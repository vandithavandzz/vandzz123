'use strict';
/**
 * Backend for the Document Question Answering System.
 * Pure Node.js (no npm install needed).
 *
 *   GET  /api/document   -> { document, stats }
 *   POST /api/build      -> body { document }  -> stats
 *   POST /api/ask        -> body { question }  -> { answer, because }
 *   anything else        -> static files from ../frontend
 */
const http = require('http');
const fs = require('fs');
const path = require('path');
const { createKB } = require('./engine');

const PORT = process.env.PORT || 3000;
const FRONTEND = path.join(__dirname, '..', 'frontend');
const MAX_BODY = 1024 * 1024; // 1 MB

const kb = createKB();
let currentDoc = fs.readFileSync(path.join(__dirname, 'document.txt'), 'utf8');
let stats = kb.build(currentDoc);

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8'
};

function sendJSON(res, code, data) {
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(JSON.stringify(data));
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on('data', c => {
      size += c.length;
      if (size > MAX_BODY) { reject(new Error('Body too large')); req.destroy(); return; }
      chunks.push(c);
    });
    req.on('end', () => {
      try { resolve(JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}')); }
      catch { reject(new Error('Invalid JSON')); }
    });
    req.on('error', reject);
  });
}

function serveStatic(req, res) {
  const urlPath = decodeURIComponent(req.url.split('?')[0]);
  const rel = urlPath === '/' ? 'index.html' : urlPath.replace(/^\/+/, '');
  const file = path.normalize(path.join(FRONTEND, rel));
  if (!file.startsWith(FRONTEND)) { res.writeHead(403); return res.end('Forbidden'); }
  fs.readFile(file, (err, data) => {
    if (err) { res.writeHead(404); return res.end('Not found'); }
    res.writeHead(200, { 'Content-Type': MIME[path.extname(file)] || 'application/octet-stream' });
    res.end(data);
  });
}

const server = http.createServer(async (req, res) => {
  try {
    if (req.method === 'GET' && req.url === '/api/document') {
      return sendJSON(res, 200, { document: currentDoc, stats });
    }
    if (req.method === 'POST' && req.url === '/api/build') {
      const { document: doc } = await readBody(req);
      if (typeof doc !== 'string' || !doc.trim()) return sendJSON(res, 400, { error: 'document must be a non-empty string' });
      currentDoc = doc;
      stats = kb.build(doc);
      return sendJSON(res, 200, stats);
    }
    if (req.method === 'POST' && req.url === '/api/ask') {
      const { question } = await readBody(req);
      if (typeof question !== 'string' || !question.trim()) return sendJSON(res, 400, { error: 'question must be a non-empty string' });
      return sendJSON(res, 200, kb.ask(question));
    }
    if (req.method === 'GET') return serveStatic(req, res);
    res.writeHead(405); res.end('Method not allowed');
  } catch (e) {
    sendJSON(res, 400, { error: e.message });
  }
});

server.listen(PORT, () => console.log(`Document QA running at http://localhost:${PORT}`));
