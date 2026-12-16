// Small JSON service that runs the paperhug CLI for Open WebUI and returns
// PNG previews plus the printable PDF. Only reachable on the internal Docker
// network shared with Open WebUI (no published port).
import http from 'node:http';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { randomUUID } from 'node:crypto';
import { mkdir, readFile, readdir, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';

const run = promisify(execFile);
const CLI = '/app/src/cli.js';
const JOBS = '/jobs';
const OCCASIONS = new Set(['birthday', 'mothers-day', 'fathers-day', 'anniversary', 'thank-you', 'congratulations', 'new-baby', 'custom']);
const INSIDE = new Set(['classic-serif', 'modern-sans', 'typewriter', 'script']);
const UUID = /^[0-9a-f-]{36}$/;

function str(value, name, max = 2000, required = false) {
  if (value === undefined || value === null || value === '') {
    if (required) throw new Error(`${name} is required`);
    return undefined;
  }
  if (typeof value !== 'string' || value.length > max) throw new Error(`${name} must be text under ${max} characters`);
  // The local model sometimes HTML-escapes tool arguments.
  return value.replace(/&amp;/g, '&').replace(/&#39;|&apos;/g, "'").replace(/&quot;/g, '"');
}

async function paperhug(args, cwd) {
  const { stdout } = await run('node', [CLI, ...args], { cwd, timeout: 300_000, maxBuffer: 10_000_000, env: process.env });
  return JSON.parse(stdout.slice(stdout.indexOf('{')));
}

async function result(job, kind, dir, pdfPath, extra = {}) {
  for (const f of await readdir(dir)) if (f.startsWith('page-') && f.endsWith('.png')) await rm(path.join(dir, f));
  await run('pdftoppm', ['-png', '-r', '60', pdfPath, path.join(dir, 'page')], { timeout: 120_000 });
  const pages = (await readdir(dir)).filter((f) => f.startsWith('page-') && f.endsWith('.png')).sort();
  const files = [];
  for (const name of pages) files.push({ name: `${kind}-${name}`, mime: 'image/png', data: (await readFile(path.join(dir, name))).toString('base64') });
  files.push({ name: `${kind}.pdf`, mime: 'application/pdf', data: (await readFile(pdfPath)).toString('base64') });
  return { ok: true, job, kind, pages: pages.length, files, ...extra };
}

// A user-supplied picture: RGB JPEG prepared by the Open WebUI tool (covers are pre-cropped to the cover box).
const IMAGE_SLOTS = {
  cover_image: { field: 'artwork', file: 'custom-cover.jpg' },
  inside_image: { field: 'insideArtwork', file: 'inside.jpg' },
  back_image: { field: 'backArtwork', file: 'back.jpg' }
};

async function applyImage(dir, project, key, image) {
  if (typeof image?.data !== 'string' || image.data.length > 12_000_000) throw new Error(`${key} must be base64 JPEG data`);
  const data = Buffer.from(image.data, 'base64');
  if (data[0] !== 0xff || data[1] !== 0xd8) throw new Error(`${key} must be a JPEG`);
  const [width, height] = [image.width, image.height];
  if (![width, height].every((n) => Number.isInteger(n) && n > 0 && n <= 4000)) throw new Error(`${key} needs width and height`);
  const { field, file } = IMAGE_SLOTS[key];
  await mkdir(path.join(dir, 'assets'), { recursive: true });
  await writeFile(path.join(dir, 'assets', file), data);
  project[field] = { provider: 'custom', path: `assets/${file}`, width, height };
}

async function applyImages(dir, project, body) {
  for (const key of Object.keys(IMAGE_SLOTS)) if (body[key]) await applyImage(dir, project, key, body[key]);
  if (body.remove_inside_image) delete project.insideArtwork;
  if (body.remove_back_image) delete project.backArtwork;
}

async function jobDir(job) {
  if (!UUID.test(job || '')) throw new Error('unknown job');
  const meta = JSON.parse(await readFile(path.join(JOBS, job, 'job.json'), 'utf8'));
  return meta;
}

const routes = {
  async '/card'(body) {
    const occasion = str(body.occasion, 'occasion', 40) || 'birthday';
    if (!OCCASIONS.has(occasion)) throw new Error(`occasion must be one of ${[...OCCASIONS].join(', ')}`);
    const job = randomUUID();
    const base = path.join(JOBS, job);
    await mkdir(base, { recursive: true });
    const args = ['quick', occasion, '--for', str(body.recipient, 'recipient', 120, true), '--out', base];
    const opts = { from: ['sender', 120], style: ['style', 500], message: ['tone', 500], idea: ['idea', 1000], text: ['inside_text', 2000], title: ['cover_title', 120], 'inside-style': ['inside_style', 40] };
    for (const [flag, [key, max]] of Object.entries(opts)) {
      const value = str(body[key], key, max);
      if (value !== undefined) args.push(`--${flag}`, value);
    }
    if (body.inside_style && !INSIDE.has(body.inside_style)) throw new Error(`inside_style must be one of ${[...INSIDE].join(', ')}`);
    if (body.cover_title === 'none' || body.no_cover_title) args.push('--no-cover-title');
    const useOpenAI = process.env.OPENAI_API_KEY && body.artwork !== false && !body.cover_image;
    args.push('--provider', useOpenAI ? 'openai' : 'none');
    if (useOpenAI) args.push('--image-model', process.env.PAPERHUG_IMAGE_MODEL || 'gpt-image-2');
    const out = await paperhug(args, base);
    await writeFile(path.join(base, 'job.json'), JSON.stringify({ kind: 'card', dir: out.outputDir }));
    if (body.cover_image || body.inside_image || body.back_image) {
      const projectPath = path.join(out.outputDir, 'project.json');
      const project = JSON.parse(await readFile(projectPath, 'utf8'));
      await applyImages(out.outputDir, project, body);
      await writeFile(projectPath, JSON.stringify(project, null, 2));
      await paperhug(['render', projectPath], out.outputDir);
    }
    return result(job, 'card', out.outputDir, out.cardPdf, { provider: body.cover_image ? 'custom' : out.provider });
  },

  async '/card/update'(body) {
    const meta = await jobDir(body.job);
    if (meta.kind !== 'card') throw new Error('job is not a card');
    const projectPath = path.join(meta.dir, 'project.json');
    const project = JSON.parse(await readFile(projectPath, 'utf8'));
    const text = str(body.inside_text, 'inside_text', 2000);
    const title = str(body.cover_title, 'cover_title', 120);
    const inside = str(body.inside_style, 'inside_style', 40);
    if (inside && !INSIDE.has(inside)) throw new Error(`inside_style must be one of ${[...INSIDE].join(', ')}`);
    if (text) project.message = text;
    if (title) project.coverTitle = title === 'none' ? false : title;
    if (inside) project.insideStyle = inside;
    await applyImages(meta.dir, project, body);
    await writeFile(projectPath, JSON.stringify(project, null, 2));
    await paperhug(['render', projectPath], meta.dir);
    return result(body.job, 'card', meta.dir, path.join(meta.dir, 'card.pdf'));
  },

  async '/print'(body) {
    const meta = await jobDir(body.job);
    const { stdout } = await run('lpstat', ['-e'], { timeout: 20_000 });
    const printers = stdout.split('\n').filter(Boolean);
    const systemDefault = await run('lpstat', ['-d'], { timeout: 20_000 }).then((r) => r.stdout.split(': ')[1]?.trim() || '', () => '');
    const wanted = (str(body.printer, 'printer', 120) || process.env.PAPERHUG_PRINTER || systemDefault).toLowerCase();
    const printer = printers.find((p) => p.toLowerCase() === wanted) || printers.find((p) => p.toLowerCase().includes(wanted));
    if (!printer) throw new Error(`No printer matching "${wanted}". Printers: ${printers.join(', ')}`);
    const copies = Number.isInteger(body.copies) && body.copies >= 1 && body.copies <= 10 ? body.copies : 1;
    // Cards: same options as `paperhug print` (A4 landscape, short-edge duplex). Sheets: one-sided at 100%.
    const pdf = meta.kind === 'card' ? path.join(meta.dir, 'card.pdf') : path.join(meta.dir, `${meta.kind}.pdf`);
    const options = meta.kind === 'card'
      ? ['-o', 'landscape', '-o', 'PageSize=A4', '-o', 'fit-to-page', '-o', 'Duplex=DuplexTumble', '-o', 'sides=two-sided-short-edge']
      : ['-o', 'PageSize=A4', '-o', 'print-scaling=none', '-o', 'Duplex=None', '-o', 'sides=one-sided'];
    const out = await run('lp', ['-d', printer, '-n', String(copies), '-t', `paperhug ${meta.kind}`, ...options, pdf], { timeout: 60_000 });
    return { ok: true, job: body.job, kind: meta.kind, printer, copies, lp: out.stdout.trim(), files: [], pages: 0 };
  },

  async '/printers'() {
    const { stdout } = await run('lpstat', ['-e'], { timeout: 20_000 });
    return { ok: true, printers: stdout.split('\n').filter(Boolean), default: process.env.PAPERHUG_PRINTER || null };
  },

  async '/coupons'(body) { return sheet('coupons', body, ['layout', 'theme', 'title', 'subtitle']); },
  async '/certificates'(body) { return sheet('certificates', body, ['theme', 'orientation']); }
};

async function sheet(kind, body, flags) {
  if (!body.sheet || typeof body.sheet !== 'object') throw new Error('sheet must be a JSON object');
  const job = body.job && UUID.test(body.job) ? body.job : randomUUID();
  const dir = path.join(JOBS, job);
  await mkdir(dir, { recursive: true });
  const file = path.join(dir, `${kind}.json`);
  await writeFile(file, JSON.stringify(body.sheet, null, 2));
  const args = [kind, file, '--out', dir];
  for (const flag of flags) if (typeof body.sheet[flag] === 'string' && body.sheet[flag]) args.push(`--${flag}`, body.sheet[flag]);
  const out = await paperhug(args, dir);
  await writeFile(path.join(dir, 'job.json'), JSON.stringify({ kind, dir }));
  return result(job, kind, dir, out.pdf);
}

http.createServer(async (req, res) => {
  const reply = (status, data) => { res.writeHead(status, { 'content-type': 'application/json' }); res.end(JSON.stringify(data)); };
  if (req.method === 'GET' && req.url === '/health') return reply(200, { ok: true, openai: Boolean(process.env.OPENAI_API_KEY) });
  const handler = req.method === 'POST' && routes[req.url];
  if (!handler) return reply(404, { ok: false, error: 'not found' });
  let raw = '';
  for await (const chunk of req) { raw += chunk; if (raw.length > 16_000_000) return reply(413, { ok: false, error: 'too large' }); }
  try {
    reply(200, await handler(JSON.parse(raw || '{}')));
  } catch (error) {
    const detail = (error.stderr || error.message || String(error)).toString().slice(-800);
    console.error(req.url, detail);
    reply(400, { ok: false, error: detail });
  }
}).listen(8790, '0.0.0.0', () => console.log('paperhug service on :8790'));
