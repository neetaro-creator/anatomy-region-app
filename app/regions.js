// 部位名の判定（画面から切り離した純粋な計算。node でも試験できる）
// 座標: three.js（mm）。x = 本人の左が +、y = 上が +、z = 前が +。
// 方式: ハイブリッド。①いちばん近い骨（BodyParts3D の骨のメッシュ名）で大まかな部位を決め、
// ②骨の軸の上の位置（近位→遠位の割合）と面の向き（法線）で 関節・前面/後面・内側/外側 を決め、
// ③体幹の前面は、骨から求めた目印（鎖骨中線・肋骨下縁・腸骨稜）による座標の区分（腹部9区分・4区分）で決める。

const ORD = ['', '第1', '第2', '第3', '第4', '第5', '第6', '第7', '第8', '第9', '第10', '第11', '第12'];
const ORDW = { first: 1, second: 2, third: 3, fourth: 4, fifth: 5, sixth: 6, seventh: 7, eighth: 8, ninth: 9, tenth: 10, eleventh: 11, twelfth: 12 };
const FINGER = {
  thumb: '母指', 'index finger': '示指', 'middle finger': '中指', 'ring finger': '環指', 'little finger': '小指',
  'big toe': '母趾', 'second toe': '第2趾', 'third toe': '第3趾', 'fourth toe': '第4趾', 'little toe': '第5趾（小趾）',
};

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const len = (a) => Math.hypot(a[0], a[1], a[2]);
const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2];

export function buildIndex(lm) {
  const bones = lm.bones.map((b, i) => {
    const en = b.en.toLowerCase();
    let side = 0;
    if (/(^| )left /.test(en) || / of left /.test(en)) side = 1;
    if (/(^| )right /.test(en) || / of right /.test(en)) side = -1;
    const base = en.replace(/^(left|right) /, '').replace(/ of (left|right) /, ' of ');
    // 端を 近位→遠位 の順に並べる（足の骨は 後ろ→前、それ以外は 上→下）
    let [a, c] = b.ends;
    const foot = /metatarsal|toe|navicular bone of foot|cuboid|cuneiform|sesamoid bone of foot/.test(base);
    if (foot ? a[2] > c[2] : a[1] < c[1]) [a, c] = [c, a];
    return { i, en, base, side, ja: b.ja, min: b.min, max: b.max, prox: a, dist: c, foot };
  });
  // 近いものを探すための点群
  let n = 0;
  lm.bones.forEach((b) => (n += b.pts.length));
  const P = new Float32Array(n * 3), PI = new Uint16Array(n);
  let k = 0;
  lm.bones.forEach((b, bi) => b.pts.forEach((p) => { P[k * 3] = p[0]; P[k * 3 + 1] = p[1]; P[k * 3 + 2] = p[2]; PI[k] = bi; k++; }));
  const by = (name) => bones.find((b) => b.en === name);
  const ribs = (s) => bones.filter((b) => /\brib$/.test(b.en) && b.side === s);
  // 目印
  const clavR = by('right clavicle'), clavL = by('left clavicle');
  const mcl = (Math.abs((clavR.min[0] + clavR.max[0]) / 2) + Math.abs((clavL.min[0] + clavL.max[0]) / 2)) / 2; // 鎖骨中線
  const xiph = by('xiphoid process');
  const tenth = [by('right tenth rib'), by('left tenth rib')];
  const subcostal = Math.min(...tenth.map((b) => b.min[1])) + 15; // 肋骨下縁の平面（おおよそ）
  const hipR = by('right hip bone'), hipL = by('left hip bone');
  const crest = (hipR.max[1] + hipL.max[1]) / 2; // 腸骨稜の高さ
  const intertubercular = crest - 30; // 結節間平面（腸骨稜結節。おおよそ。要確認）
  const pubis = Math.max(hipR.min[1], hipL.min[1]) + 20;
  const L3 = by('third lumbar vertebra'), L4 = by('fourth lumbar vertebra');
  const umb = (L3.min[1] + L4.max[1]) / 2; // 臍の高さ（L3/L4 椎間のあたり。おおよそ）
  const scapR = by('right scapula'), scapL = by('left scapula');
  const rib12 = Math.min(by('right twelfth rib').min[1], by('left twelfth rib').min[1]);
  const C7 = by('seventh cervical vertebra');
  const sacrum = by('sacrum');
  const lm2 = { mcl, xiphY: xiph.min[1], subcostal, intertubercular, crest, pubis, umb, scapR, scapL, rib12, neckY: C7.min[1], sacrum,
    clavY: Math.min(clavR.min[1], clavL.min[1]) };
  return { bones, P, PI, by, ribs, lm: lm2 };
}

// n（外向きの法線）を渡すと、皮膚より外側（法線の向きに OUT_MM より先で、法線から 60°以内）にある骨の点は数えない。
// 法線が少し乱れた点で、横にある本来の骨まで外さないように、向きの幅を 60°に絞る。
// 太ももの外側の皮膚の横に垂れた手の指の骨や、腕の内側の横の体幹の骨を拾わないため（v0.16.2）
const OUT_MM = 8;
function nearestBone(ix, p, filter, n) {
  const { P, PI } = ix;
  let best = Infinity, bi = -1;
  for (let k = 0; k < PI.length; k++) {
    if (filter && !filter(ix.bones[PI[k]])) continue;
    const dx = P[k * 3] - p[0], dy = P[k * 3 + 1] - p[1], dz = P[k * 3 + 2] - p[2];
    const d = dx * dx + dy * dy + dz * dz;
    if (n) { const o = dx * n[0] + dy * n[1] + dz * n[2]; if (o > OUT_MM && o * o > 0.25 * d) continue; }
    if (d < best) { best = d; bi = PI[k]; }
  }
  return bi < 0 ? null : { bone: ix.bones[bi], dist: Math.sqrt(best) };
}

function axisT(b, p) {
  const ax = sub(b.dist, b.prox);
  const L = len(ax);
  return dot(sub(p, b.prox), ax) / (L * L);
}

const sideJa = (s) => (s > 0 ? '左' : s < 0 ? '右' : '');
const third = (t) => (t < 1 / 3 ? '近位' : t > 2 / 3 ? '遠位' : '中央');

// 面の向き（四肢）: 前・後・外側・内側 のうち法線がいちばん向いている方
function face(n, s) {
  const c = [
    ['front', n[2]], ['back', -n[2]], ['lat', n[0] * s], ['med', -n[0] * s],
  ];
  c.sort((a, b) => b[1] - a[1]);
  return c[0][0];
}

const R = (o) => ({ name: '', face: '', level: '', note: '', also: '', system: '', ...o });

// p: 点（mm）、n: 外向きの法線（単位ベクトル）、opts.female: 女性の外形のとき
export function classify(ix, p, n, opts = {}) {
  const flt = (b) => !/tooth|disk/.test(b.base);
  // opts.noOut: 法線の向きが確かでない点（索引づくりで外から見えない頂点）は、皮膚の外の骨を外す扱いをしない
  const near = (n && !opts.noOut && nearestBone(ix, p, flt, n)) || nearestBone(ix, p, flt);
  if (!near) return R({ name: '（判定できません）' });
  const b = near.bone;
  const base = b.base;
  const s = b.side || Math.sign(p[0]) || 1;
  const S = sideJa(b.side || Math.sign(p[0]));
  const t = axisT(b, p);
  const f = face(n, s);
  const L = ix.lm;

  // ---- 手・指 ----
  let m;
  if ((m = base.match(/^(proximal|middle|distal) phalanx of (thumb|index finger|middle finger|ring finger|little finger|big toe|second toe|third toe|fourth toe|little toe)$/))) {
    const seg = m[1], fing = m[2], F = FINGER[fing];
    const toe = /toe/.test(fing);
    const thumbLike = fing === 'thumb' || fing === 'big toe';
    const fv = toe ? toeFace(n, s) : handFace(n, s);
    const J = (name, full) => R({ name: `${S}${F}${name}関節部`, face: fv, note: full, system: 'joint' });
    if (seg === 'proximal' && t < 0.2) return toe ? J('MTP', '中足趾節関節') : J('MP', '中手指節関節');
    if (thumbLike) {
      if ((seg === 'proximal' && t > 0.8) || (seg === 'distal' && t < 0.25)) return J('IP', '趾節間関節・指節間関節（母指・母趾は IP 関節が1つ）');
    } else {
      if ((seg === 'proximal' && t > 0.78) || (seg === 'middle' && t < 0.25)) return J('PIP', toe ? '近位趾節間関節' : '近位指節間関節');
      if ((seg === 'middle' && t > 0.72) || (seg === 'distal' && t < 0.3)) return J('DIP', toe ? '遠位趾節間関節' : '遠位指節間関節');
    }
    if (seg === 'distal' && t > 0.6) return R({ name: `${S}${F}${toe ? '趾尖部' : '指尖部'}`, face: fv, note: `${toe ? '末節' : '末節'}の先（指先）` });
    const segJa = { proximal: '基節部', middle: '中節部', distal: '末節部' }[seg];
    return R({ name: `${S}${F}${segJa}`, face: fv });
  }
  if ((m = base.match(/^(\w+) metacarpal bone$/))) {
    const k = ORDW[m[1]];
    if (t > 0.82) return R({ name: `${S}${['', '母指', '示指', '中指', '環指', '小指'][k]}MP関節部`, face: handFace(n, s), note: '中手指節関節', system: 'joint' });
    if (k === 1 && t < 0.15) return R({ name: `${S}母指CM関節部`, face: handFace(n, s), note: '手根中手関節（母指）', system: 'joint' });
    const fv = handFace(n, s);
    return R({ name: fv.startsWith('掌') ? `${S}手掌部` : fv.startsWith('背') ? `${S}手背部` : `${S}手部`, face: fv, note: `${ORD[k]}中手骨の上（中手部）` });
  }
  if (/^(scaphoid|lunate|triquetral|pisiform|trapezium|trapezoid|capitate|hamate)$/.test(base)) {
    const fv = handFace(n, s);
    return R({ name: `${S}手関節部`, face: fv, note: '手根部（手首）', system: 'joint' });
  }
  if ((m = base.match(/^(\w+) metatarsal bone$/))) {
    const k = ORDW[m[1]];
    if (t > 0.82) return R({ name: `${S}${['', '母趾', '第2趾', '第3趾', '第4趾', '第5趾（小趾）'][k]}MTP関節部`, face: toeFace(n, s), note: '中足趾節関節', system: 'joint' });
    return R({ name: footName(S, n, s), face: footEdge(n, s), note: `${ORD[k]}中足骨の上（中足部）` });
  }
  if (/^(talus)$/.test(base)) return ankle(S, n, s);
  if (/^calcaneus$/.test(base)) {
    if (n[1] < -0.5) return R({ name: `${S}足底部`, note: '踵部の足底面（かかとの下）' });
    if (n[2] < -0.3) return R({ name: `${S}踵部` });
    return ankle(S, n, s, '踵骨の側面');
  }
  if (/navicular bone of foot|cuboid|cuneiform|sesamoid bone of foot/.test(base)) {
    return R({ name: footName(S, n, s), face: footEdge(n, s), note: '足根部〜中足部' });
  }

  // ---- 上肢 ----
  if (base === 'humerus') {
    if (t < 0.16) return R({ name: `${S}肩部`, face: f === 'lat' ? '外側（三角筋部）' : f === 'front' ? '前面' : f === 'back' ? '後面' : '内側（腋窩寄り）', note: '上腕骨頭の周り（肩関節部）', system: 'joint' });
    if (t > 0.88) return elbow(S, f);
    return R({ name: `${S}上腕部`, face: limbFace(f), level: third((t - 0.16) / 0.72) });
  }
  if (base === 'radius' || base === 'ulna') {
    if (t < 0.1) return elbow(S, f);
    if (t > 0.92) return R({ name: `${S}手関節部`, face: armFace(f), note: '手首', system: 'joint' });
    return R({ name: `${S}前腕部`, face: armFace(f), level: third((t - 0.1) / 0.82) });
  }
  if (base === 'clavicle') return R({ name: `${S}鎖骨部`, face: f === 'back' ? '後面' : '', note: '鎖骨の上' });
  if (base === 'scapula') {
    if (n[2] > 0.3 || p[1] > L.clavY - 10) return R({ name: `${S}肩部`, face: '上面', note: '肩峰の周り（要確認）' });
    return R({ name: `${S}肩甲部` });
  }

  // ---- 下肢 ----
  if (base === 'femur') {
    if (t < 0.13) {
      if (f === 'lat') return R({ name: `${S}大転子部`, face: '外側', note: '股関節の外側', system: 'joint' });
      if (f === 'back') return R({ name: `${S}殿部`, note: '殿部の下部' });
      return R({ name: `${S}鼠径部`, face: '', note: '大腿の付け根（前面）' });
    }
    if (t > 0.86) return knee(S, f);
    return R({ name: `${S}大腿部`, face: limbFace(f), level: third((t - 0.13) / 0.73) });
  }
  if (base === 'patella') return knee(S, f);
  if (base === 'tibia' || base === 'fibula') {
    if (t < 0.08) return knee(S, f);
    if (t > 0.9) return ankle(S, n, s);
    const fv = f === 'front' ? '前面（脛骨前面＝すね）' : f === 'back' ? '後面（腓腹部＝ふくらはぎ）' : f === 'lat' ? '外側（腓側）' : '内側（脛側）';
    return R({ name: `${S}下腿部`, face: fv, level: third((t - 0.08) / 0.82) });
  }

  // ---- 頭部・顔面 ----
  if (/^(frontal bone)$/.test(base)) return R({ name: n[2] > 0.5 ? '前頭部' : n[1] > 0.6 ? '頭頂部' : `${S}前頭部`, note: n[2] > 0.5 ? '額（ひたい）' : '' });
  if (base === 'parietal bone') return R({ name: n[1] > 0.7 ? '頭頂部' : `${S}頭頂部`, note: '' });
  if (base === 'occipital bone') return R({ name: '後頭部' });
  if (base === 'temporal bone' || base === 'sphenoid bone') return R({ name: `${S}側頭部`, note: base === 'sphenoid bone' ? 'こめかみ' : '' });
  if (/nasal bone|nasal cartilage|alar cartilage|septal nasal|vomer|inferior nasal concha/.test(base)) return R({ name: '鼻部' });
  if (/lacrimal bone|ethmoid/.test(base)) return R({ name: `${S}眼窩部`, note: '目の周り（要確認）' });
  if (base === 'zygomatic bone') return R({ name: `${S}頬骨部`, note: 'ほお骨の上' });
  if (base === 'maxilla' || base === 'palatine bone') {
    if (Math.abs(p[0]) < 22 && n[2] > 0.4) return R({ name: '口部', note: '上唇のあたり' });
    return R({ name: `${S}頬部` });
  }
  if (base === 'mandible') {
    if (Math.abs(p[0]) < 25 && n[2] > 0.3) return R({ name: 'オトガイ部', note: '下あご（あごの先）' });
    if (n[1] < -0.5) return R({ name: `${S}顎下部`, note: '下あごの下（要確認）' });
    return R({ name: `${S}下顎部`, note: p[2] < L.scapR.max[2] + 40 ? '下顎角のあたり' : '' });
  }

  // ---- 頸部 ----
  if (/cervical vertebra|^atlas$|^axis$|hyoid|cricoid|thyroid cartilage|arytenoid|corniculate|cuneiform cartilage|epiglott/.test(base) || (p[1] > L.clavY + 15 && p[1] < 1520 && Math.abs(p[0]) < 90)) {
    if (f === 'front' || n[2] > 0.5) return R({ name: '前頸部', note: Math.abs(p[0]) > 20 ? `${sideJa(Math.sign(p[0]))}側寄り` : '正中' });
    if (n[2] < -0.5) return R({ name: '後頸部（項部）' });
    return R({ name: `${sideJa(Math.sign(p[0]))}側頸部` });
  }

  // ---- 体幹 ----
  return trunk(ix, p, n, b, opts);
}

function handFace(n, s) {
  // 解剖学的正位（手のひらが前）のモデル。掌側＝前、背側＝後ろ、橈側＝外側（母指側）、尺側＝内側（小指側）
  const c = [['掌側', n[2]], ['背側', -n[2]], ['橈側（母指側）', n[0] * s], ['尺側（小指側）', -n[0] * s]];
  c.sort((a, b) => b[1] - a[1]);
  return c[0][0];
}
function armFace(f) {
  return { front: '前面（掌側）', back: '後面（背側）', lat: '外側（橈側）', med: '内側（尺側）' }[f];
}
function limbFace(f) {
  return { front: '前面', back: '後面', lat: '外側', med: '内側' }[f];
}
function toeFace(n, s) {
  if (n[1] > 0.4) return '背側';
  if (n[1] < -0.4) return '底側';
  return n[0] * s > 0 ? '外側（腓側）' : '内側（脛側）';
}
// 足背部・足底部と名前で言ったときは面を重ねない。側面のときだけ縁を言う
function footEdge(n, s) {
  if (Math.abs(n[1]) > 0.35) return '';
  return n[0] * s > 0 ? '外側縁（小趾側）' : '内側縁（母趾側）';
}
function footFace(n, s) {
  if (n[1] > 0.35) return '足背';
  if (n[1] < -0.35) return '足底';
  return n[0] * s > 0 ? '外側縁（小趾側）' : '内側縁（母趾側）';
}
function footName(S, n, s) {
  if (n[1] > 0.35) return `${S}足背部`;
  if (n[1] < -0.35) return `${S}足底部`;
  return `${S}足部`;
}
function elbow(S, f) {
  if (f === 'front') return R({ name: `${S}肘窩`, face: '', note: '前肘部（ひじの内側のくぼみ）', system: 'joint' });
  if (f === 'back') return R({ name: `${S}肘頭部`, face: '', note: '後肘部（ひじの先）', system: 'joint' });
  return R({ name: `${S}肘部`, face: f === 'lat' ? '外側' : '内側', system: 'joint' });
}
function knee(S, f) {
  if (f === 'front') return R({ name: `${S}膝蓋部`, face: '', note: '前膝部（ひざのお皿）', system: 'joint' });
  if (f === 'back') return R({ name: `${S}膝窩`, face: '', note: '後膝部（ひざの裏）', system: 'joint' });
  return R({ name: `${S}膝部`, face: f === 'lat' ? '外側' : '内側', system: 'joint' });
}
function ankle(S, n, s, note = '') {
  const lat = n[0] * s;
  if (lat > 0.5) return R({ name: `${S}外果部`, face: '', note: 'そとくるぶし', system: 'joint' });
  if (lat < -0.5) return R({ name: `${S}内果部`, face: '', note: 'うちくるぶし', system: 'joint' });
  if (n[2] < -0.4) return R({ name: `${S}踵骨腱部`, face: '', note: 'アキレス腱のあたり（要確認）' });
  return R({ name: `${S}足関節部`, face: '前面', note: note || '足首（距腿関節）', system: 'joint' });
}

function trunk(ix, p, n, b, opts) {
  const L = ix.lm;
  const x = p[0], y = p[1];
  const S = sideJa(Math.sign(x));
  const front = n[2] > 0.35, back = n[2] < -0.35;
  // 恥骨結合より下（股のあいだ）
  if (y < L.pubis - 5) {
    if (back && Math.abs(x) > 30) return R({ name: `${S}殿部`, note: '殿部の下部・殿溝のあたり（要確認）' });
    if (Math.abs(x) < 30) return R({ name: '会陰部・陰部', note: '要確認' });
    return R({ name: `${S}大腿部`, face: '内側', level: '近位', note: '大腿の付け根の内側' });
  }
  // 前面
  if (front || (!back && Math.abs(x) < L.mcl * 1.2 && n[2] > 0)) {
    if (y > L.xiphY) {
      // 胸部の前面
      if (Math.abs(x) < 25) return R({ name: '胸骨部', note: ribLevel(ix, p) });
      if (y > L.clavY - 45) return R({ name: `${S}鎖骨下部`, note: ribLevel(ix, p) });
      if (opts.female && isBreast(ix, p)) return R({ name: `${S}乳房部`, note: ribLevel(ix, p) });
      return R({ name: `${S}前胸部`, note: ribLevel(ix, p) });
    }
    // 腹部 9 区分
    const col = Math.abs(x) <= L.mcl ? 'mid' : 'side';
    let nine;
    if (y >= L.subcostal) nine = col === 'mid' ? '心窩部（上胃部）' : `${S}季肋部（下肋部）`;
    else if (y >= L.intertubercular) nine = col === 'mid' ? '臍部' : `${S}側腹部`;
    else nine = col === 'mid' ? '下腹部（恥骨部）' : `${S}鼠径部（腸骨部）`;
    const four = Math.abs(x) < 12 ? `${y > L.umb ? '上' : '下'}腹部の正中` : `${x > 0 ? '左' : '右'}${y > L.umb ? '上' : '下'}腹部`;
    return R({ name: nine, also: `4区分では ${four}`, note: '腹部9区分（鎖骨中線と、肋骨下縁・腸骨稜結節を結ぶ線で分ける）', system: 'abdomen' });
  }
  // 背面
  if (back) {
    if (y > L.neckY) return R({ name: '後頸部（項部）' });
    const scap = x > 0 ? L.scapL : L.scapR;
    const medialEdge = Math.min(Math.abs(scap.min[0]), Math.abs(scap.max[0]));
    if (y >= scap.min[1] && y <= scap.max[1]) {
      if (Math.abs(x) < medialEdge) return R({ name: Math.abs(x) < 15 ? '脊柱部（胸椎部）' : '肩甲間部', note: `${S}側寄り・` + vertLevel(ix, p) });
      return R({ name: `${S}肩甲部`, note: vertLevel(ix, p) });
    }
    if (y > L.rib12) return R({ name: Math.abs(x) < 15 ? '脊柱部（胸椎部）' : `${S}肩甲下部`, note: vertLevel(ix, p) + '・' + ribLevel(ix, p) });
    if (y > L.crest) return R({ name: Math.abs(x) < 15 ? '脊柱部（腰椎部）' : `${S}腰部`, note: vertLevel(ix, p) });
    if (Math.abs(x) < 45 && y > L.sacrum.min[1]) return R({ name: '仙骨部' });
    return R({ name: `${S}殿部` });
  }
  // 側面
  if (y > L.xiphY - 20) {
    const ax = y > L.clavY - 150 && Math.abs(n[1]) < 0.9 && n[1] < 0.3;
    return R({ name: ax ? `${S}腋窩部` : `${S}側胸部`, note: (ax ? 'わきの下（要確認）・' : '') + ribLevel(ix, p) });
  }
  if (y > L.crest) return R({ name: `${S}側腹部`, note: '脇腹' });
  return R({ name: `${S}腸骨部（側腹部の下）`, note: '腸骨稜のあたり（要確認）' });
}

function ribLevel(ix, p) {
  const r = nearestBone(ix, p, (b) => /\brib$|costal cartilage/.test(b.base));
  if (!r || r.dist > 60) return '';
  const m = r.bone.base.match(/^(\w+) (rib|costal cartilage)$/);
  if (!m || !ORDW[m[1]]) return '';
  return `${ORD[ORDW[m[1]]]}${m[2] === 'rib' ? '肋骨' : '肋軟骨'}の付近`;
}
function vertLevel(ix, p) {
  const r = nearestBone(ix, p, (b) => /vertebra$|^sacrum$/.test(b.base));
  if (!r) return '';
  return `${r.bone.ja}の高さ`;
}
export function breastCenters(ix) {
  // 第4肋間のあたり・鎖骨中線（おおよそ）。女性の外形の簡易変形と「乳房部」の判定に使う
  const L = ix.lm;
  const r4 = ix.by('right fourth rib'), l4 = ix.by('left fourth rib');
  const y = (r4.min[1] + l4.min[1]) / 2 + 10;
  return [[-L.mcl * 0.95, y], [L.mcl * 0.95, y]];
}
function isBreast(ix, p) {
  return breastCenters(ix).some(([cx, cy]) => Math.hypot(p[0] - cx, p[1] - cy) < 80);
}

// 名称を1行に（「左大腿部前面」など）
export function label(r) {
  return r.name + (r.face || '');
}

// 線でなぞった点の判定の並びから表現文を作る
// 始点・終点・途中とも面まで言う（例：右大腿部外側から右膝部外側を経て右下腿部外側にかけて）。
// 途中は部位の大きな名前にまとめ（膝蓋部・膝窩・膝部 → 膝部）、その部位を通った点の6割以上が同じ面なら面も付ける。
// 始点・終点の面も、そこから続く同じ部位の点の多数で決める（縁の1点の法線で面が揺れないように）。
const FAMILY = [[/(膝蓋部|膝窩|膝部)$/, '膝部'], [/(肘窩|肘頭部|肘部)$/, '肘部'], [/(季肋部|心窩部|臍部|側腹部|下腹部|鼠径部)$/, null]];
function family(r) {
  const n = r.name.replace(/（[^）]*）/g, '');
  for (const [re, f] of FAMILY) if (re.test(n)) return f ? n.replace(re, f) : n;
  return n;
}
const clean = (t) => t.replace(/\s*（[^）]*）/g, '').replace(/\s+/g, '');
// 面の無い名前（膝蓋部・膝窩・肘窩・肘頭部）は、大きな名前にまとめたときの面に読み替える
const IMPLIED = [[/膝蓋部$/, '前面'], [/膝窩$/, '後面'], [/肘窩$/, '前面'], [/肘頭部$/, '後面']];
function faceOf(r) {
  const f = clean(r.face || '');
  if (f) return f;
  const n = r.name.replace(/（[^）]*）/g, '');
  for (const [re, v] of IMPLIED) if (re.test(n)) return v;
  return '';
}
function majority(list, share = 0.6) {
  const c = {};
  for (const x of list) c[x] = (c[x] || 0) + 1;
  let best = '', k = 0;
  for (const [x, v] of Object.entries(c)) if (v > k) { best = x; k = v; }
  return k >= list.length * share ? best : null;
}
// 手・指の部位（大腿の横に垂れた手に吸われた点を見分けるため）
const HAND = /(指|手掌部|手背部|手部|手関節部)/;
const ARM = /(指|手掌部|手背部|手部|手関節部|前腕部|肘)/;
// 点の並びのつながりを見て、離れた部位へ飛んだ点を除く。
// ①途中の 1〜2 点だけが、前後と違う部位（前後は同じ部位）なら、前後の部位とみなす
// ②始点・終点の側の 1〜2 点（全体の1割まで）が手・指で、隣が腕でない部位（大腿など）なら除く
export function smooth(results) {
  let r = results.slice();
  const runs = () => {
    const out = [];
    for (let i = 0; i < r.length; i++) {
      const f = family(r[i]);
      if (out.length && out[out.length - 1].f === f) out[out.length - 1].n++;
      else out.push({ f, i, n: 1 });
    }
    return out;
  };
  let rs = runs();
  for (let k = 1; k < rs.length - 1; k++) {
    if (rs[k].n <= 2 && rs[k - 1].f === rs[k + 1].f && rs[k - 1].n + rs[k + 1].n >= 4) {
      for (let j = rs[k].i; j < rs[k].i + rs[k].n; j++) r[j] = r[rs[k].i - 1];
    }
  }
  rs = runs();
  const lim = Math.max(2, Math.floor(r.length * 0.1));
  const stray = (a, b) => a.n <= 2 && a.n <= lim && HAND.test(a.f) && !ARM.test(b.f);
  if (rs.length >= 2 && stray(rs[rs.length - 1], rs[rs.length - 2])) r = r.slice(0, rs[rs.length - 1].i);
  if (rs.length >= 2 && stray(rs[0], rs[1])) r = r.slice(rs[0].n);
  return r.length ? r : results;
}
export function phrase(results, lengthMm) {
  if (!results.length) return '';
  results = smooth(results);
  // 端の名前（細かい名前のまま）と、そこから続く同じ名前の点の面の多数
  const endLabel = (list) => {
    const nm = list[0].name;
    const run = [];
    for (const r of list) { if (r.name !== nm) break; run.push(faceOf(r)); }
    const f = majority(run, 0.5);
    return clean(nm) + (f != null && clean(list[0].face || '') ? f : clean(list[0].face || ''));
  };
  const start = endLabel(results);
  const end = endLabel(results.slice().reverse());
  const last = results[results.length - 1];
  const startFam = family(results[0]), endFam = family(last);
  const via = [], faces = {};
  for (const r of results.slice(1, -1)) {
    const f = family(r);
    if (f === startFam || f === endFam) continue;
    if (!via.includes(f)) via.push(f);
    (faces[f] ||= []).push(faceOf(r));
  }
  const viaTxt = via.map((f) => f + (majority(faces[f]) || ''));
  const cm = Math.round(lengthMm / 10);
  const size = cm > 0 ? `（長さ 約${cm}cm）` : '';
  if (startFam === endFam && !via.length) return start === end ? `${start}${size}` : `${start}から${end}にかけて${size}`;
  if (!via.length) return `${start}から${end}にかけて${size}`;
  if (via.length <= 2) return `${start}から${viaTxt.join('・')}を経て${end}にかけて${size}`;
  return `${start}から${end}にかけて${size}（途中 ${via.length} 部位）`;
}
