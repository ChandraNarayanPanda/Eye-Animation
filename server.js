// Minimal static server with HTTP Range support (needed for smooth <video> playback).
// Usage: node server.js  → http://localhost:5173
const http = require('http');
const fs = require('fs');
const path = require('path');

const ROOT = __dirname;
const PORT = process.env.PORT || 5180;   // 5173 is usually taken by Vite
const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.mp4': 'video/mp4',
  '.webm': 'video/webm',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
};

// ---------------------------------------------------------------- MP4 export
// The page posts PNG frames to /export/frame/<n>, then /export/finish runs ffmpeg.
const { spawn } = require('child_process');
const EXPORT_DIR = path.join(ROOT, 'output', '_frames');
function ffmpegExe() {
  const dir = path.join(ROOT, '.venv', 'Lib', 'site-packages', 'imageio_ffmpeg', 'binaries');
  try { const f = fs.readdirSync(dir).find(n => /^ffmpeg.*\.exe$/i.test(n) || /^ffmpeg/.test(n)); if (f) return path.join(dir, f); } catch (e) {}
  return 'ffmpeg';
}
function readBody(req) { return new Promise(r => { const c = []; req.on('data', d => c.push(d)); req.on('end', () => r(Buffer.concat(c))); }); }
function json(res, code, obj) { res.writeHead(code, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(obj)); }

async function handleExport(req, res, urlPath) {
  if (urlPath === '/export/start') {
    fs.rmSync(EXPORT_DIR, { recursive: true, force: true });
    fs.mkdirSync(EXPORT_DIR, { recursive: true });
    return json(res, 200, { ok: true });
  }
  const m = /^\/export\/frame\/(\d+)$/.exec(urlPath);
  if (m) {
    const body = await readBody(req);
    fs.writeFileSync(path.join(EXPORT_DIR, `f${String(+m[1]).padStart(6, '0')}.png`), body);
    return json(res, 200, { ok: true });
  }
  if (urlPath === '/export/finish') {          // starts ffmpeg and returns at once; the page polls /export/status
    const opts = JSON.parse((await readBody(req)).toString() || '{}');
    const fps = Math.max(1, Math.min(120, +opts.fps || 60));
    const name = /^[\w-]+$/.test(opts.name || '') ? opts.name : 'export';
    const out = path.join(ROOT, 'output', `${name}.mp4`);
    const args = ['-y', '-loglevel', 'error', '-framerate', String(fps), '-i', path.join(EXPORT_DIR, 'f%06d.png')];
    // optional song: a file inside this folder, muxed from 0 s, cut to the video length with a fade-out
    let audioFile = null;
    if (opts.audio) { const a = path.normalize(path.join(ROOT, String(opts.audio))); if (a.startsWith(ROOT) && fs.existsSync(a)) audioFile = a; }
    const delay = Math.max(-60, Math.min(60, +opts.audioDelay || 0));     // song offset vs. video start, seconds
    if (audioFile) {
      if (delay < 0) args.push('-ss', (-delay).toFixed(3));
      args.push('-i', audioFile, '-map', '0:v:0', '-map', '1:a:0', '-c:a', 'aac', '-b:a', '192k', '-shortest');
      const af = [];
      if (delay > 0) { const ms = Math.round(delay * 1000); af.push(`adelay=${ms}|${ms}`); }
      const dur = +opts.duration || 0;
      if (dur > 3) af.push(`afade=t=out:st=${(dur - 1.5).toFixed(2)}:d=1.5`);    // fade with the picture
      if (af.length) args.push('-af', af.join(','));
    } else args.push('-an');
    args.push('-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out);
    exportJob = { done: false, ok: false, url: `/output/${name}.mp4`, file: out, error: '' };
    const p = spawn(ffmpegExe(), args);
    let err = '';
    p.stderr.on('data', d => err += d);
    p.on('close', code => {
      fs.rmSync(EXPORT_DIR, { recursive: true, force: true });
      exportJob.done = true; exportJob.ok = code === 0;
      if (code !== 0) exportJob.error = err.slice(-2000) || `ffmpeg exit ${code}`;
    });
    p.on('error', e => { exportJob.done = true; exportJob.ok = false; exportJob.error = e.message; });
    return json(res, 200, { ok: true, started: true });
  }
  if (urlPath === '/export/status') return json(res, 200, exportJob || { done: false });
  json(res, 404, { ok: false });
}
let exportJob = null;

http.createServer((req, res) => {
  let urlPath = decodeURIComponent(req.url.split('?')[0]);
  if (req.method === 'POST' && urlPath.startsWith('/export/')) { handleExport(req, res, urlPath).catch(e => json(res, 500, { ok: false, error: e.message })); return; }
  if (urlPath === '/') urlPath = '/index.html';
  const filePath = path.normalize(path.join(ROOT, urlPath));
  if (!filePath.startsWith(ROOT)) { res.writeHead(403); return res.end(); }

  fs.stat(filePath, (err, stat) => {
    if (err || !stat.isFile()) { res.writeHead(404); return res.end('Not found'); }
    const type = MIME[path.extname(filePath).toLowerCase()] || 'application/octet-stream';
    const range = req.headers.range;
    if (range) {
      const m = /bytes=(\d*)-(\d*)/.exec(range);
      let start = m[1] ? parseInt(m[1], 10) : 0;
      let end = m[2] ? parseInt(m[2], 10) : stat.size - 1;
      if (start >= stat.size) { res.writeHead(416, { 'Content-Range': `bytes */${stat.size}` }); return res.end(); }
      end = Math.min(end, stat.size - 1);
      res.writeHead(206, {
        'Content-Type': type,
        'Content-Range': `bytes ${start}-${end}/${stat.size}`,
        'Accept-Ranges': 'bytes',
        'Content-Length': end - start + 1,
        'Cache-Control': 'no-cache',
      });
      fs.createReadStream(filePath, { start, end }).pipe(res);
    } else {
      res.writeHead(200, {
        'Content-Type': type,
        'Content-Length': stat.size,
        'Accept-Ranges': 'bytes',
        'Cache-Control': 'no-cache',
      });
      fs.createReadStream(filePath).pipe(res);
    }
  });
}).listen(PORT, '0.0.0.0', () => {
  const os = require('os');
  const lan = Object.values(os.networkInterfaces()).flat().filter(i => i && i.family === 'IPv4' && !i.internal).map(i => i.address);
  console.log(`\n  ♥  Her Eyes running\n     laptop:  http://localhost:${PORT}`);
  for (const ip of lan) console.log(`     phone:   http://${ip}:${PORT}   (same Wi-Fi)`);
  console.log();
});
