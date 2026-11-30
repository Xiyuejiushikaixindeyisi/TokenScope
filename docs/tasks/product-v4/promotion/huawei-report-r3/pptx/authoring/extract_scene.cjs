const fs=require('fs'),path=require('path');
const {pathToFileURL}=require('url');
const root=path.resolve(__dirname,'../../../../../../..');
const {chromium}=require(path.join(root,'apps/viewer/node_modules/playwright/index.js'));
const target=path.resolve(__dirname,'../../dist/index.html');
const out=path.resolve(__dirname,'../build');fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{
 const page=await browser.newPage({viewport:{width:1664,height:1040},deviceScaleFactor:1});
 await page.goto(pathToFileURL(target).href);await page.evaluate(()=>document.fonts.ready);
 const slides=[];
 for(let n=1;n<=6;n++){
  await page.locator(`[data-goto="${n-1}"]`).click();
  const data=await page.locator(`#page-${n}`).evaluate((slide,n)=>{
   const sr=slide.getBoundingClientRect(),scale=sr.width/1600,objects=[];
   const pos=r=>({left:(r.left-sr.left)/scale,top:(r.top-sr.top)/scale,width:r.width/scale,height:r.height/scale});
   const styleText=c=>({fontSize:parseFloat(c.fontSize),fontFamily:c.fontFamily.split(',')[0].replaceAll('"',''),bold:parseInt(c.fontWeight)>=600,color:c.color,italic:c.fontStyle==='italic',letterSpacing:c.letterSpacing});
   const visible=c=>c.display!=='none'&&c.visibility!=='hidden';
   function dom(el){
    if(el.tagName==='svg'){svg(el);return;}
    const c=getComputedStyle(el),r=el.getBoundingClientRect();if(!visible(c)||!r.width||!r.height)return;
    const p=pos(r);
    if(c.backgroundColor!=='rgba(0, 0, 0, 0)'&&c.backgroundColor!=='transparent')objects.push({kind:'rect',...p,fill:c.backgroundColor,name:el.className||el.tagName});
    for(const side of ['Top','Right','Bottom','Left']){
     const w=parseFloat(c['border'+side+'Width']);if(w&&c['border'+side+'Style']!=='none'){
      let x=p.left,y=p.top,width=p.width,height=w;
      if(side==='Bottom')y+=p.height-w;
      if(side==='Right'){x+=p.width-w;width=w;height=p.height;}
      if(side==='Left'){width=w;height=p.height;}
      objects.push({kind:'rect',left:x,top:y,width,height,fill:c['border'+side+'Color'],name:'border-'+side});
     }
    }
    const before=getComputedStyle(el,'::before');
    if(before.content==='""'&&parseFloat(before.width)>0&&parseFloat(before.height)>0&&before.backgroundColor!=='rgba(0, 0, 0, 0)')objects.push({kind:'rect',left:p.left,top:p.top+(p.height-parseFloat(before.height))/2,width:parseFloat(before.width),height:parseFloat(before.height),fill:before.backgroundColor,name:'pseudo-before'});
    for(const node of el.childNodes){
     if(node.nodeType===1){dom(node);continue;}
     if(node.nodeType!==3||!node.textContent.trim())continue;
     const groups=[];let last=null;
     for(let k=0;k<node.textContent.length;k++){
      const range=document.createRange();range.setStart(node,k);range.setEnd(node,k+1);const rr=range.getBoundingClientRect();if(!rr.width||!rr.height)continue;
      if(!last||Math.abs(last.y-rr.y)>.8||Math.abs(last.h-rr.height)>.8){last={start:k,end:k+1,y:rr.y,h:rr.height};groups.push(last);}else last.end=k+1;
     }
     for(const g of groups){
      const range=document.createRange();range.setStart(node,g.start);range.setEnd(node,g.end);let text=range.toString().replace(/\s+/g,' ');if(!text.trim())continue;
      const rr=range.getBoundingClientRect();objects.push({kind:'text',text,...pos(rr),...styleText(c),name:el.className||el.tagName,href:el.closest('a')?.href});
     }
    }
   }
   function svg(el){
    for(const child of el.querySelectorAll('rect,line,circle,text,path')){
     const c=getComputedStyle(child),r=child.getBoundingClientRect(),m=child.getScreenCTM(),sc=m.a/scale;
     if(child.tagName==='text'){objects.push({kind:'text',text:child.textContent,...pos(r),...styleText(c),fontSize:parseFloat(c.fontSize)*sc,color:c.fill,name:'chart-label'});continue;}
     if(child.tagName==='rect'||child.tagName==='circle'){objects.push({kind:child.tagName==='circle'?'ellipse':'rect',...pos(r),fill:c.fill,opacity:parseFloat(c.fillOpacity),stroke:c.stroke,strokeWidth:parseFloat(c.strokeWidth)*sc,name:child.getAttribute('class')||'chart-region',record:child.getAttribute('data-record')});continue;}
     const xy=(x,y)=>{const p=new DOMPoint(x,y).matrixTransform(m);return {x:(p.x-sr.x)/scale,y:(p.y-sr.y)/scale}};
     if(child.tagName==='line'){objects.push({kind:'line',from:xy(child.x1.baseVal.value,child.y1.baseVal.value),to:xy(child.x2.baseVal.value,child.y2.baseVal.value),stroke:c.stroke,strokeWidth:parseFloat(c.strokeWidth)*sc,dash:c.strokeDasharray,name:'chart-line'});continue;}
     if(child.tagName==='path'){
      const len=child.getTotalLength(),points=[];for(let t=0;t<=len;t+=2){const p=child.getPointAtLength(t);points.push(xy(p.x,p.y));}const p=child.getPointAtLength(len);points.push(xy(p.x,p.y));objects.push({kind:'path',points,stroke:c.stroke,strokeWidth:parseFloat(c.strokeWidth)*sc,name:'chart-annotation'});
     }
    }
   }
   dom(slide);
   const note=document.querySelector(`[data-note="${n-1}"]`);
   return {number:n,title:slide.querySelector('h1').textContent,width:1600,height:900,objects,visibleText:slide.innerText,notes:note.textContent,links:[...note.querySelectorAll('a')].map(a=>({label:a.textContent,href:a.href}))};
  },n);
  slides.push(data);await page.locator(`#page-${n}`).screenshot({path:path.join(out,`html-${n}.png`)});
 }
 fs.writeFileSync(path.join(out,'scenes.json'),JSON.stringify(slides,null,2));
 console.log(JSON.stringify(slides.map(s=>({page:s.number,objects:s.objects.length,texts:s.objects.filter(o=>o.kind==='text').length}))));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
