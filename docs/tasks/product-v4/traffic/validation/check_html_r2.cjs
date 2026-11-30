// Local document review: browser rendering and evidence navigation, no server or simulation.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const {pathToFileURL,fileURLToPath}=require('url');
const {chromium}=require(process.env.TOKENSCOPE_PLAYWRIGHT_MODULE || 'playwright');
const traffic=process.env.TOKENSCOPE_TRAFFIC_DIRECTORY || path.resolve(__dirname,'..');
const html=path.join(traffic,'PRODUCTION_TRAFFIC_AND_USER_OPTIMIZATION.html');
const out=path.join(traffic,'validation','html-r2');
const profile=path.join(out,'browser-profile');
fs.mkdirSync(out,{recursive:true});
(async()=>{
  let context;
  const errors=[],network=[];
  const result={date:'2026-11-16',artifact:path.basename(html),sha256:crypto.createHash('sha256').update(fs.readFileSync(html)).digest('hex'),mode:'offline local file; research document only',viewports:[],screenshots:[]};
  try{
    context=await chromium.launchPersistentContext(profile,{headless:true,executablePath:process.env.TOKENSCOPE_BROWSER_EXECUTABLE,viewport:{width:1440,height:1000},deviceScaleFactor:1,args:['--allow-file-access-from-files']});
    await context.setOffline(true);
    const page=context.pages()[0] || await context.newPage();
    page.on('pageerror',e=>errors.push(String(e)));
    page.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url());});
    await page.emulateMedia({reducedMotion:'reduce'});
    const url=pathToFileURL(html).href;
    await page.goto(url);
    await page.evaluate(()=>document.fonts.ready);
    result.document=await page.evaluate(()=>{
      const ids=[...document.querySelectorAll('[id]')].map(e=>e.id);
      return {
        title:document.title,lang:document.documentElement.lang,
        duplicateIds:ids.filter((v,i)=>ids.indexOf(v)!==i),
        missingAnchors:[...document.querySelectorAll('a[href^="#"]')].filter(a=>!document.getElementById(a.hash.slice(1))).map(a=>a.hash),
        shortLowRows:document.querySelectorAll('#short-low-index tr').length,
        scenarioRows:document.querySelectorAll('#scenario-rows tr').length,
        fiveObjects:document.querySelectorAll('table[aria-label="五个长低业务并列优化对象"] tbody tr').length,
        initialDetailsOpen:[...document.querySelectorAll('details')].filter(d=>d.open).length,
        initialVisibleStages:[...document.querySelectorAll('.stage-panel')].filter(p=>!p.hidden).map(p=>p.id),
        links:[...document.querySelectorAll('a[href]')].map(a=>a.getAttribute('href')).filter(h=>!h.startsWith('#')),
        externalDependencies:[...document.querySelectorAll('script[src],link[rel="stylesheet"],img[src],iframe[src]')].map(e=>e.getAttribute('src')||e.getAttribute('href'))
      };
    });
    result.document.links=result.document.links.map(h=>{const u=new URL(h,url);return {href:h,exists:u.protocol==='file:'&&fs.existsSync(fileURLToPath(u))};});
    for(const viewport of [{width:1440,height:1000},{width:1024,height:900},{width:390,height:844}]){
      await page.setViewportSize(viewport);await page.goto(url);
      await page.evaluate(()=>document.fonts.ready);
      const item={...viewport,stages:[]};
      const name=viewport.width===390?'mobile-overview.png':`overview-${viewport.width}.png`;
      await page.screenshot({path:path.join(out,name)});result.screenshots.push(name);
      for(const id of ['stage1','stage2','stage3']){
        const tab=page.locator(`[data-stage="${id}"]`);
        await tab.click();
        const state=await page.evaluate((id)=>({
          selected:document.querySelector(`[data-stage="${id}"]`).getAttribute('aria-pressed')==='true',
          onlySelectedVisible:[...document.querySelectorAll('.stage-panel')].every(p=>p.hidden===(p.id!==id)),
          noPageOverflow:document.documentElement.scrollWidth<=innerWidth && document.body.scrollWidth<=innerWidth
        }),id);
        item.stages.push({id,...state});
        if(viewport.width===390&&id==='stage2'){
          await page.locator('#stage2').scrollIntoViewIfNeeded();
          await page.evaluate(()=>document.getElementById('stage2').scrollIntoView({block:'start',behavior:'instant'}));
          await page.screenshot({path:path.join(out,'mobile-stage2.png')});result.screenshots.push('mobile-stage2.png');
        }
      }
      result.viewports.push(item);
    }
    await page.setViewportSize({width:1440,height:1000});await page.goto(url);
    for(const id of ['landscape','stage1','stage2','stage3','governance']){
      if(id.startsWith('stage'))await page.locator(`[data-stage="${id}"]`).click();
      await page.locator('#'+id).screenshot({path:path.join(out,id+'.png')});result.screenshots.push(id+'.png');
    }
    await page.locator('[data-stage="stage2"]').focus();await page.keyboard.press('Enter');
    result.keyboardSelectsStage=await page.locator('#stage2').isVisible();
    await page.locator('.quad[href="#stage3"]').click();
    result.quadrantSelectsStage=await page.locator('#stage3').isVisible();
    await page.locator('a[href="#scenario-evidence"]').first().click();
    result.evidenceLinkRevealsHiddenStage=await page.locator('#scenario-evidence').evaluate(e=>e.open&&!e.closest('.stage-panel').hidden);
    await page.locator('#scenario-evidence').screenshot({path:path.join(out,'scenario-evidence.png')});result.screenshots.push('scenario-evidence.png');
    await page.locator('#stage2 a[href="#s4"]').click();
    result.sourceLinkOpensIndex=await page.locator('#source-index').evaluate(e=>e.open);
    await page.locator('#toggle-evidence').click();
    result.expandAll=await page.locator('details').evaluateAll(es=>es.every(e=>e.open));
    result.expandAllShowsAllStages=await page.locator('.stage-panel').evaluateAll(es=>es.every(e=>!e.hidden));
    await page.locator('#toggle-evidence').click();
    result.collapseAll=await page.locator('details').evaluateAll(es=>es.every(e=>!e.open));
    await page.locator('#show-all').click();
    result.restoreSingleStage=await page.locator('.stage-panel').evaluateAll(es=>es.filter(e=>!e.hidden).length===1);
    await page.emulateMedia({media:'print'});
    result.printIncludesThreeStages=await page.locator('.stage-panel').evaluateAll(es=>es.every(e=>getComputedStyle(e).display!=='none'));
    await page.emulateMedia({media:'screen'});
    // Read-only visual reference, never rewritten.
    const reference=path.resolve(traffic,'../../product-v3/promotion/quadrant-detail/dist/index.html');
    await page.goto(pathToFileURL(reference).href);
    await page.screenshot({path:path.join(out,'reference-quadrant.png')});result.screenshots.push('reference-quadrant.png');
    result.referenceSha256=crypto.createHash('sha256').update(fs.readFileSync(reference)).digest('hex');
    result.errors=errors;result.httpRequests=network;
    result.pass=!errors.length&&!network.length&&!result.document.duplicateIds.length&&!result.document.missingAnchors.length&&!result.document.externalDependencies.length&&result.document.links.every(l=>l.exists)&&result.document.shortLowRows===23&&result.document.scenarioRows===17&&result.document.fiveObjects===5&&result.document.initialDetailsOpen===0&&JSON.stringify(result.document.initialVisibleStages)==='["stage1"]'&&result.viewports.every(v=>v.stages.every(s=>s.selected&&s.onlySelectedVisible&&s.noPageOverflow))&&['keyboardSelectsStage','quadrantSelectsStage','evidenceLinkRevealsHiddenStage','sourceLinkOpensIndex','expandAll','expandAllShowsAllStages','collapseAll','restoreSingleStage','printIncludesThreeStages'].every(k=>result[k]);
    fs.writeFileSync(path.join(out,'validation.json'),JSON.stringify(result,null,2)+'\n');
    console.log(JSON.stringify({pass:result.pass,viewports:result.viewports,links:result.document.links.length,missingLinks:result.document.links.filter(x=>!x.exists),errors,httpRequests:network,screenshots:result.screenshots}));
    if(!result.pass)process.exitCode=1;
  } finally {
    if(context)await context.close();
    const resolved=path.resolve(profile),allowed=path.resolve(out);
    if(path.dirname(resolved)===allowed&&path.basename(resolved)==='browser-profile'&&fs.existsSync(resolved))fs.rmSync(resolved,{recursive:true,force:true});
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
