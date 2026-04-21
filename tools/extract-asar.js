const fs = require("fs");
const path = require("path");

const source = process.argv[2];
const destination = process.argv[3];

if (!source || !destination) {
  console.error("Usage: node tools/extract-asar.js <source.asar> <destination>");
  process.exit(1);
}

const archive = fs.readFileSync(source);
const headerSize = archive.readUInt32LE(4);
const jsonSize = archive.readUInt32LE(12);
const header = JSON.parse(archive.slice(16, 16 + jsonSize).toString("utf8"));
const contentStart = 8 + headerSize;

function extractDirectory(node, outputDir) {
  fs.mkdirSync(outputDir, { recursive: true });
  for (const [name, child] of Object.entries(node.files || {})) {
    const childPath = path.join(outputDir, name);
    if (child.files) {
      extractDirectory(child, childPath);
      continue;
    }

    const offset = contentStart + Number(child.offset || 0);
    const content = archive.subarray(offset, offset + child.size);
    fs.mkdirSync(path.dirname(childPath), { recursive: true });
    fs.writeFileSync(childPath, content);
  }
}

extractDirectory(header, destination);
console.log(`Extracted ${source} to ${destination}`);
