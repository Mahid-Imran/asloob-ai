// Serve the compiled React website with a real API proxy on the legacy preview port.
const http = require('http');
const fs = require('fs');
const path = require('path');
const root = path.resolve(__dirname, '../frontend/dist');
const types = {'.html':'text/html; charset=utf-8','.js':'application/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.svg':'image/svg+xml','.png':'image/png','.webp':'image/webp','.ico':'image/x-icon','.woff2':'font/woff2'};
http.createServer((req,res)=>{
  if(req.url.startsWith('/api/')){
    const upstream=http.request({hostname:'127.0.0.1',port:8000,path:req.url,method:req.method,headers:req.headers},response=>{
      res.writeHead(response.statusCode,response.headers);response.pipe(res);
    });
    upstream.on('error',()=>{if(!res.headersSent){res.writeHead(503,{'Content-Type':'application/json'});res.end(JSON.stringify({detail:'The Python backend is starting or unavailable. Please try again shortly.'}));}});
    req.pipe(upstream);return;
  }
  if(!['GET','HEAD'].includes(req.method)){res.writeHead(405);res.end('Method not allowed');return;}
  let pathname;
  try {pathname=decodeURIComponent(new URL(req.url,'http://localhost').pathname);} catch {res.writeHead(400);res.end('Invalid URL');return;}
  const file=path.resolve(root,'.'+(pathname==='/'?'/index.html':pathname));
  if(!file.startsWith(root+path.sep)){res.writeHead(403);res.end('Forbidden');return;}
  if(!fs.existsSync(path.join(root,'index.html'))){res.writeHead(503,{'Content-Type':'text/plain; charset=utf-8'});res.end('Build the React frontend first: npm.cmd --prefix frontend ci, then npm.cmd --prefix frontend run build.');return;}
  fs.stat(file,(error,stat)=>{
    if(error||!stat.isFile()){res.writeHead(404);res.end('Not found');return;}
    res.writeHead(200,{'Content-Type':types[path.extname(file)]||'application/octet-stream','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});
    if(req.method==='HEAD'){res.end();return;}
    const stream=fs.createReadStream(file);stream.on('error',()=>res.destroy());stream.pipe(res);
  });
}).listen(8765,'127.0.0.1',()=>console.log('Asloob React website: http://127.0.0.1:8765'));
