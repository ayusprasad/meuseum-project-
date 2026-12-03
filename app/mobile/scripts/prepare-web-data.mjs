import { mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const sourcePath = path.join(repoRoot, 'streamlit_data', 'exhibits.json');
const outputRoot = path.resolve(here, '..', 'public', 'data', 'exhibits');
const ids = new Set();
const records = JSON.parse(await readFile(sourcePath, 'utf8'));

if (!Array.isArray(records) || records.length < 150) {
  throw new Error('Expected the checked-in 150+ exhibit catalogue.');
}

await rm(outputRoot, { recursive: true, force: true });
await mkdir(outputRoot, { recursive: true });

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
    description: String(source.description || '').slice(0, 6000),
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
