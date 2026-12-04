// Card table / image grid for the Streamlit app (st.components.v2).
// Sorting happens here in the browser; empty values always sort last.
// All card text is inserted with textContent, never innerHTML.

const SYMBOLS = "https://svgs.scryfall.io/card-symbols/";

// Module scope survives Streamlit reruns, so sort/view/selection persist.
// Each table (data.table_id) keeps its own state.
const states = {};

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}

function symbol(code) {
  // "{W/U}" -> "WU.svg", "{2}" -> "2.svg"; anything odd is shown as text.
  const name = code.replace(/[{}\/]/g, "").toUpperCase();
  if (!/^[A-Z0-9]{1,4}$/.test(name)) return el("span", null, code);
  const img = el("img", "sym");
  img.src = SYMBOLS + name + ".svg";
  img.alt = code;
  img.title = code;
  return img;
}

function manaCost(cost) {
  const wrap = el("span", "mana");
  (cost || "").split(" // ").forEach((part, i) => {
    if (i) wrap.appendChild(el("span", "sep", "//"));
    (part.match(/\{[^}]+\}/g) || []).forEach((s) => wrap.appendChild(symbol(s)));
  });
  return wrap;
}

function identity(id) {
  const wrap = el("span", "mana");
  if (!id || id === "?") return wrap;
  for (const c of id) wrap.appendChild(symbol("{" + c + "}"));
  return wrap;
}

function isEmpty(v) {
  return v === null || v === undefined || v === "" || (typeof v === "number" && isNaN(v));
}

function compare(a, b, kind) {
  if (typeof a === "number" && typeof b === "number") return a - b;
  if (kind === "bool") return (b ? 1 : 0) - (a ? 1 : 0);
  return String(a).localeCompare(String(b), undefined, { sensitivity: "base" });
}

function sortRows(rows, col, dir) {
  if (!col) return rows.slice();
  const key = col.sort_key || col.key;
  const filled = rows.filter((r) => !isEmpty(r[key]));
  const empty = rows.filter((r) => isEmpty(r[key]));
  filled.sort((x, y) => {
    const c = compare(x[key], y[key], col.kind);
    return dir === "desc" ? -c : c;
  });
  return filled.concat(empty); // empties last in both directions
}

function cell(row, col) {
  // Widths for text columns come from a per-table <style> (see layoutColumns).
  const td = el("td", "k-" + col.kind + " c-" + col.key);
  const v = row[col.key];
  switch (col.kind) {
    case "name": {
      const name = el("span", "name", v);
      name.title = v; // full name on hover when it's cut off
      td.appendChild(name);
      if (row.draft) {
        const b = el("span", "badge", "draft");
        b.title = "Auto-filled from the rules text and not reviewed yet";
        td.appendChild(b);
      }
      if (row.uri) {
        const a = el("a", "ext", "↗");
        a.href = row.uri;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.title = "Open on Scryfall";
        a.addEventListener("click", (e) => e.stopPropagation());
        td.appendChild(a);
      }
      break;
    }
    case "mana": td.appendChild(manaCost(v)); break;
    case "identity": td.appendChild(identity(v)); break;
    case "num": td.textContent = isEmpty(v) ? "" : Number(v).toFixed(2); break;
    case "count": td.textContent = isEmpty(v) ? "" : String(+Number(v).toFixed(2)); break;
    case "bool": td.textContent = v ? "✓" : ""; break;
    case "price": td.textContent = isEmpty(v) ? "" : "$" + Number(v).toFixed(2); break;
    default:
      td.textContent = isEmpty(v) ? "" : String(v);
      td.title = td.textContent; // full text when it's cut off
  }
  return td;
}

// Text columns start at their median width (width_ch). Spare room in the
// window goes to the columns that are cutting text off, in proportion to
// how much they cut, until their longest value fits; anything left after
// that widens Name. Numeric columns never grow, so no gaps between columns.
function layoutColumns(root, wrap, cols, rows, styleEl) {
  const text = cols.filter((c) => c.width_ch && (c.kind === "text" || c.kind === "name"));
  if (!text.length) return;
  const probe = el("span", null, "0000000000");
  probe.style.cssText = "position:absolute;visibility:hidden;white-space:nowrap";
  root.appendChild(probe);
  const ch = probe.getBoundingClientRect().width / 10 || 8;
  probe.remove();

  const rule = (c, px) => c.kind === "name"
    ? `.c-${c.key} .name { max-width: ${Math.floor(px)}px; }`
    : `td.c-${c.key} { max-width: ${Math.floor(px)}px; }`;
  const base = Object.fromEntries(text.map((c) => [c.key, c.width_ch * ch]));
  const need = {};
  for (const c of text) {
    const longest = rows.reduce((m, r) => Math.max(m, String(r[c.key] ?? "").length), 0);
    need[c.key] = Math.max(0, (longest + 1) * ch - base[c.key]);
  }
  // Width of the table if each text column gets `share` (0..1) of what it needs.
  const table = wrap.querySelector("table");
  const apply = (share) => {
    styleEl.textContent = text.map((c) => rule(c, base[c.key] + need[c.key] * share)).join("\n");
  };
  const measure = (share) => { apply(share); return table.offsetWidth; };

  const room = root.clientWidth - 2; // 2px for the border
  // Rows that decide column widths: the longest value in each column.
  const trs = table.tBodies[0].rows;
  const reps = new Set();
  for (const c of cols) {
    let best = 0, bestLen = -1;
    rows.forEach((r, i) => {
      const len = String(r[c.key] ?? "").length + (c.kind === "name" && r.draft ? 6 : 0);
      if (len > bestLen) { bestLen = len; best = i; }
    });
    reps.add(best);
  }
  for (const i of reps) trs[i] && trs[i].classList.add("rep");
  table.classList.add("measuring");
  try {
    const w0 = measure(0);
    if (w0 >= room) return; // narrow window: median widths, headers may wrap
    const w1 = measure(1);
    let share = 1;
    if (w1 > room) {
      // Width grows roughly in step with share: aim for the room, then trim.
      share = (room - w0) / (w1 - w0);
      for (let i = 0; i < 6 && measure(share) > room; i++) share *= 0.95;
    }
    // Everything fits and there's still room: give it to Name, not the gaps.
    const left = room - measure(share);
    const nameTh = table.querySelector("th.c-name");
    if (share === 1 && left > 1 && nameTh) {
      styleEl.textContent += `\nth.c-name { width: ${nameTh.offsetWidth + left}px; }`;
    }
  } finally {
    table.classList.remove("measuring");
    for (const i of reps) trs[i] && trs[i].classList.remove("rep");
  }
}

export default function (component) {
  const { data, setTriggerValue, parentElement } = component;
  const tableId = data.table_id || "default";
  const state = (states[tableId] ||= {
    sortKey: null, dir: "asc", view: "table", selected: null, reset: null,
  });
  const cols = data.columns;
  const allCols = data.sortable;
  const reset = data.reset !== state.reset; // "Clear filters" was pressed
  state.reset = data.reset;
  if (reset) { state.selected = null; state.scrollTop = 0; state.scrollLeft = 0; }
  if (reset || !state.sortKey || !allCols.some((c) => c.key === state.sortKey)) {
    state.sortKey = data.default_sort;
    state.dir = "asc";
  }
  // When the page keeps the sort in its URL (data.sort), that is the truth.
  if (data.sort) {
    if (allCols.some((c) => c.key === data.sort.sort)) state.sortKey = data.sort.sort;
    state.dir = data.sort.dir;
    state.view = data.sort.view;
  }
  const report = () => {
    if (data.sort) setTriggerValue("sorted", { sort: state.sortKey, dir: state.dir, view: state.view });
  };

  let root = parentElement.querySelector(".lr-root");
  if (!root) {
    root = el("div", "lr-root");
    parentElement.appendChild(root);
  }

  const preview = el("img", "preview");
  const select = (row) => {
    state.selected = row.id;
    setTriggerValue("clicked", row.id);
    render();
  };
  const hoverPreview = (node, row) => {
    if (!row.image) return;
    node.addEventListener("mouseenter", () => { preview.src = row.image; preview.style.display = "block"; });
    node.addEventListener("mousemove", (e) => {
      // Show the card above or below the hovered row (whichever has more room),
      // never on top of it, so the whole row stays readable.
      const gap = 8, maxH = 340, ratio = 244 / 340;
      const row = node.getBoundingClientRect();
      const below = window.innerHeight - row.bottom - gap * 2;
      const above = row.top - gap * 2;
      const h = Math.max(120, Math.min(maxH, Math.max(below, above)));
      const w = Math.round(h * ratio);
      const y = below >= above ? row.bottom + gap : row.top - gap - h;
      const x = Math.max(gap, Math.min(e.clientX - w / 2, window.innerWidth - w - gap));
      preview.style.width = w + "px";
      preview.style.left = x + "px";
      preview.style.top = y + "px";
    });
    node.addEventListener("mouseleave", () => { preview.style.display = "none"; });
  };

  function toolbar() {
    const bar = el("div", "bar");
    const label = el("label", null, "Sorted by ");
    label.style.display = "inline-flex";
    label.style.alignItems = "center";
    label.style.gap = "6px";
    const sel = el("select");
    for (const c of allCols) {
      const o = el("option", null, c.label);
      o.value = c.key;
      if (c.key === state.sortKey) o.selected = true;
      sel.appendChild(o);
    }
    sel.addEventListener("change", () => { state.sortKey = sel.value; state.dir = "asc"; toTop(); render(); report(); });
    label.appendChild(sel);
    const dir = el("button", "btn", state.dir === "asc" ? "↑ Low to high" : "↓ High to low");
    dir.title = "Empty values always go last";
    dir.addEventListener("click", () => { state.dir = state.dir === "asc" ? "desc" : "asc"; toTop(); render(); report(); });
    const views = el("div", "seg");
    for (const v of ["table", "images"]) {
      const b = el("button", "btn" + (state.view === v ? " on" : ""), v === "table" ? "Table" : "Images");
      b.addEventListener("click", () => { state.view = v; render(); report(); });
      views.appendChild(b);
    }
    bar.append(label, dir, el("span", "grow"), views);
    return bar;
  }

  function table(rows) {
    const wrap = el("div", "scroll");
    const t = el("table");
    const thead = el("thead");
    const hr = el("tr");
    for (const c of cols) {
      const th = el("th", "k-" + c.kind + " c-" + c.key);
      const active = c.key === state.sortKey;
      th.appendChild(el("span", null, c.label));
      th.appendChild(el("span", "arrow" + (active ? " on" : ""), active ? (state.dir === "asc" ? "▲" : "▼") : "▲"));
      th.title = c.help + "\n\nClick to sort (empty values always last).";
      th.addEventListener("click", () => {
        if (state.sortKey === c.key) state.dir = state.dir === "asc" ? "desc" : "asc";
        else { state.sortKey = c.key; state.dir = "asc"; }
        toTop();
        render();
        report();
      });
      hr.appendChild(th);
    }
    thead.appendChild(hr);
    const tbody = el("tbody");
    for (const r of rows) {
      const tr = el("tr", r.id === state.selected ? "sel" : "");
      if (!r.scored) tr.classList.add("unscored");
      for (const c of cols) tr.appendChild(cell(r, c));
      tr.addEventListener("click", () => select(r));
      hoverPreview(tr, r);
      tbody.appendChild(tr);
    }
    t.append(thead, tbody);
    wrap.appendChild(t);
    // Remember where the list is scrolled, so a rerun (e.g. opening a card)
    // doesn't jump it back to the top.
    wrap.addEventListener("scroll", () => {
      state.scrollTop = wrap.scrollTop;
      state.scrollLeft = wrap.scrollLeft;
    });
    return wrap;
  }

  function toTop() {
    state.scrollTop = 0;
  }

  function grid(rows) {
    const g = el("div", "grid");
    const sortCol = allCols.find((c) => c.key === state.sortKey);
    for (const r of rows) {
      const card = el("div", "tile" + (r.id === state.selected ? " sel" : ""));
      if (r.image) {
        const img = el("img");
        img.src = r.image;
        img.alt = r.name;
        img.loading = "lazy";
        card.appendChild(img);
      } else {
        card.appendChild(el("div", "noimg", r.name));
      }
      card.appendChild(el("div", "tname", r.name));
      const v = sortCol ? r[sortCol.key] : null;
      const shown = isEmpty(v) ? "—" : (typeof v === "number" ? +v.toFixed(2) : String(v));
      card.appendChild(el("div", "tscore", sortCol ? `${sortCol.label}: ${shown}` : ""));
      card.addEventListener("click", () => select(r));
      g.appendChild(card);
    }
    return g;
  }

  function render() {
    const col = allCols.find((c) => c.key === state.sortKey);
    const rows = sortRows(data.rows, col, state.dir);
    root.replaceChildren(toolbar());
    if (!rows.length) root.appendChild(el("p", "empty", "No cards match these filters."));
    else if (state.view === "table") {
      const wrap = table(rows);
      const widthStyle = el("style");
      root.append(widthStyle, wrap);
      const relayout = () => layoutColumns(root, wrap, cols, rows, widthStyle);
      relayout();
      // Re-fit when the window (or sidebar) changes size.
      root._relayout = relayout;
      if (!root._resizeObserver) {
        let lastWidth = root.clientWidth;
        root._resizeObserver = new ResizeObserver(() => {
          if (Math.abs(root.clientWidth - lastWidth) < 2) return;
          lastWidth = root.clientWidth;
          root._relayout && root._relayout();
        });
        root._resizeObserver.observe(root);
      }
      wrap.scrollTop = state.scrollTop || 0;
      wrap.scrollLeft = state.scrollLeft || 0;
    } else root.appendChild(grid(rows));
    root.appendChild(preview);
  }

  render();
}
