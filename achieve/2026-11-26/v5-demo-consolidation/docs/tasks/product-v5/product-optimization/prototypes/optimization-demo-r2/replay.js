// Browser-only fixture adapter. No backend exists, all write operations are blocked.
(()=>{
const data=window.REVIEW_DATA,clone=x=>structuredClone(x),native=window.fetch;
const reply=(x,status=200)=>Promise.resolve(new Response(JSON.stringify(x),{status,headers:{'Content-Type':'application/json'}}));
const notice=text=>parent.postMessage({type:'review-notice',text},location.origin);
const selectModel=id=>data.models.find(m=>m.receipt.user_run_id===id||m.receipt.base_run_id===id);
if(!location.hash.includes('?'))location.hash=(location.hash||'#/users')+'?run='+data.models[3].receipt.user_run_id+'&appid=synthetic.v41.a';
window.fetch=(input,init={})=>{
 const url=new URL(typeof input==='string'?input:input.url,location.href),p=url.pathname,q=url.searchParams;
 if(url.origin!==location.origin)return Promise.reject(Error('External network disabled in prototype'));
 if((init.method||'GET')!=='GET'){notice('此项沿用 V4.1 原控件，本原型不执行任务或保存设置。');return reply({error:{code:'DEMO_READ_ONLY',message:'原型只读；未提交任务或修改配置'}},409);}
 if(p==='/openapi.json')return reply(data.openapi);
 if(p==='/monitoring/catalog')return reply({service_instance_id:data.instance,view_schema_version:'1',offset:'0',limit:100,total:'0',next_offset:null,cursor:data.instance+':1',catalog_revision:'1',items:[]});
 if(p==='/monitoring/user-v2/runs')return reply(data.discovery);
 if(p==='/monitoring/user-v2/ttft/defaults')return reply({service_instance_id:data.instance,contract_version:'2.1.0',configs:[]});
 let match=p.match(/^\/monitoring\/user-v2\/runs\/([^/]+)(.*)$/);
 if(match){const m=selectModel(match[1]);if(!m)return reply({error:{code:'RUN_NOT_FOUND',message:'原型未保存该结果'}},404);
   if(!match[2])return reply(m.receipt);
   if(match[2]==='/rankings'){const value=clone(m.ranking);value.rows=value.rows.filter(r=>r.appid.includes(q.get('appid_contains')||''));value.total=String(value.rows.length);return reply(value);}
   if(match[2]==='/modes'){const r=m.ranking.rows.find(r=>r.appid===q.get('appid'))||m.ranking.rows[0];return reply({...m.ranking,appid:r.appid,bins:[r.representative_bin],total:'1',next_offset:null});}
 }
 match=p.match(/^\/analysis-runs\/([^/]+)\/(.*)$/);
 if(match){const m=selectModel(match[1]),s=m?.snapshots[q.get('appid')||'synthetic.v41.a'];if(!s)return reply({error:{code:'RUN_NOT_FOUND',message:'未保存此原型结果'}},404);
   if(match[2]==='view-snapshot')return reply(s);
   const identity={service_instance_id:data.instance,view_schema_version:'1',run_id:s.identity.run_id,appid:s.identity.appid,model_id:s.identity.model_id};
   if(match[2]==='view-signals')return reply({...identity,offset:'0',limit:50,total:'0',next_offset:null,items:[]});
   if(match[2]==='requests'){
     const total=Number(s.metrics.request_count),totals=s.metrics.totals;
     const items=Array.from({length:total},(_,i)=>({request_ref:{source_record_index:String(i+1),run_id:s.identity.run_id},hash_id:s.identity.appid+'-'+i,time_utc:`2026-11-24T01:00:0${i}.000000000Z`,position:String(i+1),...Object.fromEntries(Object.entries(totals).map(([k,v])=>[k,String(Math.floor(Number(v)/total)+(i<Number(v)%total?1:0))]))}));
     return reply({...identity,offset:'0',limit:100,total:String(total),next_offset:null,filter:{metric:'prompt_tokens',lower:'0',upper:null,hash_id:null,hash_match:'exact'},sort:{by:'prompt_tokens',order:'desc',tie_breaker:'source_record_index_asc'},items});
   }
 }
 if(p.startsWith('/baseline/')||p.endsWith('.js')||p.endsWith('.css'))return native(input,init);
 console.info('REPLAY_UNAVAILABLE',p);return reply({error:{code:'DEMO_NOT_INCLUDED',message:'此项未纳入本轮 1–5 展示评审'}},404);
};
document.addEventListener('click',e=>{const a=e.target.closest('a');if(a&&['#/ma','#/analysis'].includes(a.getAttribute('href'))){e.preventDefault();e.stopImmediatePropagation();notice(a.hash==='#/ma'?'MA 页面不属于本轮增量评审：分窗为内部数据处理，界面保持 V4.1。':'异常分析页保持 V4.1，包括 L4/L5。本轮只评审推荐入口与确认。');}},true);
window.addEventListener('hashchange',()=>parent.postMessage({type:'review-route',route:location.hash.split('?')[0].slice(2)},location.origin));
})();
