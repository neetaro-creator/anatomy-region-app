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
const names = [''], nameId = new Map();
const idOf = (s) => { if (!nameId.has(s)) { nameId.set(s, names.length); names.push(s); } return nameId.get(s); };
const main = new Uint16Array(NV), four = new Uint16Array(NV);
const t0 = Date.now();
for (let v = 0; v < NV; v++) {
  const p = [P[v * 3], P[v * 3 + 1], P[v * 3 + 2]];
  let n = [N[v * 3], N[v * 3 + 1], N[v * 3 + 2]];
  const L = Math.hypot(...n) || 1; n = n.map((x) => x / L);
  // 皮膚は外向きの法線（BodyParts3D の皮膚は外向きの巻き方。タップでは視線に向けてそろえるので、ほぼ同じになる）
  const r = classify(ix, p, n);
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
