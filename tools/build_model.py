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


def write_layer(layer, parts, pq=1.0):
    """parts: [(meta dict, v, f)]  -> data/<layer>.bin（Int16 位置 + Uint16/Uint32 索引）
    pq: 位置の刻み（mm）。皮膚は足趾・指先が 1mm 刻みでギザギザになるので 0.1mm（v0.13.0。Int16 で ±3.2m まで入る）"""
    pos_chunks, idx_chunks, meta = [], [], []
    voff = ioff = 0
    for m, v, f in parts:
        q = np.round((v - OFF) / pq).astype(np.int32)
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
        json.dump({'layer': layer, **({'pq': pq} if pq != 1 else {}), 'posBytes': pos.nbytes, 'idxOffset': padded, 'idx32': big,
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


# ---- 足趾の皮膚を作り直す（v0.13.0、依頼者「手と見比べて、クオリティの低さをみて」） ----
# 切れ込み（separate_toes）だけでは、足趾が溝で分かれるだけで、先がくっつき、ギザギザが残った。
# 水かきから先（基節骨の長さの TOE_CUT から先）の皮膚を外し、足趾ごとに、骨の軸に沿った管の形の皮膚を作ってつなぐ。
# 管の太さ（背側・底側の高さ、内側・外側の幅）は、元の皮膚のその足趾の点から測って、軸に沿ってなめらかにした値。
# となりの足趾の側の幅は、となりの軸までの距離の半分から TOE_GAP を引いた長さまでに抑える。先は丸く閉じる。
TOE_CUT = 0.45
TOE_RING = 28       # 管の1周の点の数
TOE_DS = 1.0        # 管の輪の間隔（mm）
TOE_POW = 2.3       # 断面の形（2 で楕円、大きいほど角ばる）
TOE_TUBE_GAP = 0.5  # 管どうしのすき間の半分（mm）
TOE_JOIN_SMOOTH = 6  # つなぎ目のならしの回数
TOE_ROOT = 10.0      # 管を切り口より手前（足の中）から始める長さ（mm）
TOE_EDGE_R = 8.0     # 切り口のまわりをならす幅（mm）
TOE_EDGE_ITER = 15   # そのならしの回数
TOE_DROP_R = 20.0    # 切り口より先の皮膚を外す、足趾の軸からの距離（mm）
TOE_WRAP_X = 0.9    # となりの側の根もとの幅（となりとの中ほどまでの何倍か。1 を超えると重なり、判定がとなりの足趾に混ざる）
TOE_GROW = 1.25      # 足趾の根もと側の太さは、先の半分の太さの何倍までか
TOE_BASE_MAX = 3.0   # 根もとの高さは、足趾そのものの高さの何倍までか（高すぎると、となりの足趾の根もとと重なる）
TOE_WRAP = 1.15      # 根もとを切り口の皮膚より大きくして、切り口を包む
TOE_TAPER = 10.0     # 根もとの太さから足趾の太さへ細くする長さ（mm）
TOE_FLARE = 0.45      # 根もとの太らせ方


def _smooth_line(P, step=0.5, sigma=3.0, ext=0.0):
    """折れ線 P を step ごとに取り直し、先を ext だけ延ばし、ガウスでならした中心線と、根もとからの長さを返す。"""
    seg = np.diff(P, axis=0)
    L = np.linalg.norm(seg, axis=1)
    cum = np.concatenate([[0], np.cumsum(L)])
    tot = cum[-1] + ext
    ss = np.arange(-6.0, tot + 1e-9, step)
    pts = []
    for x in ss:
        if x <= 0:
            pts.append(P[0] + seg[0] / L[0] * x)
        elif x >= cum[-1]:
            pts.append(P[-1] + seg[-1] / L[-1] * (x - cum[-1]))
        else:
            k = np.searchsorted(cum, x) - 1
            pts.append(P[k] + seg[k] / L[k] * (x - cum[k]))
    pts = np.array(pts)
    r = int(3 * sigma / step)
    w = np.exp(-0.5 * (np.arange(-r, r + 1) * step / sigma) ** 2)
    pad = np.concatenate([np.repeat(pts[:1], r, 0), pts, np.repeat(pts[-1:], r, 0)])
    sm = np.stack([np.convolve(pad[:, d], w / w.sum(), mode='valid') for d in range(3)], axis=1)
    return ss, sm


def _frames(C):
    UPW = np.array([0.0, 1.0, 0.0])
    T = np.gradient(C, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    U = UPW - (T @ UPW)[:, None] * T
    U /= np.linalg.norm(U, axis=1, keepdims=True)
    Lx = np.cross(T, U)
    return T, U, Lx


def _fit(sv_, yv, wv, s_eval, deg=2):
    ok = np.isfinite(yv)
    if ok.sum() < 3:
        return np.full(len(s_eval), np.nanmedian(yv) if ok.any() else 6.0)
    c = np.polyfit(sv_[ok], yv[ok], min(deg, ok.sum() - 1), w=wv[ok])
    lo, hi = np.nanmin(yv[ok]), np.nanmax(yv[ok])
    return np.clip(np.polyval(c, s_eval), lo * 0.9, hi * 1.05)


def rebuild_toes(v, f, blend=0.0):
    UPW = np.array([0.0, 1.0, 0.0])
    v0 = v
    v = v.copy()
    zone = []  # つなぎ目の点（あとで動かした量をならし、管の内側へ戻す）
    toeinfo = []  # 足趾ごとの点と管の形
    drop = np.zeros(len(v), bool)
    add_v, add_f = [], []
    base = len(v)
    for side, lines in TOE_AX.items():
        res = [poly_closest(v, P) for P, _ in lines]
        D = np.stack([r[3] for r in res], axis=1)
        nearest = D.argmin(axis=1)
        dmin = D.min(axis=1)
        smooth = [_smooth_line(P, ext=12.0) for P, _ in lines]
        for i, (P, lprox) in enumerate(lines):
            m = np.where((nearest == i) & (dmin < 22))[0]
            q, s, u = res[i][0][m], res[i][1][m], res[i][2][m]
            o = v[m] - q
            al = (o * u).sum(1)
            se = s + np.where((s <= 1e-6) | (s >= s.max() - 1e-6), al, 0)  # 軸の先より先の点は、延ばした長さ
            up = UPW - (u @ UPW)[:, None] * u
            up /= np.linalg.norm(up, axis=1, keepdims=True)
            Lv = np.cross(u, up)
            lat = (o * Lv).sum(1); ver = (o * up).sum(1)
            s_cut = TOE_CUT * lprox
            s_tip = float(np.percentile(se, 99.5))
            drop[m[se > s_cut]] = True
            # いちばん近い足趾でなくても、この足趾の軸から TOE_DROP_R mm 以内で切り口より先の点は外す
            # （足の甲の点が、となりの足趾の側に数えられて残り、管の上にとげのように出るのを防ぐ）
            ma = np.where(D[:, i] < TOE_DROP_R)[0]
            qa, sa, ua, _ = res[i][0][ma], res[i][1][ma], res[i][2][ma], None
            ala = ((v[ma] - qa) * ua).sum(1)
            sea = sa + np.where((sa <= 1e-6) | (sa >= sa.max() - 1e-6), ala, 0)
            drop[ma[sea > s_cut]] = True
            # 太さを測る（1.5mm ごと）
            bins = np.arange(s_cut - 6, s_tip - 4, 1.5)
            bu, bd, bp, bn, wv = [], [], [], [], []
            for b0 in bins:
                k = (se >= b0) & (se < b0 + 1.5)
                cen = k & (np.abs(lat) < 2.5)
                mid = k & (np.abs(ver - np.median(ver[k]) if k.any() else ver) < 2.5)
                bu.append(np.percentile(ver[cen], 90) if (cen & (ver > 0)).sum() >= 2 else np.nan)
                bd.append(-np.percentile(ver[cen], 10) if (cen & (ver < 0)).sum() >= 2 else np.nan)
                bp.append(np.percentile(lat[mid], 92) if (mid & (lat > 0)).sum() >= 2 else np.nan)
                bn.append(-np.percentile(lat[mid], 8) if (mid & (lat < 0)).sum() >= 2 else np.nan)
                wv.append(max(k.sum(), 1) ** 0.5)
            bins = bins + 0.75; wv = np.array(wv)
            ss, C = smooth[i]
            keep = (ss >= s_cut - blend - 2) & (ss <= s_tip)
            ss, C = ss[keep], C[keep]
            T, U, Lx = _frames(C)
            BU = np.maximum(_fit(bins, np.array(bu), wv, ss), 2.5)
            BD = np.maximum(_fit(bins, np.array(bd), wv, ss), 2.5)
            BP = np.maximum(_fit(bins, np.array(bp), wv, ss), 2.5)
            BN = np.maximum(_fit(bins, np.array(bn), wv, ss), 2.5)
            # 根もと側は足の厚みが入って太く測れるので、先の半分の太さの TOE_GROW 倍までに抑える
            far = ss >= s_cut + 0.5 * (s_tip - s_cut)
            if far.any():
                BU = np.minimum(BU, np.median(BU[far]) * TOE_GROW); BD = np.minimum(BD, np.median(BD[far]) * TOE_GROW)
                BP = np.minimum(BP, np.median(BP[far]) * TOE_GROW); BN = np.minimum(BN, np.median(BN[far]) * TOE_GROW)
            # となりの足趾の側は、となりの軸までの距離の半分 − TOE_GAP まで
            HP = np.full(len(ss), np.inf); HN = np.full(len(ss), np.inf)  # となりの軸までの距離の半分（つなぎ目で使う）
            for j in (i - 1, i + 1):
                if 0 <= j < len(lines):
                    Cj = smooth[j][1]
                    dd = np.linalg.norm(C[:, None, :] - Cj[None, :, :], axis=2)
                    jj = dd.argmin(axis=1)
                    dv = Cj[jj] - C
                    H = np.linalg.norm(dv, axis=1) / 2 - TOE_TUBE_GAP
                    pos = (dv * Lx).sum(1) >= 0
                    hh = np.linalg.norm(dv, axis=1) / 2
                    HP = np.where(pos, np.minimum(HP, hh), HP); HN = np.where(~pos, np.minimum(HN, hh), HN)
                    # 元の皮膚は足趾がくっついていて、となりの側の幅は測れない。高さに見合う幅（高さの 0.62 倍）を、となりとの境までで使う
                    natural = 0.62 * (BU + BD)
                    BP = np.where(pos, np.minimum(natural, np.maximum(H, 2.5)), BP)
                    BN = np.where(~pos, np.minimum(natural, np.maximum(H, 2.5)), BN)
            idx_of = lambda x: np.clip(np.searchsorted(ss, x), 0, len(ss) - 1)
            toeinfo.append((m, se, ss, C, T, Lx, U, BP, BN, BU, BD, HP, HN))
            # 切り口での足の皮膚の高さ（芯の上・下）を測り、根もとの管の高さをそれに合わせる（段差が出ないように）
            jc = idx_of(s_cut)
            nearc = (se > s_cut - 3) & (se <= s_cut)
            oc = v[m[nearc]] - C[jc]
            xc = oc @ Lx[jc]; yc = oc @ U[jc]
            band = np.abs(xc) < 0.35 * (BP[jc] + BN[jc]) / 2
            top = np.percentile(yc[band & (yc > 0)], 95) if (band & (yc > 0)).sum() >= 3 else BU[jc]
            bot = -np.percentile(yc[band & (yc < 0)], 5) if (band & (yc < 0)).sum() >= 3 else BD[jc]
            # 輪を作る。先は丸く閉じる（四分円で細くする）
            cap = 0.5 * float(BU[-1] + BD[-1])
            s_body = np.arange(s_cut - TOE_ROOT, s_tip - cap, TOE_DS)
            alpha = np.linspace(0, np.pi / 2, 9)[1:]
            s_all = np.concatenate([s_body, (s_tip - cap) + cap * np.sin(alpha)])
            kk = np.concatenate([np.ones(len(s_body)), np.cos(alpha)])
            phi = np.linspace(0, 2 * np.pi, TOE_RING, endpoint=False)
            cph, sph = np.cos(phi), np.sin(phi)
            ex = 2 / TOE_POW
            ring0 = base + sum(len(x) for x in add_v)
            rings = []
            for sx, kf in zip(s_all, kk):
                j = idx_of(sx)
                # 根もとは太らせて足の皮膚の中へ差し込む（切り口と足趾のあいだを、根もとの中に隠す）
                # 根もと（切り口のあたり）は、足の皮膚の断面に合わせる：横はとなりとの中ほどまで、縦は切り口の皮膚の高さ。
                # 切り口から TOE_TAPER mm 先へ向かって、足趾そのものの太さへ細くする
                fb = np.clip((s_cut + TOE_TAPER - sx) / (TOE_TAPER + 2), 0, 1); fb = fb * fb * (3 - 2 * fb)
                kf = max(kf, 0.0)
                bp_ = BP[j] * (1 - fb) + (np.maximum(BP[j], HP[j] * TOE_WRAP_X) if np.isfinite(HP[j]) else BP[j] * 1.03) * fb
                bn_ = BN[j] * (1 - fb) + (np.maximum(BN[j], HN[j] * TOE_WRAP_X) if np.isfinite(HN[j]) else BN[j] * 1.03) * fb
                bu_ = BU[j] * (1 - fb) + min(max(top, BU[j]) * TOE_WRAP, BU[j] * TOE_BASE_MAX) * fb
                bd_ = BD[j] * (1 - fb) + min(max(bot, BD[j]) * TOE_WRAP, BD[j] * TOE_BASE_MAX) * fb
                pw = TOE_POW * (1 - fb) + 3.5 * fb  # 根もとは角ばらせて、足趾のあいだのすき間を埋める
                ex = 2 / pw
                ax_ = np.where(cph >= 0, bp_, bn_) * kf
                ay_ = np.where(sph >= 0, bu_, bd_) * kf
                x = np.sign(cph) * np.abs(cph) ** ex * ax_
                y = np.sign(sph) * np.abs(sph) ** ex * ay_
                cpos = C[j] + T[j] * (sx - ss[j])
                rings.append(cpos + np.outer(x, Lx[j]) + np.outer(y, U[j]))
            # 先の1点
            j = idx_of(s_tip)
            tipc = C[j] + T[j] * (s_tip - ss[j])
            verts = np.concatenate(rings + [tipc[None]])
            R = len(rings); M = TOE_RING
            tri = []
            for r_ in range(R - 1):
                for k_ in range(M):
                    a0 = r_ * M + k_; a1 = r_ * M + (k_ + 1) % M
                    b0 = (r_ + 1) * M + k_; b1 = (r_ + 1) * M + (k_ + 1) % M
                    tri += [[a0, b0, b1], [a0, b1, a1]]
            tipi = R * M
            for k_ in range(M):
                tri.append([(R - 1) * M + k_, tipi, (R - 1) * M + (k_ + 1) % M])
            tri = np.array(tri)
            # 外向きにそろえる
            t0 = tri[len(tri) // 2]
            nrm = np.cross(verts[t0[1]] - verts[t0[0]], verts[t0[2]] - verts[t0[0]])
            mid_r = (len(tri) // 2) // (2 * M)
            if nrm @ (verts[t0[0]] - (C[idx_of(s_all[mid_r])])) < 0:
                tri = tri[:, [0, 2, 1]]
            add_v.append(verts); add_f.append(tri + ring0)
            if os.environ.get('DEBUG_PT'):
                print('DEBUG 管', side, TOES[i], '番号', ring0, ring0 + len(verts), 'BU根もと', round(float(BU[0]), 1), 'BU切り口', round(float(BU[idx_of(s_cut)]), 1), 'top', round(float(top), 1), 'BP', round(float(BP[idx_of(s_cut)]), 1), 'HP', round(float(HP[idx_of(s_cut)]), 1), 'HN', round(float(HN[idx_of(s_cut)]), 1))
            print('toe', side, TOES[i], '作り直した長さ', round(s_tip - s_cut, 1), 'mm', '輪', R)
    # 外した点を使う面を除き、点の番号を詰める
    keepf = ~drop[f].any(axis=1)
    # つなぎ目：切り口から皮膚に沿って blend mm 以内の点を、その足趾の管の面の少し内側へ、切り口に近いほど強く寄せる
    # （足趾ごとの長さではなく、切り口からの道のりで重みを決めるので、足趾のあいだでも重みがそろう）
    import scipy.sparse as sp
    from scipy.sparse.csgraph import dijkstra
    fk = f[keepf]
    ek = np.unique(np.sort(np.concatenate([fk[:, [0, 1]], fk[:, [1, 2]], fk[:, [2, 0]]]), axis=1), axis=0)
    ln = np.linalg.norm(v0[ek[:, 0]] - v0[ek[:, 1]], axis=1)
    G = sp.coo_matrix((ln, (ek[:, 0], ek[:, 1])), shape=(len(v), len(v))).tocsr()
    fd = f[~keepf]
    src = np.unique(fd[~drop[fd]])  # 外す面のうち、残る点（切り口の点）
    dist = dijkstra(G, directed=False, indices=src, limit=blend, min_only=True) if blend > 0 else np.full(len(v), np.inf)
    for m, se, ss, C, T, Lx, U, BP, BN, BU, BD, HP, HN in toeinfo:
        mm = m[np.isfinite(dist[m]) & ~drop[m]]
        if not len(mm):
            continue
        sem = se[np.searchsorted(m, mm)] if np.all(np.diff(m) > 0) else se[[np.where(m == x)[0][0] for x in mm]]
        jj = np.clip(np.searchsorted(ss, sem), 0, len(ss) - 1)
        o2 = v0[mm] - C[jj]
        al2 = (o2 * T[jj]).sum(1); x2 = (o2 * Lx[jj]).sum(1); y2 = (o2 * U[jj]).sum(1)
        ax2 = np.where(x2 >= 0, BP[jj], BN[jj]); ay2 = np.where(y2 >= 0, BU[jj], BD[jj])
        e = ((np.abs(x2) / ax2) ** TOE_POW + (np.abs(y2) / ay2) ** TOE_POW) ** (1 / TOE_POW)
        t_ = np.clip(1 - dist[mm] / blend, 0, 1)
        w_ = t_ * t_ * (3 - 2 * t_)
        # 縦だけ動かす（横に寄せると、足趾のあいだの皮膚が大きく動いてひだになる）
        # ① 足趾の上・下の点は、その横の位置での管の高さより外にあれば、その少し内側へ寄せる
        rx = np.minimum(np.abs(x2) / np.where(x2 >= 0, BP[jj], BN[jj]), 1)
        hy = np.where(y2 >= 0, BU[jj], BD[jj]) * (1 - rx ** TOE_POW) ** (1 / TOE_POW)
        ey = np.abs(y2) / np.maximum(hy, 0.5)
        ky1 = np.where(ey > 0.95, ((1 - w_) * ey + w_ * 0.93) / np.maximum(ey, 1e-9), 1.0)
        # ② となりの足趾との境に近い点は、縦を足趾の芯の高さへ閉じる（水かきのように）
        cc = np.abs(x2) / np.where(x2 >= 0, HP[jj], HN[jj])
        g_ = np.clip((cc - 0.5) / 0.4, 0, 1); g_ = g_ * g_ * (3 - 2 * g_)
        ky = (1 - g_) * ky1 + g_ * (1 - w_)
        v[mm] = C[jj] + T[jj] * al2[:, None] + Lx[jj] * x2[:, None] + U[jj] * (y2 * ky)[:, None]
        zone.append((mm, w_, C[jj], T[jj], Lx[jj], U[jj], BP[jj], BN[jj], BU[jj], BD[jj]))
        if os.environ.get('DEBUG_TOES'):
            dd_ = np.linalg.norm(v[mm] - v0[mm], axis=1); print('DEBUG 寄せた点', len(mm), '外にあった', int((e > 0.95).sum()), '動かした量の最大', round(float(dd_.max()), 2), '平均', round(float(dd_.mean()), 2), 'e の中央', round(float(np.median(e)), 2))
    # つなぎ目の点の動かした量を、残る面のとなりの点とならす（足趾のあいだで、点ごとに寄せる足趾が替わるギザギザを消す）
    if zone:
        import scipy.sparse as sp
        zi = np.concatenate([z[0] for z in zone])
        inz = np.zeros(len(v), bool); inz[zi] = True
        e_ = np.concatenate([fk[:, [0, 1]], fk[:, [1, 2]], fk[:, [2, 0]]])
        A = sp.coo_matrix((np.ones(len(e_)), (e_[:, 0], e_[:, 1])), shape=(len(v), len(v))).tocsr()
        A = ((A + A.T) > 0).astype(np.float64)
        deg = np.asarray(A.sum(axis=1)).ravel(); deg[deg == 0] = 1
        disp = v - v0
        for _ in range(TOE_JOIN_SMOOTH):
            avg = (A @ disp) / deg[:, None]
            disp = np.where(inz[:, None], 0.5 * disp + 0.5 * avg, disp)
        v = v0 + disp
    # 切り口から皮膚に沿って TOE_EDGE_R mm 以内の点の位置を、となりの点との平均でならす。
    # 切り口のギザギザの縁が、なめらかな線に縮んで管の中に入る
    dist_e = dijkstra(G, directed=False, indices=src, limit=TOE_EDGE_R, min_only=True)
    ring = np.isfinite(dist_e) & ~drop
    if ring.any():
        A2 = (G > 0).astype(np.float64); A2 = ((A2 + A2.T) > 0).astype(np.float64)
        deg2 = np.asarray(A2.sum(axis=1)).ravel(); deg2[deg2 == 0] = 1
        wgt = np.clip(1 - dist_e / TOE_EDGE_R, 0, 1)[:, None]
        wgt[~ring] = 0
        for _ in range(TOE_EDGE_ITER):
            avg = (A2 @ v) / deg2[:, None]
            v = v + 0.5 * wgt * (avg - v)
    f2 = f[keepf]
    if os.environ.get('DEBUG_TOES'):
        ee = np.sort(np.concatenate([f2[:, [0, 1]], f2[:, [1, 2]], f2[:, [2, 0]]]), axis=1)
        uu, cc = np.unique(ee, axis=0, return_counts=True)
        bv = np.unique(uu[cc == 1].ravel())
        bv = bv[(v[bv, 1] - OFF[1] < 80)]
        zi_all = np.concatenate([z[0] for z in zone]) if zone else np.array([], int)
        wz = np.zeros(len(v)); 
        for z in zone: wz[z[0]] = z[1]
        print('DEBUG 境界の点', len(bv), 'つなぎ目にある', int(np.isin(bv, zi_all).sum()), '重み>0.6', int((wz[bv] > 0.6).sum()), '外した点に隣る', int(drop[bv].sum()))
    allv = np.concatenate([v] + add_v)
    allf = np.concatenate([f2] + add_f)
    used = np.zeros(len(allv), bool); used[allf.ravel()] = True
    newid = -np.ones(len(allv), np.int64); newid[used] = np.arange(used.sum())
    print('toe 外した皮膚の面', int((~keepf).sum()), '足した面', sum(len(x) for x in add_f))
    if os.environ.get('DEBUG_PT'):
        q = np.array([float(x) for x in os.environ['DEBUG_PT'].split(',')]) + OFF
        d = np.linalg.norm(allv - q, axis=1)
        for k in np.argsort(d)[:4]:
            print('DEBUG 点', k, '足した点' if k >= len(v) else '元の皮膚', round(float(d[k]), 2), '外す' if (k < len(v) and drop[k]) else '', 'used', bool(used[k]))
        # 元の皮膚の点として、各足趾での se と距離
        k = int(np.argmin(np.linalg.norm(v - q, axis=1)))
        for side, lines in TOE_AX.items():
            for i, (P, lprox) in enumerate(lines):
                qq, ss_, uu, dd = poly_closest(v[k:k + 1], P)
                print('DEBUG', side, TOES[i], 's', round(float(ss_[0]), 1), 'dist', round(float(dd[0]), 1), 's_cut', round(TOE_CUT * lprox, 1))
    return allv[used], newid[allf]

# ---- 足を距離の場で作り直す（v0.16.0、依頼者「足の指もっと3d詰めて」） ----
# v0.13.0 の管の差し込み（rebuild_toes）では、足の皮膚の切り口と管の根もとに段が残った。
# 足首より先を、元の皮膚（簡略化していない）からの符号付き距離の場にして、足趾の先の側を外し、
# 足趾ごとの管の距離と「なめらかな和」でつなぎ、0 の面を取り出す（marching cubes）。
# 根もとは丸い付け根（水かき）になり、段もとげも出ない。足首より上の体とは、輪どうしを三角形でつなぐ。
FOOT_H = 0.6         # 距離の場の目の細かさ（mm）
FOOT_K = 3.0         # 足と足趾をつなぐ丸みの大きさ（mm）
FOOT_ERODE = 14.0    # 切り口に向かって足を細らせる量（mm）。足の甲が足趾へなだらかに下り、切り口で足はなくなる
FOOT_ERODE_L = 16.0  # 細らせ始める、切り口の手前の長さ（mm）
FOOT_TRIS = 35000    # 片足の面の数
FOOT_BLUR = 0.9      # 距離の場をならす幅（mm）
FOOT_SEAM = 8.0      # 足首のつなぎ目をならす幅（mm）
FOOT_FALL0 = 22.0    # 足趾の中心線からこの距離までは、足を細らせる効き目がいっぱい
FOOT_FALL1 = 36.0    # この距離で効き目が 0（そのあいだはなだらかに）
TOE_JOINT = 0.06     # 関節のところを太らせる割合
TOE_JOINT_W = 2.2    # その幅（mm）
TOE_PAD = 0.10       # 末節の腹（足底側）をふくらませる割合


def _toe_params(vv):
    """足趾ごとの管の形（中心線・向き・太さ）を、元の皮膚の点 vv から測る。"""
    UPW = np.array([0.0, 1.0, 0.0])
    out = {}
    for side, lines in TOE_AX.items():
        res = [poly_closest(vv, P) for P, _ in lines]
        D = np.stack([r[3] for r in res], axis=1)
        nearest = D.argmin(axis=1)
        dmin = D.min(axis=1)
        smooth = [_smooth_line(P, ext=12.0) for P, _ in lines]
        toes = []
        for i, (P, lprox) in enumerate(lines):
            m = np.where((nearest == i) & (dmin < 22))[0]
            q, s, u = res[i][0][m], res[i][1][m], res[i][2][m]
            o = vv[m] - q
            al = (o * u).sum(1)
            se = s + np.where((s <= 1e-6) | (s >= s.max() - 1e-6), al, 0)
            up = UPW - (u @ UPW)[:, None] * u
            up /= np.linalg.norm(up, axis=1, keepdims=True)
            Lv = np.cross(u, up)
            lat = (o * Lv).sum(1); ver = (o * up).sum(1)
            s_cut = TOE_CUT * lprox
            s_tip = float(np.percentile(se, 99.5))
            bins = np.arange(s_cut - 6, s_tip - 4, 1.5)
            bu, bd, bp, bn, wv = [], [], [], [], []
            for b0 in bins:
                k = (se >= b0) & (se < b0 + 1.5)
                cen = k & (np.abs(lat) < 2.5)
                mid = k & (np.abs(ver - np.median(ver[k]) if k.any() else ver) < 2.5)
                bu.append(np.percentile(ver[cen], 90) if (cen & (ver > 0)).sum() >= 2 else np.nan)
                bd.append(-np.percentile(ver[cen], 10) if (cen & (ver < 0)).sum() >= 2 else np.nan)
                bp.append(np.percentile(lat[mid], 92) if (mid & (lat > 0)).sum() >= 2 else np.nan)
                bn.append(-np.percentile(lat[mid], 8) if (mid & (lat < 0)).sum() >= 2 else np.nan)
                wv.append(max(k.sum(), 1) ** 0.5)
            bins = bins + 0.75; wv = np.array(wv)
            ss, C = smooth[i]
            keep = (ss >= s_cut - 14) & (ss <= s_tip)
            ss, C = ss[keep], C[keep]
            T, U, Lx = _frames(C)
            BU = np.maximum(_fit(bins, np.array(bu), wv, ss), 2.5)
            BD = np.maximum(_fit(bins, np.array(bd), wv, ss), 2.5)
            BP = np.maximum(_fit(bins, np.array(bp), wv, ss), 2.5)
            BN = np.maximum(_fit(bins, np.array(bn), wv, ss), 2.5)
            far = ss >= s_cut + 0.5 * (s_tip - s_cut)
            if far.any():
                BU = np.minimum(BU, np.median(BU[far]) * TOE_GROW); BD = np.minimum(BD, np.median(BD[far]) * TOE_GROW)
                BP = np.minimum(BP, np.median(BP[far]) * TOE_GROW); BN = np.minimum(BN, np.median(BN[far]) * TOE_GROW)
            for j in (i - 1, i + 1):
                if 0 <= j < len(lines):
                    Cj = smooth[j][1]
                    dd = np.linalg.norm(C[:, None, :] - Cj[None, :, :], axis=2)
                    dv = Cj[dd.argmin(axis=1)] - C
                    H = np.linalg.norm(dv, axis=1) / 2 - TOE_TUBE_GAP
                    pos = (dv * Lx).sum(1) >= 0
                    natural = 0.62 * (BU + BD)
                    BP = np.where(pos, np.minimum(natural, np.maximum(H, 2.5)), BP)
                    BN = np.where(~pos, np.minimum(natural, np.maximum(H, 2.5)), BN)
            # 関節（骨の折れ線の点）の、中心線に沿った位置
            seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
            sj = np.cumsum(seg)[:-1]
            toes.append(dict(ss=ss, C=C, T=T, U=U, Lx=Lx, BU=BU, BD=BD, BP=BP, BN=BN,
                             s_cut=s_cut, s_tip=s_tip, cap=0.5 * float(BU[-1] + BD[-1]), sj=sj, sd=float(np.cumsum(seg)[-2]) if len(seg) > 1 else 0.0))
        out[side] = toes
    return out


def _tube_sdf(p, t):
    """足趾の管までの、おおよその符号付き距離（内が負）。先と根もとは丸める。"""
    from scipy.spatial import cKDTree
    ss, C, T, U, Lx = t['ss'], t['C'], t['T'], t['U'], t['Lx']
    _, j = cKDTree(C).query(p)
    o = p - C[j]
    a = (o * T[j]).sum(1); x = (o * Lx[j]).sum(1); y = (o * U[j]).sum(1)
    s = ss[j] + a
    jo = np.zeros(len(p))
    for sj in t['sj']:
        jo = np.maximum(jo, np.exp(-0.5 * ((s - sj) / TOE_JOINT_W) ** 2))
    g = 1 + TOE_JOINT * jo
    # 末節の腹（足底側）は、先へ向かってふくらむ
    pad = 1 + TOE_PAD * np.clip((s - t['sd']) / max(t['s_tip'] - t['sd'], 1e-3), 0, 1) * np.clip(1 - (s - (t['s_tip'] - t['cap'])) / t['cap'], 0, 1)
    ax = np.where(x >= 0, t['BP'][j], t['BN'][j]) * g
    ay = np.where(y >= 0, t['BU'][j] * g, t['BD'][j] * g * pad)
    pw = TOE_POW
    e = ((np.abs(x) / ax) ** pw + (np.abs(y) / ay) ** pw) ** (1 / pw)
    r = np.minimum(ax, ay)
    s0 = t['s_tip'] - t['cap']
    tz = np.clip((s - s0) / t['cap'], 0, None)
    rz = np.clip((t['ss'][0] + 2 - s) / 4.0, 0, None)  # 根もとの端も閉じる（足の中に隠れる）
    e3 = np.sqrt(e ** 2 + tz ** 2 + rz ** 2)
    return (e3 - 1) * r


def _smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def _loop(fc, near, allloops=False):
    """面 fc の開いた縁のうち、点の条件 near を満たす輪を、順に並べて返す。"""
    e = np.concatenate([fc[:, [0, 1]], fc[:, [1, 2]], fc[:, [2, 0]]])
    key = np.sort(e, axis=1)
    _, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    b = e[cnt[inv.ravel()] == 1]
    b = b[near[b[:, 0]] & near[b[:, 1]]]
    nxt = {int(a): int(c) for a, c in b}
    loops, seen = [], set()
    for st in nxt:
        if st in seen:
            continue
        lp, cur = [], st
        while cur not in seen and cur in nxt:
            seen.add(cur); lp.append(cur); cur = nxt[cur]
        loops.append(lp)
    if allloops:
        return loops
    return max(loops, key=len)


def _clip_plane(V, F, c, below, region):
    """面 F のうち region（点の条件）に触れる面を、平面 y=c で切り、below なら下側を残す。ほかの面はそのまま残す。"""
    d = V[:, 1] - c
    if not below:
        d = -d
    inreg = region[F].any(1)
    keep = ~inreg | (d[F] <= 0).all(1)
    keep &= ~(inreg & (d[F] > 0).all(1)) | ~inreg
    cross = inreg & ~((d[F] <= 0).all(1)) & ~((d[F] > 0).all(1))
    newv = []
    ekey = {}
    nV = len(V)

    def cut(i, j):
        k = (min(i, j), max(i, j))
        if k not in ekey:
            t = d[i] / (d[i] - d[j])
            ekey[k] = nV + len(newv)
            newv.append(V[i] + t * (V[j] - V[i]))
        return ekey[k]
    tri = []
    for f_ in F[cross]:
        ins = [x for x in f_ if d[x] <= 0]
        # 頂点の並びを保って切る
        out = []
        for k in range(3):
            i, j = f_[k], f_[(k + 1) % 3]
            if d[i] <= 0:
                out.append(i)
            if (d[i] <= 0) != (d[j] <= 0):
                out.append(cut(i, j))
        for k in range(1, len(out) - 1):
            tri.append([out[0], out[k], out[k + 1]])
    V2 = np.concatenate([V, np.array(newv).reshape(-1, 3)])
    F2 = np.concatenate([F[keep & ~cross], np.array(tri, dtype=np.int64).reshape(-1, 3)])
    return V2, F2


def _bridge(V, la, lb, cen):
    """輪 la と輪 lb（どちらも cen のまわりを回る）を三角形でつなぐ。"""
    def ang(l):
        d = V[l] - cen
        return np.arctan2(d[:, 2], d[:, 0])
    aa, ab = ang(la), ang(lb)
    # 向きをそろえる（角度が増える向き）
    if np.median(np.diff(np.unwrap(aa))) < 0:
        la, aa = la[::-1], aa[::-1]
    if np.median(np.diff(np.unwrap(ab))) < 0:
        lb, ab = lb[::-1], ab[::-1]
    ia, ib = int(np.argmin(np.abs((aa + np.pi) % (2 * np.pi)))), 0
    ib = int(np.argmin(np.abs(((ab - aa[ia]) + np.pi) % (2 * np.pi) - np.pi)))
    la = np.roll(la, -ia); lb = np.roll(lb, -ib)
    ua = np.unwrap(ang(la)); ub = np.unwrap(ang(lb))
    ua -= ua[0]; ub -= ub[0]
    ua = np.append(ua, 2 * np.pi); ub = np.append(ub, 2 * np.pi)
    la = np.append(la, la[0]); lb = np.append(lb, lb[0])
    i = j = 0; tri = []
    while i < len(la) - 1 or j < len(lb) - 1:
        if j >= len(lb) - 1 or (i < len(la) - 1 and ua[i + 1] <= ub[j + 1]):
            tri.append([la[i], la[i + 1], lb[j]]); i += 1
        else:
            tri.append([la[i], lb[j + 1], lb[j]]); j += 1
    return np.array(tri)


def rebuild_feet(v, f, ov, of):
    """v, f: 体の皮膚（足も含む）。ov, of: 簡略化していない元の皮膚。足首より先を作り直して返す。"""
    from scipy.spatial import cKDTree
    from scipy import ndimage
    from skimage.measure import marching_cubes
    params = _toe_params(ov)
    y0 = OFF[1] + FOOT_Y
    add_v, add_f, bridges = [], [], []
    # 元の皮膚の面から、細かく点を取る（面の向きも持つ）
    tri = ov[of]
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.linalg.norm(nrm, axis=1) / 2
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
    for side, toes in params.items():
        sgn = np.sign(np.mean([t['C'][:, 0].mean() for t in toes]) - OFF[0])
        sel = (ov[:, 1] < y0 + 10) & ((ov[:, 0] - OFF[0]) * sgn > 0)
        lo = ov[sel].min(0) - 6; hi = ov[sel].max(0) + 6
        hi[1] = y0 + 4
        fs = (tri[:, :, 1].min(1) < y0 + 12) & (((tri[:, :, 0].mean(1) - OFF[0]) * sgn) > 0)
        # 面ごとに、広さに応じた数の点（0.3mm おきくらい）
        n_s = np.maximum(1, (area[fs] / 0.09).astype(int))
        fi = np.repeat(np.where(fs)[0], n_s)
        r1 = np.random.default_rng(0).random(len(fi)); r2 = np.random.default_rng(1).random(len(fi))
        sq = np.sqrt(r1)
        pts = tri[fi, 0] * (1 - sq)[:, None] + tri[fi, 1] * (sq * (1 - r2))[:, None] + tri[fi, 2] * (sq * r2)[:, None]
        pn = nrm[fi]
        kd = cKDTree(pts)
        h = FOOT_H
        shape = np.ceil((hi - lo) / h).astype(int) + 1
        # 点の入る目を壁にして、外からの塗りつぶしで中と外を分ける
        vi = np.clip(np.round((pts - lo) / h).astype(int), 0, shape - 1)
        wall = np.zeros(shape, bool); wall[vi[:, 0], vi[:, 1], vi[:, 2]] = True
        wall = ndimage.binary_dilation(wall)  # すき間から外が中へ回り込まないよう、壁を厚くする
        lab, _ = ndimage.label(~wall)
        border = np.zeros(shape, bool)
        border[0, :, :] = border[-1, :, :] = True
        border[:, 0, :] = True
        border[:, :, 0] = border[:, :, -1] = True
        outl = np.unique(lab[border & ~wall]); outl = outl[outl > 0]
        outside = np.isin(lab, outl)
        del lab
        edt = ndimage.distance_transform_edt(~wall).astype(np.float32) * h
        # 壁の目は、いちばん近い壁でない目の中・外に従う
        _, ind = ndimage.distance_transform_edt(wall, return_indices=True)
        ins = ~outside[ind[0], ind[1], ind[2]]
        del ind
        sdf = np.where(ins, -edt, edt).astype(np.float32)
        # 面の近く（4 目以内）は、点までの正しい距離に、中・外の符号を付ける
        bi = np.argwhere(edt < 4.5 * h)
        bp_ = lo + bi * h
        du, ii = kd.query(bp_, workers=-1)
        sg = np.where(ins[bi[:, 0], bi[:, 1], bi[:, 2]], -1.0, 1.0)
        # 元の皮膚には、中に重なった面（皮膚の内側の薄い面）がある。中の点は、外までの距離より近い面を数えない
        edo = ndimage.distance_transform_edt(~outside).astype(np.float32) * h - 1.5 * h
        eo = edo[bi[:, 0], bi[:, 1], bi[:, 2]]
        du = np.where((sg < 0) & (du < eo - 1.0 * h), eo, du)
        sdf = np.where(ins & (edo > 4.5 * h), -edo, sdf).astype(np.float32)
        sdf[bi[:, 0], bi[:, 1], bi[:, 2]] = (sg * du).astype(np.float32)
        del edo
        del edt, outside, wall, ins
        sdf = ndimage.gaussian_filter(sdf, FOOT_BLUR / FOOT_H)  # 点から測った距離の細かいでこぼこをならす
        sdf0 = sdf.copy() if os.environ.get('DUMP_FEET') else None
        # 足趾のあたり（中心線から 25mm 以内）だけ、足趾の先の側を外し、管とつなぐ
        allC = np.concatenate([t['C'] for t in toes])
        tl = np.concatenate([np.full(len(t['C']), k) for k, t in enumerate(toes)])
        tj = np.concatenate([np.arange(len(t['C'])) for t in toes])
        blo = np.floor((allC.min(0) - FOOT_FALL1 - 2 - lo) / h).astype(int).clip(0); bhi = np.ceil((allC.max(0) + FOOT_FALL1 + 2 - lo) / h).astype(int).clip(None, shape - 1)
        sub = np.stack(np.meshgrid(*[np.arange(blo[d], bhi[d] + 1) for d in range(3)], indexing='ij'), -1).reshape(-1, 3)
        G = lo + sub * h
        dax, kk = cKDTree(allC).query(G, distance_upper_bound=FOOT_FALL1 + 1, workers=-1)
        ok = np.isfinite(dax)
        sub, G, dax, kk = sub[ok], G[ok], dax[ok], kk[ok]
        # 足趾ごとの、中心線までの距離と、中心線に沿った位置。近い足趾ほど重く混ぜる（足趾の境でギザギザにしない）
        DS, SS = [], []
        for t in toes:
            dk, jk = cKDTree(t['C']).query(G, workers=-1)
            o = G - t['C'][jk]
            DS.append(dk); SS.append(t['ss'][jk] + (o * t['T'][jk]).sum(1))
        DS = np.stack(DS, 1); SS = np.stack(SS, 1)
        W = np.exp(-(DS - DS.min(1, keepdims=True)) / 3.0); W /= W.sum(1, keepdims=True)
        sc = np.array([t['s_cut'] for t in toes])[None, :]
        ramp = np.clip((SS - (sc - FOOT_ERODE_L)) / (FOOT_ERODE_L + 2), 0, 1)
        ramp = ramp * ramp * (3 - 2 * ramp)
        fall = np.clip(1 - (DS.min(1) - FOOT_FALL0) / (FOOT_FALL1 - FOOT_FALL0), 0, 1)  # 中心線から FOOT_FALL1 mm で効き目を 0 に（範囲の縁で場が跳ばないように）
        fall = fall * fall * (3 - 2 * fall)
        ero = (W * ramp).sum(1) * FOOT_ERODE * fall
        cut = (W * (SS - sc)).sum(1) - 4.0 - 60 * (1 - fall)
        f0 = sdf[sub[:, 0], sub[:, 1], sub[:, 2]].astype(np.float64)
        foot = np.maximum(f0 + ero, cut)
        tube = np.full(len(G), 1e3)
        for t in toes:
            tube = np.minimum(tube, _tube_sdf(G, t))
        sdf[sub[:, 0], sub[:, 1], sub[:, 2]] = _smin(foot, tube, FOOT_K).astype(np.float32)
        if os.environ.get('DEBUG_FEET'):
            kdG = cKDTree(G)
            for t in toes:
                for sx in (t['s_cut'] - 10, t['s_cut'], t['s_cut'] + 8, t['s_tip'] - 5):
                    j = int(np.clip(np.searchsorted(t['ss'], sx), 0, len(t['ss']) - 1))
                    dq, q = kdG.query(t['C'][j])
                    print('DEBUG feet', side, round(sx - t['s_cut'], 1), 'dq', round(float(dq), 2), 'f0', round(float(f0[q]), 1), 'ero', round(float(ero[q]), 1), 'cut', round(float(cut[q]), 1), 'tube', round(float(tube[q]), 1), 'fld', round(float(_smin(foot, tube, FOOT_K)[q]), 1))
        fld = sdf
        if os.environ.get('DUMP_FEET') and side == '右':
            np.savez(os.environ['DUMP_FEET'], fld=fld, lo=lo, h=h, sdf0=sdf0, C=np.concatenate([t['C'] for t in toes]), CN=np.array([len(t['C']) for t in toes]))
        mv, mf, _, _ = marching_cubes(fld.astype(np.float32), level=0.0, spacing=(h, h, h))
        mv = mv + lo
        mf = mf.astype(np.int64)
        # 外向きにそろえる
        cn = mv[mf].mean(1)
        fn = np.cross(mv[mf[:, 1]] - mv[mf[:, 0]], mv[mf[:, 2]] - mv[mf[:, 0]])
        if (fn * (cn - cn.mean(0))).sum() < 0:
            mf = mf[:, [0, 2, 1]]
        # 足首の高さより上と、場の縁の面を外す
        okf = mv[mf][:, :, 1].min(1) < y0 + 3 * h
        # 一番大きなつながりだけ残す
        mf = mf[okf]
        import scipy.sparse as sp
        nV = len(mv)
        A = sp.coo_matrix((np.ones(len(mf) * 3), (mf[:, [0, 1, 2]].ravel(), mf[:, [1, 2, 0]].ravel())), shape=(nV, nV))
        ncomp, cl = sp.csgraph.connected_components(A, directed=False)
        big = np.bincount(cl[mf[:, 0]]).argmax()
        mf = mf[cl[mf[:, 0]] == big]
        u_ = np.unique(mf); rm = -np.ones(nV, np.int64); rm[u_] = np.arange(len(u_))
        mv, mf = mv[u_], rm[mf]
        mv, mf = weld(mv, mf)
        print('foot', side, '取り出した面', len(mf))
        mv, mf = _clip_plane(mv, mf, y0, below=True, region=np.ones(len(mv), bool))
        mv, mf = weld(mv, mf)
        sv_, sf_ = fast_simplification.simplify(mv.astype(np.float32), mf.astype(np.int32), target_count=FOOT_TRIS, preserve_border=True)
        mv, mf = np.asarray(sv_, np.float64), np.asarray(sf_, np.int64)
        # 体の側：この足の、足首の高さより下を平面で切って外す
        reg = ((v[:, 0] - OFF[0]) * sgn > 0) & (v[:, 1] < y0 + 40)
        nb = len(f)
        v, f = _clip_plane(v, f, y0, below=False, region=reg)
        # 作り直した足の側：平面より上を切る
        mv, mf = _clip_plane(mv, mf, y0, below=True, region=np.ones(len(mv), bool))
        add_v.append(mv); add_f.append(mf)
        print('foot', side, '面', len(mf), '体の面', nb, '→', len(f))
        if os.environ.get('DEBUG_FEET'):
            for nm_, VV, FF in (('体', v, f), ('足', mv, mf)):
                e_ = np.concatenate([FF[:, [0, 1]], FF[:, [1, 2]], FF[:, [2, 0]]]); k_ = np.sort(e_, 1)
                u_, inv_, c_ = np.unique(k_, axis=0, return_inverse=True, return_counts=True)
                bb = e_[c_[inv_.ravel()] == 1]
                yy = VV[bb[:, 0], 1] - OFF[1]
                sel_ = (yy < 200) & ((VV[bb[:, 0], 0] - OFF[0]) * sgn > 0)
                print('DEBUG 縁', nm_, side, int(sel_.sum()), np.histogram(yy[sel_], bins=[0, 119, 120.5, 124, 150, 200])[0])
    # つなぐ
    fk = f
    base = len(v)
    allv = [v]; allf = [fk]
    nV = base
    for (mv, mf), side in zip(zip(add_v, add_f), params.keys()):
        allv.append(mv); allf.append(mf + nV)
        nV += len(mv)
    V = np.concatenate(allv); F = np.concatenate(allf)
    extra_v = []
    for k, side in enumerate(params.keys()):
        toes = params[side]
        sgn = np.sign(np.mean([t['C'][:, 0].mean() for t in toes]) - OFF[0])
        nearb = (np.abs(V[:, 1] - y0) < 25) & ((V[:, 0] - OFF[0]) * sgn > 0)
        st = base + sum(len(x) for x in add_v[:k])
        isb = np.zeros(len(V), bool); isb[:base] = True
        ism = np.zeros(len(V), bool); ism[st:st + len(add_v[k])] = True
        la = np.array(_loop(F, nearb & isb)); lb = np.array(_loop(F, nearb & ism))
        cen = np.concatenate([V[la], V[lb]]).mean(0)
        br = _bridge(V, la, lb, cen)
        # 向きを体の面に合わせる（輪の縁の向きと逆向きの辺を使う）
        e0 = (la[0], la[1])
        fa = F[np.isin(F, la).sum(1) >= 2]
        own = any(((r[0], r[1]) == e0 or (r[1], r[2]) == e0 or (r[2], r[0]) == e0) for r in fa)
        has = any(((r[0], r[1]) == e0 or (r[1], r[2]) == e0 or (r[2], r[0]) == e0) for r in br)
        if own == has:
            br = br[:, [0, 2, 1]]
        bridges.append(br)
        print('foot', side, 'つなぎ', len(la), len(lb), '面', len(br))
        # 体の側の切り口に、ほかの輪（元の皮膚の内側にある薄い面の切り口）が残れば、扇の形でふさぐ（脚の中に隠れる）
        for lp in _loop(F, nearb & isb, allloops=True):
            if len(lp) < 3 or set(lp) & set(la.tolist()):
                continue
            ci = len(V) + len(extra_v)
            extra_v.append(V[lp].mean(0))
            cap = np.array([[lp[i], lp[(i + 1) % len(lp)], ci] for i in range(len(lp))])
            # 縁の向き（a→b）を持つ面と逆向きにする
            cap = cap[:, [1, 0, 2]]
            bridges.append(cap)
            print('foot', side, '内側の切り口をふさぐ', len(lp))
    F = np.concatenate([F] + bridges)
    if extra_v:
        V = np.concatenate([V, np.array(extra_v)])
    # つなぎ目（足首の高さ）の上下 FOOT_SEAM mm の点を、となりの点との平均へ少しずつ寄せる
    import scipy.sparse as sp
    near = np.abs(V[:, 1] - y0) < FOOT_SEAM
    A = sp.coo_matrix((np.ones(len(F) * 3), (F.ravel(), F[:, [1, 2, 0]].ravel())), shape=(len(V), len(V)))
    A = ((A + A.T) > 0).astype(np.float64)
    deg = np.asarray(A.sum(1)).ravel(); deg[deg == 0] = 1
    wgt = (np.clip(1 - np.abs(V[:, 1] - y0) / FOOT_SEAM, 0, 1) * near)[:, None]
    for _ in range(10):
        V = V + 0.5 * wgt * ((A @ V) / deg[:, None] - V)
    used = np.zeros(len(V), bool); used[F.ravel()] = True
    nid = -np.ones(len(V), np.int64); nid[used] = np.arange(used.sum())
    return V[used], nid[F]


# 皮膚
# 簡略化してから足趾を作り直す（簡略化は開いた縁を守らないので、切り口を作ってから簡略化すると縁がとげになる）。
# v0.12.0 の切れ込み（separate_toes）は使わない（水かきの手前にギザギザが残るため）
# 手と足（手根骨・足根骨より先）は、元データの細かさのまま使う（追加指示8。簡略化するのは体の残りだけ）
FOOT_Y = 120.0       # この高さ（足の裏から mm）より下を作り直す
HF_BONE = re.compile(r'phalanx|metacarp|metatars|scaphoid|lunate|triquetr|pisiform|trapezium|trapezoid|capitate|hamate|'
                     r'talus|calcane|navicular|cuboid|cuneiform|sesamoid', re.I)
HF_FULL = os.environ.get('HF_FULL', '1') != '0'


def is_hf_bone(fid):
    return bool(HF_BONE.search(name_of(fid)[1] or ''))


HF_MUSCLE = re.compile(r'hand|foot|finger|toe|digit|pollicis|hallucis|lumbrical|interosse|thenar|plantar\b|plantae|palmar', re.I)


def is_hf_muscle(fid):
    return bool(HF_MUSCLE.search(name_of(fid)[1] or ''))


def skin_hf_mask(v, f):
    """皮膚の面のうち、いちばん近い骨が手・足の骨である面（手首・足首より先）"""
    from scipy.spatial import cKDTree
    pts, lab = [], []
    for fid in bones:
        bv, _ = load_obj(fid)
        bv = straighten_bone(fid, bv)[::4]
        pts.append(bv)
        lab.append(np.full(len(bv), is_hf_bone(fid)))
    pts, lab = np.concatenate(pts), np.concatenate(lab)
    c = v[f].mean(axis=1)
    _, k = cKDTree(pts).query(c)
    m = lab[k].astype(float)
    # となりの面と多数決でならし、境目をなめらかにする
    from scipy.sparse import coo_matrix
    nfc = len(f)
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    fid_ = np.tile(np.arange(nfc), 3)
    vf = coo_matrix((np.ones(len(e)), (np.concatenate([f[:, 0], f[:, 1], f[:, 2]]), fid_)), shape=(len(v), nfc)).tocsr()
    for _ in range(4):
        vm = (vf @ m) / np.maximum(vf.sum(axis=1).A1, 1)
        m = vm[f].mean(axis=1)
    return m > 0.5


sv2, sf2 = weld(straighten_soft(sv), sf)
if HF_FULL:
    hf = skin_hf_mask(sv2, sf2)
    if os.environ.get('FEET_OLD') is None:
        # 足は足首より下を距離の場で作り直すので、元の細かさで残すのは手だけ（足首のまわりに継ぎ目を二つ作らない）
        hf &= sv2[sf2].mean(1)[:, 1] > OFF[1] + FOOT_Y + 60
    tgt = int((int(70000 * SCALE) - 30000) * (~hf).sum() / len(sf2))
    fa = sf2[~hf]
    ua = np.unique(fa)
    ra = -np.ones(len(sv2), dtype=np.int64)
    ra[ua] = np.arange(len(ua))
    av, af = fast_simplification.simplify(sv2[ua].astype(np.float32), ra[fa].astype(np.int32), target_count=tgt, preserve_border=True)
    av, af = np.asarray(av, dtype=np.float64), np.asarray(af, dtype=np.int64)
    fb = sf2[hf]
    ub = np.unique(fb)
    rb = -np.ones(len(sv2), dtype=np.int64)
    rb[ub] = np.arange(len(ub))
    # 簡略化は 32 ビットで計算するので、縁の点がわずかにずれる。手足の側の同じ点にそろえてからまとめる（つなぎ目にすき間を残さない）
    from scipy.spatial import cKDTree as _KD
    dd_, jj_ = _KD(sv2[ub]).query(av, distance_upper_bound=0.01)
    hit = np.isfinite(dd_)
    av[hit] = sv2[ub][jj_[hit]]
    v, f = weld(np.concatenate([av, sv2[ub]]), np.concatenate([af, rb[fb] + len(av)]))
    print('skin 手足（元の細かさ）', int(hf.sum()), '面、体の残り', len(fa), '→', len(af), '面')
else:
    v, f = simplify(sv2, sf2, int(70000 * SCALE) - 30000)
v, f = rebuild_feet(v, f, sv2, sf2) if os.environ.get('FEET_OLD') is None else rebuild_toes(v, f)
write_layer('skin', [({'id': SKIN_ID, 'fma': 'FMA7163', 'en': 'skin', 'ja': '皮膚', 'kana': 'ひふ'}, v, f)], pq=0.1)
if os.environ.get('SKIN_ONLY'):
    sys.exit(0)  # 試すときに皮膚だけ作る


def per_part(files, total_budget, min_tris, kind, full=False):
    raw = []
    for fid in files:
        v, f = load_obj(fid)
        v = straighten_bone(fid, v) if kind == 'bone' else straighten_soft(v)
        raw.append((fid, v, f))
    tot = sum(len(f) for _, _, f in raw)
    out = []
    for fid, v, f in raw:
        tgt = max(min_tris, int(len(f) * total_budget / tot))
        if HF_FULL and full and (is_hf_bone(fid) if kind == 'bone' else is_hf_muscle(fid)):
            tgt = len(f)  # 手・足の骨と筋は元の細かさのまま（追加指示8）
        nv, nf = simplify(v, f, tgt)
        cid, en, ja, kana = name_of(fid)
        out.append(({'id': fid, 'fma': cid, 'en': en, 'ja': ja or en, 'kana': kana or ''}, nv, nf))
    return out


bone_parts = per_part(bones, int(140000 * SCALE), int(160 * SCALE), 'bone')
write_layer('bone', per_part(bones, int(140000 * SCALE), int(160 * SCALE), 'bone', full=True) if HF_FULL else bone_parts)
write_layer('muscle', per_part(muscles, int(200000 * SCALE), int(120 * SCALE), 'muscle', full=True))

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
