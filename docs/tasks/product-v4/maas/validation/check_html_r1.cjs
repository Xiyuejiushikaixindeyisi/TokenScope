// Offline document review only. No server, production code, endpoint, or replay.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const {pathToFileURL, fileURLToPath} = require('url');
const {chromium} = require(process.env.TOKENSCOPE_PLAYWRIGHT_MODULE || 'playwright');
const directory = path.resolve(__dirname, '..');
const html = path.join(directory, 'SCENARIO_ROUTING_MAAS_ARCHITECTURE.html');
const out = path.join(__dirname, 'html-r1');
fs.mkdirSync(out, {recursive:true});
const hash = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const rawEvidence = [
  ['../../product-v3/promotion/quadrant-detail/dist/index.html','8d76928147dd8a4f274fd0e160a916a493e7878d4ba14c7c339683877ba2a354'],
  ['../../../architecture/MAAS_REFERENCE.md','c3b2201aa925e691a03bbcb099534e52cb6999edc1380847242bbd8130a0e363'],
  ['../../../huawei/HUAWEI_V4_P2_MAAS_TRAFFIC_AND_FEASIBILITY.md','d5d3c8fc6c40e16390b19e76d4865c6083cd6a2baf6ec2e84b80228d8d799b6a'],
  ['../../../huawei/HUAWEI_V4_P3_5_TWO_HOUR_REPLAY_RESULTS.md','37dc5dde1244c22eb88a164d47582ac2305819139e1ed0e6725de32eb2d38614']
];
(async()=>{
  let browser;
  const errors=[],network=[];
  const result={date:'2026-11-16',artifact:path.basename(html),sha256:hash(html),mode:'offline local document only',viewports:[],screenshots:[]};
  try {
    browser=await chromium.launch({headless:true,executablePath:process.env.TOKENSCOPE_BROWSER_EXECUTABLE,args:['--allow-file-access-from-files']});
    const context=await browser.newContext({offline:true,viewport:{width:1440,height:1000},deviceScaleFactor:1,reducedMotion:'reduce'});
    const page=await context.newPage();
    page.on('pageerror',e=>errors.push(String(e)));
    page.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url())});
    await page.goto(pathToFileURL(html).href,{waitUntil:'load'});
    await page.evaluate(()=>document.fonts.ready);
    const structure=await page.evaluate(()=>{
      const ids=[...document.querySelectorAll('[id]')].map(e=>e.id);
      return {
        title:document.title,lang:document.documentElement.lang,
        duplicateIds:ids.filter((v,i)=>ids.indexOf(v)!==i),
        missingAnchors:[...document.querySelectorAll('a[href^="#"]')].filter(a=>!document.getElementById(a.hash.slice(1))).map(a=>a.hash),
        links:[...new Set([...document.querySelectorAll('a[href]')].map(a=>a.getAttribute('href')).filter(h=>!h.startsWith('#')))],
        dependencies:[...document.querySelectorAll('script[src],link[rel="stylesheet"],iframe[src],img[src]')].map(e=>e.getAttribute('src')||e.getAttribute('href')).filter(s=>!s.startsWith('data:')),
        images:[...document.images].map(e=>({alt:e.alt,loaded:e.complete&&e.naturalWidth>0})),
        placeholders:document.documentElement.outerHTML.includes('__DIAGRAM_'),
        initialClosed:[...document.querySelectorAll('details')].every(d=>!d.open),
        metricCards:document.querySelectorAll('.metric').length
      };
    });
    result.structure=structure;
    result.links=structure.links.map(h=>{const url=new URL(h,pathToFileURL(html));return {href:h,type:url.protocol==='file:'?'local':'external',exists:url.protocol==='file:'?fs.existsSync(fileURLToPath(url)):null}});
    for(const viewport of [{width:1440,height:1000},{width:1024,height:900},{width:768,height:1024},{width:390,height:844}]){
      await page.setViewportSize(viewport);
      await page.evaluate(()=>window.scrollTo(0,0));
      const widths=await page.evaluate(()=>({document:document.documentElement.scrollWidth,body:document.body.scrollWidth}));
      await page.locator('.nav a[href="#pilot"]').click();
      const anchorClear=await page.evaluate(()=>document.querySelector('#pilot').getBoundingClientRect().top>=document.querySelector('.topbar').getBoundingClientRect().bottom);
      result.viewports.push({...viewport,...widths,noPageOverflow:widths.document<=viewport.width&&widths.body<=viewport.width,anchorClear});
      const name=`pilot-${viewport.width}.png`;
      await page.screenshot({path:path.join(out,name)});result.screenshots.push(name);
      await page.evaluate(()=>window.scrollTo(0,0));
      const overview=`overview-${viewport.width}.png`;
      await page.screenshot({path:path.join(out,overview)});result.screenshots.push(overview);
    }
    await page.setViewportSize({width:1440,height:1000});
    result.tabs=[];
    for(const name of ['inferx','deepseek','mooncake']){
      await page.locator('#tab-'+name).click();
      result.tabs.push({name,selected:await page.locator('#tab-'+name).getAttribute('aria-selected'),visible:await page.locator('#panel-'+name).isVisible(),visibleCount:await page.locator('[role="tabpanel"]:visible').count()});
      await page.locator('#diagram-'+name+' summary').click();
      await page.locator('.topbar').evaluate(e=>e.style.visibility='hidden');
      await page.locator('#panel-'+name).screenshot({path:path.join(out,name+'.png')});result.screenshots.push(name+'.png');
      await page.locator('.topbar').evaluate(e=>e.style.visibility='');
      await page.locator('#diagram-'+name+' summary').click();
    }
    await page.locator('#tab-inferx').focus();await page.keyboard.press('ArrowRight');
    result.keyboardTab=await page.locator('#tab-deepseek').evaluate(e=>e===document.activeElement&&e.getAttribute('aria-selected')==='true');
    await page.locator('a[href="#pilot-evidence"]').click();
    result.anchorOpensEvidence=await page.locator('#pilot-evidence').evaluate(e=>e.open);
    await page.locator('#toggle-evidence').click();result.expandAll=await page.locator('details').evaluateAll(es=>es.every(e=>e.open));
    await page.locator('#toggle-evidence').click();result.collapseAll=await page.locator('details').evaluateAll(es=>es.every(e=>!e.open));
    await page.locator('.topbar').evaluate(e=>e.style.visibility='hidden');
    for(const id of ['landscape','current','pilot','direction']){
      await page.locator('#'+id).screenshot({path:path.join(out,id+'.png')});result.screenshots.push(id+'.png');
    }
    await page.locator('.topbar').evaluate(e=>e.style.visibility='');
    await page.setViewportSize({width:390,height:844});
    await page.locator('#tab-deepseek').click();
    await page.locator('#diagram-deepseek summary').click();
    const mobileDiagram=await page.locator('#diagram-deepseek .diagram-frame').evaluate(e=>({scrollable:e.scrollWidth>e.clientWidth,pageOverflow:document.documentElement.scrollWidth>innerWidth}));
    result.mobileDiagram=mobileDiagram;
    await page.locator('.topbar').evaluate(e=>e.style.visibility='hidden');
    await page.locator('#panel-deepseek').screenshot({path:path.join(out,'deepseek-mobile.png')});result.screenshots.push('deepseek-mobile.png');
    await page.setViewportSize({width:1440,height:1000});
    await page.emulateMedia({media:'print'});
    await page.evaluate(()=>window.dispatchEvent(new Event('beforeprint')));
    result.print={panels:await page.locator('[role="tabpanel"]:visible').count(),detailsOpen:await page.locator('details').evaluateAll(es=>es.every(e=>e.open)),imagesLoaded:await page.locator('img').evaluateAll(es=>es.every(e=>e.complete&&e.naturalWidth>0))};
    await page.evaluate(()=>window.dispatchEvent(new Event('afterprint')));
    await page.emulateMedia({media:'screen'});
    result.print.restore=await page.locator('[role="tabpanel"]:visible').count()===1;
    result.rawEvidence=rawEvidence.map(([file,expected])=>({file,sha256:hash(path.resolve(directory,file)),unchanged:hash(path.resolve(directory,file))===expected}));
    const actualHtml=fs.readFileSync(html,'utf8');
    result.embeddedDiagrams=['inferx','deepseek','mooncake'].map(name=>({name,matches:actualHtml.includes(fs.readFileSync(path.resolve(directory,'../figures/maas-architecture-20261114',name+'.svg')).toString('base64'))}));
    result.calculations={quadrantTotal:124913+1276+3296+21213,dispatchedTotal:2814+12+38+47,hit:75898880/95858326*100,inputPerSecond:95858326/7200,uncachedPerSecond:19959446/7200,outputPerSecond:788583/7213.433,endFailure:85/104*100};
    result.errors=errors;result.httpRequests=network;
    result.pass=!errors.length&&!network.length&&!structure.duplicateIds.length&&!structure.missingAnchors.length&&!structure.dependencies.length&&!structure.placeholders&&structure.initialClosed&&structure.images.length===3&&structure.images.every(i=>i.loaded)&&structure.metricCards===4&&result.links.filter(l=>l.type==='local').every(l=>l.exists)&&result.viewports.every(v=>v.noPageOverflow&&v.anchorClear)&&result.tabs.every(t=>t.selected==='true'&&t.visible&&t.visibleCount===1)&&result.keyboardTab&&result.anchorOpensEvidence&&result.expandAll&&result.collapseAll&&mobileDiagram.scrollable&&!mobileDiagram.pageOverflow&&result.print.panels===3&&result.print.detailsOpen&&result.print.restore&&result.rawEvidence.every(r=>r.unchanged)&&result.embeddedDiagrams.every(d=>d.matches);
    fs.writeFileSync(path.join(out,'validation.json'),JSON.stringify(result,null,2)+'\n');
    console.log(JSON.stringify({pass:result.pass,viewports:result.viewports,missingLinks:result.links.filter(l=>l.type==='local'&&!l.exists),interactions:[result.tabs,result.keyboardTab,result.anchorOpensEvidence,result.expandAll,result.collapseAll],print:result.print,rawEvidenceUnchanged:result.rawEvidence.every(e=>e.unchanged),errors,network,screenshots:result.screenshots}));
    if(!result.pass)process.exitCode=1;
  } finally {if(browser)await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
