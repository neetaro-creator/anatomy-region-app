// 名称検索の索引を作る（node tools/build_search.mjs）。モデル（data/*.bin）を作り直したら、これも作り直す。
// 出力:
//   data/search.json      … 候補の一覧（名前・読み・層・部品の番号・皮膚の区分の番号）
//   data/skin_regions.bin … 皮膚の頂点ごとの区分の番号（Uint16 × 頂点数 × 2。前半は部位名、後半は腹部4区分。0 は無し）
// 皮膚の部位区分は、アプリのタップと同じ判定（app/regions.js の classify）を皮膚の全頂点にかけて作る。
// 筋・骨・臓器は部品名（data/*.json の ja）。同じ名前の部品はまとめて1候補にする。
// 左右の付かない名前で、部品が体の右と左に分かれているもの（外肋間筋など）は「右〜」「左〜」の2候補に分ける。
import fs from 'node:fs';
import { buildIndex, classify } from '../app/regions.js';
import { reading, setBp3d } from '../app/reading.js';

const D = (f) => new URL('../data/' + f, import.meta.url);
const rdJson = (f) => JSON.parse(fs.readFileSync(D(f)));
setBp3d(rdJson('yomi_bp3d.json'));
const ix = buildIndex(rdJson('landmarks.json'));

function readLayer(name) {
  const meta = rdJson(name + '.json');
  const buf = fs.readFileSync(D(name + '.bin'));
  const ab = buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
  const pos = new Int16Array(ab, 0, meta.posBytes / 2);
  const idx = meta.idx32 ? new Uint32Array(ab, meta.idxOffset) : new Uint16Array(ab, meta.idxOffset);
  return { meta, pos, idx };
}

// ---- 皮膚 ----
const skin = readLayer('skin');
const sp = skin.meta.parts[0];
const NV = sp.vn;
const P = new Float32Array(NV * 3);
for (let k = 0; k < NV * 3; k++) P[k] = skin.pos[sp.v0 * 3 + k] * (skin.meta.pq || 1);
// 頂点の法線（three.js の computeVertexNormals と同じ：面の法線を面積の重みで足す）
const N = new Float32Array(NV * 3);
for (let t = sp.i0; t < sp.i0 + sp.in; t += 3) {
  const a = skin.idx[t], b = skin.idx[t + 1], c = skin.idx[t + 2];
  const ux = P[b * 3] - P[a * 3], uy = P[b * 3 + 1] - P[a * 3 + 1], uz = P[b * 3 + 2] - P[a * 3 + 2];
  const vx = P[c * 3] - P[a * 3], vy = P[c * 3 + 1] - P[a * 3 + 1], vz = P[c * 3 + 2] - P[a * 3 + 2];
  const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
  for (const v of [a, b, c]) { N[v * 3] += nx; N[v * 3 + 1] += ny; N[v * 3 + 2] += nz; }
}
// 外から見える面の法線（v0.16.2）。皮膚には内側に重なった面や巻き方の逆な面が少しあり、頂点の法線が内向きのことがある。
// アプリのタップは当たった面の法線を見ている側へ向けて使うので、それと同じになるよう、10 の向き（水平 8・斜め上下 2）から
// 見える面（z バッファでいちばん手前の面）の法線を見ている側へ向けて頂点に足す。どの向きからも見えない頂点は、
// 皮膚の外の骨を外す扱いをしない（classify の noOut）。
const VIS = new Float32Array(NV * 3), seen = new Uint8Array(NV);
{
  const CELL = 4, views = [];
  for (let a = 0; a < 360; a += 45) { const r = (a * Math.PI) / 180; views.push([Math.sin(r), 0, Math.cos(r)]); }
  views.push([0, 0.7071, 0.7071], [0, -0.7071, 0.7071]);
  const cr = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const dt = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const W = Math.ceil(2200 / CELL), H = W, Z = new Float32Array(W * H), F = new Int32Array(W * H);
  const pr = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
  for (const v of views) {
    const up0 = Math.abs(v[1]) > 0.9 ? [0, 0, 1] : [0, 1, 0];
    let ux = cr(up0, v); const ul = Math.hypot(...ux); ux = ux.map((x) => x / ul); const uy = cr(v, ux);
    Z.fill(-Infinity); F.fill(-1);
    for (let t = sp.i0; t < sp.i0 + sp.in; t += 3) {
      for (let j = 0; j < 3; j++) { const q = skin.idx[t + j] * 3, p = [P[q], P[q + 1], P[q + 2]]; pr[j][0] = dt(p, ux) / CELL + W / 2; pr[j][1] = dt(p, uy) / CELL + H / 4; pr[j][2] = dt(p, v); }
      const [p0, p1, p2] = pr;
      const den = (p1[1] - p2[1]) * (p0[0] - p2[0]) + (p2[0] - p1[0]) * (p0[1] - p2[1]); if (Math.abs(den) < 1e-9) continue;
      const x0 = Math.max(0, Math.ceil(Math.min(p0[0], p1[0], p2[0]) - 0.5)), x1 = Math.min(W - 1, Math.floor(Math.max(p0[0], p1[0], p2[0]) - 0.5));
      const y0 = Math.max(0, Math.ceil(Math.min(p0[1], p1[1], p2[1]) - 0.5)), y1 = Math.min(H - 1, Math.floor(Math.max(p0[1], p1[1], p2[1]) - 0.5));
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
        const px = x + 0.5, py = y + 0.5;
        const w0 = ((p1[1] - p2[1]) * (px - p2[0]) + (p2[0] - p1[0]) * (py - p2[1])) / den, w1 = ((p2[1] - p0[1]) * (px - p2[0]) + (p0[0] - p2[0]) * (py - p2[1])) / den, w2 = 1 - w0 - w1;
        if (w0 < 0 || w1 < 0 || w2 < 0) continue;
        const z = w0 * p0[2] + w1 * p1[2] + w2 * p2[2], k = y * W + x;
        if (z > Z[k]) { Z[k] = z; F[k] = t; }
      }
    }
    const done = new Set();
    for (let k = 0; k < W * H; k++) {
      const t = F[k]; if (t < 0 || done.has(t)) continue; done.add(t);
      const [a, b, c] = [skin.idx[t], skin.idx[t + 1], skin.idx[t + 2]];
      const u = [P[b * 3] - P[a * 3], P[b * 3 + 1] - P[a * 3 + 1], P[b * 3 + 2] - P[a * 3 + 2]], w = [P[c * 3] - P[a * 3], P[c * 3 + 1] - P[a * 3 + 1], P[c * 3 + 2] - P[a * 3 + 2]];
      let n = cr(u, w); if (dt(n, v) < 0) n = n.map((x) => -x);
      for (const q of [a, b, c]) { VIS[q * 3] += n[0]; VIS[q * 3 + 1] += n[1]; VIS[q * 3 + 2] += n[2]; seen[q] = 1; }
    }
  }
  let ns = 0; for (let q = 0; q < NV; q++) ns += seen[q];
  console.log(`外から見える頂点 ${ns}/${NV}`);
}
const names = [''], nameId = new Map();
const idOf = (s) => { if (!nameId.has(s)) { nameId.set(s, names.length); names.push(s); } return nameId.get(s); };
const main = new Uint16Array(NV), four = new Uint16Array(NV);
const t0 = Date.now();
for (let v = 0; v < NV; v++) {
  const p = [P[v * 3], P[v * 3 + 1], P[v * 3 + 2]];
  const src = seen[v] && Math.hypot(VIS[v * 3], VIS[v * 3 + 1], VIS[v * 3 + 2]) > 0 ? VIS : N;
  let n = [src[v * 3], src[v * 3 + 1], src[v * 3 + 2]];
  const L = Math.hypot(...n) || 1; n = n.map((x) => x / L);
  // 見える頂点は、見ている側へ向けた面の法線（タップと同じ）。見えない頂点は、元の頂点の法線で、皮膚の外の骨を外す扱いはしない
  const r = classify(ix, p, n, src === VIS ? {} : { noOut: true });
  main[v] = idOf(r.name);
  if (r.also) four[v] = idOf(r.also.replace('4区分では ', ''));
  if (v % 10000 === 0) process.stdout.write(`皮膚の頂点 ${v}/${NV}（${((Date.now() - t0) / 1000).toFixed(0)}秒）\n`);
}
const cnt = new Map();
for (let v = 0; v < NV; v++) { cnt.set(main[v], (cnt.get(main[v]) || 0) + 1); if (four[v]) cnt.set(four[v], (cnt.get(four[v]) || 0) + 1); }

const items = [];
for (let i = 1; i < names.length; i++) {
  const n = names[i];
  if (/判定できません|正中$/.test(n)) continue; // 「上腹部の正中」は4区分の境目の細い帯なので候補にしない
  if ((cnt.get(i) || 0) < 3) continue; // 頂点が2つ以下の区分は範囲として見せられない
  items.push({ n, y: reading(n).yomi, l: 'skin', r: i, c: cnt.get(i) });
}

// ---- 筋・骨・臓器 ----
for (const L of ['muscle', 'bone', 'organ']) {
  const { meta, pos } = readLayer(L);
  const groups = new Map();
  meta.parts.forEach((p, pi) => {
    let cx = 0;
    for (let k = 0; k < p.vn; k++) cx += pos[(p.v0 + k) * 3];
    cx /= p.vn;
    if (!groups.has(p.ja)) groups.set(p.ja, []);
    groups.get(p.ja).push({ pi, cx });
  });
  for (const [ja, g] of groups) {
    const split = !/^[左右]/.test(ja) && g.some((e) => e.cx < -10) && g.some((e) => e.cx > 10) && g.every((e) => Math.abs(e.cx) > 10);
    if (split) {
      for (const [S, f] of [['右', (e) => e.cx < 0], ['左', (e) => e.cx > 0]]) {
        const n = S + ja;
        items.push({ n, y: reading(n).yomi, l: L, p: g.filter(f).map((e) => e.pi), note: `元データの名前は「${ja}」（右と左を分けて出しています）` });
      }
    } else items.push({ n: ja, y: reading(ja).yomi, l: L, p: g.map((e) => e.pi) });
  }
}

// 部分にしか分かれていない筋（上腕二頭筋の長頭・短頭など）は、まとめた名前の候補も足す（全部の部分を強調する）
for (const L of ['muscle', 'bone', 'organ']) {
  const have = new Set(items.filter((it) => it.l === L).map((it) => it.n));
  const agg = new Map();
  for (const it of items.filter((x) => x.l === L)) {
    const m = it.n.match(/^(.+[筋骨])の([^の]+[頭部])$/);
    if (!m || have.has(m[1])) continue;
    if (!agg.has(m[1])) agg.set(m[1], { parts: [], subs: [] });
    agg.get(m[1]).parts.push(...it.p); agg.get(m[1]).subs.push(m[2]);
  }
  for (const [n, g] of agg) if (g.subs.length >= 2) items.push({ n, y: reading(n).yomi, l: L, p: g.parts, note: `元データでは ${g.subs.join('・')} に分かれています。全部をまとめて強調しています` });
}

const unread = items.filter((it) => reading(it.n).unknown.length).map((it) => it.n);
fs.writeFileSync(D('search.json'), JSON.stringify({ skinVerts: NV, items }));
const out = Buffer.alloc(NV * 4);
Buffer.from(main.buffer).copy(out, 0);
Buffer.from(four.buffer).copy(out, NV * 2);
fs.writeFileSync(D('skin_regions.bin'), out);
const by = (l) => items.filter((it) => it.l === l).length;
console.log(`候補 ${items.length}（皮膚の区分 ${by('skin')}・筋 ${by('muscle')}・骨 ${by('bone')}・臓器 ${by('organ')}）`);
console.log('読めない字のある候補:', unread.length ? unread.join('、') : 'なし');
