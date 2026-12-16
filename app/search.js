// 名称検索（画面から切り離した純粋な計算。node でも試験できる）
// 候補は data/search.json（tools/build_search.mjs で作る）。漢字・ひらがな・カタカナのどれで打っても探せる。
// 空白で区切ると、全部の語を含むものだけ出す（例：「腓骨 左」）。

// 比べる前にそろえる：全角英数→半角、カタカナ→ひらがな、大文字→小文字、空白・かっこ・中黒を外す
export function norm(s) {
  return String(s).normalize('NFKC').toLowerCase()
    .replace(/[ァ-ヶ]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0x60))
    .replace(/[\s()（）・、，,。]/g, '');
}

const SIDE = /^(右|左|みぎ|ひだり)/;
export function makeIndex(items) {
  return items.map((it, i) => {
    const kn = norm(it.n), ky = norm(it.y || '');
    const side = /^右/.test(it.n) ? 0 : /^左/.test(it.n) ? 1 : 2;
    return { ...it, i, kn, ky, bn: kn.replace(SIDE, ''), by: ky.replace(SIDE, ''), side };
  });
}

const LAYER_ORDER = { skin: 0, muscle: 1, bone: 2, organ: 3 };
export function search(index, q, max = 40) {
  const toks = String(q).split(/[\s　]+/).map(norm).filter(Boolean);
  if (!toks.length) return [];
  const hits = [];
  for (const it of index) {
    let score = 0, ok = true;
    for (const t of toks) {
      // 「左」「右」「ひだり」「みぎ」だけの語は、左右をしぼる語として扱う
      if (/^(右|みぎ)$/.test(t)) { if (it.side !== 0) { ok = false; break; } continue; }
      if (/^(左|ひだり)$/.test(t)) { if (it.side !== 1) { ok = false; break; } continue; }
      if (!it.kn.includes(t) && !it.ky.includes(t)) { ok = false; break; }
      if (it.bn === t || it.by === t || it.kn === t || it.ky === t) score += 0; // 名前そのもの（左右は除いて）
      else if (it.bn.startsWith(t) || it.by.startsWith(t) || it.kn.startsWith(t) || it.ky.startsWith(t)) score += 1; // 頭が合う
      else score += 2; // 途中に含む
    }
    if (ok) hits.push({ it, score });
  }
  hits.sort((a, b) => a.score - b.score || a.it.bn.length - b.it.bn.length || (a.it.bn < b.it.bn ? -1 : a.it.bn > b.it.bn ? 1 : 0)
    || a.it.side - b.it.side || LAYER_ORDER[a.it.l] - LAYER_ORDER[b.it.l]);
  return hits.slice(0, max).map((h) => h.it);
}
