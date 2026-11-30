const fs=require('fs'),path=require('path'),crypto=require('crypto');
const {pathToFileURL}=require('url');
const root=path.resolve(__dirname,'../../../../../../../..');
const {chromium}=require(path.join(root,'apps/viewer/node_modules/playwright'));
const source=path.join(root,'docs/tasks/product-v4/promotion/huawei-report-r2/dist/index.html');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{
  const context=await browser.newContext({viewport:{width:1664,height:1040},offline:true});
  const page=await context.newPage();await page.goto(pathToFileURL(source).href);await page.evaluate(()=>document.fonts.ready);
  const spec=await page.evaluate(()=>{
   const slide=document.querySelector('#page-1'),sr=slide.getBoundingClientRect(),scale=sr.width/1600;
   const rect=e=>{const r=e.getBoundingClientRect();return {x:+((r.x-sr.x)/scale).toFixed(3),y:+((r.y-sr.y)/scale).toFixed(3),w:+(r.width/scale).toFixed(3),h:+(r.height/scale).toFixed(3)}};
   const style=e=>{const s=getComputedStyle(e);return {font:s.fontFamily,size:parseFloat(s.fontSize),weight:s.fontWeight,color:s.color,lineHeight:s.lineHeight,align:s.textAlign,background:s.backgroundColor,borders:['Top','Right','Bottom','Left'].map(d=>({side:d,width:s['border'+d+'Width'],color:s['border'+d+'Color'],style:s['border'+d+'Style']}))}};
   const node=e=>({tag:e.tagName,class:e.getAttribute('class'),text:e.innerText||e.textContent,rect:rect(e),style:style(e)});
   const svg=slide.querySelector('svg');
   const pointList=[...svg.querySelectorAll('.data-point')].map(e=>({id:+e.getAttribute('data-record'),cx:+e.getAttribute('cx'),cy:+e.getAttribute('cy'),r:+e.getAttribute('r'),fill:e.getAttribute('fill'),opacity:+e.getAttribute('fill-opacity'),label:e.getAttribute('aria-label')}));
   const rawText=[];const walker=document.createTreeWalker(slide,NodeFilter.SHOW_TEXT);
   while(walker.nextNode()){
    const t=walker.currentNode;if(!t.textContent.trim()||t.parentElement.closest('svg'))continue;
    const r=document.createRange();r.selectNodeContents(t);
    const boxes=[...r.getClientRects()].map(b=>({x:+((b.x-sr.x)/scale).toFixed(3),y:+((b.y-sr.y)/scale).toFixed(3),w:+(b.width/scale).toFixed(3),h:+(b.height/scale).toFixed(3)}));
    rawText.push({text:t.textContent,boxes,style:style(t.parentElement)});
   }
   return {canvas:{width:1600,height:900},title:node(slide.querySelector('h1')),sections:{chartPanel:node(slide.querySelector('.quadrants-panel')),chartHeading:node(slide.querySelector('.panel-heading')),coverage:[...slide.querySelectorAll('.coverage-stat')].map(node),legend:[...slide.querySelectorAll('.legend-row span')].map(node),quadrantGuides:[...slide.querySelectorAll('.scenario-guide>div')].map(node),actions:[...slide.querySelectorAll('.v4-action')].map(e=>({...node(e),children:[...e.children].map(node)}))},nativeTextRuns:rawText,svg:{viewBox:svg.getAttribute('viewBox'),rect:rect(svg),matrix:(()=>{const m=svg.getScreenCTM();return {a:m.a/scale,b:m.b/scale,c:m.c/scale,d:m.d/scale,e:(m.e-sr.x)/scale,f:(m.f-sr.y)/scale}})(),elements:[...svg.children].map(e=>({tag:e.tagName,attrs:Object.fromEntries([...e.attributes].map(a=>[a.name,a.value])),text:e.tagName==='text'?e.textContent:undefined,rect:rect(e),style:e.tagName==='text'?style(e):undefined})),points:pointList},navigation:[...slide.querySelectorAll('.location span')].map(node),footer:node(slide.querySelector('.slide-footer'))};
  });
  spec.source='docs/tasks/product-v4/promotion/huawei-report-r2/dist/index.html';
  spec.sourceSha256=crypto.createHash('sha256').update(fs.readFileSync(source)).digest('hex');
  spec.identity={thread:process.env.CODEX_THREAD_ID,sessionEnv:process.env.CODEX_SESSION_ID,note:'THREAD differs from inherited SESSION, use THREAD as child identity'};
  spec.checks={points:spec.svg.points.length,coverage:spec.sections.coverage.map(x=>x.text),xAxis:'logarithmic base 10; labels 1K 2K 5K 10K 20K 50K 100K 200K',divider:{inputToken:10000,idealHit:50}};
  fs.writeFileSync(path.join(__dirname,'source-spec.json'),JSON.stringify(spec,null,2)+'\n');
  console.log(JSON.stringify({sourceSha256:spec.sourceSha256,identity:spec.identity,checks:spec.checks,runs:spec.nativeTextRuns.length,svgElements:spec.svg.elements.length,svgRect:spec.svg.rect,matrix:spec.svg.matrix}));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
