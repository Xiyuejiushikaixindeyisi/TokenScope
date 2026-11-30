// Local static preview only. No product code, state, endpoints, or data processing.
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const files = {'/':'index.html','/index.html':'index.html','/styles.css':'styles.css','/app.js':'app.js'};
const mime = {'.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8','.js':'text/javascript; charset=utf-8'};
const server = http.createServer((req,res)=>{
  const name=files[new URL(req.url,'http://localhost').pathname];
  if(!name){res.writeHead(404);res.end('Not found');return;}
  res.writeHead(200,{'Content-Type':mime[path.extname(name)],'Cache-Control':'no-store'});
  fs.createReadStream(path.join(__dirname,name)).pipe(res);
});
server.listen(18765,'127.0.0.1',()=>console.log('TokenScope product DEMO only: http://127.0.0.1:18765/#/users'));
