# ホーム画面のアイコンを作る道具。
# data/skin.bin（BodyParts3D の皮膚を簡略化したもの）を正面から描き、陰を付けた人体の絵にする。
# 本人の右下腹部（4区分。画面では左下）に、部位を指す黄色の印を付ける（位置は regions.js の判定で確かめた）。
# 使い方: python -X utf8 tools/make_icons.py   （このリポジトリのフォルダで）
# 出力: icons/apple-touch-icon.png（180）、icons/icon-192.png、icons/icon-512.png、icons/icon-maskable-512.png
import json, os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
meta = json.load(open(os.path.join(ROOT, 'data/skin.json'), encoding='utf-8'))
buf = open(os.path.join(ROOT, 'data/skin.bin'), 'rb').read()
pos = np.frombuffer(buf, dtype='<i2', count=meta['posBytes'] // 2).reshape(-1, 3).astype(np.float64) * meta.get('pq', 1)
idx = np.frombuffer(buf, dtype='<u4' if meta['idx32'] else '<u2', offset=meta['idxOffset']).reshape(-1, 3)
# 座標: x＝本人の左が＋、y＝上、z＝前。正面から見ると、本人の左は画面の右。


S = 2048  # 下書きの大きさ（あとで縮める）


def background(img):
    d = ImageDraw.Draw(img)
    top, bot = np.array([0x2f, 0x4a, 0x66]), np.array([0x0f, 0x16, 0x1f])
    for y in range(S):
        c = top + (bot - top) * (y / S)
        d.line([(0, y), (S, y)], fill=tuple(int(v) for v in c))


def figure(img, height_frac, cy_frac):
    ymin, ymax = pos[:, 1].min(), pos[:, 1].max()
    sc = S * height_frac / (ymax - ymin)
    cx, cy = S / 2, S * cy_frac
    ymid = (ymin + ymax) / 2
    X = cx + pos[:, 0] * sc
    Y = cy - (pos[:, 1] - ymid) * sc
    tri = pos[idx]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    front = n[:, 2] > 0
    light = np.array([-0.35, 0.45, 0.82]); light /= np.linalg.norm(light)
    lam = np.clip(n @ light, 0, 1)
    order = np.argsort(tri[:, :, 2].mean(axis=1))  # 奥から手前へ
    base = np.array([0xe8, 0xbd, 0xa2])
    d = ImageDraw.Draw(img)
    for t in order:
        if not front[t]:
            continue
        a, b, c = idx[t]
        col = base * (0.42 + 0.62 * lam[t])
        d.polygon([(X[a], Y[a]), (X[b], Y[b]), (X[c], Y[c])], fill=tuple(int(min(255, v)) for v in col))
    return sc, cx, cy, ymid


def mark(img, sc, cx, cy, ymid):
    # 本人の右下腹部（x＝−70mm、y＝980mm。regions.js の判定で 4区分の右下腹部）
    y_mm = 980
    px, py = cx + (-70) * sc, cy - (y_mm - ymid) * sc
    glow = Image.new('RGBA', img.size, (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    r = S * 0.07
    g.ellipse([px - r, py - r, px + r, py + r], fill=(255, 210, 74, 150))
    glow = glow.filter(ImageFilter.GaussianBlur(S * 0.02))
    img.alpha_composite(glow)
    d = ImageDraw.Draw(img)
    r1 = S * 0.034
    d.ellipse([px - r1, py - r1, px + r1, py + r1], fill=(255, 225, 77, 255), outline=(255, 255, 255, 255), width=int(S * 0.008))


def make(height_frac, cy_frac):
    img = Image.new('RGBA', (S, S))
    background(img)
    m = figure(img, height_frac, cy_frac)
    mark(img, *m)
    return img.convert('RGB')  # iPhone のアイコンは透明を使わない


os.makedirs(os.path.join(ROOT, 'icons'), exist_ok=True)
full = make(0.9, 0.5)         # ふつうのアイコン（角は端末が丸める）
safe = make(0.66, 0.5)        # maskable: 中心の円（直径 80%）の中に収める
for name, img, px in [('apple-touch-icon.png', full, 180), ('icon-192.png', full, 192), ('icon-512.png', full, 512), ('icon-maskable-512.png', safe, 512)]:
    img.resize((px, px), Image.LANCZOS).save(os.path.join(ROOT, 'icons', name), optimize=True)
    print(name, px)
