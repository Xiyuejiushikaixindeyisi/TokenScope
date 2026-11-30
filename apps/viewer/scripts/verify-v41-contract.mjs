import { readFile, readdir, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { resolve, join } from 'node:path';
import Ajv from 'ajv/dist/2020.js';
import addFormats from 'ajv-formats';
const root = new URL('../../../', import.meta.url);
const revision = process.argv[2];
if (!['ds41-r1', 'eight-models-r2'].includes(revision)) throw Error('Unknown revision');
const folder = `docs/contracts/simulator-v41/${revision}/`;
const read = async p => JSON.parse(await readFile(new URL(p, root), 'utf8'));
const manifest = await read(folder + 'manifest.json');
for (const [p, expected] of Object.entries(manifest.files)) {
  const bytes = await readFile(new URL(folder + p, root));
  if (createHash('sha256').update(bytes).digest('hex') !== expected) throw Error('Contract digest: ' + p);
}
for (const [p, expected] of Object.entries(manifest.historical_inputs)) {
  if (createHash('sha256').update(await readFile(new URL(p, root))).digest('hex') !== expected) throw Error('Historical contract changed: ' + p);
}
const schema = await read(folder + 'view.schema.json');
const ajv = new Ajv({ strict: false, allErrors: true, coerceTypes: false, useDefaults: false });
addFormats(ajv);
const validate = ajv.compile({ $defs: schema.$defs, $ref: '#/$defs/ViewSnapshot' });
const responses = [];
async function visit(dir) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    if (entry.isDirectory()) await visit(join(dir, entry.name));
    else if (entry.name === 'v41-view-response.json') responses.push(join(dir, entry.name));
  }
}
await visit(resolve(process.argv[3]));
if (!responses.length) throw Error('No captured actual responses');
for (const p of responses) {
  const value = JSON.parse(await readFile(p, 'utf8'));
  if (!validate(value)) throw Error(JSON.stringify(validate.errors));
  const invalid = structuredClone(value); invalid.identity.model_id = 'unknown';
  if (validate(invalid)) throw Error('Unknown model accepted');
}
const result = { status: 'PASS', revision, actualResponses: responses.length, unknownRejected: true, manifestVerified: true };
await writeFile(resolve(process.argv[4]), JSON.stringify(result, null, 2));
console.log(result);
