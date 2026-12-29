# RustIfy 0.19.6 · Grandes listes de résultats

## Coût des copies

La 0.19.5 copiait la réponse complète à chaque mise en page, puis chaque
titre une deuxième fois pour créer la liste de lecture affichée. La 0.19.6
déplace temporairement la réponse dans la vue, prépare chaque ligne visible
et ses voisines, puis remet la réponse en place avant de calculer la page
suivante. Les actions attendent la fin de la mise en page.

La mesure isole ces opérations sur les types réels de `src/api/models.rs`.
Un seul onglet contient des résultats. Chaque titre fictif a un identifiant,
un nom, une URI, un artiste et un album sans illustrations. Dix lignes sont
préparées dans la variante optimisée. Le test utilise le compilateur
Rust 1.101.0, l’optimisation de niveau 3 et deux unités de génération de code
sous Windows x64 10.0.26200 sur un Ryzen 5 5600X.

Pour chaque variante, cinq lots d’échauffement précèdent cent lots chronométrés.
Chaque lot contient dix passages. Le tableau donne les médianes de trois
exécutions alternées par variante. Les centiles portent sur le temps moyen
d’un passage dans chaque lot, en microsecondes.

| Titres chargés | Copies simulées | p50 | p95 | p99 |
|---:|:---|---:|---:|---:|
| 10 | 0.19.5 | 12,86 | 26,21 | 59,70 |
| 10 | 0.19.6 | 5,05 | 15,98 | 59,19 |
| 1 000 | 0.19.5 | 1 989,89 | 5 027,84 | 7 266,18 |
| 1 000 | 0.19.6 | 5,20 | 8,22 | 26,69 |

Avec 1 000 titres, le p50 varie de 1 972,73 à 2 103,96 µs avant et de 5,07 à
5,24 µs après. Les compilations concurrentes perturbent les valeurs extrêmes.
Ce microtest exclut le réseau, le dessin, le calcul du nombre de lignes
visibles et le GPU. L’amélioration de la fluidité réelle reste à mesurer.

Pour reproduire la comparaison, préparer `results` avec une page complète
de titres (`Page::whole`). Donner à chaque titre un identifiant décimal, un
nom et deux URI distinctes pour le titre et son album. L’artiste porte un
nom unique partagé entre les titres. Laisser les autres champs par défaut.
Les deux passages chronométrés utilisent `std::hint::black_box`.

```rust
// 0.19.5
let frame = black_box(&results).clone();
let items: Vec<_> = frame.tracks.as_ref().unwrap().items
    .iter().cloned().map(PlayableItem::Track).collect();
black_box(items);
```

```rust
// 0.19.6
let frame = std::mem::take(black_box(&mut results));
for track in frame.tracks.as_ref().unwrap().items.iter().take(10) {
    black_box(PlayableItem::Track(track.clone()));
}
*black_box(&mut results) = frame;
```

## Vérification fonctionnelle

Les tests hors écran vérifient le maintien des résultats et de la pagination,
le premier lot sans titre visible, ainsi que l’indication d’un filtre vide en
français et en anglais. Le modèle teste aussi les doublons dans une même page
et les décalages hors limites. Si une réponse omet la catégorie demandée
ou arrive avec un décalage inattendu, le lecteur garde les résultats déjà
chargés et interrompt les demandes automatiques pour cette catégorie.

```powershell
cargo test --locked --lib demo::tests::search_draws_only_visible_songs
cargo test --locked --lib demo::tests::search_withheld_results_advance
cargo test --locked --lib demo::tests::empty_search_category
cargo test --locked --lib api::models::tests::
```

Le nombre de lignes préparées augmente avec la hauteur de la fenêtre.
Pour comparer les anciens calculs, consulter `src/ui/search.rs` sur la
révision `b562f22`. Les fichiers du profil et les droits du compte ne changent pas.
