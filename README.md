# 3D 部位名称アプリ — 試作 v0.17.0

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
| 正面・背面・頭部・手・足 | ボタンで、全身の正面・全身の背面・頭部の拡大・手の拡大（手のひら側）・足の拡大（足の甲側）に移る。「手」「足」は押すたびに右と左が替わり、画面の上に「右手（手のひら側）」「右足（足の甲側）」のように出る。足は、足趾の MTP・PIP・DIP（母趾は IP）を押しやすいよう、足趾の骨が画面いっぱいに入る近さで前の上から見下ろす。元データの皮膚は足趾が分かれていない（のっぺりした）形なので、足趾の先の側の皮膚を外し、足趾ごとに骨の軸に沿った丸い管（先は丸め）を作り直して、5本の足趾が手の指のように分かれて見えるようにしている（v0.13.0。v0.12.0 は切れ込みだけだった）。v0.16.0 から、足首より下の皮膚を距離の場から作り直し、足趾と足を段のない、なめらかなつながりにしている。v0.17.0 から、足の視点のあいだは左上に「足底側を見る」（足底側では「甲側を見る」）が出て、同じ足を下（少し前）から見上げる向きと甲側を替えられる。足底側では足趾が画面の上、かかと側が下で、右足は母趾が画面の右に来る |
| 層を変えても残る | 打った点・なぞった線と結果の文は、層を切り替えても消えない |
| 裏側の点・線 | 回して体の裏側に回った点・線は、薄い水色で透けて見える（見えている面の上は黄色） |
| 点・線を消す | 点・線と結果の文（と検索の強調）を消して、最初の案内に戻す |
| 検索（右上） | 部位名（皮膚の区分）と部品名（筋・骨・臓器）を、漢字・ひらがな・カタカナで探す（例: 腓骨、ひこつ、右下腹部、左季肋部、大腿直筋）。空白で区切ると両方を含むものだけ（例: 示指 左）。候補を選ぶと、その層に切り替えて場所を黄色にし、カメラが寄る（陰になったところは薄い黄色で透ける）。左右のあるものは右と左を別の候補で出す。点・線は消えない。筋・骨・臓器の部品は、前・後ろ・外側・内側・下・上のうち、覆う部品のいちばん少ない向きから見る（v0.17.0。足底の筋は下から、梨状筋・菱形筋などの深い背側の筋は後ろから） |

## 起動のしかた
- iPhone: Safari で公開 URL を開きます。共有 → 「ホーム画面に追加」で、アプリのように開けます（一度開くと、電波の無い所でも開けるように端末に保存します）。
- PC で試す: このフォルダで `python -m http.server 8790` を動かし、ブラウザで http://localhost:8790/ を開きます（ファイルを直接開くと読み込めません）。

## フォルダ
- `index.html`・`app/`（main.js＝画面と操作、regions.js＝部位名の判定、search.js＝名称検索の照合、style.css）・`sw.js`（端末への保存）
- `docs/compare/`: v0.5.0 で比べた、簡略版（約49万面）と今のモデル（約95万面）の見た目（同じ視点の画面）
- `data/`: 層ごとのモデル（`*.bin`＝位置と面、`*.json`＝部品の名前。約95万面、合計 約9.5MB、Pages の圧縮後に送る量 約5.2MB）と `landmarks.json`（判定に使う骨の目印）、`search.json`（検索の候補 920 件と読み）・`skin_regions.bin`（皮膚の頂点ごとの区分の番号）
- `vendor/three/`: three.js r187（MIT）
- `app/reading.js`: 読み仮名（慣用の読みの辞書＋BodyParts3D の読み）
- `icons/`: ホーム画面のアイコン（apple-touch-icon 180、192、512、maskable 512）。`tools/make_icons.py` で `data/skin.bin` から作る
- `99_退避/`: 使わなくなったファイル（v0.3.0 までの文字のアイコン）
- `tools/build_model.py`: BodyParts3D の OBJ から `data/` を作る道具。`tools/build_yomi.py`: 読みの辞書 `data/yomi_bp3d.json` を作る道具。`tools/build_search.mjs`: 検索の索引（`data/search.json`・`data/skin_regions.bin`）を作る道具
- 見返しの試験: `node tools/review_regions.mjs`（左右・近位/遠位・内側/外側・関節名・腹部区分の 49 項目）、`node tools/review_yomi.mjs`（全部の名前の読み。読めない字と要確認の語を出す）、`node tools/test_regions.mjs`（皮膚の頂点ごとの判定の分布）、`node tools/review_toes.mjs`（足趾の各部の甲側の皮膚が、正しい足趾の名前になるか。左右の 56 か所）

## data/ を作り直すとき
1. https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html から `isa_BP3D_4.0_obj_99.zip`（136MB）、`isa_element_parts.txt`、`partof_element_parts.txt`、`isa_parts_list.txt`、`partof_parts_list.txt` を取り、zip を `<フォルダ>/isa/` に展開します。
2. `pip install numpy trimesh fast-simplification`
3. `python -X utf8 tools/build_model.py <フォルダ>`（面の数は既定で 2倍＝今の約95万面。判定の目印は、v0.1.0 からの細かさの骨から作るので変わりません）
4. `node tools/build_search.mjs`（検索の索引。データの読み込みには `?v=版` が付くので、データを変えたら `app/main.js` の VERSION も上げます。モデルか `app/regions.js` の判定を変えたら作り直します。約1分）

## 版を上げるとき
`app/main.js` の `VERSION`、`sw.js` の `CACHE`、`index.html`（アイコン・style.css・main.js）と `manifest.webmanifest` のアイコンの `?v=` を同じ値に上げます（端末に古い版や古いアイコンが残らないように）。版は画面の「出典・注意」に出ます。
