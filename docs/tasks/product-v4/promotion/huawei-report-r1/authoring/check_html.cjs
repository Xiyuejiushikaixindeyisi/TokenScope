// Offline reporting-document QA. No service or product test is started.
const fs=require('fs'),path=require('path'),crypto=require('crypto');
const {pathToFileURL,fileURLToPath}=require('url');
const root=path.resolve(__dirname,'../../../../../..');
const {chromium}=require(path.join(root,'apps/viewer/node_modules/playwright/index.js'));
const dir=path.resolve(__dirname,'..'), target=path.join(dir,'dist/index.html');
const source=path.join(root,'docs/tasks/product-v3/promotion/huawei-demo-r2/dist/index.html');
const out=path.join(root,'artifacts/reviews/v4-huawei-report-20261116');fs.mkdirSync(out,{recursive:true});
const sha=f=>crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex');
const result={date:'2026-11-16',source_sha256:sha(source),v4_sha256:sha(target),errors:[],network:[],screenshots:[],layouts:[],interactions:{}};
async function main(){
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',args:['--allow-file-access-from-files']});
 try{
 const context=await browser.newContext({offline:true,viewport:{width:1664,height:1040},deviceScaleFactor:1});
 const page=await context.newPage();page.on('pageerror',e=>result.errors.push(String(e)));page.on('request',r=>{if(/^https?:/.test(r.url()))result.network.push(r.url())});
 for(const [kind,file] of [['original',source],['v4',target]]){
  await page.goto(pathToFileURL(file).href);await page.evaluate(()=>document.fonts.ready);
  for(let i=0;i<4;i++){
   await page.locator(`[data-goto="${i}"]`).click();
   await page.locator(`#page-${i+1}`).screenshot({path:path.join(out,`${kind}-page-${i+1}.png`)});
   result.screenshots.push(`${kind}-page-${i+1}.png`);
  }
 }
 result.structure=await page.evaluate(()=>{const ids=[...document.querySelectorAll('[id]')].map(e=>e.id);return {slides:document.querySelectorAll('.slide').length,points:document.querySelectorAll('.data-point').length,actions:document.querySelectorAll('.v4-action').length,notes:document.querySelectorAll('[data-note]').length,duplicateIds:ids.filter((x,i)=>ids.indexOf(x)!==i),dependencies:document.querySelectorAll('script[src],link[rel="stylesheet"],iframe, img[src]').length,links:[...document.querySelectorAll('a[href]')].map(a=>a.getAttribute('href'))}});
 result.localLinks=result.structure.links.filter(h=>!/^https?:/.test(h)).map(h=>({href:h,exists:fs.existsSync(fileURLToPath(new URL(h,pathToFileURL(target))))}));
 for(const viewport of [{width:1664,height:1040},{width:1920,height:1080},{width:1280,height:800}]){
  await page.setViewportSize(viewport);
  for(let i=0;i<4;i++){
   await page.locator(`[data-goto="${i}"]`).click();
   result.layouts.push(await page.locator(`#page-${i+1}`).evaluate((slide,viewport)=>{
    const sr=slide.getBoundingClientRect(),body=slide.querySelector('.slide-body').getBoundingClientRect(),foot=slide.querySelector('.slide-footer').getBoundingClientRect();
    const overflow=[...slide.querySelectorAll('h1,.flowstep,.responsibility,.module-content,.business,.business-list,.value-strip,.v4-action,.panel-heading,.scenario-guide,.coverage-note')].filter(e=>e.scrollHeight>e.clientHeight+2||e.scrollWidth>e.clientWidth+2).map(e=>({selector:e.className,scroll:[e.scrollWidth,e.scrollHeight],client:[e.clientWidth,e.clientHeight]}));
    const outside=[...slide.querySelectorAll('.slide-body *')].filter(e=>{if(e.closest('svg'))return false;const r=e.getBoundingClientRect();return r.width&&r.height&&(r.left<sr.left-1||r.right>sr.right+1||r.bottom>foot.top+1)}).map(e=>e.className).slice(0,10);
    return {page:slide.id,viewport,overflow,outside,bodyBeforeFooter:body.bottom<=foot.top+1,documentOverflow:document.documentElement.scrollWidth>innerWidth+1};
   },viewport));
  }
 }
 await page.setViewportSize({width:1664,height:1040});
 for(const [key,index] of [['Home',1],['ArrowRight',2],['ArrowLeft',1],['End',4],['2',2],['PageDown',3],['PageUp',2],['4',4]]){
  await page.keyboard.press(key);result.interactions[key]=await page.locator(`#page-${index}`).isVisible();
 }
 await page.locator('#previous').click();result.interactions.previous=await page.locator('#page-3').isVisible();await page.locator('#next').click();result.interactions.next=await page.locator('#page-4').isVisible();
 await page.locator('.data-point').last().hover();result.interactions.hover=await page.locator('#plot-tooltip').isVisible();
 await page.locator('.data-point').last().focus();result.interactions.focus=await page.locator('#plot-tooltip').isVisible();
 for(let i=0;i<4;i++){
  await page.locator(`[data-goto="${i}"]`).click();await page.keyboard.press('n');
  result.interactions[`notes-${i+1}`]=await page.locator(`[data-note="${i}"]`).isVisible();
  if(i===3){for(const d of await page.locator('[data-note="3"] details').all()){await d.locator('summary').click();}result.interactions.originalHistogram=await page.locator('.notes .employee-hist').isVisible();result.interactions.tables=(await page.locator('[data-note="3"] .detail-table:visible').count())===2;await page.locator('#notes-dialog').screenshot({path:path.join(out,'v4-notes-4.png')});}
  await page.locator('#notes-close').click();
 }
 await page.locator('#notes-open').click();await page.keyboard.press('Escape');result.interactions.escape=!(await page.locator('#notes-dialog').isVisible());
 await page.locator('#fullscreen').click();result.interactions.fullscreen=await page.evaluate(()=>!!document.fullscreenElement);await page.keyboard.press('f');result.interactions.exitFullscreen=await page.evaluate(()=>!document.fullscreenElement);
 await page.evaluate(()=>{window.__printCalled=false;window.print=()=>{window.__printCalled=true}});await page.locator('#print').click();result.interactions.printButton=await page.evaluate(()=>window.__printCalled);
 await page.emulateMedia({media:'print'});result.interactions.printFourPages=await page.locator('.slide:visible').count()===4;await page.emulateMedia({media:'screen'});
 const a=fs.readFileSync(source,'utf8'),b=fs.readFileSync(target,'utf8');result.preservation={sourceUnchanged:sha(source)===result.source_sha256,script:a.match(/<script>([\s\S]*?)<\/script>/)[1]===b.match(/<script>([\s\S]*?)<\/script>/)[1],originalCSSPrefix:b.match(/<style>([\s\S]*?)<\/style>/)[1].startsWith(a.match(/<style>([\s\S]*?)<\/style>/)[1]),scatter:a.match(/<svg class="quad-chart"[\s\S]*?<\/svg>/)[0]===b.match(/<svg class="quad-chart"[\s\S]*?<\/svg>/)[0]};
 result.pass=result.errors.length===0&&result.network.length===0&&result.structure.slides===4&&result.structure.points===77&&result.structure.duplicateIds.length===0&&result.localLinks.every(x=>x.exists)&&result.layouts.every(x=>x.overflow.length===0&&x.outside.length===0&&x.bodyBeforeFooter&&!x.documentOverflow)&&Object.values(result.interactions).every(Boolean)&&Object.values(result.preservation).every(Boolean);
 }finally{await browser.close();fs.writeFileSync(path.join(out,'validation.json'),JSON.stringify(result,null,2)+'\n');}
 console.log(JSON.stringify(result,null,2));if(!result.pass)process.exitCode=1;
}
main().catch(e=>{result.errors.push(String(e));fs.writeFileSync(path.join(out,'validation.json'),JSON.stringify(result,null,2));console.error(e);process.exitCode=1});
