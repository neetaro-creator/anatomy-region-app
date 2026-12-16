// 読み仮名の見返し（node tools/review_yomi.mjs）。部品の名前と、判定で出る名前のすべての読みを作り、
// 読めない漢字・要確認の語・BodyParts3D の読みに頼った語を一覧にする。
import fs from 'node:fs';
import { reading, setBp3d, DICT } from '../app/reading.js';
import { buildIndex, classify, label } from '../app/regions.js';

const rd = (f) => JSON.parse(fs.readFileSync(new URL('../data/' + f, import.meta.url)));
setBp3d(rd('yomi_bp3d.json'));
const names = new Set();
for (const l of ['muscle', 'bone', 'organ']) rd(l + '.json').parts.forEach((p) => names.add(p.ja));
// 皮膚の判定で出る名前（頂点を間引いて判定する）
const ix = buildIndex(rd('landmarks.json'));
const meta = rd('skin.json');
const buf = fs.readFileSync(new URL('../data/skin.bin', import.meta.url));
const pos = Float32Array.from(new Int16Array(buf.buffer, buf.byteOffset, meta.parts[0].vn * 3), (x) => x * (meta.pq || 1));
const dirs = [[0, 0, 1], [0, 0, -1], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]];
for (let i = 0; i < meta.parts[0].vn; i += 11) {
  for (const n of dirs) {
    const r = classify(ix, [pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]], n);
    names.add(label(r));
    if (r.also) names.add(r.also.replace('4区分では ', ''));
  }
}
const unk = {}, chk = {}, viaBp = {};
for (const n of names) {
  const r = reading(n);
  r.unknown.forEach((c) => ((unk[c] ||= []).push(n)));
  r.check.forEach((c) => ((chk[c] ||= 0), chk[c]++));
}
console.log('names', names.size);
console.log('読めない漢字:', Object.entries(unk).map(([c, v]) => `${c}(${v.length}) 例:${v[0]}`).join(' / ') || 'なし');
console.log('要確認の語:', JSON.stringify(chk));
const show = process.argv[2];
if (show) for (const n of [...names].filter((x) => x.includes(show))) console.log(n, '→', reading(n).yomi);
