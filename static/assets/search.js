(() => {
  const script = document.currentScript;
  const input = document.getElementById("q");
  const list = document.getElementById("results");
  const status = document.getElementById("search-status");
  let index = null;

  // Normalise Arabic-script variants so Kurdish/Arabic/Persian spellings match.
  const norm = (s) => (s || "").toLowerCase()
    .replace(/[ً-ٰٟـ‌‍‏‎]/g, "")
    .replace(/[يى]/g, "ی").replace(/ك/g, "ک").replace(/ة/g, "ە").replace(/ه‌/g, "ە")
    .replace(/[أإآ]/g, "ا").replace(/ؤ/g, "و").replace(/ڕ/g, "ر").replace(/ڵ/g, "ل")
    .replace(/[٠-٩]/g, (d) => "٠١٢٣٤٥٦٧٨٩".indexOf(d));
  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  async function load() {
    if (index) return index;
    status.textContent = "چاوەڕێ بکە…";
    const res = await fetch(script.dataset.index);
    index = (await res.json()).map((d) => ({ ...d, _t: norm(d.t), _m: norm([d.a, d.c, d.k].join(" ")), _b: norm(d.e + " " + d.b) }));
    status.textContent = "";
    return index;
  }

  function run(q) {
    const terms = norm(q).split(/\s+/).filter(Boolean);
    if (!terms.length) { list.innerHTML = ""; status.textContent = ""; return; }
    const hits = [];
    for (const d of index) {
      let score = 0, ok = true;
      for (const t of terms) {
        const s = (d._t.includes(t) ? 10 : 0) + (d._m.includes(t) ? 5 : 0) + (d._b.includes(t) ? 1 : 0);
        if (!s) { ok = false; break; }
        score += s;
      }
      if (ok) hits.push([score, d]);
    }
    hits.sort((a, b) => b[0] - a[0]);
    status.textContent = hits.length ? `${hits.length.toLocaleString("ar-IQ")} ئەنجام` : "هیچ ئەنجامێک نەدۆزرایەوە.";
    list.innerHTML = hits.slice(0, 60).map(([, d]) =>
      `<li><a href="${d.u}">${esc(d.t)}</a><p>${esc(d.e)}</p><span class="muted">${esc([d.a, d.c, d.d].filter(Boolean).join(" · "))}</span></li>`).join("");
  }

  let timer;
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(async () => { await load(); run(input.value); history.replaceState(null, "", "?q=" + encodeURIComponent(input.value)); }, 150); });
  const initial = new URLSearchParams(location.search).get("q");
  if (initial) { input.value = initial; load().then(() => run(initial)); }
})();
