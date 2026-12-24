import { copyFile, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const sourcePath = path.join(repoRoot, 'streamlit_data', 'exhibits.json');
const outputRoot = path.resolve(here, '..', 'public', 'data', 'exhibits');
const ids = new Set();
const records = JSON.parse(await readFile(sourcePath, 'utf8'));

// Workers Builds uses npm, which does not apply pnpm's checked-in camera patch.
// Keep the decoder on the same origin for the offline scanner and Worker CSP.
const scanner = path.resolve(here, '../node_modules/expo-camera/build/web/useWebQRScanner.js');
const installed = await readFile(scanner, 'utf8');
const localDecoder = "typeof window === 'undefined' ? '' : new URL('/data/jsQR.js', window.location.origin).href";
if (!installed.includes(localDecoder)) {
  const remoteDecoder = "'https://cdn.jsdelivr.net/npm/jsqr@1.2.0/dist/jsQR.min.js'";
  if (!installed.includes(remoteDecoder)) throw new Error('Review the Expo scanner decoder before exporting');
  await writeFile(scanner, installed.replace(remoteDecoder, localDecoder));
}

if (!Array.isArray(records) || records.length < 150) {
  throw new Error('Expected the checked-in 150+ exhibit catalogue.');
}

await rm(outputRoot, { recursive: true, force: true });
await mkdir(outputRoot, { recursive: true });
// The camera's blob worker imports this same-origin decoder, even when offline.
await copyFile(fileURLToPath(import.meta.resolve('jsqr')), path.join(outputRoot, '..', 'jsQR.js'));
await copyFile(fileURLToPath(import.meta.resolve('jsqr/LICENSE')), path.join(outputRoot, '..', 'jsQR.LICENSE.txt'));

function creatorNames(creators) {
  if (!Array.isArray(creators)) return '';
  return creators.map((creator) => typeof creator === 'string' ? creator : creator?.description || creator?.name || '')
    .filter(Boolean).join('; ').slice(0, 300);
}

function safeImage(value) {
  try {
    const url = new URL(value);
    const host = url.hostname.toLowerCase();
    if (url.protocol === 'https:' && (host === 'openaccess-cdn.clevelandart.org' || host === 'art.thewalters.org' || host.endsWith('.thewalters.org'))) return url.href;
  } catch {}
  return undefined;
}

function safeCatalogue(value) {
  try {
    const url = new URL(value);
    const host = url.hostname.toLowerCase();
    if (url.protocol === 'https:' && (host === 'clevelandart.org' || host.endsWith('.clevelandart.org') || host === 'thewalters.org' || host.endsWith('.thewalters.org'))) return url.href;
  } catch {}
  return undefined;
}

const index = [];
for (const source of records) {
  const id = String(source.exhibit_id || '').toUpperCase();
  if (!/^(?:CMA|WAM)-\d{1,12}$/.test(id) || ids.has(id)) throw new Error(`Invalid or duplicate exhibit ID: ${id}`);
  ids.add(id);
  const record = {
    exhibit_id: id,
    title: String(source.title || id).slice(0, 300),
    museum: String(source.museum || 'Museum collection').slice(0, 200),
    accession_number: String(source.accession_number || '').slice(0, 100),
    // Descriptions are available only from the live, approved folder response.
    fields: {
      maker: creatorNames(source.creators),
      date: String(source.date_display || ''),
      material: String(source.medium || ''),
      culture: Array.isArray(source.culture) ? source.culture.join('; ') : String(source.culture || ''),
      dimensions: String(source.dimensions || ''),
      object_type: String(source.object_type || ''),
      collection: String(source.department || ''),
    },
    image_url: safeImage(source.image?.image_url),
    catalogue_url: safeCatalogue(source.catalogue_source?.source_url),
  };
  await writeFile(path.join(outputRoot, `${id}.json`), `${JSON.stringify(record)}\n`, 'utf8');
  index.push({ exhibit_id: id, title: record.title, museum: record.museum });
}

index.sort((left, right) => left.exhibit_id.localeCompare(right.exhibit_id));
const dataRoot = path.dirname(outputRoot);
await writeFile(path.join(dataRoot, 'exhibits-index.json'), `${JSON.stringify(index)}\n`, 'utf8');
console.log(`Prepared ${index.length} public exhibit records.`);
