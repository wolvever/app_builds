'use strict';
// Generated from PRD #432 (app_templates). Zero-dependency Node server.
const http = require('http');
const querystring = require('querystring');
const INFO = {"no": 432, "name": "竞品动态与发版日志追踪墙", "domain": "17", "pain": "自动抓取竞品更新日志/定价变更、AI 生成周报", "base": "n8n + Dify + Next.js", "arch": "admin", "features": ["自动抓取竞品更新日志/定价变更", "AI 生成周报"], "oss": [["n8n", "https://github.com/n8n-io/n8n"], ["Dify", "https://github.com/langgenius/dify"], ["Next.js", "https://github.com/vercel/next.js"]], "color": "#4F46E5", "colorLight": "#EAE9FC"};

const PORT = process.env.PORT || 3000;
const items = [];
let nextId = 1;
for (let i = 1; i <= 3; i++) {
  items.push({ id: nextId++, name: '示例记录 ' + i, note: INFO.features[i % INFO.features.length] || '', ts: new Date().toISOString() });
}

function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }

const CSS = `
:root{--primary:${INFO.color};--primary-light:${INFO.colorLight};--bg:#F5F6F8;--surface:#FFF;--text:#1F2329;--muted:#646A73;--line:#DEE0E3;}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:Inter,"PingFang SC","Microsoft YaHei","Noto Sans SC",sans-serif;background:var(--bg);color:var(--text);font-size:14px;line-height:1.6}
header{background:var(--primary);color:#fff;padding:28px 24px}
header .domain{opacity:.85;font-size:12px;letter-spacing:.05em}
header h1{font-size:22px;font-weight:600;margin-top:4px}
main{max-width:960px;margin:0 auto;padding:24px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:16px}
.card h2{font-size:16px;font-weight:600;margin-bottom:8px}
.chips{display:flex;flex-wrap:wrap;gap:8px;list-style:none}
.chips li{background:var(--primary-light);color:var(--primary);border-radius:9999px;padding:2px 12px;font-size:12px}
table{width:100%;border-collapse:collapse;font-size:14px}
th{font-size:12px;color:var(--muted);text-align:left;padding:8px;border-bottom:1px solid var(--line)}
td{padding:10px 8px;border-bottom:1px solid var(--line)}
tr:hover td{background:var(--primary-light)}
a{color:var(--primary);text-decoration:none}
.btn{display:inline-block;background:var(--primary);color:#fff;border:0;border-radius:6px;height:32px;padding:0 16px;font-size:14px;cursor:pointer;line-height:32px}
input,textarea{border:1px solid var(--line);border-radius:6px;height:40px;padding:0 12px;font-size:14px;width:100%;margin-bottom:8px;font-family:inherit}
textarea{height:64px;padding:8px 12px}
.muted{color:var(--muted);font-size:12px}
nav{background:var(--surface);border-bottom:1px solid var(--line);padding:0 24px;display:flex;gap:16px}
nav a{padding:12px 4px;color:var(--text)}
nav a.on{color:var(--primary);border-bottom:2px solid var(--primary)}
footer{padding:24px;text-align:center}
`;

function nav(on) {
  return '<nav><a href="/" class="' + (on === 'home' ? 'on' : '') + '">首页</a>' +
    '<a href="/admin" class="' + (on === 'admin' ? 'on' : '') + '">台账管理</a>' +
    '<a href="/api/info">API</a></nav>';
}

function layout(title, on, body) {
  return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<title>' + esc(title) + '</title><style>' + CSS + '</style></head><body>' +
    '<header><div class="domain">' + esc(INFO.domain) + ' · PRD #' + INFO.no + '</div><h1>' + esc(INFO.name) + '</h1></header>' +
    nav(on) + '<main>' + body + '</main>' +
    '<footer class="muted">按 PRD #' + INFO.no + ' 生成 · 推荐底座：' + esc(INFO.base) + '</footer></body></html>';
}

function homePage() {
  const feats = INFO.features.map(f => '<li>' + esc(f) + '</li>').join('');
  const oss = INFO.oss.map(o => '<tr><td>' + esc(o[0]) + '</td><td><a href="' + esc(o[1]) + '">' + esc(o[1]) + '</a></td></tr>').join('');
  return layout(INFO.name, 'home',
    '<div class="card"><h2>核心定制痛点</h2><p>' + esc(INFO.pain) + '</p></div>' +
    '<div class="card"><h2>功能清单</h2><ul class="chips">' + feats + '</ul></div>' +
    '<div class="card"><h2>开源底座</h2><table><tr><th>软件</th><th>地址</th></tr>' + oss + '</table></div>');
}

function adminPage() {
  const rows = items.map(it =>
    '<tr><td>' + it.id + '</td><td>' + esc(it.name) + '</td><td>' + esc(it.note) + '</td><td class="muted">' + esc(it.ts.slice(0, 19).replace('T', ' ')) + '</td></tr>').join('');
  return layout(INFO.name + ' · 台账管理', 'admin',
    '<div class="card"><h2>新增记录</h2><form method="POST" action="/api/items">' +
    '<input name="name" required placeholder="名称">' +
    '<textarea name="note" placeholder="备注"></textarea>' +
    '<button class="btn" type="submit">新增记录</button></form></div>' +
    '<div class="card"><h2>台账（' + items.length + ' 条）</h2><table><tr><th>ID</th><th>名称</th><th>备注</th><th>时间</th></tr>' + rows + '</table></div>');
}

const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://x');
  const send = (code, type, body) => { res.writeHead(code, { 'Content-Type': type }); res.end(body); };
  if (url.pathname === '/healthz') return send(200, 'text/plain', 'ok');
  if (url.pathname === '/' && req.method === 'GET') return send(200, 'text/html; charset=utf-8', homePage());
  if (url.pathname === '/admin' && req.method === 'GET') return send(200, 'text/html; charset=utf-8', adminPage());
  if (url.pathname === '/api/info') return send(200, 'application/json; charset=utf-8', JSON.stringify(INFO));
  if (url.pathname === '/api/items' && req.method === 'GET') return send(200, 'application/json; charset=utf-8', JSON.stringify(items));
  if (url.pathname === '/api/items' && req.method === 'POST') {
    let body = '';
    req.on('data', c => { body += c; });
    req.on('end', () => {
      const ct = req.headers['content-type'] || '';
      const data = ct.includes('json') ? JSON.parse(body || '{}') : querystring.parse(body);
      items.push({ id: nextId++, name: String(data.name || '未命名'), note: String(data.note || ''), ts: new Date().toISOString() });
      if (ct.includes('json')) return send(201, 'application/json; charset=utf-8', JSON.stringify({ ok: true }));
      res.writeHead(303, { Location: '/admin' }); res.end();
    });
    return;
  }
  return send(404, 'text/plain; charset=utf-8', 'not found');
});

server.listen(PORT, '0.0.0.0', () => {
  console.log('listening on 0.0.0.0:' + PORT);
});
