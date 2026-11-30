import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
const runtime='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1119-907-0_26.1119.907.0_x64__3k8sg7r9htsxt/dependencies';
const {Presentation,PresentationFile}=await import(pathToFileURL(runtime+'/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs').href);
const here=path.dirname(fileURLToPath(import.meta.url)),workspaceDir=path.resolve(here,'..'),build=path.join(workspaceDir,'build');
const scenes=JSON.parse(await fs.readFile(path.join(build,'scenes.json'),'utf8'));
const presentation=Presentation.create({slideSize:{width:1600,height:900}});
console.log('Presentation created');
function color(s,opacity=1){
 if(!s||s==='none'||s==='transparent')return 'none';
 if(s.startsWith('#'))return s;
 const m=s.match(/[\d.]+/g);if(!m)return s;
 const [r,g,b]=m.map(Number),a=opacity*(m.length>3?Number(m[3]):1);
 if(a===0)return 'none';
 return '#'+[r,g,b].map(v=>Math.round(v*a+255*(1-a)).toString(16).padStart(2,'0')).join('');
}
const none={fill:'none',width:0,style:'solid'};
let counter=0;
for(const scene of scenes){
 const slide=presentation.slides.add();slide.background.fill='#ffffff';
 for(const o of scene.objects){
  const name=`p${scene.number}-${String(++counter).padStart(3,'0')}-${o.name||o.kind}`;
  if(o.kind==='text'){
   const typeface=o.fontFamily==='Consolas'?'Consolas':'Microsoft YaHei';
   const shape=slide.shapes.add({geometry:'textbox',name,position:{left:o.left,top:o.top-1,width:o.width+Math.max(5,o.fontSize*.5),height:o.height+2},fill:'none',line:none});
   shape.text=o.text;
   if(o.href) shape.hyperlink={uri:o.href,isExternal:true};
   shape.text.style={typeface,fontSize:o.fontSize,bold:o.bold,italic:o.italic,color:color(o.color),alignment:'left',verticalAlignment:'middle',autoFit:'none',wrap:'none',insets:0};
  }else if(o.kind==='rect'||o.kind==='ellipse'){
   slide.shapes.add({geometry:o.kind==='ellipse'?'ellipse':'rect',name,position:{left:o.left,top:o.top,width:Math.max(.01,o.width),height:Math.max(.01,o.height)},fill:color(o.fill,o.opacity??1),line:o.stroke&&o.stroke!=='none'?{fill:color(o.stroke),width:o.strokeWidth||1,style:'solid'}:none});
  }else if(o.kind==='line'){
   const a=o.from,b=o.to;
   slide.shapes.add({geometry:'line',name,position:{left:Math.min(a.x,b.x),top:Math.min(a.y,b.y),width:Math.max(.01,Math.abs(b.x-a.x)),height:Math.max(.01,Math.abs(b.y-a.y)),verticalFlip:(b.x-a.x)*(b.y-a.y)<0},fill:'none',line:{fill:color(o.stroke),width:o.strokeWidth||1,style:'solid'}});
  }else if(o.kind==='path'){
   const xs=o.points.map(p=>p.x),ys=o.points.map(p=>p.y),left=Math.min(...xs),top=Math.min(...ys),width=Math.max(...xs)-left,height=Math.max(...ys)-top;
   slide.shapes.add({geometry:'custom',name,position:{left,top,width,height},fill:'none',line:{fill:color(o.stroke),width:o.strokeWidth||1,style:'solid'},customPaths:[{width,height,commands:o.points.map((p,i)=>({[i?'lineTo':'moveTo']:{x:p.x-left,y:p.y-top}}))}]});
  }
 }
 slide.speakerNotes.text=scene.notes+'\n\n资料链接：\n'+scene.links.map(x=>x.label+' '+x.href).join('\n');
 console.log('Authored slide',scene.number,'objects',scene.objects.length);
 // The bundled PNG renderer exits in this Windows environment; render the exported
 // PPTX with the installed PowerPoint-compatible automation server instead.
}
await (await PresentationFile.exportPptx(presentation)).save(path.join(build,'candidate.pptx'));
await fs.writeFile(path.join(build,'presentation.json'),JSON.stringify(presentation.toProto()));
console.log(JSON.stringify({slides:scenes.length,objects:counter,candidate:path.join(build,'candidate.pptx')}));
