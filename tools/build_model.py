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
        # 同じ広さの概念が並んだときは、日本語名のあるもの → 番号の順で選ぶ（実行のたびに名前が変わらないように。v0.12.0）
        cid = min(ISA[fid], key=lambda c: (CCOUNT[c], c not in JA, c))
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


# ---- 足趾のあいだに切れ込みを入れる（v0.12.0、依頼者「指が、分かれてればそれで良い」） ----
# 元データの皮膚は、足趾が分かれていない（手袋のミトンのような）形。足趾ごとに、骨の軸
# （基節骨の根もと → 関節 → 末節骨の先）を芯にする。
# 皮膚の点を、いちばん近い足趾の軸を芯にした「横・縦」に分け、となりの足趾との境目に近い点ほど
# ① 横は境目から TOE_GAP だけ離し、② 縦は芯の高さへ寄せる（境目でいっぱいに）。外側の縁（となりが無い側）と、
# 足趾の真上・真下の点は動かさないので、背側・底側のふくらみは元のまま、足趾のあいだに V 字の切れ込みができる。
# 水かき（趾間）の位置に合わせ、基節骨の長さの 5% から 45% のあいだで、効き目を 0 から 1 へなめらかに上げる。
TOES = ['母趾', '第2趾', '第3趾', '第4趾', '第5趾（小趾）']
TOE_GAP = 2.6  # mm。となりの足趾とのすき間の半分


def foot_axis(v):
    c = v.mean(axis=0)
    u, sv_, vt = np.linalg.svd(v - c, full_matrices=False)
    ax = vt[0]
    t = (v - c) @ ax
    a, b = c + ax * t.min(), c + ax * t.max()
    return (a, b) if a[2] < b[2] else (b, a)  # 後ろ（近位）→ 前（遠位）


def poly_closest(p, P):
    """点 p（n×3）に、折れ線 P のいちばん近い点 q・根もとからの長さ s・向き u を返す。"""
    best = np.full(len(p), np.inf)
    q = np.zeros_like(p); s = np.zeros(len(p)); u = np.zeros_like(p)
    acc = 0.0
    for i in range(len(P) - 1):
        a, b = P[i], P[i + 1]
        ab = b - a; L = np.linalg.norm(ab)
        t = np.clip(((p - a) @ ab) / (L * L), 0, 1)
        qq = a + t[:, None] * ab
        d = np.linalg.norm(p - qq, axis=1)
        m = d < best
        best[m] = d[m]; q[m] = qq[m]; s[m] = acc + t[m] * L; u[m] = ab / L
        acc += L
    return q, s, u, best


TOE_AX = {}
for side in ('右', '左'):
    lines = []
    for k, toe in enumerate(TOES):
        names = [toe + '基節骨'] + ([] if k == 0 else [toe + '中節骨']) + [toe + '末節骨']
        fids = [JA2FID.get(side + n) for n in names]
        if None in fids:
            print('toe: 見つからない', side, toe, fids)
            lines = None
            break
        ends = [foot_axis(load_obj(fid)[0]) for fid in fids]
        P = [ends[0][0]] + [(ends[i][1] + ends[i + 1][0]) / 2 for i in range(len(ends) - 1)] + [ends[-1][1]]
        lines.append((np.array(P), float(np.linalg.norm(ends[0][1] - ends[0][0]))))
    if lines:
        TOE_AX[side] = lines


def separate_toes(v, f, smooth_iter=3):
    out = v.copy()
    UPW = np.array([0.0, 1.0, 0.0])
    for side, lines in TOE_AX.items():
        res = [poly_closest(v, P) for P, _ in lines]
        D = np.stack([r[3] for r in res], axis=1)
        cand = np.where(D.min(axis=1) < 20)[0]
        nearest = D[cand].argmin(axis=1)
        moved = 0
        for i, (P, lprox) in enumerate(lines):
            m = cand[nearest == i]
            if not len(m):
                continue
            p = v[m]; q, s, u = res[i][0][m], res[i][1][m], res[i][2][m]
            up = UPW - (u @ UPW)[:, None] * u
            up /= np.linalg.norm(up, axis=1, keepdims=True)
            L = np.cross(u, up)
            o = p - q
            al = (o * u).sum(1); lat = (o * L).sum(1); ver = (o * up).sum(1)
            Hpos = np.full(len(m), np.inf); Hneg = np.full(len(m), np.inf)  # となりの足趾の軸までの距離の半分
            for j in (i - 1, i + 1):
                if 0 <= j < len(lines):
                    qj = poly_closest(q, lines[j][0])[0]
                    dv = qj - q
                    hh = np.linalg.norm(dv, axis=1) / 2
                    pos = (dv * L).sum(1) >= 0
                    Hpos[pos] = np.minimum(Hpos[pos], hh[pos]); Hneg[~pos] = np.minimum(Hneg[~pos], hh[~pos])
            H = np.where(lat >= 0, Hpos, Hneg)
            c = np.abs(lat) / H  # となりとの境目に近いほど 1（外側の縁は 0）
            g = np.clip((c - 0.3) / 0.45, 0, 1); g = g * g * (3 - 2 * g)
            x = np.clip((s - 0.05 * lprox) / (0.4 * lprox), 0, 1)
            w = x * x * (3 - 2 * x)  # 水かきのあたりから先で効かせる
            lat2 = np.sign(lat) * np.minimum(np.abs(lat), np.maximum(H - TOE_GAP, 2.5))  # 横は、境目からすき間のぶん離す
            ver2 = ver * (1 - 1.0 * g)  # 境目に近い点は、足趾の芯の高さまで下げる・上げる（切れ込みの深さ）
            lat3 = lat + w * (lat2 - lat); ver3 = ver + w * (ver2 - ver)
            out[m] = q + u * al[:, None] + L * lat3[:, None] + up * ver3[:, None]
            k = np.where((np.abs(lat3 - lat) + np.abs(ver3 - ver)) > 0.05, 0.0, 1.0)
            moved += int((k < 0.999).sum())
        print('toe', side, '動かした皮膚の点', moved)
    # 動かした量を、となりの点との平均でならす（境目で隣の点が別の足趾へ分かれるときの、とげ・ひだを減らす）。
    # 動かさない点（足趾から離れた点）は 0 のまま固定する
    import scipy.sparse as sp
    disp = out - v
    region = np.zeros(len(v), bool)
    for side, lines in TOE_AX.items():
        D = np.stack([poly_closest(v, P)[3] for P, _ in lines], axis=1)
        region |= D.min(axis=1) < 22
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    A = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(len(v), len(v))).tocsr()
    A = ((A + A.T) > 0).astype(np.float64)
    deg = np.asarray(A.sum(axis=1)).ravel()
    deg[deg == 0] = 1
    for _ in range(smooth_iter):
        avg = (A @ disp) / deg[:, None]
        disp = np.where(region[:, None], 0.5 * disp + 0.5 * avg, 0.0)
    return v + disp

# 皮膚
v, f = simplify(separate_toes(straighten_soft(sv), sf), sf, int(70000 * SCALE))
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
