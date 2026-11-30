const {chromium}=require('../../../../../../apps/viewer/node_modules/playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});const p=await browser.newPage({viewport:{width:1440,height:1050}});const errors=[],checks=[],requests=[];p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>requests.push({method:r.method(),url:r.url()}));
 const out=path.join(__dirname,'qa');fs.mkdirSync(out,{recursive:true});let f;const frame=()=>p.frames().find(x=>x.url().includes('/baseline/'));const check=(n,v)=>{assert.ok(v,n);checks.push(n)};
 async function screenshotContent(name){const tab=await browser.newPage({viewport:{width:1440,height:1050}});await tab.goto(f.url());if(f.url().includes('#/users/ranking'))await tab.locator('.r2-ranking tbody tr').nth(15).waitFor();else await tab.getByRole('button',{name:'查看请求 1',exact:true}).waitFor();await tab.screenshot({path:path.join(out,name),fullPage:true});await tab.close();}
 async function userReady(){await p.waitForTimeout(350);f=frame();await f.locator('.metric-grid .metric').nth(5).waitFor();await f.getByRole('button',{name:'查看请求 1',exact:true}).waitFor({timeout:10000});}
 await p.goto('http://127.0.0.1:18766/');await userReady();
 check('original six metric cards retained',await f.locator('.metric-grid .metric').count()===6);
 check('mean replaces original JSON metric in third slot',(await f.locator('.metric-grid .metric').nth(2).innerText()).includes('请求平均输入长度')&&(await f.locator('.r2-mean-card strong').innerText()).startsWith('851'));
 check('no duplicate mean caption or JSON headline',await f.locator('.r2-mean').count()===0&&!(await f.locator('.metric-grid').innerText()).includes('原始 JSON Token'));
 check('P90 panel retained',await f.locator('.ttft-panel').count()===1);
 check('three original distributions retained',await f.locator('.distributions .chart-grid .chart').count()===3);
 check('original header actions retained',(await f.locator('.page-head .actions').innerText()).includes('新建分析'));
 check('no MA window or prompt controls',!await f.locator('[id=pre-start],[id=now-start],[data-action=prompt]').count());
 const afterLabels=await f.locator('.metric-grid .metric > span:first-child').allTextContents();
 const sectionsAfter=await f.locator('h2').allTextContents();
 await screenshotContent('02-users-incremental.png');await p.screenshot({path:path.join(out,'01-review-desktop.png')});
 await f.getByText('数据质量与版本',{exact:true}).click();check('quality appended inside old disclosure',await f.locator('.r2-quality-example').isVisible());await f.locator('.r2-quality-example').screenshot({path:path.join(out,'03-quality-in-place.png')});
 await p.locator('#before').click();await userReady();
 const beforeLabels=await f.locator('.metric-grid .metric > span:first-child').allTextContents();beforeLabels[2]='请求平均输入长度';check('only third metric label changes, other five keep order',JSON.stringify(afterLabels)===JSON.stringify(beforeLabels));
 check('original section headings/order identical',JSON.stringify(sectionsAfter)===JSON.stringify(await f.locator('h2').allTextContents()));
 check('baseline still shows original JSON card',await f.locator('.r2-mean-card').count()===0&&(await f.locator('.metric-grid .metric').nth(2).innerText()).includes('原始 JSON Token'));
 await screenshotContent('00-users-baseline.png');
 await p.locator('#after').click();await userReady();
 await p.locator('#threshold').click();check('threshold example clearly distinguished',(await f.locator('#r2-dialog').innerText()).includes('未替换下方 B08'));
 await f.locator('.r2-cancel').click();await p.locator('#threshold').click();await f.locator('.r2-submit').click();check('confirm simulation does not submit',(await f.locator('#r2-dialog').innerText()).includes('未调用后端'));await f.getByLabel('关闭弹窗').click();
 await p.locator('#page').selectOption('users/ranking');await p.waitForTimeout(500);f=frame();await f.locator('.r2-ranking tbody tr').nth(15).waitFor();
 check('global default covers 8 services and 16 app/model rows',await f.locator('.r2-ranking tbody tr').count()===16);
 check('original rank controls retained',await f.locator('.r2-ranking [aria-label="众数箱宽"]').count()===1);
 check('mean is default sort',await f.locator('.r2-ranking [aria-label="排行排序"]').inputValue()==='mean');
 check('existing typical compute metric retained with definition',(await f.locator('.r2-ranking th[title]').getAttribute('title')).includes('请求最多区间内的均值'));
 await screenshotContent('04-ranking-incremental.png');
 await f.locator('.r2-ranking [aria-label="排行模型服务"]').selectOption({index:4});check('service filter narrows only rank',await f.locator('.r2-ranking tbody tr').count()===2);
 await f.locator('.r2-ranking [aria-label="搜索APPID"]').fill('.a');check('search respects service filter',await f.locator('.r2-ranking tbody tr').count()===1);
 await f.locator('.r2-ranking .r2-open').click();await userReady();check('fixed row detail retains original layout',await f.locator('.metric-grid .metric').count()===6);
 await p.setViewportSize({width:390,height:844});await p.waitForTimeout(200);await p.screenshot({path:path.join(out,'05-review-mobile.png')});check('mobile parent no overflow',await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));check('mobile original content no overflow',await f.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 check('no page script errors',errors.length===0);check('no backend write or external request',requests.every(r=>r.method==='GET'&&r.url.startsWith('http://127.0.0.1:18766/')));
 const manifest=JSON.parse(fs.readFileSync(path.join(__dirname,'baseline-manifest.json')));for(const [source,hash] of Object.entries(manifest.hashes)){const local=path.join(__dirname,'baseline/assets',path.basename(source));check('unchanged B08 asset '+path.basename(source),crypto.createHash('sha256').update(fs.readFileSync(local)).digest('hex')===hash);}
 fs.writeFileSync(path.join(out,'result.json'),JSON.stringify({scope:'prototype only',checks:checks.length,passed:checks,errors},null,2));console.log(JSON.stringify({checks:checks.length,errors}));await browser.close();
})().catch(e=>{console.error(e);process.exit(1)});
