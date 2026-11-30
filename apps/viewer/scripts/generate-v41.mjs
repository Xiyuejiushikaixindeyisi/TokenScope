import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { compile } from 'json-schema-to-typescript';
const root = new URL('../../../', import.meta.url);
const revision = process.argv[2];
if (!['ds41-r1','eight-models-r2'].includes(revision)) throw Error('Unknown contract revision');
const folder = `docs/contracts/simulator-v41/${revision}/`;
const read = async p => JSON.parse(await readFile(new URL(p,root), 'utf8'));
const manifest = await read(folder + 'manifest.json');
if (manifest.status !== 'backend_verified_frozen') throw Error('Backend contract is not verified');
for (const [file, hash] of Object.entries(manifest.files)) {
  if (createHash('sha256').update(await readFile(new URL(folder+file,root))).digest('hex') !== hash) throw Error('Contract digest: '+file);
}
function typeSchema(value) {
  if (Array.isArray(value)) return value.map(typeSchema);
  if (!value || typeof value !== 'object') return value;
  const result = Object.fromEntries(Object.entries(value).map(([k,v]) => [k,typeSchema(v)]));
  if (result.prefixItems) { result.items=result.prefixItems; delete result.prefixItems; }
  return result;
}
const banner = `/* Generated from verified V4.1 ${revision}; do not edit. */`;
const view = await read(folder+'view.schema.json');
const names = Object.keys(view.$defs);
const dir = new URL('../src/api/generated/',import.meta.url);
await writeFile(new URL('schema.json',dir),JSON.stringify(view, null, 2)+'\n');
await writeFile(new URL('types.ts',dir),await compile({...view,title:'ContractTypes',type:'object',properties:Object.fromEntries(names.map(n=>[n,{$ref:`#/$defs/${n}`}])),required:names,additionalProperties:false},'ContractTypes',{bannerComment:banner,unreachableDefinitions:true}));
await writeFile(new URL('../contract-lock.json',dir),JSON.stringify({contract_version:revision,runtime_implemented:true,definitions:names,inputs:manifest.files},null,2));
for (const [kind,file,prefix] of [['user','user.schema.json',''],['user','user-discovery.schema.json','HV2'],['ma','ma.schema.json','']]) {
  const raw = await read(folder+file);
  const schemas = kind==='ma'? raw:Object.fromEntries(Object.keys(raw.$defs).map(k=>[k,{$defs:raw.$defs,$ref:`#/$defs/${k}`} ]));
  const target=new URL(`../src/api/v2/generated/${kind}/`,import.meta.url); await mkdir(target,{recursive:true});
  let exports=banner+'\n';
  for (const [key,value] of Object.entries(schemas)) {
    await writeFile(new URL(prefix+key+'.ts',target),await compile(typeSchema(value),key,{bannerComment:banner}));
    if (!prefix) await writeFile(new URL(key+'.json',target),JSON.stringify(value));
    exports+=`export type { ${key} } from './${key}';\n`;
  }
  await writeFile(new URL(prefix?'hv2-schemas.json':'schemas.json',target),JSON.stringify(schemas));
  if (!prefix) await writeFile(new URL('index.ts',target),exports);
  await writeFile(new URL('manifest.json',target),JSON.stringify(manifest,null,2));
}
const user=new URL('../src/api/v2/generated/user/',import.meta.url);
await writeFile(new URL('hv2.openapi.json',user),JSON.stringify(await read(folder+'user.openapi.json')));
await writeFile(new URL('legacy.openapi.json',user),JSON.stringify(await read(folder+'user-original-operations.openapi.json')));
const catalog=await read(folder+'models.json');
await writeFile(new URL('model-catalog.ts',dir),banner+'\nexport const models = '+JSON.stringify(catalog.models)+' as const;\nexport const modelServices = '+JSON.stringify(catalog.services)+' as const;\n');
console.log('Generated verified',revision);
