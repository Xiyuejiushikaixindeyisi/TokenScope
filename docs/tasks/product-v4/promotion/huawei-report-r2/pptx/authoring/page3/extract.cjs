const fs=require('fs'),path=require('path'),crypto=require('crypto');
const {pathToFileURL}=require('url');
const root=path.resolve(__dirname,'../../../../../../../..');
const {chromium}=require(path.join(root,'apps/viewer/node_modules/playwright/index.js'));
const source=path.join(root,'docs/tasks/product-v4/promotion/huawei-report-r2/dist/index.html');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{
  const page=await browser.newPage({viewport:{width:1664,height:1040},offline:true});
  await page.goto(pathToFileURL(source).href+'#page-3');await page.evaluate(()=>document.fonts.ready);
  const spec=await page.locator('#page-3').evaluate(slide=>{
   const sr=slide.getBoundingClientRect(),scale=sr.width/1600;
   const rect=r=>({left:+((r.left-sr.left)/scale).toFixed(3),top:+((r.top-sr.top)/scale).toFixed(3),width:+(r.width/scale).toFixed(3),height:+(r.height/scale).toFixed(3)});
   const style=e=>{const c=getComputedStyle(e);return {fontFamily:c.fontFamily,fontSize:parseFloat(c.fontSize),fontWeight:c.fontWeight,fontStyle:c.fontStyle,lineHeight:c.lineHeight,color:c.color,backgroundColor:c.backgroundColor,textAlign:c.textAlign,letterSpacing:c.letterSpacing,borderTop:c.borderTop,borderRight:c.borderRight,borderBottom:c.borderBottom,borderLeft:c.borderLeft,padding:c.padding,display:c.display}};
   const elements=[slide,...slide.querySelectorAll('*')].map((e,i)=>({i,tag:e.tagName,class:e.className,rect:rect(e.getBoundingClientRect()),style:style(e),text:e.innerText}));
   const texts=[];const walker=document.createTreeWalker(slide,NodeFilter.SHOW_TEXT);let n;
   while(n=walker.nextNode()){
    if(!n.textContent.trim())continue;
    const range=document.createRange();range.selectNodeContents(n);
    const r=range.getBoundingClientRect();if(!r.width||!r.height)continue;
    texts.push({text:n.textContent,rect:rect(r),lineRects:[...range.getClientRects()].map(rect),style:style(n.parentElement),parentTag:n.parentElement.tagName,parentClass:n.parentElement.className});
   }
   const modules=[...slide.querySelectorAll('.architecture > .module')].map(e=>({text:e.innerText,rect:rect(e.getBoundingClientRect()),style:style(e)}));
   return {page:3,canvas:{width:1600,height:900},title:slide.querySelector('h1').innerText,visibleText:slide.innerText,notes:document.querySelector('[data-note="2"]').innerText,elements,texts,modules,collaboration:{text:slide.querySelector('.responsibilities').innerText,rect:rect(slide.querySelector('.responsibilities').getBoundingClientRect())},goal:{text:slide.querySelector('.value-strip').innerText,rect:rect(slide.querySelector('.value-strip').getBoundingClientRect())}};
  });
  spec.source='docs/tasks/product-v4/promotion/huawei-report-r2/dist/index.html';
  spec.sourceSha256=crypto.createHash('sha256').update(fs.readFileSync(source)).digest('hex');
  spec.agent={task:'/root/ppt_page3',threadId:process.env.CODEX_THREAD_ID||'unknown',sessionEnvironment:process.env.CODEX_SESSION_ID||'unknown',role:'Page 3 read-only extraction and review'};
  spec.conversionRequirements=['Keep all visible text editable; do not rasterize the full slide.','Preserve Huawei red-white style and native 1600x900 geometry.','Keep four architecture modules and collaboration below modules then common goal.','Keep XGBoost model box text; do not add evolution tags or deleted architecture footnote.','Keep title emphasis business outcomes and compute efficiency in red.','Do not import HTML toolbar into the slide.'];
  fs.writeFileSync(path.join(__dirname,'source-spec.json'),JSON.stringify(spec,null,2)+'\n');
  console.log(JSON.stringify({page:3,textNodes:spec.texts.length,elements:spec.elements.length,modules:spec.modules.length,sourceSha256:spec.sourceSha256}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
