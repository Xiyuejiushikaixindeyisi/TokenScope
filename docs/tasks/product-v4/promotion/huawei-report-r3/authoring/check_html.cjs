// Document-only offline display and interaction review; no product services.
const fs=require('fs'),path=require('path'),crypto=require('crypto');
const {pathToFileURL,fileURLToPath}=require('url');
const root=path.resolve(__dirname,'../../../../../..');
const {chromium}=require(path.join(root,'apps/viewer/node_modules/playwright/index.js'));
const target=path.resolve(__dirname,'../dist/index.html');
const out=path.resolve(__dirname,'../validation');fs.mkdirSync(out,{recursive:true});
const result={date:'2026-11-20',errors:[],network:[],layouts:[],interactions:{}};
async function main(){
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',args:['--allow-file-access-from-files']});
 try{
  const context=await browser.newContext({offline:true,viewport:{width:1664,height:1040},deviceScaleFactor:1});
  const page=await context.newPage();
  page.on('pageerror',e=>result.errors.push(String(e)));page.on('request',r=>{if(/^https?:/.test(r.url()))result.network.push(r.url())});
  await page.goto(pathToFileURL(target).href);await page.evaluate(()=>document.fonts.ready);
  result.structure=await page.evaluate(()=>{const ids=[...document.querySelectorAll('[id]')].map(e=>e.id);return {slides:document.querySelectorAll('.slide').length,points:document.querySelectorAll('.data-point').length,notes:document.querySelectorAll('[data-note]').length,tabs:document.querySelectorAll('[data-goto]').length,duplicateIds:ids.filter((v,i)=>ids.indexOf(v)!==i),titles:[...document.querySelectorAll('.slide h1')].map(e=>e.textContent),links:[...document.querySelectorAll('a[href]')].map(e=>e.getAttribute('href'))}});
  result.links=[...new Set(result.structure.links)].filter(h=>!/^https?:|^#/.test(h)).map(h=>({href:h,exists:fs.existsSync(fileURLToPath(new URL(h,pathToFileURL(target))))}));
  result.content=await page.evaluate(()=>{
   const txt=n=>document.querySelector('#page-'+n).textContent;
   return {opening:txt(1).includes('30%')&&txt(1).includes('50%'),smallCoverage:!document.querySelector('.coverage-side')&&!!document.querySelector('.coverage-caption'),target:["28,450","99.9","100","40"].every(s=>txt(2).includes(s)),tools:document.querySelectorAll('#page-3 .compare-label').length===4&&!!document.querySelector('.simple-predictor')&&!txt(3).includes('可用执行预算'),analyzers:document.querySelectorAll('#page-4 .detector-row').length===8,outcomes:['约35','90','70','35','秒以上'].every(s=>txt(5).includes(s))&&document.querySelectorAll('.impact-item').length===3,noSyntheticNumbers:!txt(5).includes('35.95')&&!txt(5).includes('102'),title:txt(6).includes('TokenScope:面向KV Cache优化Token吞吐效率与业务体验'),notesScope:document.querySelector('[data-note="4"]').textContent.includes('102条合成样本')};
  });
  for(const viewport of [{width:1664,height:1040},{width:1920,height:1080},{width:1280,height:800}]){
   await page.setViewportSize(viewport);
   for(let i=0;i<6;i++){
    await page.locator(`[data-goto="${i}"]`).click();
    if(viewport.width===1664)await page.locator(`#page-${i+1}`).screenshot({path:path.join(out,`page-${i+1}.png`)});
    result.layouts.push(await page.locator(`#page-${i+1}`).evaluate((slide,viewport)=>{
     const sr=slide.getBoundingClientRect(),foot=slide.querySelector('.slide-footer').getBoundingClientRect();
     const overflow=[...slide.querySelectorAll('h1,.challenge-content,.detector-list,.target-table,.simple-predictor,.case-story,.impact-grid,.impact-values,.prompt-example,.v4-action,.responsibility,.module-content,.panel-heading,.scenario-guide,.traffic-observation')].filter(e=>e.scrollHeight>e.clientHeight+2||e.scrollWidth>e.clientWidth+2).map(e=>({element:e.className||e.tagName,scroll:[e.scrollWidth,e.scrollHeight],client:[e.clientWidth,e.clientHeight]}));
     const outside=[...slide.querySelectorAll('.slide-body *')].filter(e=>{if(e.closest('svg'))return false;const r=e.getBoundingClientRect();return r.width&&r.height&&(r.left<sr.left-1||r.right>sr.right+1||r.bottom>foot.top+1)}).map(e=>({element:e.className||e.tagName,text:e.textContent.slice(0,40)})).slice(0,8);
     return {page:slide.id,viewport,overflow,outside,documentOverflow:document.documentElement.scrollWidth>innerWidth+1};
    },viewport));
   }
  }
  await page.setViewportSize({width:1664,height:1040});
  for(const [key,n] of [['Home',1],['ArrowRight',2],['ArrowLeft',1],['End',6],['3',3],['PageDown',4],['PageUp',3],['6',6]]){await page.keyboard.press(key);result.interactions[key]=await page.locator(`#page-${n}`).isVisible()}
  result.interactions.endDisabled=await page.locator('#next').isDisabled();
  await page.locator('#previous').click();result.interactions.previous=await page.locator('#page-5').isVisible();
  await page.locator('#next').click();result.interactions.next=await page.locator('#page-6').isVisible();
  for(let i=0;i<6;i++){await page.locator(`[data-goto="${i}"]`).click();await page.keyboard.press('n');result.interactions['notes-'+i]=await page.locator(`[data-note="${i}"]`).isVisible();await page.locator('#notes-close').click()}
  await page.locator('#notes-open').click();await page.keyboard.press('Escape');result.interactions.escape=!(await page.locator('#notes-dialog').isVisible());
  await page.locator('#fullscreen').click();result.interactions.fullscreen=await page.evaluate(()=>!!document.fullscreenElement);await page.keyboard.press('f');result.interactions.exitFullscreen=await page.evaluate(()=>!document.fullscreenElement);
  await page.evaluate(()=>{window.__printed=false;window.print=()=>window.__printed=true});await page.locator('#print').click();result.interactions.printButton=await page.evaluate(()=>window.__printed);
  await page.emulateMedia({media:'print'});result.interactions.printSix=await page.locator('.slide:visible').count()===6;await page.emulateMedia({media:'screen'});
  await page.goto(pathToFileURL(target).href+'#page-5');result.interactions.hash=await page.locator('#page-5').isVisible();
  const manifest=JSON.parse(fs.readFileSync(path.join(__dirname,'source-manifest.json'),'utf8'));
  const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
  result.sha256=sha(target);result.originalPreserved=sha(path.join(root,manifest.source))===manifest.source_sha256;
  result.pass=!result.errors.length&&!result.network.length&&result.structure.slides===6&&result.structure.notes===6&&result.structure.tabs===6&&result.structure.points===77&&!result.structure.duplicateIds.length&&result.links.every(l=>l.exists)&&result.layouts.every(l=>!l.overflow.length&&!l.outside.length&&!l.documentOverflow)&&Object.values(result.content).every(Boolean)&&Object.values(result.interactions).every(Boolean)&&result.originalPreserved;
 }finally{await browser.close();fs.writeFileSync(path.join(out,'validation.json'),JSON.stringify(result,null,2)+'\n')}
 console.log(JSON.stringify({pass:result.pass,errors:result.errors,network:result.network,brokenLinks:result.links?.filter(l=>!l.exists),layoutIssues:result.layouts.filter(l=>l.overflow.length||l.outside.length||l.documentOverflow),content:result.content,interactions:result.interactions,originalPreserved:result.originalPreserved},null,2));if(!result.pass)process.exitCode=1;
}
main().catch(e=>{result.errors.push(String(e));fs.writeFileSync(path.join(out,'validation.json'),JSON.stringify(result,null,2));console.error(e);process.exitCode=1});
