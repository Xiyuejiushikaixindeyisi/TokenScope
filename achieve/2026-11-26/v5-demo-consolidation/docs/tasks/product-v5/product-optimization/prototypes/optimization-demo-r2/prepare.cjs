// Copy frozen B08 presentation resources and synthetic acceptance fixtures only.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'../../../../../..');
const read=p=>JSON.parse(fs.readFileSync(path.join(root,p),'utf8'));
const base='artifacts/validation/simulator-v41/V41-B08/e2e-01';
const dist='artifacts/validation/simulator-v41/V41-B08/dist';
fs.mkdirSync(path.join(__dirname,'baseline'),{recursive:true});
fs.cpSync(path.join(root,dist),path.join(__dirname,'baseline'),{recursive:true});
const original=fs.readFileSync(path.join(__dirname,'baseline/index.html'),'utf8');
fs.writeFileSync(path.join(__dirname,'baseline/index.html'),original.replace('</head>','<script src="../replay-data.js"></script><script src="../replay.js"></script><script defer src="../increment.js"></script></head>'));
const example=read('docs/contracts/user-monitoring-v2/2.1.0/examples.json').find(v=>v.model==='DiscoveryPage').value;
const models=[];
for(let i=0;i<8;i++){
  const ranking=read(`${base}/model-${i}-ranking.json`),snapshots=read(`${base}/model-${i}-snapshots.json`),result=read(`${base}/model-${i}-base.json`).result;
  const entries=Object.values(snapshots).map(s=>({...structuredClone(example.entries[0]),appid:s.identity.appid,request_count:s.metrics.request_count,prompt_p90:s.metrics.quantiles.prompt_tokens.p90,
    source:{...example.entries[0].source,base_run_id:s.identity.run_id,user_run_id:ranking.user_run_id,model_id:s.identity.model_id,common_name:ranking.common_name,index_revision:ranking.index_revision,input_sha256:s.provenance.input_sha256,manifest_sha256:'a'.repeat(64),settings_sha256:'b'.repeat(64),encoder_identity:s.provenance.runtime.encoder_identity,asset_identity:s.provenance.runtime.asset_identity,file_observed_time_range_utc:[s.provenance.file_data_range_utc.start,s.provenance.file_data_range_utc.end]},registration_order:String(i+1)}));
  const receipt={service_instance_id:ranking.service_instance_id,user_run_id:ranking.user_run_id,base_run_id:result.run_id,model_id:result.model_id,common_name:ranking.common_name,index_revision:ranking.index_revision,state:'ready',error_code:null};
  models.push({ranking,snapshots,entries,receipt});
}
const instance=models[0].receipt.service_instance_id;
const discovery={...example,service_instance_id:instance,entries:models.flatMap(m=>m.entries),total:'16'};
const wire=read('docs/contracts/simulator-v41/eight-models-r2/runtime.openapi.json');
const bundle={instance,models,discovery,openapi:wire};
fs.writeFileSync(path.join(__dirname,'replay-data.js'),'window.REVIEW_DATA='+JSON.stringify(bundle)+';');
const hashes={};for(const name of fs.readdirSync(path.join(root,dist,'assets'))){const relative=`${dist}/assets/${name}`;hashes[relative]=crypto.createHash('sha256').update(fs.readFileSync(path.join(root,relative))).digest('hex');}
fs.writeFileSync(path.join(__dirname,'baseline-manifest.json'),JSON.stringify({source:'V4.1 B08 frozen build; copied assets unchanged',hashes,fixture_source:base,fixture_note:'Previously generated synthetic acceptance fixtures; not Huawei rerun data',session:'01a21196-1e9b-7040-9dc2-b02d15ddd346'},null,2));
console.log(JSON.stringify({models:models.length,entries:discovery.entries.length,assets:Object.keys(hashes).length}));
