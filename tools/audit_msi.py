"""Verify the RustIfy MSI in read-only mode. No installation or disk extraction."""
import ctypes as ct
from contextlib import contextmanager
import hashlib
import io
from pathlib import Path
import re
import struct
import sys

UPGRADE = "{CE765F48-FCF6-45F2-9634-D551586F0472}"
from check_distribution import VERSION
MAX_SIZE = 160 * 1024**2
EXECUTABLE = "[#RustIfyExe]"
H, P, W = ct.c_uint32, ct.c_void_p, ct.c_wchar_p
HP = ct.POINTER(H)
WORD = ct.c_uint16
INT = ct.c_int32
FD = ct.c_ssize_t


def require(ok, label):
    if not ok:
        raise ValueError(f"MSI: {label}")


def _function(dll, name, result, *args):
    f = getattr(dll, name)
    f.argtypes = args
    f.restype = result
    return f


class Database:
    """Only MSI read operations. In particular, never open an installer session."""
    def __init__(self, path):
        require(sys.platform == "win32" and ct.sizeof(P) == 8, "Windows x64 requis")
        dll = ct.WinDLL("msi.dll", winmode=0x800)
        self._close = _function(dll, "MsiCloseHandle", H, H)
        self._open = _function(dll, "MsiOpenDatabaseW", H, W, W, HP)
        self._query = _function(dll, "MsiDatabaseOpenViewW", H, H, W, HP)
        self._execute = _function(dll, "MsiViewExecute", H, H, H)
        self._fetch = _function(dll, "MsiViewFetch", H, H, HP)
        self._text = _function(dll, "MsiRecordGetStringW", H, H, H, W, HP)
        self._stream = _function(dll, "MsiRecordReadStream", H, H, H, P, HP)
        self._summary = _function(dll, "MsiGetSummaryInformationW", H, H, W, H, HP)
        self._property = _function(dll, "MsiSummaryInfoGetPropertyW", H, H, H, HP,
                                   ct.POINTER(INT), P, W, HP)
        self.db = H()
        # A null persistence argument is MSIDBOPEN_READONLY.
        require(self._open(str(path), None, ct.byref(self.db)) == 0, "base illisible")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._close(self.db)

    @contextmanager
    def _handle(self):
        h = H()
        try:
            yield h
        finally:
            if h.value:
                self._close(h)

    def summary(self, prop):
        with self._handle() as info:
            require(self._summary(self.db, None, 0, ct.byref(info)) == 0, "résumé absent")
            kind, number, size = H(), INT(), H(2048)
            buf = ct.create_unicode_buffer(size.value)
            require(self._property(info, prop, ct.byref(kind), ct.byref(number),
                                   None, buf, ct.byref(size)) == 0, "résumé invalide")
            return number.value if kind.value in (2, 3) else buf.value

    def _field(self, record, index, binary):
        if not binary:
            size = H(32768)
            buf = ct.create_unicode_buffer(size.value)
            require(self._text(record, index, buf, ct.byref(size)) == 0, "texte illisible")
            return buf.value
        buf = ct.create_string_buffer(65536)
        data = bytearray()
        while True:
            size = H(len(buf))
            require(self._stream(record, index, buf, ct.byref(size)) == 0, "flux illisible")
            require(len(data)+size.value <= MAX_SIZE, "flux trop grand")
            data.extend(buf.raw[:size.value])
            if size.value < len(buf):
                return bytes(data)

    def rows(self, table, columns, binary=None):
        names = columns.split()
        quote = chr(96)
        sql = "SELECT " + ", ".join(quote+n+quote for n in names) + " FROM " + quote+table+quote
        result = []
        with self._handle() as view:
            require(self._query(self.db, sql, ct.byref(view)) == 0 and
                    self._execute(view, 0) == 0, f"table {table} illisible")
            while True:
                with self._handle() as record:
                    status = self._fetch(view, ct.byref(record))
                    if status == 259:  # ERROR_NO_MORE_ITEMS
                        break
                    require(status == 0 and len(result) < 4096, f"lignes {table} invalides")
                    result.append(tuple(self._field(record, j, name == binary)
                                        for j, name in enumerate(names, 1)))
        return result


class _Notice(ct.Structure):
    # Native Windows SDK fdi.h, x64 default alignment.
    _fields_ = [("size", INT), ("name", ct.c_char_p), ("other", P), ("third", P),
                ("context", P), ("fd", FD), ("date", WORD), ("time", WORD),
                ("attributes", WORD), ("set_id", WORD), ("cabinet", WORD),
                ("folder", WORD), ("error", INT)]


def _check_cabinet(data, members):
    """FDI reads a single memory stream. Its output handle only compares bytes."""
    require(data[:4] == b"MSCF" and 36 <= len(data) <= MAX_SIZE and
            struct.unpack_from("<I", data, 8)[0] == len(data) and
            struct.unpack_from("<HH", data, 28) == (len(members), 0), "structure CAB inattendue")
    require(0 < len(members) <= 4096 and
            all(re.fullmatch(r"[a-zA-Z_][\w.]{0,71}", k, re.ASCII) for k in members),
            "nom interne CAB invalide")
    require(sys.platform == "win32" and ct.sizeof(P) == 8, "Windows x64 requis")
    dll = ct.CDLL("cabinet.dll", winmode=0x800)
    crt = ct.CDLL("msvcrt.dll", winmode=0x800)
    alloc = _function(crt, "malloc", P, ct.c_size_t)
    free = _function(crt, "free", None, P)
    create = _function(dll, "FDICreate", P, P, P, P, P, P, P, P, INT, P)
    copy = _function(dll, "FDICopy", INT, P, ct.c_char_p, ct.c_char_p, INT, P, P, P)
    destroy = _function(dll, "FDIDestroy", INT, P)
    # FDI opens independent cursors for the member directory and data blocks.
    inputs = {}
    next_fd = 10
    done = set()
    current = None
    offset = 0
    failed = False

    def safe(result, error, *args):
        def wrap(f):
            @ct.CFUNCTYPE(result, *args)
            def callback(*values):
                nonlocal failed
                try:
                    return f(*values)
                except Exception:
                    failed = True
                    return error
            return callback
        return wrap

    @safe(FD, -1, ct.c_char_p, INT, INT)
    def open_input(name, flags, mode):
        nonlocal next_fd
        require(name == b"data.cab" and not flags & 3 and len(inputs) < 8, "CAB externe")
        next_fd += 1
        inputs[next_fd] = io.BytesIO(data)
        return next_fd

    @safe(H, 0xffffffff, FD, P, H)
    def read_input(fd, buf, n):
        require(fd in inputs and n <= MAX_SIZE, "lecture CAB invalide")
        block = inputs[fd].read(n)
        ct.memmove(buf, block, len(block))
        return len(block)

    @safe(INT, -1, FD, INT, INT)
    def seek_input(fd, delta, kind):
        require(fd in inputs and kind in (0, 1, 2), "position CAB invalide")
        pos = inputs[fd].seek(delta, kind)
        require(0 <= pos <= len(data), "position CAB hors limites")
        return pos

    @safe(INT, -1, FD)
    def close_handle(fd):
        if fd != 2:
            inputs.pop(fd).close()
        return 0

    @safe(H, 0xffffffff, FD, P, H)
    def compare_output(fd, buf, n):
        nonlocal offset
        require(fd == 2 and current is not None, "sortie CAB invalide")
        wanted = members[current]
        require(offset+n <= len(wanted) and wanted[offset:offset+n] == ct.string_at(buf, n),
                "contenu CAB différent")
        offset += n
        return n

    @safe(FD, -1, INT, ct.POINTER(_Notice))
    def notify(kind, ptr):
        nonlocal current, offset
        entry = ptr.contents
        if kind == 0:  # fdintCABINET_INFO
            require(entry.cabinet == 0, "CAB multiple")
            return 0
        if kind == 2:  # fdintCOPY_FILE
            name = entry.name.decode("ascii")
            require(current is None and name in members and name not in done and
                    entry.size == len(members[name]), "fichier CAB inattendu")
            current, offset = name, 0
            return 2
        if kind == 3:  # fdintCLOSE_FILE_INFO
            require(entry.fd == 2 and current and offset == len(members[current]), "fichier CAB incomplet")
            done.add(current)
            current = None
            return 1
        if kind == 5:  # fdintENUMERATE
            return 0
        raise ValueError("CAB externe ou fractionné")

    status = (INT * 3)()
    ctx = create(alloc, free, open_input, read_input, compare_output, close_handle,
                 seek_input, -1, ct.byref(status))
    require(ctx, "initialisation du lecteur CAB")
    try:
        ok = copy(ctx, b"data.cab", b"", 0, notify, None, None)
    finally:
        destroy(ctx)
    require(ok and not failed and current is None and done == set(members),
            "fichiers du CAB différents ou incomplets")


TABLES = {
    "Property", "Directory", "File", "Component", "Feature", "FeatureComponents", "Upgrade",
    "Registry", "Shortcut", "Icon", "Media", "_Validation", "RemoveFile", "MsiFileHash",
    "LaunchCondition", "AppSearch", "RegLocator", "Signature", "TextStyle", "Dialog", "Control",
    "ControlEvent", "EventMapping", "AdminUISequence", "AdminExecuteSequence", "AdvtExecuteSequence",
    "InstallUISequence", "InstallExecuteSequence", "ListBox",
}
GUID = re.compile(r"\{[0-9A-F]{8}(?:-[0-9A-F]{4}){3}-[0-9A-F]{12}\}")
CAP = r"Software\RustIfy\WindowsX64\Capabilities"
PROGID = "RustIfy.x64.spotify"
CLASS = "Software\\Classes\\" + PROGID
ICON = "RustIfy.ico"
ALLOWED_ACTIVE = {"RustIfy.exe", "projectM-4.dll", "Sources/Rebuild-projectM.ps1"}
MARKER = "spotifast-installer.txt"


def _segment(value):
    require(value and value[-1] not in " ." and not re.search(r'[<>:"/\\|?*\x00-\x1f]', value) and
            not re.match(r"^(?:con|nul|prn|aux|com[0-9]|lpt[0-9])(?:\.|$)", value, re.I),
            "nom de fichier non sûr")
    return value


def _long_name(encoded):
    parts = encoded.split("|")
    require(1 <= len(parts) <= 2, "alias MSI invalide")
    return [_segment(part) for part in parts][-1]


def _check_expected(expected):
    require(expected and len(expected) <= 4096 and
            len({name.casefold() for name in expected}) == len(expected) and
            sum(map(len, expected.values())) <= MAX_SIZE, "manifeste invalide")
    for path, data in expected.items():
        require(isinstance(data, bytes), "contenu non binaire")
        for segment in path.split("/"):
            _segment(segment)
        if (path.casefold().endswith((".exe", ".dll", ".sys", ".msi", ".com", ".scr", ".vbs",
                                      ".lnk", ".cmd", ".bat", ".ps1", ".js", ".hta", ".reg")) or
                data.startswith(b"MZ")):
            require(path in ALLOWED_ACTIVE, "programme supplémentaire")
    require({"RustIfy.exe", "projectM-4.dll", "LICENSE", "SHA256SUMS.txt", "NOTICE.txt",
             "LICENSES.txt", "LGPL-2.1.txt", "LIRE-MOI.txt", "components.json", MARKER} <= expected.keys()
            and expected[MARKER].strip() == b"spotifast-installer-v1"
            and not any(k.casefold().endswith("-portable.txt") for k in expected), "contenu incomplet")


def _compound_size(data):
    """Reject appended payloads. WiX may end inside the final regular CFB sector."""
    require(data[:8] == bytes.fromhex("d0cf11e0a1b11ae1") and len(data) >= 512,
            "signature du conteneur MSI incorrecte")
    size = 1 << struct.unpack_from("<H", data, 30)[0]
    count, first = struct.unpack_from("<II", data, 44)
    require(size in (512, 4096) and 0 < count <= 109 and len(data) <= MAX_SIZE,
            "conteneur MSI inattendu")

    def sector(i):
        require((i+1)*size < len(data), "secteur MSI absent")
        return data[(i+1)*size:(i+2)*size]

    fat = b"".join(sector(i) for i in struct.unpack_from(f"<{count}I", data, 76))
    require(len(fat) == count*size, "table MSI tronquée")

    def chain(i):
        seen = set()
        while i != 0xfffffffe:
            require(i not in seen and 4*i+4 <= len(fat), "chaîne de secteurs MSI invalide")
            seen.add(i)
            yield i
            i = struct.unpack_from("<I", fat, 4*i)[0]

    directory = b"".join(sector(i) for i in chain(first))
    end = 0
    for pos in range(0, len(directory), 128):
        start, length = struct.unpack_from("<IQ", directory, pos+116)
        if directory[pos+66] != 2 or length < 4096:
            continue
        indices = list(chain(start))
        require(len(indices) == (length+size-1)//size, "taille de flux MSI incohérente")
        end = max(end, (indices[-1]+1)*size + (length-1) % size + 1)
    require(end == len(data), "données après le dernier flux MSI")


def _folders(rows):
    dirs = {key: (parent, name) for key, parent, name in rows}
    require(len(dirs) == len(rows) and dirs.get("TARGETDIR") == ("", "SourceDir"),
            "racine MSI invalide")
    for name in ("LocalAppDataFolder", "ProgramMenuFolder"):
        require(dirs[name][0] == "TARGETDIR", "dossier système redirigé")
    programs, install_name = dirs["INSTALLFOLDER"]
    require(_long_name(install_name) == "RustIfy x64" and
            dirs[programs][0] == "LocalAppDataFolder" and _long_name(dirs[programs][1]) == "Programs",
            "chemin d’installation différent")
    result = {"INSTALLFOLDER": ""}
    pending = set(dirs) - {"TARGETDIR", "LocalAppDataFolder", programs, "ProgramMenuFolder",
                           "INSTALLFOLDER"}
    while pending:
        ready = {k for k in pending if dirs[k][0] in result}
        require(ready, "arborescence cyclique ou hors installation")
        for key in ready:
            parent, name = dirs[key]
            result[key] = result[parent] + _long_name(name) + "/"
        pending -= ready
    require(len({x.casefold() for x in result.values()}) == len(result), "dossier dupliqué")
    return result


def _files(rows, folders, components, expected):
    members, seen, sequence = {}, set(), set()
    for key, comp, name, size, attributes, number in rows:
        require(comp in components and components[comp] in folders, "composant hors installation")
        path = folders[components[comp]] + _long_name(name)
        require(key not in members and path in expected and path not in seen and
                int(size) == len(expected[path]) and attributes == "512" and
                (key == "RustIfyExe") == (path == "RustIfy.exe"), "table File différente")
        members[key] = expected[path]
        seen.add(path)
        sequence.add(int(number))
    require(seen == set(expected) and sequence == set(range(1, len(expected)+1)),
            "fichiers absents ou séquences invalides")
    return members


def _registry(rows, components):
    expected = {
        ("Menu", r"Software\RustIfy\WindowsX64", "StartMenu"): "#1",
        ("Protocol", r"Software\RegisteredApplications", "RustIfy x64"): CAP,
        ("Protocol", CAP, "ApplicationName"): "RustIfy",
        ("Protocol", CAP, "ApplicationDescription"): "Client de lecture indépendant pour Spotify",
        ("Protocol", CAP, "ApplicationIcon"): '"[#RustIfyExe]",0',
        ("Protocol", CAP + r"\URLAssociations", "spotify"): PROGID,
        ("Protocol", CLASS, ""): "URL:RustIfy",
        ("Protocol", CLASS, "URL Protocol"): "",
        ("Protocol", CLASS + r"\DefaultIcon", ""): '"[#RustIfyExe]",0',
        ("Protocol", CLASS + r"\shell\open\command", ""): '"[#RustIfyExe]" "%1"',
    }
    for comp in components.keys() - {"Menu", "Protocol"}:
        expected[comp, r"Software\RustIfy\WindowsX64\Payload", comp] = "#1"
    ids = {}
    for ident, root, key, name, value, comp in rows:
        field = comp, key, name
        require(root == "1" and field in expected and expected.pop(field) == value,
                "écriture du registre inattendue")
        ids[ident] = comp
    require(not expected, "inscription du programme incomplète")
    return ids


def _identity(db):
    require(db.summary(7) == "x64;1036" and db.summary(15) == 10, "portée ou cible inattendue")
    props = dict(db.rows("Property", "Property Value"))
    mandatory = {"ProductName": "RustIfy", "Manufacturer": "RustIfy", "ProductVersion": VERSION,
                 "ProductLanguage": "1036", "UpgradeCode": UPGRADE, "ARPPRODUCTICON": ICON,
                 "MSIRESTARTMANAGERCONTROL": "DisableShutdown", "REBOOT": "ReallySuppress",
                 "ARPNOMODIFY": "1", "DefaultUIFont": "Body"}
    require(all(props.get(k) == v for k, v in mandatory.items()) and
            set(props) <= set(mandatory) | {"ProductCode", "SecureCustomProperties"} and
            GUID.fullmatch(props.get("ProductCode", "")) and props["ProductCode"] != UPGRADE,
            "identité ou propriétés de sécurité inattendues")
    upgrades = db.rows("Upgrade", "UpgradeCode VersionMin VersionMax Attributes Remove ActionProperty")
    require(len(upgrades) == 2 and set(upgrades) == {
                (UPGRADE, "", VERSION, "1", "", "WIX_UPGRADE_DETECTED"),
                (UPGRADE, VERSION, "", "2", "", "WIX_DOWNGRADE_DETECTED")} and
            set(props["SecureCustomProperties"].split(";")) ==
            {"WIX_UPGRADE_DETECTED", "WIX_DOWNGRADE_DETECTED"},
            "mise à niveau étrangère")
    return props["ProductCode"]


def _integration(db, tables, components, folders):
    shortcut, = db.rows("Shortcut", "Directory_ Name Component_ Target Arguments Icon_ WkDir")
    folder, label, owner, target, args, image, cwd = shortcut
    require((folder, _long_name(label), owner, target, args, image, cwd) ==
            ("ProgramMenuFolder", "RustIfy (x64)", "Menu", EXECUTABLE, "", ICON, "INSTALLFOLDER"),
            "raccourci inattendu")
    if "RemoveFile" in tables:
        for comp, name, directory, mode in db.rows("RemoveFile", "Component_ FileName DirProperty InstallMode"):
            require(mode == "2" and not name and directory in folders and components.get(comp) == directory,
                    "suppression hors du dossier de l’application")
    if "RegLocator" in tables:
        require(db.rows("RegLocator", "Root Key Name") ==
                [("2", r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "CurrentBuildNumber")],
                "lecture du registre inattendue")
    if "AppSearch" in tables:
        require(db.rows("AppSearch", "Property Signature_") == [("WINDOWSBUILD", "CurrentBuild")],
                "recherche système inattendue")
    require(db.rows("Dialog", "Dialog Control_Default Control_Cancel") ==
            [("InstallWelcome", "Cancel", "Cancel")] and
            all(row[0] in {"Text", "Line", "PushButton"} and not row[1]
                for row in db.rows("Control", "Type Property")), "dialogue ou commande inattendu")
    events = db.rows("ControlEvent", "Dialog_ Control_ Event Argument")
    require(len(events) == 2 and set(events) ==
            {("InstallWelcome", "Proceed", "EndDialog", "Return"),
             ("InstallWelcome", "Cancel", "EndDialog", "Exit")}, "action de dialogue inattendue")
    require({c for c, in db.rows("LaunchCondition", "Condition")} ==
            {"NOT WIX_DOWNGRADE_DETECTED", "Installed OR NOT WINDOWSBUILD OR WINDOWSBUILD >= 10240"},
            "conditions de démarrage inattendues")
    standard = {"AppSearch", "FindRelatedProducts", "LaunchConditions", "ValidateProductID",
                "CostInitialize", "FileCost", "CostFinalize", "MigrateFeatureStates", "InstallValidate",
                "InstallInitialize", "RemoveExistingProducts", "ProcessComponents", "UnpublishFeatures",
                "RemoveRegistryValues", "RemoveShortcuts", "RemoveFiles", "RemoveFolders", "CreateFolders",
                "InstallFiles", "CreateShortcuts", "WriteRegistryValues", "RegisterUser", "RegisterProduct",
                "PublishFeatures", "PublishProduct", "InstallFinalize"}
    for table in sorted(t for t in tables if t.endswith("Sequence")):
        rows = db.rows(table, "Action Condition Sequence")
        allowed = standard.copy()
        if "UI" in table:
            allowed.add("ExecuteAction")
        if table == "AdminExecuteSequence":
            allowed.add("InstallAdminPackage")
        if table == "InstallUISequence":
            allowed.add("InstallWelcome")
        require(all(action in allowed and int(position) > 0 and
                    cond == ("NOT Installed AND NOT REMOVE" if action == "InstallWelcome" else "")
                    for action, cond, position in rows), "action inattendue dans la séquence MSI")
    seq = {key: int(position) for key, position in db.rows("InstallExecuteSequence", "Action Sequence")}
    require(set(seq) == standard, "action requise absente du MSI")
    require(seq["InstallInitialize"] < seq["RemoveExistingProducts"] < seq["InstallFiles"] <
            seq["InstallFinalize"] and all(seq[k] > 0 for k in ("CreateShortcuts", "WriteRegistryValues",
            "RemoveRegistryValues", "RemoveShortcuts", "RemoveFiles")), "séquence MSI incorrecte")


def audit(msi: Path, expected: dict[str, bytes], icon: bytes) -> dict:
    """Audit the Windows x64 package against already verified distribution bytes."""
    msi = Path(msi).absolute()
    _check_expected(expected)
    require(msi.resolve() == msi and msi.is_file() and 0 < msi.stat().st_size <= MAX_SIZE,
            "fichier MSI invalide")
    container = msi.read_bytes()
    _compound_size(container)
    digest = hashlib.sha256(container).hexdigest()
    del container
    with Database(msi) as db:
        tables = {name for name, in db.rows("_Tables", "Name")}
        require(tables <= TABLES and "CustomAction" not in tables, "table MSI inattendue")
        product = _identity(db)
        folders = _folders(db.rows("Directory", "Directory Directory_Parent DefaultDir"))
        rows = db.rows("Component", "Component ComponentId Directory_ Attributes Condition KeyPath")
        components = {k: folder for k, _, folder, _, _, _ in rows}
        require(components.get("Menu") == "ProgramMenuFolder" and components.get("Protocol") == "INSTALLFOLDER"
                and len(set(k[1] for k in rows)) == len(rows), "composants inattendus")
        registry = _registry(db.rows("Registry", "Registry Root Key Name Value Component_"), components)
        for key, guid, folder, attrs, cond, keypath in rows:
            require(GUID.fullmatch(guid) and int(attrs) == 260 and not cond and
                    registry.get(keypath) == key and (folder in folders or key == "Menu"),
                    "composant conditionnel ou incorrect")
        require(db.rows("Feature", "Feature Level") == [("Client", "1")] and
                set(db.rows("FeatureComponents", "Feature_ Component_")) == {("Client", k) for k in components},
                "fonctionnalité manquante")
        _integration(db, tables, components, folders)
        members = _files(db.rows("File", "File Component_ FileName FileSize Attributes Sequence"),
                         folders, components, expected)
        disk, last, cabinet = db.rows("Media", "DiskId LastSequence Cabinet")[0]
        require(db.rows("Media", "DiskId") == [("1",)] and disk == "1" and
                cabinet in ("#cab1.cab", "#rustify.cab") and int(last) == len(members), "média inattendu")
        streams = {s for s, in db.rows("_Streams", "Name")}
        require(streams == {cabinet[1:], "Icon." + ICON, "\x05SummaryInformation"} and
                not db.rows("_Storages", "Name"), "flux MSI supplémentaire")
        require(db.rows("Icon", "Name Data", "Data") == [(ICON, icon)], "icône différente")
        data = dict(db.rows("_Streams", "Name Data", "Data"))[cabinet[1:]]
        _check_cabinet(data, members)
    require(hashlib.sha256(msi.read_bytes()).hexdigest() == digest, "MSI modifié pendant le contrôle")
    return {"files": len(members), "cabinet": cabinet, "sha256": digest, "product_code": product,
            "upgrade_code": UPGRADE, "version": VERSION, "architecture": "x64", "scope": "perUser",
            "components": len(components), "registry_rows": len(registry), "icon_verified": True,
            "custom_actions": 0, "all_bytes_verified": True, "protocol": PROGID,
            "installed_bytes": sum(len(v) for v in expected.values()),
            "cabinet_sha256": hashlib.sha256(data).hexdigest()}
