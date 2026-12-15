"""BodyParts3D の名前一覧（kanji・kana 列）から、漢字の語→読み（ひらがな）の辞書 data/yomi_bp3d.json を作る。
使い方: python -X utf8 tools/build_yomi.py <BodyParts3D の一覧を置いたフォルダ>
"""
import json, os, re, sys
SRC = sys.argv[1]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'yomi_bp3d.json')
d = {}
for fn in ('isa_parts_list.txt', 'partof_parts_list.txt'):
    with open(os.path.join(SRC, fn), encoding='utf-8') as f:
        for line in list(f)[1:]:
            r = line.rstrip('\n').split('\t')
            if len(r) < 5:
                continue
            ks, ys = r[3].split(';'), r[4].split(';')
            for k, y in zip(ks, ys):
                k, y = k.strip(), y.strip()
                if re.search(r'[一-鿿]', k) and re.fullmatch(r'[ぁ-ゟー]+', y):
                    d.setdefault(k, y)
with open(OUT, 'w', encoding='utf-8') as f:
    json.dump(d, f, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
print(len(d))
