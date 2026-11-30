// Offline report review only. No product service, API, or implementation test.
const fs=require('fs'), path=require('path'), crypto=require('crypto');
const {pathToFileURL,fileURLToPath}=require('url');
const root=path.resolve(__dirname,'../../../../../..');
const {chromium}=require(path.join(root,'apps/viewer/node_modules/playwright/index.js'));
const target=path.resolve(__dirname,'../dist/index.html');
const source=path.join(root,'docs/tasks/product-v4/promotion/huawei-report-r1/dist/index.html');
const v3=path.join(root,'docs/tasks/product-v3/promotion/huawei-demo-r2/dist/index.html');
const out=path.join(root,'artifacts/reviews/v4-huawei-report-r2-20261119');
fs.mkdirSync(out,{recursive:true});
const sha=f=>crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex');
const result={date:'2026-11-19',sha256:sha(target),errors:[],network:[],layouts:[],interactions:{},content:{}};
async function main(){
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',args:['--allow-file-access-from-files']});
 try{
 const context=await browser.newContext({offline:true,viewport:{width:1664,height:1040},deviceScaleFactor:1});
 const page=await context.newPage();
 page.on('pageerror',e=>result.errors.push(String(e)));
 page.on('request',r=>{if(/^https?:/.test(r.url()))result.network.push(r.url())});
 await page.goto(pathToFileURL(target).href);await page.evaluate(()=>document.fonts.ready);
 result.structure=await page.evaluate(()=>{const ids=[...document.querySelectorAll('[id]')].map(e=>e.id);return {slides:document.querySelectorAll('.slide').length,points:document.querySelectorAll('.data-point').length,notes:document.querySelectorAll('[data-note]').length,tabs:[...document.querySelectorAll('[data-goto]')].map(e=>e.textContent),duplicateIds:ids.filter((x,i)=>ids.indexOf(x)!==i),links:[...document.querySelectorAll('a[href]')].map(e=>e.getAttribute('href')),dependencies:document.querySelectorAll('script[src],link[rel="stylesheet"],iframe,img[src]').length}});
 result.localLinks=result.structure.links.filter(h=>!/^https?:/.test(h)).map(h=>({href:h,exists:fs.existsSync(fileURLToPath(new URL(h,pathToFileURL(target))))}));
 result.content=await page.evaluate(()=>{
  const p1=document.querySelector('#page-1'),p2=document.querySelector('#page-2'),p3=document.querySelector('#page-3');
  const text=p=>p.textContent;
  const forbidden1=['AI治理','悬停可查看详情','10K · 临时观察线','四象限是发现入口','员工助手clock最高单项','11月16日用户确认的现网结果','datalinkpro真实样本','成功集合；2,814','真实负载 /','2026-10-20约2小时真实Trace'];
  return {
   pageOrder:p1.querySelector('h1').textContent==='现网流量分析'&&p2.querySelector('h1').textContent==='ICSL：发现问题到优化'&&text(p3.querySelector('h1')).startsWith('TokenScope'),
   removedPage:!document.querySelector('.coverage-kpis')&&!document.querySelector('#page-4'),
   page1Removed:forbidden1.every(t=>!text(p1).includes(t)),
   coverage:['150,698','86','67'].every(t=>text(p1.querySelector('.coverage-side')).includes(t)),
   businessLabels:[...p1.querySelectorAll('.v4-object')].every(e=>text(e).startsWith('业务：')),
   businessTypography:[...p1.querySelectorAll('.v4-action')].every(e=>{const a=getComputedStyle(e.querySelector('p')),b=getComputedStyle(e.querySelector('.v4-object'));return a.fontSize===b.fontSize&&a.color===b.color}),
   resourceDirection:text(p1).includes('资源池隔离，不同负载形态的用户适用不同资源池，分别优化chat bot和agent'),
   staticPlot:!document.querySelector('#plot-tooltip')&&p1.querySelectorAll('.data-point[tabindex],.data-point title').length===0,
   icslRemoved:['ICSL /','缺少适合自身业务','目标能力','XGBoost · 演进中','发现问题后，缺少','102条合成样本','现场展示','案例来源：'].every(t=>!text(p2).includes(t)),
   icslResult:text(p2.querySelector('.result-gain')).includes('+54.21%')&&text(p2.querySelector('.result-gain')).includes('命中率差值'),
   icslHeadings:text(p2).includes('缺乏识别问题的工具')&&text(p2).includes('缺乏可执行的优化方案'),
   noIcsldemo:p2.querySelectorAll('a,.demo-row').length===0,
   productRemoved:!text(p3).includes('目标产品架构：')&&!text(p3).includes('XGBoost · 演进中'),
   collaborationOrder:p3.querySelector('.architecture').compareDocumentPosition(p3.querySelector('.responsibilities'))===4&&p3.querySelector('.responsibilities').nextElementSibling.classList.contains('value-strip'),
   detailedEvidence:document.querySelector('[data-note="0"]').textContent.includes('85条服务失败')&&document.querySelector('[data-note="1"]').textContent.includes('54.21个百分点'),
   correctedMapping:document.querySelector('[data-note="0"]').textContent.includes('数存AI辅助项目代码生成com.huawei.ipd.tianzhou.ai')
  };
 });
 for(const viewport of [{width:1664,height:1040},{width:1920,height:1080},{width:1280,height:800}]){
  await page.setViewportSize(viewport);
  for(let i=0;i<3;i++){
   await page.locator(`[data-goto="${i}"]`).click();
   if(viewport.width===1664)await page.locator(`#page-${i+1}`).screenshot({path:path.join(out,`page-${i+1}.png`)});
   result.layouts.push(await page.locator(`#page-${i+1}`).evaluate((slide,viewport)=>{
    const sr=slide.getBoundingClientRect(),body=slide.querySelector('.slide-body').getBoundingClientRect(),foot=slide.querySelector('.slide-footer').getBoundingClientRect();
    const overflow=[...slide.querySelectorAll('h1,.responsibility,.module-content,.v4-action,.panel-heading,.scenario-guide,.coverage-side,.challenge-content,.result-row')].filter(e=>e.scrollHeight>e.clientHeight+2||e.scrollWidth>e.clientWidth+2).map(e=>({selector:e.className,scroll:[e.scrollWidth,e.scrollHeight],client:[e.clientWidth,e.clientHeight]}));
    const outside=[...slide.querySelectorAll('.slide-body *')].filter(e=>{if(e.closest('svg'))return false;const r=e.getBoundingClientRect();return r.width&&r.height&&(r.left<sr.left-1||r.right>sr.right+1||r.bottom>foot.top+1)}).map(e=>e.className).slice(0,10);
    return {page:slide.id,viewport,overflow,outside,bodyBeforeFooter:body.bottom<=foot.top+1,documentOverflow:document.documentElement.scrollWidth>innerWidth+1};
   },viewport));
  }
 }
 await page.setViewportSize({width:1664,height:1040});
 for(const [key,index] of [['Home',1],['ArrowRight',2],['ArrowLeft',1],['End',3],['1',1],['PageDown',2],['PageUp',1],['3',3]]){
  await page.keyboard.press(key);result.interactions[key]=await page.locator(`#page-${index}`).isVisible();
 }
 result.interactions.endDisabled=await page.locator('#next').isDisabled();
 await page.keyboard.press('4');result.interactions.noFourthPage=await page.locator('#page-3').isVisible();
 await page.locator('#previous').click();result.interactions.previous=await page.locator('#page-2').isVisible();
 await page.locator('#next').click();result.interactions.next=await page.locator('#page-3').isVisible();
 for(let i=0;i<3;i++){
  await page.locator(`[data-goto="${i}"]`).click();await page.keyboard.press('n');
  result.interactions[`notes-${i+1}`]=await page.locator(`[data-note="${i}"]`).isVisible()&&(await page.locator('#notes-title').innerText()).includes(['场景与机会','ICSL案例','产品与协作'][i]);
  await page.locator('#notes-close').click();
 }
 await page.locator('#notes-open').click();await page.keyboard.press('Escape');result.interactions.escape=!(await page.locator('#notes-dialog').isVisible());
 await page.locator('#fullscreen').click();result.interactions.fullscreen=await page.evaluate(()=>!!document.fullscreenElement);
 await page.keyboard.press('f');result.interactions.exitFullscreen=await page.evaluate(()=>!document.fullscreenElement);
 await page.evaluate(()=>{window.__printCalled=false;window.print=()=>{window.__printCalled=true}});await page.locator('#print').click();result.interactions.printButton=await page.evaluate(()=>window.__printCalled);
 await page.emulateMedia({media:'print'});result.interactions.printThreePages=await page.locator('.slide:visible').count()===3;await page.emulateMedia({media:'screen'});
 await page.goto(pathToFileURL(target).href+'#page-3');result.interactions.hashThirdPage=await page.locator('#page-3').isVisible();
 await page.goto(pathToFileURL(target).href+'#page-4');result.interactions.oldHashFallsBack=await page.locator('#page-1').isVisible();
 result.preservation={r1:sha(source)==='ef6172e39df830e1207f5ad52acd80d1c911f09db3c86791797cbb1a6cf1f2fd',v3:sha(v3)==='600d6a6bdc925c29fdfc31a83a194021d82eeb700cbd945bcf241f98467f5a3d',geometry:JSON.parse(fs.readFileSync(path.join(__dirname,'source-manifest.json'))).point_geometry_preserved};
 result.pass=result.errors.length===0&&result.network.length===0&&result.structure.slides===3&&result.structure.points===77&&result.structure.notes===3&&result.structure.duplicateIds.length===0&&result.localLinks.every(x=>x.exists)&&result.layouts.every(x=>!x.overflow.length&&!x.outside.length&&x.bodyBeforeFooter&&!x.documentOverflow)&&Object.values(result.interactions).every(Boolean)&&Object.values(result.content).every(Boolean)&&Object.values(result.preservation).every(Boolean);
 }finally{await browser.close();fs.writeFileSync(path.join(out,'validation.json'),JSON.stringify(result,null,2)+'\n');}
 console.log(JSON.stringify(result,null,2));if(!result.pass)process.exitCode=1;
}
main().catch(e=>{result.errors.push(String(e));fs.writeFileSync(path.join(out,'validation.json'),JSON.stringify(result,null,2));console.error(e);process.exitCode=1});
