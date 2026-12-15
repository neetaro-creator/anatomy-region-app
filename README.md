# 3D 部位名称アプリ — 試作 v0.5.0

体の部位の名前と、傷や痛みなどの場所を医学的に正しい日本語で言い表す方法を確かめるための、iPhone の Safari で動く 3D の人体ビューアです。モデルは成人男性 1 体です。**参考表示の試作**で、名称の判定は医師・指導者の確認を受けていません。

- 公開 URL（GitHub Pages）: https://neetaro-creator.github.io/anatomy-region-app/
- リポジトリ: https://github.com/neetaro-creator/anatomy-region-app
- 調査と設計の報告: [docs/REPORT.md](docs/REPORT.md)
- 3D モデルの出典とライセンス: [ATTRIBUTION.md](ATTRIBUTION.md)（BodyParts3D, © DBCLS, CC BY 4.0）

## できること
| 操作 | 内容 |
|---|---|
| 1本指でなぞる | 人体を回す（左右は 360°） |
| 2本指 | ピンチで拡大・縮小、2本指で移動 |
| タップ | その場所の部位名と読み仮名（例: 右下腹部〈みぎかふくぶ〉、左大腿部前面・近位1/3、右示指PIP関節部、臍部〈4区分では左下腹部〉） |
| 層のつまみ | 皮膚 → 筋肉 → 臓器 → 骨格。筋・骨・臓器はタップした部品の名前（例: 左大腿直筋、右第6肋骨）と、その場所の部位名 |
| 「線でなぞって表現を作る」 | なぞった線から「左大腿部前面から左膝部を経て左下腿部前面にかけて（長さ 約39cm）」のような文と、その読み（別の行）を作る |
| 正面・背面・頭部 | ボタンで、全身の正面・全身の背面・頭部の拡大（正面から）に移る |
| 層を変えても残る | 打った点・なぞった線と結果の文は、層を切り替えても消えない |
| 画質（比較用） | 「出典・注意」の画面で 標準（約49万面）／高精細（約95万面、2倍）を切り替え。既定は標準。URL の `?q=hq`（高精細）・`?q=std`（標準）でも選べる。選んだものは端末に覚える |
| 点・線を消す | 点・線と結果の文を消して、最初の案内に戻す |

## 起動のしかた
- iPhone: Safari で公開 URL を開きます。共有 → 「ホーム画面に追加」で、アプリのように開けます（一度開くと、電波の無い所でも開けるように端末に保存します）。
- PC で試す: このフォルダで `python -m http.server 8790` を動かし、ブラウザで http://localhost:8790/ を開きます（ファイルを直接開くと読み込めません）。

## フォルダ
- `index.html`・`app/`（main.js＝画面と操作、regions.js＝部位名の判定、style.css）・`sw.js`（端末への保存）
- `data_hq/`: 高精細（面の数が約2倍）の層ごとのモデル。合計 約9.5MB。目印と読みは `data/` のものを使う
- `docs/compare/`: 標準と高精細の見た目の比べ（同じ視点の画面）
- `data/`: 層ごとのモデル（`*.bin`＝位置と面、`*.json`＝部品の名前）と `landmarks.json`（判定に使う骨の目印）。合計 約5MB
- `vendor/three/`: three.js r187（MIT）
- `app/reading.js`: 読み仮名（慣用の読みの辞書＋BodyParts3D の読み）
- `icons/`: ホーム画面のアイコン（apple-touch-icon 180、192、512、maskable 512）。`tools/make_icons.py` で `data/skin.bin` から作る
- `99_退避/`: 使わなくなったファイル（v0.3.0 までの文字のアイコン）
- `tools/build_model.py`: BodyParts3D の OBJ から `data/` を作る道具。`tools/build_yomi.py`: 読みの辞書 `data/yomi_bp3d.json` を作る道具
- 見返しの試験: `node tools/review_regions.mjs`（左右・近位/遠位・内側/外側・関節名・腹部区分の 49 項目）、`node tools/review_yomi.mjs`（全部の名前の読み。読めない字と要確認の語を出す）、`node tools/test_regions.mjs`（皮膚の頂点ごとの判定の分布）

## data/ を作り直すとき
1. https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html から `isa_BP3D_4.0_obj_99.zip`（136MB）、`isa_element_parts.txt`、`partof_element_parts.txt`、`isa_parts_list.txt`、`partof_parts_list.txt` を取り、zip を `<フォルダ>/isa/` に展開します。
2. `pip install numpy trimesh fast-simplification`
3. `python -X utf8 tools/build_model.py <フォルダ>`（高精細は `python -X utf8 tools/build_model.py <フォルダ> 2` で `data_hq/` に書きます）

## 版を上げるとき
`app/main.js` の `VERSION`、`sw.js` の `CACHE`、`index.html` と `manifest.webmanifest` のアイコンの `?v=` を同じ値に上げます（端末に古い版や古いアイコンが残らないように）。版は画面の「出典・注意」に出ます。
