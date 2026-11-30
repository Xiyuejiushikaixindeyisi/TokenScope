const fs=require('fs'),path=require('path'),crypto=require('crypto');
const {pathToFileURL,fileURLToPath}=require('url');
const source=path.resolve(__dirname,'../dist/index.html');
const directory=process.argv[2];if(!directory||!path.isAbsolute(directory))throw Error('Expected absolute Windows Desktop delivery folder');
const sourceHTML=fs.readFileSync(source,'utf8');let rewritten=0;const links=[];
const html=sourceHTML.replace(/href="([^"]+)"/g,(all,href)=>{
 if(/^[a-z]+:|^#/i.test(href))return all;
 const url=new URL(href,pathToFileURL(source));if(!fs.existsSync(fileURLToPath(url)))throw Error('Missing local source: '+href);
 rewritten++;links.push(url.href);return 'href="'+url.href+'"';
});
fs.mkdirSync(directory,{recursive:true});const target=path.join(directory,'TokenScope_V4_六页汇报_审批版.html');
if(fs.existsSync(target)&&fs.readFileSync(target,'utf8')!==html){
 const previous=fs.readFileSync(target);const previousSHA=crypto.createHash('sha256').update(previous).digest('hex');
 const receiptFile=path.resolve(__dirname,'../validation/desktop-delivery.json');
 if(!fs.existsSync(receiptFile)||JSON.parse(fs.readFileSync(receiptFile,'utf8')).desktop_sha256!==previousSHA)throw Error('Desktop file has changes outside this delivery; refusing to overwrite');
 const revisions=path.resolve(__dirname,'../revisions');fs.mkdirSync(revisions,{recursive:true});
 const archive=path.join(revisions,'desktop-'+previousSHA.slice(0,12)+'.html');if(!fs.existsSync(archive))fs.writeFileSync(archive,previous);
}
fs.writeFileSync(target,html,'utf8');
const sha=s=>crypto.createHash('sha256').update(s).digest('hex');
const receipt={date:'2026-11-20',source,target,source_sha256:sha(sourceHTML),desktop_sha256:sha(html),bytes:Buffer.byteLength(html),rewritten_links:rewritten,unique_sources:[...new Set(links)].length,changes:'Only relative evidence hrefs converted to absolute local file URLs',ppt_generated:false};
receipt.ppt_generated=fs.existsSync(path.join(directory,'TokenScope_V4_六页汇报_可编辑.pptx'));
fs.writeFileSync(path.resolve(__dirname,'../validation/desktop-delivery.json'),JSON.stringify(receipt,null,2)+'\n');console.log(JSON.stringify(receipt,null,2));
