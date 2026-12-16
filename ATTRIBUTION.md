# 出典とライセンス

## 3D モデル（data/ の中身）

**BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International.**

- 出典: BodyParts3D（ライフサイエンス統合データベースセンター DBCLS）、版 4.0（`isa_BP3D_4.0_obj_99.zip`・`partof_BP3D_4.0_obj_99.zip`）
  - ダウンロード: https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html
  - ライセンス: https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html （CC BY 4.0。2026-12-15 に確認。表示の文言はこの頁の指定どおり）
  - CC BY 4.0 の本文: https://creativecommons.org/licenses/by/4.0/
- 日本語名: 同じ配布物の `isa_parts_list.txt`・`partof_parts_list.txt`（kanji 列）。左右・番号・〜頭・〜部の名前は、`tools/build_model.py` の規則で英語名から組み立てたものがあります（例: `Right fourth rib` → `右第4肋骨`）。

- 読み仮名: `data/yomi_bp3d.json` は同じ名前一覧の kana 列から取り出したものです（`tools/build_yomi.py`）。アプリでは、慣用の読みの手書きの辞書（`app/reading.js`）を優先し、BodyParts3D の読みで足りない語を補います（例: 一覧の「尺骨＝しゃくこつ」は、慣用の「しゃっこつ」に直して出しています）。

### 改変の内容（CC BY 4.0 の「変更したことの表示」）
`tools/build_model.py` で次のように変えています。
1. 形の簡略化: 頂点を減らしました（fast-simplification。皮膚 7万面、骨 約15万面、筋 約21万面、臓器 約6.5万面）。
2. 座標の変換: BodyParts3D の (X 左, Y 後, Z 上) を three.js の (x 左, y 上, z 前) に変え、足の裏を y=0 にしました。単位は mm のままです。
3. 層への組み直し: 皮膚（FMA7163）、筋（FMA5022 muscle organ と、筋の部分〈〜頭・〜部〉）、骨格（FMA5018 bone organ・軟骨・胸骨）、臓器（part-of の分類で臓器ごとに合わせたもの）。歯・血管・神経は入れていません。
4. 肺: 元データに肺の実質の形が無いため、気管支樹と肺血管の外形の凸包で近似しました。実際の肺の形ではありません。
5. 肝臓: 肝静脈区域（Hepatovenous segment I〜IX）と尾状葉を合わせたものです。

## 足趾の皮膚の作り直し
v0.13.0 から、元データでは足趾が分かれていない皮膚のうち、足趾の基節骨の半ばより先を外し、足趾ごとに作り直した皮膚に替えています。足趾の骨の軸を芯にして、元の皮膚から測った太さ（上・下・左右）で丸い管を作り、先を丸めています。足と管の境目は、まわりの皮膚の点をならしています（`tools/build_model.py` の rebuild_toes）。足趾の形は元データの皮膚そのものではありません。v0.12.0 の切れ込み（separate_toes）は使っていません。

v0.16.0 から、足首（足の裏から 120mm）より下の皮膚全体を作り直しています。元の皮膚から距離の場（各点から皮膚までの距離）を作り、足趾の付け根より先を細らせてから、足趾ごとの管（関節のふくらみと趾腹を少し加えたもの）となめらかに合わせ、その 0 の面を取り出しています（marching cubes。`tools/build_model.py` の rebuild_feet）。足の甲・足の裏・かかとの形は元の皮膚に沿っていますが、面は元データの面そのものではありません。
あわせて、皮膚の点の位置を 0.1mm 刻みで持つようにしました（ほかの層は 1mm 刻み）。

## 手と足の細かさ
v0.14.0 から、皮膚の手首より先（v0.15.0 までは足首より先も）と、手・足の骨（手根骨・中手骨・指骨、足根骨・中足骨・趾骨）は、元データを簡略化せずに使っています。v0.15.0 から、手・足の筋（名前に手・足・指・母指・母趾などを含む 78 部品。前腕・下腿から手・足へ続く長い筋も含む）も簡略化していません（ほかは簡略化しています）。

## 手の指
v0.8.0 から、元データでは少し曲がっている手の指（MP・PIP・DIP、母指は MP・IP）を、関節を中心に回してまっすぐに伸ばしています（骨・筋・皮膚をそろえて動かしています）。

## モデルの細かさ
v0.6.0 から、元データを v0.1.0 の約2倍の面の数（約95万面）まで簡略化したものを使っています。改変の中身は上と同じです。

## 左右の名前の直し（v0.9.0）
元データで左右の名前が逆になっていた4つの部品（短母指屈筋 FJ1469・FJ1469M、中咽頭収縮筋 FJ2742・FJ2754）は、部品の位置に合わせて名前の左右を入れ替えています（`tools/build_model.py` の SIDE_FIX。形と位置は変えていません）。

## 名称検索の候補
`data/search.json` と `data/skin_regions.bin` は、上の改変をした BodyParts3D の部品名と皮膚の形から作った検索の索引です（`tools/build_search.mjs`）。左右の付かない名前で体の右と左に分かれている部品（外肋間筋など）は「右〜」「左〜」の名前に、長頭・短頭などの部分にしか分かれていない筋は、まとめた名前（上腕二頭筋など）の候補にしています。

## ホーム画面のアイコン
`icons/` のアイコンは、上の改変をした BodyParts3D の皮膚を正面から描いた絵です（tools/make_icons.py）。同じく CC BY 4.0 の表示の対象です。

## プログラム
- このリポジトリのプログラム（app/、tools/、index.html、sw.js）: MIT License（LICENSE）
- three.js r187（vendor/three/）: MIT License（vendor/three/LICENSE）
