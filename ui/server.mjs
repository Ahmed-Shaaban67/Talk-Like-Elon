import http from 'node:http';
import {readFile} from 'node:fs/promises';

const files = new Map([['/', ['index.html', 'text/html']], ['/studio.css', ['studio.css', 'text/css']], ['/planet.js', ['planet.js', 'text/javascript']], ['/studio.js', ['studio.js', 'text/javascript']]]);
const backend = (process.env.API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');
const port = Number(process.env.PORT || 3000);
const server = http.createServer(async (request, response) => {
  const path = request.url.split('?')[0];
  try {
    if ((path === '/api/health' && request.method === 'GET') || (path === '/api/chat' && request.method === 'POST')) {
      const options = {method: request.method, signal: AbortSignal.timeout(300000), redirect: 'error'};
      if (request.method === 'POST') {
        options.body = request;
        options.duplex = 'half';
        options.headers = {'Content-Type': 'application/json'};
      }
      const result = await fetch(backend + path.slice(4), options);
      const body = await result.text();
      response.writeHead(result.status, {'Content-Type': 'application/json', 'Cache-Control': 'no-store'}).end(body);
      return;
    }
    const asset = files.get(path);
    if (request.method !== 'GET' || !asset) {
      response.writeHead(404).end();
      return;
    }
    const body = await readFile(new URL(asset[0], import.meta.url));
    response.writeHead(200, {'Content-Type': asset[1] + '; charset=utf-8'}).end(body);
  } catch {
    response.writeHead(502, {'Content-Type': 'application/json'}).end(JSON.stringify({detail: 'Backend or resource unavailable'}));
  }
});

server.on('error', error => {
  if (error.code === 'EADDRINUSE') {
    console.error('Port ' + port + ' is busy. Check http://localhost:' + port +
      ' for an existing studio, or set PORT to a free port and retry.');
  } else {
    console.error('Studio server error:', error.message);
  }
  process.exitCode = 1;
});
server.listen(port, '0.0.0.0', () => console.log('Interview studio: http://localhost:' + server.address().port));
