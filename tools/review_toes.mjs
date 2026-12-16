// 足趾ごとの見返し（node tools/review_toes.mjs）。v0.12.0 で皮膚の足趾のあいだに切れ込みを入れたので、
// 足趾の骨の各部（基節・中節・末節の中ほど、MTP・PIP・DIP・IP の関節）の真上（甲側）の皮膚の点が、
// アプリのタップと同じ判定（classify）で、正しい足趾・正しい部分の名前になるかを確かめる。
import fs from 'node:fs';
import { buildIndex, classify } from '../app/regions.js';

const D = (f) => new URL('../data/' + f, import.meta.url);
const rdJson = (f) => JSON.parse(fs.readFileSync(D(f)));
const lm = rdJson('landmarks.json');
const ix = buildIndex(lm);
const meta = rdJson('skin.json');
const buf = fs.readFileSync(D('skin.bin'));
const ab = buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
const pos = new Int16Array(ab, 0, meta.posBytes / 2);
const idx = meta.idx32 ? new Uint32Array(ab, meta.idxOffset) : new Uint16Array(ab, meta.idxOffset);
const sp = meta.parts[0];
const NV = sp.vn;
const P = new Float32Array(NV * 3);
for (let k = 0; k < NV * 3; k++) P[k] = pos[sp.v0 * 3 + k] * (meta.pq || 1);
const N = new Float32Array(NV * 3);
for (let t = sp.i0; t < sp.i0 + sp.in; t += 3) {
  const a = idx[t], b = idx[t + 1], c = idx[t + 2];
  const ux = P[b * 3] - P[a * 3], uy = P[b * 3 + 1] - P[a * 3 + 1], uz = P[b * 3 + 2] - P[a * 3 + 2];
  const vx = P[c * 3] - P[a * 3], vy = P[c * 3 + 1] - P[a * 3 + 1], vz = P[c * 3 + 2] - P[a * 3 + 2];
  const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
  for (const v of [a, b, c]) { N[v * 3] += nx; N[v * 3 + 1] += ny; N[v * 3 + 2] += nz; }
}
const off = lm.offset || [0, 0];
const bone = (re) => lm.bones.find((b) => re.test(b.en));
const toes = [['big', '母趾'], ['second', '第2趾'], ['third', '第3趾'], ['fourth', '第4趾'], ['little', '第5趾（小趾）']];
const meta5 = { big: 'first', second: 'second', third: 'third', fourth: 'fourth', little: 'fifth' };
// 目印の座標をモデルの座標へ（landmarks は元の座標。皮膚の bin と同じなら offset は使わない）
const near = (q) => {
  // q の真上（y が大きい側）の皮膚の点で、横（x・z）のずれが小さく、上を向いているもの
  let best = -1, bd = 1e9;
  for (let v = 0; v < NV; v++) {
    const dy = P[v * 3 + 1] - q[1];
    if (dy < 0 || dy > 25) continue;
    const ny = N[v * 3 + 1] / (Math.hypot(N[v * 3], N[v * 3 + 1], N[v * 3 + 2]) || 1);
    if (ny < 0.3) continue;
    const d = Math.hypot(P[v * 3] - q[0], P[v * 3 + 2] - q[2]);
    if (d < bd) { bd = d; best = v; }
  }
  return [best, bd];
};
let ok = 0, ng = 0, toeNg = 0;
const out = [];
for (const [side, sj] of [['right', '右'], ['left', '左']]) {
  for (const [en, ja] of toes) {
    const prox = bone(new RegExp(`^Proximal phalanx of ${side} ${en} toe$`));
    const mid = bone(new RegExp(`^Middle phalanx of ${side} ${en} toe$`));
    const dist = bone(new RegExp(`^Distal phalanx of ${side} ${en} toe$`));
    const mt = bone(new RegExp(`^${side[0].toUpperCase() + side.slice(1)} ${meta5[en]} metatarsal bone$`));
    const segs = mid ? [prox, mid, dist] : [prox, dist];
    const back = (b) => (b.ends[0][2] < b.ends[1][2] ? b.ends : [b.ends[1], b.ends[0]]); // 後ろ → 前
    const avg = (a, b) => a.map((x, i) => (x + b[i]) / 2);
    const checks = [];
    checks.push([avg(back(mt)[1], back(prox)[0]), 'MTP']);
    checks.push([avg(...back(prox)), '基節']);
    if (mid) {
      checks.push([avg(back(prox)[1], back(mid)[0]), 'PIP']);
      checks.push([avg(...back(mid)), '中節']);
      checks.push([avg(back(mid)[1], back(dist)[0]), 'DIP']);
    } else checks.push([avg(back(prox)[1], back(dist)[0]), 'IP']);
    checks.push([avg(...back(dist)), '末節']);
    for (const [q, want] of checks) {
      const [v0, d] = near(q);
      // その点のまわり（横 2.5mm 以内、上を向いた皮膚で、いちばん上の面に近いもの）の判定の多数決
      const top = P[v0 * 3 + 1];
      const votes = new Map();
      for (let v = 0; v < NV; v++) {
        if (Math.hypot(P[v * 3] - P[v0 * 3], P[v * 3 + 2] - P[v0 * 3 + 2]) > 2.5) continue;
        if (Math.abs(P[v * 3 + 1] - top) > 3) continue;
        let n = [N[v * 3], N[v * 3 + 1], N[v * 3 + 2]];
        const L = Math.hypot(...n) || 1; n = n.map((x) => x / L);
        if (n[1] < 0.3) continue;
        const nm = classify(ix, [P[v * 3], P[v * 3 + 1], P[v * 3 + 2]], n).name;
        votes.set(nm, (votes.get(nm) || 0) + 1);
      }
      const ranked = [...votes].sort((x, y) => y[1] - x[1]);
      const name = ranked[0][0];
      const toeOk = ranked.every(([nm]) => nm.startsWith(sj + ja) || nm.includes('足背'));
      const partOk = name.includes(want);
      const good = toeOk && partOk;
      (good ? ok++ : ng++);
      if (!toeOk) toeNg++;
      out.push(`${good ? '○' : '×'} ${sj}${ja} ${want}: ${ranked.map(([nm, c]) => nm + '×' + c).join('、')}（横のずれ ${d.toFixed(1)}mm）`);
    }
  }
}
console.log(out.join('\n'));
console.log(`ほかの足趾の名前が混ざった所 ${toeNg}`);
console.log(`足趾の部分まで合う所 ${ok} / ${ok + ng}`);
