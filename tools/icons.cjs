// Rebuild the app artwork from its single vector source.
// npm install --prefix target/art --ignore-scripts @resvg/resvg-js@2.6.2
const { Resvg } = require('../target/art/node_modules/@resvg/resvg-js')
const fs = require('node:fs')
const svg = fs.readFileSync('packaging/icons/RustIfy.svg')
const render = size => new Resvg(svg, {fitTo: {mode: 'width', value: size}}).render().asPng()
const sizes = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
const header = Buffer.alloc(6 + sizes.length * 16)
header.writeUInt16LE(1, 2)
header.writeUInt16LE(sizes.length, 4)
let offset = header.length
const rasters = sizes.map((size, index) => {
  const png = render(size)
  const p = 6 + 16 * index
  header[p] = header[p+1] = size % 256
  header.writeUInt16LE(1, p + 4)
  header.writeUInt16LE(32, p + 6)
  header.writeUInt32LE(png.length, p + 8)
  header.writeUInt32LE(offset, p + 12)
  offset += png.length
  return png
})
fs.writeFileSync('packaging/windows/RustIfy.ico', Buffer.concat([header, ...rasters]))
fs.writeFileSync('packaging/icons/RustIfy.png', rasters.at(-1))
fs.writeFileSync('packaging/macos/icon-1024.png', render(1024))
fs.writeFileSync('docs/assets/images/logo.svg', svg)
