const fs=require('fs'),path=require('path'),crypto=require('crypto');
const {pathToFileURL}=require('url');
const root=path.resolve(__dirname,'../../../../../../../..');
const {chromium}=require(path.join(root,'apps/viewer/node_modules/playwright/index.js'));
const source=path.join(root,'docs/tasks/product-v4/promotion/huawei-report-r2/dist/index.html');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{
  const context=await browser.newContext({offline:true,viewport:{width:1664,height:1040},deviceScaleFactor:1});
  const page=await context.newPage();
  await page.goto(pathToFileURL(source).href+'#page-2');await page.evaluate(()=>document.fonts.ready);
  const spec=await page.locator('#page-2').evaluate(slide=>{
   const sr=slide.getBoundingClientRect(),scale=sr.width/1600,round=n=>Math.round(n*100)/100;
   const box=r=>({x:round((r.left-sr.left)/scale),y:round((r.top-sr.top)/scale),w:round(r.width/scale),h:round(r.height/scale)});
   const style=e=>{const c=getComputedStyle(e);return {font:c.fontFamily,fontPx:parseFloat(c.fontSize),weight:c.fontWeight,color:c.color,align:c.textAlign,lineHeight:c.lineHeight,background:c.backgroundColor,borders:['Top','Right','Bottom','Left'].map(s=>({side:s.toLowerCase(),width:c['border'+s+'Width'],style:c['border'+s+'Style'],color:c['border'+s+'Color']})),padding:[c.paddingTop,c.paddingRight,c.paddingBottom,c.paddingLeft]}};
   const elements=[...slide.querySelectorAll('*')].map((e,i)=>({index:i,tag:e.tagName.toLowerCase(),class:e.className,text:e.childElementCount===0?e.textContent.trim():null,box:box(e.getBoundingClientRect()),style:style(e)}));
   const walker=document.createTreeWalker(slide,NodeFilter.SHOW_TEXT),runs=[];let n;
   while(n=walker.nextNode()){
    if(!n.nodeValue.trim())continue;const p=n.parentElement,c=getComputedStyle(p),r=document.createRange();r.selectNodeContents(n);
    const lines=[];
    for(let k=0;k<n.length;k++){
     r.setStart(n,k);r.setEnd(n,k+1);const cr=r.getBoundingClientRect();if(!cr.width&&!cr.height)continue;
     const b=box(cr),last=lines[lines.length-1];
     if(last&&Math.abs(last.y-b.y)<.5){last.text+=n.nodeValue[k];last.w=round(b.x+b.w-last.x);last.h=Math.max(last.h,b.h)}
     else lines.push({text:n.nodeValue[k],...b});
    }
    runs.push({parentTag:p.tagName.toLowerCase(),parentClass:p.className,style:style(p),lines});
   }
   return {slide:2,title:slide.querySelector('h1').textContent,canvas:{width:1600,height:900},visibleText:slide.innerText,elements,textRuns:runs,notes:document.querySelector('[data-note="1"]').innerText};
  });
  spec.source='docs/tasks/product-v4/promotion/huawei-report-r2/dist/index.html';
  spec.sha256=crypto.createHash('sha256').update(fs.readFileSync(source)).digest('hex');
  spec.thread_id=process.env.CODEX_THREAD_ID||'未知';
  spec.session_env_id=process.env.CODEX_SESSION_ID||'未知';
  spec.identity_note='THREAD_ID为本人子agent实际ID，SESSION_ID为继承父环境值，不用作本人身份';
  spec.required_exact_text=['ICSL：发现问题到优化','缺乏识别问题的工具','缺乏可执行的优化方案','35.95','90.16','+54.21%','命中率差值'];
  spec.exclude_from_canvas=['102条合成样本','XGBoost · 演进中','现场展示','目标能力'];
  spec.note='主画布+54.21%为原HTML评审文字；备注明确54.21个百分点。不得改为相对增长。';
  fs.writeFileSync(path.join(__dirname,'source-spec.json'),JSON.stringify(spec,null,2)+'\n');
  console.log(JSON.stringify({thread:spec.thread_id,slide:spec.slide,elements:spec.elements.length,textRuns:spec.textRuns.length,sha256:spec.sha256}));
 }finally{await browser.close()}
})();
