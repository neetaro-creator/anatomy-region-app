// 部位判定の試験（node tools/test_regions.mjs）。皮膚の頂点ごとに判定し、部位ごとの数と代表の位置を出す。
import fs from 'node:fs';
import { buildIndex, classify, label, phrase } from '../app/regions.js';

const lm = JSON.parse(fs.readFileSync(new URL('../data/landmarks.json', import.meta.url)));
const ix = buildIndex(lm);
const meta = JSON.parse(fs.readFileSync(new URL('../data/skin.json', import.meta.url)));
const buf = fs.readFileSync(new URL('../data/skin.bin', import.meta.url));
const pos = Float32Array.from(new Int16Array(buf.buffer, buf.byteOffset, meta.parts[0].vn * 3), (x) => x * (meta.pq || 1));
const idx = meta.idx32 ? new Uint32Array(buf.buffer, buf.byteOffset + meta.idxOffset, meta.parts[0].in)
  : new Uint16Array(buf.buffer, buf.byteOffset + meta.idxOffset, meta.parts[0].in);
const nv = meta.parts[0].vn;
const nrm = new Float32Array(nv * 3);
for (let i = 0; i < idx.length; i += 3) {
  const [a, b, c] = [idx[i], idx[i + 1], idx[i + 2]];
  const A = [pos[a * 3], pos[a * 3 + 1], pos[a * 3 + 2]], B = [pos[b * 3], pos[b * 3 + 1], pos[b * 3 + 2]], C = [pos[c * 3], pos[c * 3 + 1], pos[c * 3 + 2]];
  const u = [B[0] - A[0], B[1] - A[1], B[2] - A[2]], v = [C[0] - A[0], C[1] - A[1], C[2] - A[2]];
  const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
  for (const k of [a, b, c]) for (let j = 0; j < 3; j++) nrm[k * 3 + j] += n[j];
}
const cnt = {};
const t0 = Date.now();
for (let i = 0; i < nv; i += 7) {
  const p = [pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]];
  let n = [nrm[i * 3], nrm[i * 3 + 1], nrm[i * 3 + 2]];
  const L = Math.hypot(...n) || 1; n = n.map((x) => x / L);
  const r = classify(ix, p, n);
  const k = r.name;
  (cnt[k] ||= { n: 0, s: [0, 0, 0] }).n++;
  cnt[k].s = cnt[k].s.map((x, j) => x + p[j]);
}
console.log('ms', Date.now() - t0, 'points', Math.ceil(nv / 7));
for (const [k, v] of Object.entries(cnt).sort((a, b) => b[1].n - a[1].n)) {
  console.log(String(v.n).padStart(5), k.padEnd(18), v.s.map((x) => Math.round(x / v.n)).join(','));
}
console.log(phrase([{ name: '左大腿部', face: '内側' }, { name: '左大腿部', face: '内側' }, { name: '左膝部', face: '内側' }], 184));
