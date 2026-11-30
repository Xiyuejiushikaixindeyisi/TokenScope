// Offline artifact review only; launches a separate headless browser, no server.
const fs = require('fs');
const path = require('path');
const {pathToFileURL, fileURLToPath} = require('url');
const {chromium} = require(process.env.TOKENSCOPE_PLAYWRIGHT_MODULE || 'playwright');
const crypto = require('crypto');
const traffic = process.env.TOKENSCOPE_TRAFFIC_DIRECTORY || path.resolve(__dirname, '..');
const html = path.join(traffic, 'PRODUCTION_TRAFFIC_AND_USER_OPTIMIZATION.html');
const out = path.join(traffic, 'validation', 'html-r1');
const profile = path.join(out, 'browser-profile');
fs.mkdirSync(out, {recursive:true});

(async()=>{
  let context;
  const errors=[], network=[];
  const result={date:'2026-11-15', artifact:path.basename(html), sha256:crypto.createHash('sha256').update(fs.readFileSync(html)).digest('hex'), mode:'offline local file; no production or simulation tests', viewports:[], screenshots:[]};
  try {
    context=await chromium.launchPersistentContext(profile,{headless:true,executablePath:process.env.TOKENSCOPE_BROWSER_EXECUTABLE, viewport:{width:1440,height:1000},deviceScaleFactor:1,args:['--allow-file-access-from-files']});
    await context.setOffline(true);
    const page=context.pages()[0] || await context.newPage();
    page.on('pageerror',e=>errors.push(String(e)));
    page.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url());});
    await page.goto(pathToFileURL(html).href,{waitUntil:'load'});
    await page.evaluate(()=>document.fonts.ready);
    await page.emulateMedia({reducedMotion:'reduce'});
    const documentCheck=await page.evaluate(()=>{
      const ids=[...document.querySelectorAll('[id]')].map(e=>e.id);
      const missingAnchors=[...document.querySelectorAll('a[href^="#"]')].filter(a=>!document.getElementById(a.hash.slice(1))).map(a=>a.getAttribute('href'));
      return {title:document.title,lang:document.documentElement.lang,duplicateIds:ids.filter((v,i)=>ids.indexOf(v)!==i),missingAnchors,shortLowRows:document.querySelectorAll('#short-low-index tr').length,scenarioRows:document.querySelectorAll('#scenario-rows tr').length,initialDetailsOpen:[...document.querySelectorAll('details')].filter(d=>d.open).length,links:[...document.querySelectorAll('a[href]')].map(a=>a.getAttribute('href')).filter(h=>!h.startsWith('#')),externalDependencies:[...document.querySelectorAll('script[src],link[rel="stylesheet"],img[src],iframe[src]')].map(e=>e.getAttribute('src')||e.getAttribute('href'))};
    });
    const linkChecks=documentCheck.links.map(h=>{const u=new URL(h,pathToFileURL(html));return {href:h,exists:u.protocol==='file:' && fs.existsSync(fileURLToPath(u))};});
    result.document={...documentCheck,links:linkChecks};
    for(const viewport of [{width:1440,height:1000},{width:1024,height:900},{width:390,height:844}]){
      await page.setViewportSize(viewport);
      await page.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));
      const sizes=await page.evaluate(()=>({viewport:innerWidth,document:document.documentElement.scrollWidth,body:document.body.scrollWidth}));
      await page.locator('.nav a[href="#stage2"]').click();
      const anchorClear=await page.evaluate(()=>document.querySelector('#stage2').getBoundingClientRect().top >= document.querySelector('.topbar').getBoundingClientRect().bottom);
      result.viewports.push({...viewport,...sizes,noPageOverflow:sizes.document<=viewport.width && sizes.body<=viewport.width,anchorClear});
      await page.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));
      const name=viewport.width===390?'mobile-overview.png':`overview-${viewport.width}.png`;
      await page.screenshot({path:path.join(out,name),fullPage:false});
      result.screenshots.push(name);
    }
    await page.setViewportSize({width:1440,height:1000});
    await page.emulateMedia({reducedMotion:'reduce'});
    // Section-only captures omit the sticky header so it cannot obscure evidence.
    await page.locator('.topbar').evaluate(e=>e.style.visibility='hidden');
    for(const id of ['landscape','stage1','stage2','stage3','collaboration']){
      await page.locator('#'+id).screenshot({path:path.join(out,id+'.png')});
      result.screenshots.push(id+'.png');
    }
    await page.locator('.topbar').evaluate(e=>e.style.visibility='');
    await page.locator('a.head-link[href="#clock-evidence"]').click();
    result.anchorOpensEvidence=await page.locator('#clock-evidence').evaluate(e=>e.open);
    await page.locator('#toggle-evidence').click();
    result.expandAll=await page.locator('details').evaluateAll(es=>es.every(e=>e.open));
    await page.locator('.topbar').evaluate(e=>e.style.visibility='hidden');
    await page.locator('#scenario-evidence').screenshot({path:path.join(out,'scenario-evidence.png')});
    await page.locator('.topbar').evaluate(e=>e.style.visibility='');
    result.screenshots.push('scenario-evidence.png');
    await page.locator('#toggle-evidence').click();
    result.collapseAll=await page.locator('details').evaluateAll(es=>es.every(e=>!e.open));
    await page.setViewportSize({width:390,height:844});
    await page.locator('.nav a[href="#stage2"]').click();
    await page.screenshot({path:path.join(out,'mobile-stage2.png')});
    result.screenshots.push('mobile-stage2.png');
    result.keyboardFocusableControls=await page.locator('button,summary,a[href]').count();
    result.errors=errors;result.httpRequests=network;
    result.pass=!errors.length&&!network.length&&!documentCheck.duplicateIds.length&&!documentCheck.missingAnchors.length&&!documentCheck.externalDependencies.length&&linkChecks.every(l=>l.exists)&&documentCheck.shortLowRows===23&&documentCheck.scenarioRows===17&&documentCheck.initialDetailsOpen===0&&result.viewports.every(v=>v.noPageOverflow&&v.anchorClear)&&result.anchorOpensEvidence&&result.expandAll&&result.collapseAll;
    fs.writeFileSync(path.join(out,'validation.json'),JSON.stringify(result,null,2)+'\n');
    console.log(JSON.stringify({pass:result.pass,viewports:result.viewports,links:linkChecks.length,missingLinks:linkChecks.filter(x=>!x.exists),interactions:[result.anchorOpensEvidence,result.expandAll,result.collapseAll],errors,httpRequests:network,screenshots:result.screenshots}));
    if(!result.pass)process.exitCode=1;
  } finally {
    if(context)await context.close();
    const resolved=path.resolve(profile), allowed=path.resolve(out);
    if(path.dirname(resolved)===allowed && path.basename(resolved)==='browser-profile' && fs.existsSync(resolved))fs.rmSync(resolved,{recursive:true,force:true});
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
