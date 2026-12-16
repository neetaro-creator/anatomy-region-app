"""BodyParts3D 4.0 の OBJ から、スマホ向けのモデル（層ごとの .bin と .json）を作る。

使い方（Git Bash）:
    python -X utf8 tools/build_model.py <BodyParts3D を展開したフォルダ> [倍率=2] [書き出す先=data/]

<フォルダ> には次を置いておく（https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html）:
    isa/isa_BP3D_4.0_obj_99/*.obj   （isa_BP3D_4.0_obj_99.zip を展開）
    isa_element_parts.txt, partof_element_parts.txt
    isa_parts_list.txt, partof_parts_list.txt   （日本語名つき）

出力: data/skin.bin|json, data/muscle.*, data/organ.*, data/bone.*, data/landmarks.json
座標: three.js の Y 上・Z 前（BodyParts3D の X=左, Y=後, Z=上 を (X, Z, -Y) に変換し、足の裏を y=0、体の中心を x=z=0 にする）。単位は mm。

元データ: BodyParts3D, (c) The Database Center for Life Science licensed under CC Attribution 4.0 International.
このスクリプトは元データを減らし（簡略化し）、まとめ直す。改変の内容は ATTRIBUTION.md に書く。
"""
import json, os, re, sys
from collections import defaultdict
import numpy as np
import fast_simplification

SRC = sys.argv[1]
# 2つ目の引数: 面数の倍率（既定 2＝今の公開版の高精細、約95万面。2026-12-16 に依頼者が高精細を基本と決めた）
# 3つ目の引数: 書き出す先（既定はこのリポジトリの data/）
# 判定に使う目印（landmarks.json）は、倍率に関係なく、v0.1.0 からの細かさ（倍率 1）の骨から作る（判定を変えないため）
SCALE = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
OUT = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data')
OBJDIR = os.path.join(SRC, 'isa', 'isa_BP3D_4.0_obj_99')


def read_tsv(name):
    with open(os.path.join(SRC, name), encoding='utf-8') as f:
        return [l.rstrip('\n').split('\t') for l in f][1:]


# ---- 名前（日本語） ----
JA = {}
for fn in ('isa_parts_list.txt', 'partof_parts_list.txt'):
    for r in read_tsv(fn):
        cid, en, kanji, kana = r[0], r[2], r[3], r[4]
        if kanji and kanji != en and not re.match(r'^[A-Za-z0-9 ,()\-]+$', kanji):
            JA[cid] = (kanji.split(';')[0], kana.split(';')[0])

ISA = defaultdict(set)
CNAME, CCOUNT = {}, defaultdict(int)
for c, n, f in read_tsv('isa_element_parts.txt'):
    ISA[f].add(c)
    CNAME[c] = n
    CCOUNT[c] += 1
PARTOF = defaultdict(set)
for c, n, f in read_tsv('partof_element_parts.txt'):
    PARTOF[f].add(c)


def header(fid):
    h = {}
    with open(os.path.join(OBJDIR, fid + '.obj'), encoding='utf-8', errors='replace') as fh:
        for line in fh:
            if not line.startswith('#'):
                break
            m = re.match(r'# (.+?) : (.*)', line.strip())
            if m:
                h[m.group(1)] = m.group(2)
    return h


def load_obj(fid):
    vs, fs = [], []
    with open(os.path.join(OBJDIR, fid + '.obj'), encoding='utf-8', errors='replace') as fh:
        for line in fh:
            if line.startswith('v '):
                vs.append(line.split()[1:4])
            elif line.startswith('f '):
                fs.append([int(p.split('/')[0]) - 1 for p in line.split()[1:4]])
    v = np.asarray(vs, dtype=np.float64)
    f = np.asarray(fs, dtype=np.int64)
    # BodyParts3D (X 左+, Y 後+, Z 上+) -> three (x, y=Z, z=-Y)
    return np.stack([v[:, 0], v[:, 2], -v[:, 1]], axis=1), f


def weld(v, f):
    """同じ位置の頂点をまとめる（簡略化の前に必要）。"""
    key = np.round(v * 100).astype(np.int64)
    uniq, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    nv = v[first]
    nf = inv.reshape(-1)[f]
    ok = (nf[:, 0] != nf[:, 1]) & (nf[:, 1] != nf[:, 2]) & (nf[:, 0] != nf[:, 2])
    return nv, nf[ok]


def simplify(v, f, target):
    v, f = weld(v, f)
    if len(f) <= target:
        return v, f
    red = 1.0 - target / len(f)
    nv, nf = fast_simplification.simplify(v.astype(np.float32), f.astype(np.int32), target_reduction=red)
    return np.asarray(nv, dtype=np.float64), np.asarray(nf, dtype=np.int64)


ALL = sorted(fn[:-4] for fn in os.listdir(OBJDIR) if fn.endswith('.obj'))
HDR = {fid: header(fid) for fid in ALL}

# 体全体の基準（皮膚 FJ2810）
SKIN_ID = 'FJ2810'
sv, sf = load_obj(SKIN_ID)
OFF = np.array([(sv[:, 0].min() + sv[:, 0].max()) / 2, sv[:, 1].min(), (sv[:, 2].min() + sv[:, 2].max()) / 2])
print('offset', OFF, 'height', sv[:, 1].max() - sv[:, 1].min())


EN2JA = {}
for fn in ('isa_parts_list.txt', 'partof_parts_list.txt'):
    for r in read_tsv(fn):
        if r[0] in JA:
            EN2JA[r[2].lower()] = JA[r[0]][0]
ORD = {w: i + 1 for i, w in enumerate('first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth'.split())}
FINGER = {'thumb': '母指', 'index finger': '示指', 'middle finger': '中指', 'ring finger': '環指', 'little finger': '小指',
          'big toe': '母趾', 'second toe': '第2趾', 'third toe': '第3趾', 'fourth toe': '第4趾', 'little toe': '第5趾（小趾）'}
PHAL = {'proximal': '基節骨', 'middle': '中節骨', 'distal': '末節骨'}
EXTRA = {
    'abductor digiti minimi of foot': '小趾外転筋', 'abductor digiti minimi of hand': '小指外転筋',
    'flexor digiti minimi brevis of foot': '短小趾屈筋', 'flexor digiti minimi brevis of hand': '短小指屈筋',
    'iliocostalis thoracis': '胸腸肋筋', 'infraspinatus muscle': '棘下筋', 'interspinalis thoracis': '胸棘間筋',
    'lateral lumbar intertransversarius': '腰外側横突間筋', 'medial lumbar intertransversarius': '腰内側横突間筋',
    'lateral nasal cartilage': '外側鼻軟骨', 'major alar cartilage': '大鼻翼軟骨', 'sesamoid bone of foot': '足の種子骨', 'longus colli': '頸長筋', 'trapezius': '僧帽筋', 'deltoid': '三角筋', 'pectoralis major': '大胸筋',
}


def ja_rule(base):
    if base in EN2JA and not re.search(r' (part|head) of ', base):
        return EN2JA[base]
    if base in EXTRA:
        return EXTRA[base]
    m = re.match(r'(\w+) (rib|thoracic vertebra|cervical vertebra|lumbar vertebra|metacarpal bone|metatarsal bone)$', base)
    if m and m.group(1) in ORD:
        return '第%d%s' % (ORD[m.group(1)], {'rib': '肋骨', 'thoracic vertebra': '胸椎', 'cervical vertebra': '頸椎',
                                            'lumbar vertebra': '腰椎', 'metacarpal bone': '中手骨', 'metatarsal bone': '中足骨'}[m.group(2)])
    m = re.match(r'(proximal|middle|distal) phalanx of (.+)$', base)
    if m and m.group(2) in FINGER:
        return FINGER[m.group(2)] + PHAL[m.group(1)]
    m = re.match(r'(\w+) (lumbrical|plantar interosseous) of foot$', base)
    if m and m.group(1) in ORD:
        return '足の第%d%s' % (ORD[m.group(1)], {'lumbrical': '虫様筋', 'plantar interosseous': '底側骨間筋'}[m.group(2)])
    m = re.match(r'(clavicular|acromial|spinal|sternocostal|abdominal|transverse|ascending|descending|long|short|lateral|medial|humeral|ulnar|radial|oblique|superficial|deep|inferior oblique|superior oblique|vertical intermediate) (part|head) of (.+)$', base)
    if m:
        PART = {'clavicular part': '鎖骨部', 'acromial part': '肩峰部', 'spinal part': '肩甲棘部', 'sternocostal part': '胸肋部',
                'abdominal part': '腹部', 'transverse part': '横部', 'ascending part': '上行部', 'descending part': '下行部',
                'long head': '長頭', 'short head': '短頭', 'lateral head': '外側頭', 'medial head': '内側頭', 'humeral head': '上腕頭',
                'ulnar head': '尺骨頭', 'radial head': '橈骨頭', 'oblique head': '斜頭', 'transverse head': '横頭',
                'superficial head': '浅頭', 'deep head': '深頭', 'inferior oblique part': '下斜部', 'superior oblique part': '上斜部',
                'vertical intermediate part': '垂直部'}
        j = ja_rule(m.group(3))
        k = m.group(1) + ' ' + m.group(2)
        if j and k in PART:
            return j + 'の' + PART[k]
        if base in EN2JA:
            return EN2JA[base]
    m = re.match(r'intervertebral disk of (.+)$', base)
    if m:
        j = ja_rule(m.group(1))
        return j + 'の椎間円板' if j else None
    if base == 'axis':
        return '軸椎'
    return None


def name_of(fid):
    h = HDR[fid]
    cid = h.get('Concept ID', '')
    en = h.get('English name', '')
    if not cid and ISA[fid]:  # 見出しが空のファイルは、いちばん狭い概念の名前を使う
        cid = min(ISA[fid], key=lambda c: CCOUNT[c])
        en = CNAME[cid]
        en = en[:1].upper() + en[1:]
    ja, kana = JA.get(cid, (None, None))
    if not ja or re.search(r' (part|head) of ', en.lower()):
        low = en.lower()
        side = ''
        m = re.match(r'^(left|right) (.+)$', low)
        if m:
            side, low = m.group(1), m.group(2)
        m = re.match(r'^(.+) of (left|right) (.+)$', low)
        if m:
            side, low = m.group(2), m.group(1) + ' of ' + m.group(3)
        j = ja_rule(low)
        if j:
            ja = ({'left': '左', 'right': '右'}.get(side, '')) + j
            kana = ''
    if ja:
        ja = re.sub(r'\[.*?\]', '', ja.split('|')[0])
    if fid in SIDE_FIX:
        en, ja, kana = swap_side(en), swap_side(ja or ''), swap_side(kana or '')
    return cid, en, ja, kana


# 元データで左右の名前が逆になっている部品（v0.9.0 の見返しで、部品の位置と名前の左右を全部比べて見つけた）。
# 本人の右（x が負）にあるのに Left、左にあるのに Right と名付けられている。名前の左右だけを入れ替える
SIDE_FIX = {'FJ1469', 'FJ1469M',  # 短母指屈筋（Left flexor pollicis brevis が右手に、Right が左手にある）
            'FJ2742', 'FJ2754'}   # 中咽頭収縮筋（Right が左側に、Left が右側にある）


def swap_side(t):
    tr = {'Left': 'Right', 'Right': 'Left', 'left': 'right', 'right': 'left', '左': '右', '右': '左', 'ひだり': 'みぎ', 'みぎ': 'ひだり'}
    return re.sub('Left|Right|left|right|左|右|ひだり|みぎ', lambda m: tr[m.group(0)], t)


# ---- 層の振り分け ----
STERNUM = re.compile(r'manubrium|body of sternum|xiphoid', re.I)
bones = [f for f in ALL if 'FMA5018' in ISA[f] or 'FMA55107' in ISA[f] or STERNUM.search(HDR[f].get('English name', ''))]
bones = [f for f in bones if 'FMA12516' not in ISA[f]]  # 歯は骨格層から外す（小さく多い）
# 筋: 「muscle organ」に加え、筋の部分（〜頭・〜部。三角筋・大胸筋・大腿四頭筋など）も入れる。心臓の乳頭筋・腸の結腸ひもは除く
CN = defaultdict(set)
for c, n, f in read_tsv('isa_element_parts.txt'):
    CN[f].add(n)
muscles = [f for f in ALL if any(re.search(r'\bmuscle\b', n) for n in CN[f])
           and not any(re.search(r'artery|vein|nerve|smooth muscle|tendon|papillary|heart|taenia|intestin|colon', n) for n in CN[f])]
muscles += [f for f in ALL if re.match(r'(Ascending|Descending) part of (left|right) trapezius$', HDR[f].get('English name', '')) and f not in muscles]

ORGANS = [  # (FMA, 日本語名, 色)
    ('FMA50801', '脳', '#d9a6a6'),
    ('FMA7088', '心臓', '#b8322e'),
    ('FMA7309', '右肺', '#e3a3a0'),
    ('FMA7310', '左肺', '#e3a3a0'),
    ('FMA7394', '気管', '#cfd6d8'),
    ('FMA7131', '食道', '#c98a6e'),
    ('FMA7197', '肝臓', '#8c3b2a'),
    ('FMA7202', '胆嚢', '#5f8a3a'),
    ('FMA7148', '胃', '#d68b74'),
    ('FMA7196', '脾臓', '#7b2f4a'),
    ('FMA7198', '膵臓', '#e0b26a'),
    ('FMA7206', '十二指腸', '#d9967a'),
    ('FMA7200', '小腸', '#e6a088'),
    ('FMA7201', '大腸', '#c9906a'),
    ('FMA7204', '右腎臓', '#9c4a3a'),
    ('FMA7205', '左腎臓', '#9c4a3a'),
    ('FMA15900', '膀胱', '#d8b48a'),
]
CARDIO = 'FMA7161'
organ_files = {}
used = set()
for fma, ja, col in ORGANS:
    fs = [f for f in ALL if fma in PARTOF[f] and f not in used]
    if fma != 'FMA7088':
        fs = [f for f in fs if CARDIO not in PARTOF[f]]  # 血管を除く（心臓だけは血管系の一部なので残す）
    if fma == 'FMA7197':  # 肝臓は part-of 側に実質が無いので、肝静脈区域（実質）と尾状葉を名前で選ぶ
        fs = [f for f in ALL if re.match(r'(Hepatovenous segment|Caudate lobe of liver)', HDR[f].get('English name', ''))]
    if fma == 'FMA7196':
        fs = [f for f in ALL if HDR[f].get('Concept ID') == 'FMA7196']
    if fma in ('FMA7309', 'FMA7310'):
        fs = [f for f in ALL if fma in PARTOF[f]]  # 肺の実質の形は無い。気管支樹と肺血管の外形（凸包）で近似する
    used.update(fs)
    organ_files[fma] = fs
    print('organ', ja, len(fs))


def write_layer(layer, parts):
    """parts: [(meta dict, v, f)]  -> data/<layer>.bin（Int16 位置 + Uint16/Uint32 索引）"""
    pos_chunks, idx_chunks, meta = [], [], []
    voff = ioff = 0
    for m, v, f in parts:
        q = np.round(v - OFF).astype(np.int32)
        assert np.abs(q).max() < 32767
        pos_chunks.append(q.astype(np.int16).reshape(-1))
        idx_chunks.append(f.astype(np.uint32).reshape(-1))
        m.update(v0=voff, vn=len(v), i0=ioff, in_=int(f.size))
        meta.append(m)
        voff += len(v)
        ioff += f.size
    pos = np.concatenate(pos_chunks)
    idx = np.concatenate(idx_chunks)
    big = any(m['vn'] > 65535 for m in meta)
    idx = idx.astype(np.uint32 if big else np.uint16)
    with open(os.path.join(OUT, layer + '.bin'), 'wb') as fh:
        fh.write(pos.tobytes())
        if pos.nbytes % 4:
            fh.write(b'\0' * (4 - pos.nbytes % 4))
        fh.write(idx.tobytes())
    padded = pos.nbytes + (4 - pos.nbytes % 4) % 4
    for m in meta:
        m['in'] = m.pop('in_')
    with open(os.path.join(OUT, layer + '.json'), 'w', encoding='utf-8') as fh:
        json.dump({'layer': layer, 'posBytes': pos.nbytes, 'idxOffset': padded, 'idx32': big,
                   'tris': int(idx.size // 3), 'parts': meta}, fh, ensure_ascii=False, separators=(',', ':'))
    print(layer, 'parts', len(meta), 'tris', idx.size // 3, 'bytes', padded + idx.nbytes)


os.makedirs(OUT, exist_ok=True)


# ---- 手の指を伸ばす（v0.8.0、依頼者「手は曲げてないほうがいい」） ----
# 元データの指は、MP・PIP・DIP（母指は MP・IP）で 10〜25° ほど曲がっている。
# 各指の骨を、関節を中心に回して、中手骨の向きにそろえる（まっすぐにする）。
# 骨はそれぞれの骨ごとにそのまま動かす。皮膚と筋は、いちばん近い骨を見て、その指の骨の動きをなめらかに混ぜて動かす。
# 判定の目印も、動かしたあとの骨から作るので、皮膚と骨と判定がずれない。
from scipy.spatial import cKDTree

FINGERS = {'母指': ['第1中手骨', '母指基節骨', '母指末節骨'],
           '示指': ['第2中手骨', '示指基節骨', '示指中節骨', '示指末節骨'],
           '中指': ['第3中手骨', '中指基節骨', '中指中節骨', '中指末節骨'],
           '環指': ['第4中手骨', '環指基節骨', '環指中節骨', '環指末節骨'],
           '小指': ['第5中手骨', '小指基節骨', '小指中節骨', '小指末節骨']}
BONE_JA = {fid: (name_of(fid)[2] or '') for fid in bones}
JA2FID = {ja: fid for fid, ja in BONE_JA.items() if ja}


def bone_axis(v):
    c = v.mean(axis=0)
    u, sv_, vt = np.linalg.svd(v - c, full_matrices=False)
    ax = vt[0]
    t = (v - c) @ ax
    a, b = c + ax * t.min(), c + ax * t.max()
    return (a, b) if a[1] > b[1] else (b, a)  # 上（近位）→ 下（遠位）。手は下に垂れている


def rot_between(a, b):
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b)
    v = np.cross(a, b); c = a @ b; sn = np.linalg.norm(v)
    if sn < 1e-9:
        return np.eye(3)
    k = v / sn
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    ang = np.arctan2(sn, c)
    return np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * K @ K


HAND_T = {}     # fid -> (R, t)  p' = R p + t
CHAIN_OF = {}   # fid -> その指の骨の fid の並び（中手骨から）
SEG = {}        # fid -> (近位端, 遠位端)  元の位置
for side in ('右', '左'):
    for finger, names in FINGERS.items():
        fids = [JA2FID.get(side + n) for n in names]
        if None in fids:
            print('hand: 見つからない', side, finger, fids)
            continue
        ends = [bone_axis(load_obj(fid)[0]) for fid in fids]
        R, t = np.eye(3), np.zeros(3)
        HAND_T[fids[0]] = (R, t)
        angles = []
        for i in range(1, len(fids)):
            J = (ends[i - 1][1] + ends[i][0]) / 2
            dp = R @ (ends[i - 1][1] - ends[i - 1][0])
            dc = R @ (ends[i][1] - ends[i][0])
            Jn = R @ J + t
            Ri = rot_between(dc, dp)
            angles.append(round(float(np.degrees(np.arccos(np.clip(dc @ dp / np.linalg.norm(dc) / np.linalg.norm(dp), -1, 1))))))
            R, t = Ri @ R, Ri @ (t - Jn) + Jn
            HAND_T[fids[i]] = (R, t)
        for fid, e in zip(fids, ends):
            CHAIN_OF[fid] = fids
            SEG[fid] = e
        print('hand', side, finger, '伸ばした角度', angles)

# いちばん近い骨を探すための点（全部の骨の頂点を間引いたもの）
_pts, _lab = [], []
for fid in bones:
    bv = load_obj(fid)[0]
    step = max(1, len(bv) // 400)
    _pts.append(bv[::step]); _lab += [fid] * len(bv[::step])
_TREE = cKDTree(np.concatenate(_pts))
_LAB = np.array(_lab)


def seg_dist(p, a, b):
    ab = b - a
    t = np.clip(((p - a) @ ab) / (ab @ ab), 0, 1)
    return np.linalg.norm(p - (a + t[:, None] * ab), axis=1)


def straighten_soft(v, sigma=4.0):
    """皮膚・筋の頂点を、近い指の骨の動きに合わせて動かす。"""
    dist, ii = _TREE.query(v)
    near = _LAB[ii]
    out = v.copy()
    for fid in set(near) & set(CHAIN_OF):
        m = (near == fid) & (dist < 25)  # 手の骨から 25mm より遠い点（そばの太ももなど）は動かさない
        p = v[m]
        chain = CHAIN_OF[fid]
        d = np.stack([seg_dist(p, *SEG[c]) for c in chain], axis=1)
        w = np.exp(-((d - d.min(axis=1, keepdims=True)) / sigma) ** 2)
        w /= w.sum(axis=1, keepdims=True)
        acc = np.zeros_like(p)
        for j, c in enumerate(chain):
            R, t = HAND_T[c]
            acc += w[:, j:j + 1] * (p @ R.T + t)
        out[m] = acc
    return out


def straighten_bone(fid, v):
    if fid in HAND_T:
        R, t = HAND_T[fid]
        return v @ R.T + t
    return v

# 皮膚
v, f = simplify(straighten_soft(sv), sf, int(70000 * SCALE))
write_layer('skin', [({'id': SKIN_ID, 'fma': 'FMA7163', 'en': 'skin', 'ja': '皮膚', 'kana': 'ひふ'}, v, f)])


def per_part(files, total_budget, min_tris, kind):
    raw = []
    for fid in files:
        v, f = load_obj(fid)
        v = straighten_bone(fid, v) if kind == 'bone' else straighten_soft(v)
        raw.append((fid, v, f))
    tot = sum(len(f) for _, _, f in raw)
    out = []
    for fid, v, f in raw:
        tgt = max(min_tris, int(len(f) * total_budget / tot))
        nv, nf = simplify(v, f, tgt)
        cid, en, ja, kana = name_of(fid)
        out.append(({'id': fid, 'fma': cid, 'en': en, 'ja': ja or en, 'kana': kana or ''}, nv, nf))
    return out


bone_parts = per_part(bones, int(140000 * SCALE), int(160 * SCALE), 'bone')
write_layer('bone', bone_parts)
write_layer('muscle', per_part(muscles, int(200000 * SCALE), int(120 * SCALE), 'muscle'))

organ_parts = []
for fma, ja, col in ORGANS:
    vs, fs, n = [], [], 0
    for fid in organ_files[fma]:
        v, f = load_obj(fid)
        vs.append(v)
        fs.append(f + n)
        n += len(v)
    if not vs:
        continue
    v, f = np.concatenate(vs), np.concatenate(fs)
    approx = False
    if fma in ('FMA7309', 'FMA7310'):
        import trimesh
        h = trimesh.Trimesh(v, f, process=False).convex_hull
        v, f = np.asarray(h.vertices), np.asarray(h.faces)
        approx = True
    nv, nf = simplify(v, f, int(SCALE * (9000 if ja in ('脳', '肝臓', '右肺', '左肺', '小腸', '大腸', '心臓') else 3000)))
    organ_parts.append(({'id': fma, 'fma': fma, 'en': '', 'ja': ja, 'kana': '', 'color': col, 'approx': approx}, nv, nf))
write_layer('organ', organ_parts)

# ---- 目印（部位の判定に使う）----
if SCALE != 1:
    bone_parts = per_part(bones, 140000, 160, 'bone')
lm = {'offset': OFF.tolist(), 'bones': []}
for m, v, f in bone_parts:
    p = v - OFF
    c = p.mean(axis=0)
    u, s, vt = np.linalg.svd(p - c, full_matrices=False)
    ax = vt[0]
    t = (p - c) @ ax
    a, b = c + ax * t.min(), c + ax * t.max()
    step = max(1, len(p) // 260)
    samp = np.round(p[::step]).astype(int).tolist()
    lm['bones'].append({'id': m['id'], 'en': m['en'], 'ja': m['ja'],
                        'min': np.round(p.min(0), 1).tolist(), 'max': np.round(p.max(0), 1).tolist(),
                        'ends': [np.round(a, 1).tolist(), np.round(b, 1).tolist()], 'pts': samp})
with open(os.path.join(OUT, 'landmarks.json'), 'w', encoding='utf-8') as fh:
    json.dump(lm, fh, ensure_ascii=False, separators=(',', ':'))
print('landmarks', len(lm['bones']))
