// 部位判定の見返し（node tools/review_regions.mjs）。骨の目印から体の表面に近い点を作り、
// 期待する名前と比べる。左右（本人の左＝+x）、近位/遠位、内側/外側、関節名（MP/PIP/DIP/IP/MTP）、腹部区分を確かめる。
import fs from 'node:fs';
import { buildIndex, classify, label } from '../app/regions.js';
import { reading, setBp3d } from '../app/reading.js';
const rd = (f) => JSON.parse(fs.readFileSync(new URL('../data/' + f, import.meta.url)));
setBp3d(rd('yomi_bp3d.json'));
const ix = buildIndex(rd('landmarks.json'));
const B = (n) => ix.by(n);
const lerp = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
const add = (a, d, k) => a.map((v, i) => v + d[i] * k);
const DIR = { front: [0, 0, 1], back: [0, 0, -1], left: [1, 0, 0], right: [-1, 0, 0], up: [0, 1, 0], down: [0, -1, 0] };
let ok = 0, ng = 0;
function check(title, p, dir, expect) {
  const r = classify(ix, p, DIR[dir]);
  const l = label(r);
  const pass = expect.every((e) => (l + ' ' + r.level + ' ' + r.note + ' ' + r.also).includes(e));
  pass ? ok++ : ng++;
  console.log(pass ? 'OK ' : 'NG ', title.padEnd(26), '→', l, r.level ? `〔${r.level}〕` : '', r.also ? `［${r.also}］` : '', `（${reading(l).yomi}）`, pass ? '' : '  期待: ' + expect.join('・'));
}
const mid = (b, t = 0.5) => lerp(b.prox, b.dist, t);
// 左右: 本人の左は +x。左の骨の外側（+x 向き）、右の骨の外側（-x 向き）
for (const [s, side, out, inn] of [['left', '左', 'left', 'right'], ['right', '右', 'right', 'left']]) {
  const hum = B(`${s} humerus`), fem = B(`${s} femur`), tib = B(`${s} tibia`), rad = B(`${s} radius`);
  check(`${side}上腕 外側・中央`, add(mid(hum), DIR[out], 35), out, [`${side}上腕部外側`, '中央']);
  check(`${side}上腕 前面・近位`, add(mid(hum, 0.25), DIR.front, 40), 'front', [`${side}上腕部前面`, '近位']);
  check(`${side}大腿 内側・遠位`, add(mid(fem, 0.75), DIR[inn], 45), inn, [`${side}大腿部内側`, '遠位']);
  check(`${side}大腿 後面`, add(mid(fem), DIR.back, 60), 'back', [`${side}大腿部後面`]);
  check(`${side}下腿 外側`, add(mid(tib), DIR[out], 50), out, [`${side}下腿部外側（腓側）`]);
  check(`${side}前腕 前面＝掌側`, add(mid(rad), DIR.front, 30), 'front', [`${side}前腕部`, '掌側']);
  check(`${side}前腕 外側＝橈側`, add(mid(rad), DIR[out], 30), out, [`${side}前腕部`, '橈側']);
  check(`${side}膝 前面`, add(lerp(fem.dist, tib.prox, 0.5), DIR.front, 50), 'front', [`${side}膝蓋部`]);
  check(`${side}膝 後面`, add(lerp(fem.dist, tib.prox, 0.5), DIR.back, 50), 'back', [`${side}膝窩`]);
  check(`${side}肘 前面`, add(lerp(hum.dist, rad.prox, 0.5), DIR.front, 30), 'front', [`${side}肘窩`]);
  check(`${side}外果`, add(B(`${s} fibula`).dist, DIR[out], 12), out, [`${side}外果部`]);
  check(`${side}内果`, add(tib.dist, DIR[inn], 12), inn, [`${side}内果部`]);
  // 指（示指: 基節骨の遠位端と中節骨の近位端のあいだ＝PIP）
  const F = (k, f) => B(`${k} phalanx of ${s} ${f}`);
  const mc2 = B(`${s} second metacarpal bone`);
  check(`${side}示指 MP`, add(lerp(mc2.dist, F('proximal', 'index finger').prox, 0.5), DIR.back, 10), 'back', [`${side}示指MP関節部`]);
  check(`${side}示指 PIP`, add(lerp(F('proximal', 'index finger').dist, F('middle', 'index finger').prox, 0.5), DIR.back, 8), 'back', [`${side}示指PIP関節部`]);
  check(`${side}示指 DIP`, add(lerp(F('middle', 'index finger').dist, F('distal', 'index finger').prox, 0.5), DIR.back, 7), 'back', [`${side}示指DIP関節部`]);
  check(`${side}母指 IP`, add(lerp(F('proximal', 'thumb').dist, F('distal', 'thumb').prox, 0.5), DIR.back, 8), 'back', [`${side}母指IP関節部`]);
  check(`${side}小指 基節部`, add(mid(F('proximal', 'little finger')), DIR.front, 8), 'front', [`${side}小指基節部`, '掌側']);
  const mt1 = B(`${s} first metatarsal bone`);
  check(`${side}母趾 MTP`, add(lerp(mt1.dist, F('proximal', 'big toe').prox, 0.5), DIR.up, 12), 'up', [`${side}母趾MTP関節部`]);
  check(`${side}母趾 IP`, add(lerp(F('proximal', 'big toe').dist, F('distal', 'big toe').prox, 0.5), DIR.up, 9), 'up', [`${side}母趾IP関節部`]);
  check(`${side}足背`, add(mid(B(`${s} third metatarsal bone`)), DIR.up, 15), 'up', [`${side}足背部`]);
}
// 体幹の前面（皮膚の前の面を想定。z は胸骨・腹壁の前）
const L = ix.lm;
const zf = (y) => B('xiphoid process').max[2] + (y < L.xiphY ? -10 : 0) + 15;
check('臍のやや下・本人の右（腹部）', [-50, L.umb - 30, zf(L.umb)], 'front', ['臍部', '右下腹部']);
check('右季肋部', [-(L.mcl + 30), L.subcostal + 20, zf(L.subcostal)], 'front', ['右季肋部', '右上腹部']);
check('左鼠径部', [L.mcl + 30, L.intertubercular - 30, zf(L.intertubercular)], 'front', ['左鼠径部', '左下腹部']);
check('心窩部', [0, L.subcostal + 20, zf(L.subcostal)], 'front', ['心窩部']);
check('胸骨部', [0, (L.xiphY + L.clavY) / 2, B('body of sternum').max[2] + 10], 'front', ['胸骨部']);
check('左前胸部', [L.mcl, L.xiphY + 60, B('body of sternum').max[2] - 10], 'front', ['左前胸部']);
// 背面
check('右肩甲部', add(mid(B('right scapula')), DIR.back, 20), 'back', ['右肩甲部']);
check('腰部（左）', [60, (L.rib12 + L.crest) / 2, -120], 'back', ['左腰部']);
check('後頭部', add(mid(B('occipital bone')), DIR.back, 10), 'back', ['後頭部']);
console.log(`\n合格 ${ok} / ${ok + ng}`);
