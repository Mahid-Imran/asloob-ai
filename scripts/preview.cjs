// Local UI server with a real API proxy. It never fabricates analysis results.
const http = require('http');
const fs = require('fs');
const path = require('path');
const files = {'/':'workspace.html','/assets/workspace.css':'workspace.css','/assets/workspace.js':'workspace.js','/assets/site.css':'site.css','/assets/site.js':'site.js'};
http.createServer((req,res)=>{
  if(req.url.startsWith('/api/')){
    const upstream=http.request({hostname:'127.0.0.1',port:8000,path:req.url,method:req.method,headers:req.headers},response=>{
      res.writeHead(response.statusCode,response.headers);response.pipe(res);
    });
    upstream.on('error',()=>{if(!res.headersSent){res.writeHead(503,{'Content-Type':'application/json'});res.end(JSON.stringify({detail:'The Python backend is starting or unavailable. Open System status for connection details.'}));}});
    req.pipe(upstream);return;
  }
  const name=files[req.url.split('?')[0]];
  if(!name){res.writeHead(404);res.end('Not found');return;}
  res.writeHead(200,{'Content-Type':name.endsWith('.css')?'text/css':name.endsWith('.js')?'application/javascript':'text/html; charset=utf-8','Cache-Control':'no-store'});
  fs.createReadStream(path.resolve(__dirname,'../web',name)).pipe(res);
}).listen(8765,'127.0.0.1',()=>console.log('Asloob workspace: http://127.0.0.1:8765'));
