import * as THREE from 'three';
import { OrbitControls } from '../vendor/three/OrbitControls.js';
import { buildIndex, classify, label, phrase } from './regions.js';
import { reading, setBp3d } from './reading.js';
import { makeIndex, search } from './search.js';

const VERSION = '0.17.0';
document.getElementById('ver').textContent = VERSION;
// モデルは約95万面の1つだけ（2026-12-16 に依頼者が決め、軽い版と画質の切り替えは外した）
localStorage.removeItem('quality'); // v0.5.0 の画質の切り替えで覚えた値は使わない
const T0 = performance.now();
const timing = {};
if ('serviceWorker' in navigator) {
  // 端末に古い版が置いてあると、新しい版を公開しても1回目は古い画面が出る。
  // 新しい版の保存が済んで切り替わったら、その場で1回だけ読み直して、新しい画面にする
  const hadOld = !!navigator.serviceWorker.controller;
  let reloaded = false;
  navigator.serviceWorker.addEventListener('controllerchange', () => { if (hadOld && !reloaded) { reloaded = true; location.reload(); } });
  navigator.serviceWorker.register('sw.js').then((r) => r.update()).catch(() => {});
}

const $ = (id) => document.getElementById(id);
// iPhone の Safari で、2本指の操作がページ全体の拡大にならないようにする（3D の拡大はアプリの中で行う）
for (const ev of ['gesturestart', 'gesturechange']) document.addEventListener(ev, (e) => e.preventDefault(), { passive: false });
const canvas = $('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(35, 1, 5, 20000);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.dampingFactor = 0.12;
controls.rotateSpeed = 0.9;
controls.minDistance = 120;
controls.maxDistance = 6000;
controls.touches = { ONE: THREE.TOUCH.ROTATE, TWO: THREE.TOUCH.DOLLY_PAN };
scene.add(new THREE.HemisphereLight(0xffffff, 0x445566, 1.6));
const key = new THREE.DirectionalLight(0xffffff, 1.6);
camera.add(key);
key.position.set(300, 600, 200);
scene.add(camera);

const LAYERS = ['skin', 'muscle', 'organ', 'bone'];
const LAYER_JA = ['皮膚', '筋肉', '臓器', '骨格'];
const groups = {};
const metas = {};
const ready = {}, readyDone = {}; // 層の読み込みが済んだら解ける（検索で、まだ読み込み中の層を選んだときに待つ）
for (const l of ['skin', 'muscle', 'organ', 'bone']) ready[l] = new Promise((r) => (readyDone[l] = r));
for (const l of LAYERS) { groups[l] = new THREE.Group(); groups[l].visible = false; scene.add(groups[l]); }

const mats = {
  skin: new THREE.MeshStandardMaterial({ color: 0xe0b49a, roughness: 0.75, side: THREE.DoubleSide }),
  bone: new THREE.MeshStandardMaterial({ color: 0xece3cc, roughness: 0.6, side: THREE.DoubleSide }),
  boneGhost: new THREE.MeshStandardMaterial({ color: 0xece3cc, roughness: 0.6, transparent: true, opacity: 0.16, depthWrite: false }),
};
const hl = new THREE.MeshStandardMaterial({ color: 0xffd24a, emissive: 0x7a5a00, roughness: 0.5, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });

let ix = null;
let layer = 0;
let skinGeo = null;

async function loadLayer(name, onProgress) {
  // ?v=版 を付ける（ブラウザに残った古い版の json と新しい bin が混ざると形が壊れるため。端末の保存は ?v を見ないので、そのまま使える）
  const meta = await (await fetch(`data/${name}.json?v=${VERSION}`)).json();
  const res = await fetch(`data/${name}.bin?v=${VERSION}`);
  const total = +res.headers.get('content-length') || 0;
  const reader = res.body.getReader();
  const chunks = []; let got = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value); got += value.length;
    if (onProgress && total) onProgress(got / total);
  }
  const buf = new Uint8Array(got); let o = 0;
  for (const c of chunks) { buf.set(c, o); o += c.length; }
  const pos = new Int16Array(buf.buffer, 0, meta.posBytes / 2);
  const idx = meta.idx32 ? new Uint32Array(buf.buffer, meta.idxOffset) : new Uint16Array(buf.buffer, meta.idxOffset);
  metas[name] = meta;
  const g = groups[name];
  const pq = meta.pq || 1; // 位置の刻み（mm）。皮膚は 0.1mm（v0.13.0）
  meta.parts.forEach((p, pi) => {
    const f = new Float32Array(p.vn * 3);
    for (let k = 0; k < p.vn * 3; k++) f[k] = pos[p.v0 * 3 + k] * pq;
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(f, 3));
    const ii = idx.slice(p.i0, p.i0 + p.in);
    geo.setIndex(new THREE.BufferAttribute(meta.idx32 ? new Uint32Array(ii) : new Uint16Array(ii), 1));
    geo.computeVertexNormals();
    geo.computeBoundingSphere();
    let mat;
    if (name === 'skin') mat = mats.skin;
    else if (name === 'bone') mat = mats.bone;
    else if (name === 'organ') mat = new THREE.MeshStandardMaterial({ color: p.color, roughness: 0.55, side: THREE.DoubleSide, transparent: !!p.approx, opacity: p.approx ? 0.55 : 1, depthWrite: !p.approx });
    else {
      const c = new THREE.Color().setHSL(0.0 + ((pi * 37) % 10) / 400, 0.55, 0.36 + ((pi * 13) % 7) / 70);
      mat = new THREE.MeshStandardMaterial({ color: c, roughness: 0.6, side: THREE.DoubleSide });
    }
    const mesh = new THREE.Mesh(geo, mat);
    mesh.userData = { layer: name, part: p };
    g.add(mesh);
    if (name === 'skin') skinGeo = geo;
  });
  readyDone[name]();
  return meta;
}

// ---- 層 ----
// 層を変えても、点・線と結果の文は残す（追加指示3）。部品の黄色い強調だけは、その層の部品なので外す
function showLayer(i, keepFound = false) {
  layer = i;
  $('layer').value = i;
  if (!keepFound) clearFound();
  const L = LAYERS[i];
  $('layerName').textContent = LAYER_JA[i] + (metas[L] ? '' : '（読込中）');
  $('layer').setAttribute('aria-valuetext', LAYER_JA[i]);
  for (const l of LAYERS) groups[l].visible = false;
  groups[L].visible = true;
  groups.bone.children.forEach((m) => (m.material = mats.bone));
  if (L === 'muscle') groups.bone.visible = true;
  if (L === 'organ') { groups.bone.visible = true; groups.bone.children.forEach((m) => (m.material = mats.boneGhost)); }
  if (hlMesh) { hlMesh.parent.remove(hlMesh); hlMesh = null; }
}
function pickables() {
  const L = LAYERS[layer];
  const list = [...groups[L].children];
  if (L === 'muscle') list.push(...groups.bone.children);
  return list;
}

// ---- 選択の表示 ----
const marks = new THREE.Group();
scene.add(marks);
let hlMesh = null;
let markText = ''; // いまの点・線の結果の文（検索の結果を出しても、下に残して見せる）
function clearMarks() {
  marks.clear();
  markText = '';
  if (hlMesh) { hlMesh.parent.remove(hlMesh); hlMesh = null; }
}
// 点・線は2通りに描く。見えている面の上は黄色。回して体の裏側に回ったところは、薄い水色（線は点線）で透かして出す
const MARK_FRONT = 0xffe14d, MARK_BACK = 0x6fb8ff;
// 黄色も「透明の組」で描く（裏側の水色や、検索の薄い黄色より後に描いて、色が混ざらないように。不透明度は1のまま）
const matDotFront = new THREE.MeshBasicMaterial({ color: MARK_FRONT, transparent: true, opacity: 1 });
const matDotBack = new THREE.MeshBasicMaterial({ color: MARK_BACK, transparent: true, opacity: 0.55, depthTest: false, depthWrite: false });
function dot(p) {
  const r = Math.max(4, camera.position.distanceTo(p) / 140);
  const g = new THREE.SphereGeometry(r, 16, 12);
  const back = new THREE.Mesh(g, matDotBack); back.renderOrder = 10; back.position.copy(p); marks.add(back);
  const front = new THREE.Mesh(g, matDotFront); front.renderOrder = 11; front.position.copy(p); marks.add(front);
}

const ray = new THREE.Raycaster();
function hitAt(cx, cy) {
  const r = canvas.getBoundingClientRect();
  const v = new THREE.Vector2(((cx - r.left) / r.width) * 2 - 1, -((cy - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(v, camera);
  const h = ray.intersectObjects(pickables(), false)[0];
  if (!h) return null;
  const n = h.face.normal.clone();
  if (n.dot(ray.ray.direction) > 0) n.negate(); // 法線をこちら向き（外向き）にそろえる
  return { point: h.point.clone(), normal: n, object: h.object };
}

const SYS = { joint: '関節の部位', abdomen: '腹部の区分' };
function describe(h) {
  const r = classify(ix, h.point.toArray(), h.normal.toArray());
  const part = h.object.userData.part;
  const L = h.object.userData.layer;
  let main, lines = [];
  if (L === 'skin') {
    main = label(r);
  } else {
    main = part.ja;
    lines.push(`場所：${label(r)}（${reading(label(r)).yomi}）`);
    if (part.approx) lines.push('<span class="warn">肺の形は近似（元データに肺の実質が無いため）</span>');
  }
  if (L === 'skin') {
    if (r.level) lines.push(`${r.level}1/3（${r.level === '近位' ? '体幹に近い側' : r.level === '遠位' ? '体幹から遠い側' : '真ん中'}）`);
    if (r.note) lines.push(r.note.replace('要確認', '<span class="warn">要確認</span>'));
    if (r.also) { const f = r.also.replace('4区分では ', ''); lines.push(`4区分では ${f}（${reading(f).yomi}）`); }
  } else if (r.note && /関節/.test(r.note)) lines.push(r.note);
  return { main, detail: lines.join('　') };
}

function showTap(h) {
  clearMarks();
  clearFound();
  dot(h.point);
  const L = h.object.userData.layer;
  if (L !== 'skin') {
    hlMesh = new THREE.Mesh(h.object.geometry, hl);
    hlMesh.renderOrder = 2;
    h.object.parent.add(hlMesh);
  }
  const d = describe(h);
  $('rname').textContent = d.main;
  $('rname').classList.remove('long');
  showYomi(d.main);
  $('rdetail').innerHTML = d.detail || '&nbsp;';
  markText = d.main;
}

// 読み仮名（ひらがな）。読めない字は「？」、読みが分かれる語は「読み要確認」と出す
function showYomi(text) {
  const y = reading(text);
  const warn = y.unknown.length || y.check.length ? ' <span class="warn">（読み要確認：' + [...new Set([...y.check, ...y.unknown])].join('・') + '）</span>' : '';
  $('ryomi').innerHTML = y.yomi ? `よみ：${y.yomi}${warn}` : '';
}

// ---- 操作 ----
let mode = 'tap';
const pointers = new Map();
let down = null, stroke = null;
function hint() {
  $('rname').classList.remove('long');
  $('rname').textContent = mode === 'line' ? '1本指で傷の範囲をなぞってください' : '人体をタップすると、部位の名前が出ます';
  $('ryomi').textContent = '';
  $('rdetail').textContent = mode === 'line' ? '2本指で拡大・移動はできます。回すときは「回す・点で示す」に戻します' : '1本指で回す・2本指で拡大と移動';
}
function setMode(m) {
  mode = m;
  $('mTap').classList.toggle('on', m === 'tap'); $('mTap').setAttribute('aria-pressed', m === 'tap');
  $('mLine').classList.toggle('on', m === 'line'); $('mLine').setAttribute('aria-pressed', m === 'line');
  controls.enableRotate = m === 'tap';
  if (!marks.children.length) hint(); // 点・線があるときは、その結果を残す
}
$('mTap').onclick = () => setMode('tap');
$('mLine').onclick = () => setMode('line');

canvas.addEventListener('pointerdown', (e) => {
  pointers.set(e.pointerId, e);
  if (pointers.size === 1) {
    down = { x: e.clientX, y: e.clientY, t: performance.now() };
    if (mode === 'line') { stroke = [[e.clientX, e.clientY]]; drawInk(); }
  } else { down = null; stroke = null; drawInk(); }
});
canvas.addEventListener('pointermove', (e) => {
  if (!pointers.has(e.pointerId)) return;
  pointers.set(e.pointerId, e);
  if (stroke && pointers.size === 1) {
    const [lx, ly] = stroke[stroke.length - 1];
    if (Math.hypot(e.clientX - lx, e.clientY - ly) > 3) { stroke.push([e.clientX, e.clientY]); drawInk(); }
  }
});
const up = (e) => {
  pointers.delete(e.pointerId);
  if (mode === 'tap' && down && Math.hypot(e.clientX - down.x, e.clientY - down.y) < 10 && performance.now() - down.t < 500) {
    const h = ix && hitAt(e.clientX, e.clientY);
    if (h) showTap(h);
  }
  if (mode === 'line' && stroke) finishStroke();
  down = null;
};
canvas.addEventListener('pointerup', up);
canvas.addEventListener('pointercancel', (e) => { pointers.delete(e.pointerId); stroke = null; down = null; drawInk(); });

function drawInk() {
  const svg = $('ink');
  if (!stroke) { svg.innerHTML = ''; return; }
  const r = canvas.getBoundingClientRect();
  svg.innerHTML = `<polyline points="${stroke.map(([x, y]) => `${x - r.left},${y - r.top}`).join(' ')}" fill="none" stroke="#ffe14d" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" opacity=".9"/>`;
}

function finishStroke() {
  const pts = stroke; stroke = null; drawInk();
  if (!ix || pts.length < 2) return;
  // 画面の上で 6px ごとに点を取り、体に当たった点だけ使う
  const samp = [pts[0]];
  for (let i = 1; i < pts.length; i++) {
    const [ax, ay] = samp[samp.length - 1], [bx, by] = pts[i];
    const d = Math.hypot(bx - ax, by - ay);
    for (let k = 6; k <= d; k += 6) samp.push([ax + ((bx - ax) * k) / d, ay + ((by - ay) * k) / d]);
    if (d % 6) samp.push([bx, by]);
  }
  const step = Math.max(1, Math.floor(samp.length / 120));
  const hits = [];
  for (let i = 0; i < samp.length; i += step) { const h = hitAt(samp[i][0], samp[i][1]); if (h) hits.push(h); }
  const last = hitAt(...samp[samp.length - 1]); if (last) hits.push(last);
  if (hits.length < 2) { $('ryomi').textContent = ''; $('rname').textContent = '体の上をなぞってください'; $('rdetail').textContent = ''; return; }
  let mm = 0;
  for (let i = 1; i < hits.length; i++) { const d = hits[i].point.distanceTo(hits[i - 1].point); if (d < 80) mm += d; }
  const res = hits.map((h) => {
    const r = classify(ix, h.point.toArray(), h.normal.toArray());
    if (h.object.userData.layer !== 'skin') return { ...r, name: h.object.userData.part.ja, face: '' };
    return r;
  });
  clearMarks();
  // 線は細い管で描く（スマホで見えやすいように。太さは見ている距離に合わせる）
  const tp = hits.map((h) => h.point.clone().addScaledVector(h.normal, 3));
  const rad = Math.max(1.5, camera.position.distanceTo(tp[0]) / 450);
  const tube = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(tp, false, 'centripetal'), Math.min(400, tp.length * 4), rad, 8, false);
  const back = new THREE.Mesh(tube, matDotBack); back.renderOrder = 10; marks.add(back);
  const front = new THREE.Mesh(tube, matDotFront); front.renderOrder = 11; marks.add(front);
  dot(hits[0].point); dot(hits[hits.length - 1].point);
  const ph = phrase(res, mm);
  $('rname').textContent = ph;
  $('rname').classList.toggle('long', ph.length > 22);
  showYomi(ph);
  const seen = []; res.forEach((r) => { const l = label(r); if (!seen.includes(l)) seen.push(l); });
  $('rdetail').innerHTML = `通った部位：${seen.join(' → ')}<br>長さは身長約172cmのモデルの上の長さ（参考）`;
  markText = ph;
  clearFound();
}

$('layer').addEventListener('input', (e) => showLayer(+e.target.value));
$('reset').onclick = () => { stroke = null; drawInk(); clearMarks(); clearFound(); hint(); };
$('info').onclick = () => $('about').showModal();

// モデルの面の数と、この端末で読み込みにかかった時間（開いてから）を「出典・注意」の画面に出す
function showQuality() {
  const tris = LAYERS.reduce((s, l) => s + (metas[l] ? metas[l].tris : 0), 0);
  const sec = (ms) => (ms / 1000).toFixed(1) + '秒';
  $('qNow').textContent = timing.all ? `約${Math.round(tris / 10000)}万面。この端末での読み込み：皮膚まで ${sec(timing.skin)}、全部の層まで ${sec(timing.all)}` : '読み込み中';
}
showQuality();
window.__app = { timing, camera, controls, view, renderer, scene, showLayer, choose: (n) => chooseFound(n), found: () => found, marks, dest: () => lastDest }; // 点検用（画面の比べ・読み込み時間の測定）

// 視点：正面・背面・頭部（頭部は、頭のてっぺんからあごの下までが画面に入る近さ）
const TARGET = new THREE.Vector3(0, 880, 0);
function fitDist(hMm, wMm) {
  const h = canvas.clientHeight || 1, w = canvas.clientWidth || 1;
  const t = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  return Math.max(hMm / 2 / t, wMm / 2 / t / (w / h));
}
// 手：手のひら側（正面）から、手首から指先までが入る近さ。押すたびに 右手 → 左手 → 右手 と替わる
const HAND = { right: new THREE.Vector3(-292, 805, 50), left: new THREE.Vector3(292, 805, 50) };
// 足：足趾の MTP・PIP・DIP（母趾は IP）を押しやすいよう、足趾の骨（基節骨〜末節骨）が画面いっぱいに入る近さで、
// 足の甲側（前の上）から見下ろす。中心と幅は骨の目印から求める。押すたびに 右足 → 左足 → 右足 と替わる（手と同じ）
const FOOT_FALLBACK = { right: [new THREE.Vector3(-128, 15, 92), 95], left: [new THREE.Vector3(128, 15, 92), 95] };
function footFrame(side) {
  if (!ix) return FOOT_FALLBACK[side];
  const bs = ix.bones.filter((b) => new RegExp(`phalanx of ${side} (big|second|third|fourth|little) toe$`).test(b.en));
  if (!bs.length) return FOOT_FALLBACK[side];
  const box = new THREE.Box3();
  for (const b of bs) { box.expandByPoint(new THREE.Vector3(...b.min)); box.expandByPoint(new THREE.Vector3(...b.max)); }
  const sz = box.getSize(new THREE.Vector3());
  return [box.getCenter(new THREE.Vector3()), Math.max(sz.x, sz.z)];
}
let handSide = null, footSide = null, tagTimer = 0;
// 足の視点の面：甲側（dorsal）か足底側（plantar）。左上の「足底側を見る／甲側を見る」で替える（v0.17.0）。
// footCur は、いま映している足（回したあとでも、左上のボタンは同じ足の反対の面へ移る）
let footFace = 'dorsal', footCur = null;
function soleBtn() {
  const b = $('vSole');
  b.hidden = !footCur;
  b.textContent = footFace === 'plantar' ? '甲側を見る' : '足底側を見る';
  b.setAttribute('aria-pressed', footFace === 'plantar');
}
function viewTag(text) {
  $('viewTag').textContent = text; $('viewTag').hidden = false;
  clearTimeout(tagTimer); tagTimer = setTimeout(() => ($('viewTag').hidden = true), 2500);
}
function view(v = 'front', flipFace = false) {
  let target = TARGET, d = fitDist(1900, 800);
  if (v === 'hand') {
    handSide = handSide === 'right' ? 'left' : 'right';
    target = HAND[handSide];
    d = fitDist(260, 220);
    viewTag(handSide === 'right' ? '右手（手のひら側）' : '左手（手のひら側）');
  } else handSide = null;
  if (v === 'foot') {
    if (flipFace) { footSide = footCur; footFace = footFace === 'plantar' ? 'dorsal' : 'plantar'; }
    else footSide = footSide === 'right' ? 'left' : 'right';
    footCur = footSide;
    const [c, span] = footFrame(footSide);
    target = c;
    d = fitDist(span * 1.1, span * 1.1);
    viewTag((footSide === 'right' ? '右足' : '左足') + (footFace === 'plantar' ? '（足底側）' : '（足の甲側）'));
  } else { footSide = null; footCur = null; footFace = 'dorsal'; }
  soleBtn();
  if (v === 'head') {
    const top = skinGeo ? (skinGeo.computeBoundingBox(), skinGeo.boundingBox.max.y) : 1720;
    target = new THREE.Vector3(0, top - 130, 0);
    d = fitDist(340, 260);
  }
  fly = null;
  controls.target.copy(target);
  if (v === 'foot' && footFace === 'plantar') camera.position.set(target.x, target.y - d * 0.94, target.z + d * 0.34); // 下（少し前）から見上げる。足趾が画面の上、かかと側が下
  else if (v === 'foot') camera.position.set(target.x, target.y + d * 0.8, target.z + d * 0.6); // 前の上（約53°）から見下ろす
  else camera.position.set(target.x, target.y, target.z + (v === 'back' ? -1 : 1) * d);
  controls.update();
  for (const [id, k] of [['vFront', 'front'], ['vBack', 'back'], ['vHead', 'head'], ['vHand', 'hand'], ['vFoot', 'foot']]) { $(id).classList.toggle('on', k === v); $(id).setAttribute('aria-pressed', k === v); }
}
$('vFront').onclick = () => view('front');
$('vBack').onclick = () => view('back');
$('vHead').onclick = () => view('head');
$('vHand').onclick = () => view('hand');
$('vFoot').onclick = () => view('foot');
$('vSole').onclick = () => { if (footCur) view('foot', true); };
// 回したり拡大したりしたら、どのボタンの視点でもなくなる
controls.addEventListener('start', () => { fly = null; handSide = null; footSide = null; for (const id of ['vFront', 'vBack', 'vHead', 'vHand', 'vFoot']) { $(id).classList.remove('on'); $(id).setAttribute('aria-pressed', false); } });

// ---- 名称検索（追加指示6） ----
// 皮膚の部位区分と、筋・骨・臓器の部品名を、漢字・読み（ひらがな・カタカナ）で探す。選ぶと、その層に切り替えて
// 黄色で強調し、カメラを寄せる。ほかの部品や体の陰になったところは、薄い黄色で透かして見せる。
// 点・線は消さない（強調は点・線とは別に持つ）。強調は、タップ・なぞり・層の切り替え・「点・線を消す」で外す。
const found = new THREE.Group();
scene.add(found);
const hlGhost = new THREE.MeshBasicMaterial({ color: 0xffd24a, transparent: true, opacity: 0.3, depthTest: false, depthWrite: false });
function clearFound() {
  found.clear(); // 皮膚の強調の形は皮膚の頂点を共有しているので、dispose はしない（皮膚の表示まで消えないように）
}
let sIndex = null, sItems = null, skinReg = null, sLoading = null;
function loadSearch() {
  if (!sLoading) sLoading = (async () => {
    const js = await (await fetch(`data/search.json?v=${VERSION}`)).json();
    sItems = js.items;
    sIndex = makeIndex(js.items);
    const buf = await (await fetch(`data/skin_regions.bin?v=${VERSION}`)).arrayBuffer();
    skinReg = { main: new Uint16Array(buf, 0, js.skinVerts), four: new Uint16Array(buf, js.skinVerts * 2, js.skinVerts) };
  })();
  return sLoading;
}

function addFound(geo) {
  const a = new THREE.Mesh(geo, hl); a.renderOrder = 2; found.add(a);
  const b = new THREE.Mesh(geo, hlGhost); b.renderOrder = 9; found.add(b);
}

// カメラを、強調した場所の正面に寄せる（0.45秒かけて動かす）
let fly = null, lastDest = null;
function stepFly() {
  if (!fly) return;
  const k = Math.min(1, (performance.now() - fly.t0) / 450), e = k * k * (3 - 2 * k);
  controls.target.lerpVectors(fly.t1, fly.t2, e);
  camera.position.lerpVectors(fly.p1, fly.p2, e);
  if (k >= 1) fly = null;
}
function flyTo(center, dir, size) {
  dir = dir.clone();
  // 真上・真下からだと回す操作が効きにくいので、少し前（前が無ければ後ろ）に倒す（頭頂部・足底部など）
  const hz = Math.hypot(dir.x, dir.z);
  if (hz < 0.5) { const f = dir.z < -0.05 ? -1 : 1; dir.x *= 0.5 / Math.max(hz, 1e-6) * (hz > 0.05 ? 1 : 0); dir.z = hz > 0.05 ? dir.z * 0.5 / hz : 0.5 * f; dir.y = Math.sign(dir.y) * 0.87; }
  dir.normalize();
  const d = Math.max(220, fitDist(size * 1.6, size * 1.6));
  lastDest = { dir: dir.clone(), target: center.clone(), d };
  fly = { t0: performance.now(), t1: controls.target.clone(), t2: center.clone(), p1: camera.position.clone(), p2: center.clone().addScaledVector(dir, d) };
  for (const id of ['vFront', 'vBack', 'vHead', 'vHand', 'vFoot']) { $(id).classList.remove('on'); $(id).setAttribute('aria-pressed', false); }
  handSide = null; footSide = null; footCur = null; footFace = 'dorsal'; soleBtn();
}
// 部品のときの向き：その高さの体の厚みの中で、後ろ寄り（後ろ 3割より後ろ）なら後ろから、ほかは前から。
// 左右に離れた部品は、少しその側から
function partDir(c) {
  const side = THREE.MathUtils.clamp(c.x / 300, -0.6, 0.6);
  const b = bodyZ[THREE.MathUtils.clamp(Math.floor(c.y / 20), 0, bodyZ.length - 1)];
  const back = b && b[1] > b[0] && c.z < b[0] + (b[1] - b[0]) * 0.3;
  return new THREE.Vector3(side, 0, back ? -1 : 1);
}
let bodyZ = []; // 高さ 2cm ごとの、皮膚の前後の端 [後ろ, 前]（mm）
const visRay = new THREE.Raycaster();
// 部品の向き（v0.17.0）：前・後ろ・外側・内側・下・上の6つの向きから、部品の表面に 20 点（面積に比例）を取り、
// 各点からその向きへ出した光線が、ほかの部品と自分の別の所を何枚くぐるかを数える。
// 点の重みは「向きに対する面の向き |n·d|」÷「1＋くぐる部品の数」。隠れていない点ほど大きく、深い筋でも覆う部品の少ない向きが選ばれる。
// 光線の前に、その向きで取りうる上限（すべて見えたとき）を出し、今の最良の 1.1 倍に届かない向きは数えない。
// 同じくらい（1.1 倍以内）なら 前→後ろ→外側→内側→下→上 の順を選ぶ。0.35 秒を超えたら、そこまでの最良にする（iPhone で待たせないように）。光線は 40cm まで
function bestDir(meshes, c, budgetMs = 350) {
  const t0 = performance.now();
  const FAR = 400; // 光線は 40cm まで（体の厚みより長い）。それより遠い部品は数えない
  // 隠すかもしれない部品だけを先に選ぶ（自分も入れる：自分の裏側の点は、自分の表側に隠れる）
  let R = 0; for (const m of meshes) { const bs = m.geometry.boundingSphere; R = Math.max(R, bs.center.distanceTo(c) + bs.radius); }
  const occ = pickables().filter((m) => { const bs = m.geometry.boundingSphere; return bs.center.distanceTo(c) <= R + FAR + bs.radius; });
  const ray = visRay; ray.far = FAR;
  const s = THREE.MathUtils.clamp(c.x / 300, -0.6, 0.6), sx = Math.sign(c.x) || 1;
  const cands = [[s, 0, 1], [s, 0, -1], [sx, 0, 0.25], [-sx, 0, 0.25], [0, -1, 0.35], [0, 1, 0.35]].map((v) => new THREE.Vector3(...v).normalize());
  let A = 0;
  const a = new THREE.Vector3(), b = new THREE.Vector3(), q = new THREE.Vector3(), n = new THREE.Vector3();
  const area = (m, t, ix, p) => { a.fromBufferAttribute(p, ix[t]); b.fromBufferAttribute(p, ix[t + 1]); q.fromBufferAttribute(p, ix[t + 2]); b.sub(a); q.sub(a); return n.crossVectors(b, q).length() / 2; };
  for (const m of meshes) { const p = m.geometry.attributes.position, ix = m.geometry.index.array; for (let t = 0; t < ix.length; t += 3) A += area(m, t, ix, p); }
  const N = 20, step = A / N, pts = []; let acc = 0, nxt = step / 2;
  for (const m of meshes) {
    const p = m.geometry.attributes.position, ix = m.geometry.index.array;
    for (let t = 0; t < ix.length && pts.length < N; t += 3) {
      acc += area(m, t, ix, p);
      if (acc >= nxt) {
        nxt += step;
        const nn = n.clone().normalize();
        a.fromBufferAttribute(p, ix[t]); b.fromBufferAttribute(p, ix[t + 1]); q.fromBufferAttribute(p, ix[t + 2]);
        pts.push([a.clone().add(b).add(q).divideScalar(3), nn]);
      }
    }
  }
  let best = cands[0], bestS = -1;
  for (const d of cands) {
    if (bestS >= 0 && performance.now() - t0 > budgetMs) break;
    let ub = 0; for (const [, nn] of pts) { const f = Math.abs(nn.dot(d)); if (f >= 0.2) ub += f; }
    if (ub <= bestS * 1.1) continue;
    let sc = 0;
    for (const [p, nn] of pts) {
      const f = Math.abs(nn.dot(d)); if (f < 0.2) continue;
      ray.set(p.clone().addScaledVector(d, 1.0), d);
      const hits = ray.intersectObjects(occ, false);
      let k = 0; if (hits.length) { const seen = new Set(); for (const h of hits) seen.add(h.object); k = seen.size; }
      sc += f / (1 + k);
    }
    if (sc > bestS * 1.1) { bestS = sc; best = d; }
  }
  return best;
}

async function chooseFound(item) {
  if (typeof item === 'string') { await loadSearch(); item = sItems.find((x) => x.n === item); if (!item) return; }
  closeSearch();
  const L = item.l, li = LAYERS.indexOf(L);
  $('rname').classList.remove('long');
  $('rname').textContent = item.n;
  showYomi(item.n);
  if (!metas[L]) { $('rdetail').textContent = `${LAYER_JA[li]}の層を読み込んでいます…`; showLayer(li); await ready[L]; }
  await loadSearch();
  showLayer(li); // 層を切り替え、前の強調を外す
  if (hlMesh) { hlMesh.parent.remove(hlMesh); hlMesh = null; }
  const box = new THREE.Box3();
  let dir;
  if (L === 'skin') {
    // 皮膚：区分の番号が合う頂点を2つ以上持つ三角形を強調する
    const pos = skinGeo.attributes.position, nor = skinGeo.attributes.normal, idx = skinGeo.index.array;
    const inR = (v) => skinReg.main[v] === item.r || skinReg.four[v] === item.r;
    const tri = [];
    for (let t = 0; t < idx.length; t += 3) {
      const a = idx[t], b = idx[t + 1], c = idx[t + 2];
      if (inR(a) + inR(b) + inR(c) >= 2) tri.push(a, b, c);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', pos); g.setAttribute('normal', nor);
    g.setIndex(tri);
    addFound(g);
    const sum = new THREE.Vector3(), v = new THREE.Vector3();
    for (let i = 0; i < pos.count; i++) if (inR(i)) { box.expandByPoint(v.fromBufferAttribute(pos, i)); sum.add(v.fromBufferAttribute(nor, i)); }
    const c = box.getCenter(new THREE.Vector3());
    // 法線の平均がはっきり1つの向きなら、その向きから見る（足底部なら下から、殿部なら後ろから）。
    // 太もものように一周する区分は平均が小さくなるので、部品と同じ決め方にする
    dir = sum.length() / Math.max(1, item.c) > 0.35 ? sum.normalize() : partDir(c);
    const lines = ['皮膚の部位区分（黄色の範囲。範囲はこのアプリの判定による目安）'];
    if (/季肋部|心窩部|臍部|側腹部|下腹部|鼠径部（腸骨部）/.test(item.n) && !/^[左右][上下]腹部$/.test(item.n)) lines.push('腹部9区分（鎖骨中線と、肋骨下縁・腸骨稜結節を結ぶ線で分ける）');
    if (/^[左右][上下]腹部$/.test(item.n)) lines.push('腹部4区分（臍を通る縦と横の線で分ける）');
    $('rdetail').innerHTML = lines.join('<br>');
  } else {
    const meshes = item.p.map((pi) => groups[L].children[pi]);
    for (const m of meshes) { addFound(m.geometry); m.geometry.computeBoundingBox(); box.union(m.geometry.boundingBox); }
    dir = bestDir(meshes, box.getCenter(new THREE.Vector3()));
    const lines = [`${LAYER_JA[li]}の層の部品（黄色）。ほかの部品の陰になったところは、薄い黄色で透けて見えます`];
    if (item.note) lines.push(item.note);
    $('rdetail').innerHTML = lines.join('<br>');
  }
  if (markText) $('rdetail').innerHTML += `<br>点・線の結果（残しています）：${markText}`;
  const size = box.getSize(new THREE.Vector3());
  flyTo(box.getCenter(new THREE.Vector3()), dir, Math.max(size.x, size.y, size.z));
}

// 検索の画面
const KIND = { skin: '皮膚の区分', muscle: '筋', bone: '骨', organ: '臓器' };
function openSearch() {
  $('search').hidden = false;
  $('sBtn').setAttribute('aria-expanded', true);
  $('sq').focus();
  loadSearch().then(renderList).catch((e) => ($('sList').textContent = '検索の準備に失敗しました：' + e.message));
}
function closeSearch() {
  $('search').hidden = true;
  $('sBtn').setAttribute('aria-expanded', false);
  $('sq').blur();
}
function renderList() {
  const ul = $('sList');
  const q = $('sq').value;
  if (!sIndex) { ul.innerHTML = '<li class="msg">準備中…</li>'; return; }
  if (!q.trim()) { ul.innerHTML = '<li class="msg">例：腓骨・ひこつ・右下腹部・左季肋部・大腿直筋。空白で区切ると、両方を含むものだけ出ます（例：示指 左）</li>'; return; }
  const res = search(sIndex, q, 60);
  if (!res.length) { ul.innerHTML = '<li class="msg">見つかりません。漢字の一部や、読みの一部でも探せます</li>'; return; }
  ul.innerHTML = '';
  for (const it of res) {
    const li = document.createElement('li');
    const b = document.createElement('button');
    b.type = 'button';
    b.innerHTML = `<span class="sn"></span><span class="sk">${KIND[it.l]}</span><span class="sy"></span>`;
    b.querySelector('.sn').textContent = it.n;
    b.querySelector('.sy').textContent = it.y;
    b.onclick = () => chooseFound(it);
    li.appendChild(b); ul.appendChild(li);
  }
}
$('sBtn').onclick = () => ($('search').hidden ? openSearch() : closeSearch());
$('sClose').onclick = closeSearch;
$('sq').addEventListener('input', renderList);
$('sq').addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closeSearch();
  if (e.key === 'Enter' && !e.isComposing) { const first = sIndex && search(sIndex, $('sq').value, 1)[0]; if (first) chooseFound(first); }
});
// 高さごとの体の前後の端。部品を前から見るか後ろから見るかの境に使う
ready.skin.then(() => {
  const pos = skinGeo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const k = Math.max(0, Math.floor(pos.getY(i) / 20)), z = pos.getZ(i);
    const b = bodyZ[k] || (bodyZ[k] = [Infinity, -Infinity]);
    if (z < b[0]) b[0] = z; if (z > b[1]) b[1] = z;
  }
});

function resize() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
// 結果の欄：高さは決めてあり、長い結果は欄の中でスクロールする。新しい結果が出たら先頭に戻し、続きがあるときは「続きがあります」を出す
{
  const box = $('result'), more = $('rmore');
  const upd = () => { more.hidden = box.scrollTop + box.clientHeight >= box.scrollHeight - 2; };
  new MutationObserver(() => { box.scrollTop = 0; more.hidden = true; upd(); }).observe(box, { childList: true, subtree: true, characterData: true });
  box.addEventListener('scroll', upd, { passive: true });
  window.addEventListener('resize', upd);
}
window.addEventListener('resize', resize);
resize();
view();
renderer.setAnimationLoop(() => { stepFly(); controls.update(); renderer.render(scene, camera); });

(async () => {
  try {
    const lm = await (await fetch(`data/landmarks.json?v=${VERSION}`)).json();
    ix = buildIndex(lm);
    setBp3d(await (await fetch(`data/yomi_bp3d.json?v=${VERSION}`)).json());
    await loadLayer('skin', (r) => ($('prog').textContent = Math.round(r * 100) + '%'));
    timing.skin = performance.now() - T0;
    $('loading').hidden = true;
    showLayer(0, true);
    setMode('tap');
    for (const l of ['muscle', 'bone', 'organ']) {
      await loadLayer(l);
      if (LAYERS[layer] === l || (l === 'bone' && layer > 0)) showLayer(layer, true);
    }
    timing.all = performance.now() - T0;
    showQuality();
    loadSearch().catch(() => {});
  } catch (err) {
    $('loading').textContent = '読み込みに失敗しました：' + err.message;
  }
})();
