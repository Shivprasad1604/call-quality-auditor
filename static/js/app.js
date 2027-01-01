// Adds movement and shortcuts to pages that already work without it.
// It never calculates a score or a count: every number comes from Python.

const root = document.documentElement;
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const one = (selector, from = document) => from.querySelector(selector);
const all = (selector, from = document) => [...from.querySelectorAll(selector)];
// Background waves and other parts listen for this small "something happened" signal.
const pulse = (strength = 1) => dispatchEvent(new CustomEvent("signal", { detail: strength }));
const clamp = (value, low, high) => Math.max(low, Math.min(high, value));

// Change the page with a soft cross-fade where the browser supports it.
// A short fade for table changes. A full page transition here would block clicks while it runs.
function swap(box, change) {
  change();
  if (!calm.matches) box.animate([{ opacity: .35, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }], { duration: 220, easing: "cubic-bezier(.2, .8, .2, 1)" });
}
function morph(change) {
  if (document.startViewTransition && !calm.matches) document.startViewTransition(change);
  else change();
}

// ---------- Theme and menu ----------
all("[data-theme-toggle]").forEach((button) => button.addEventListener("click", () => {
  const next = root.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem("theme", next);
  morph(() => { root.dataset.theme = next; });
}));
one("[data-collapse]").addEventListener("click", () => {
  const small = root.classList.toggle("menu-small");
  localStorage.setItem("menu", small ? "small" : "full");
});
all("[data-menu]").forEach((item) => item.addEventListener("click", () => root.classList.toggle("menu-open")));

// ---------- Numbers count up to the value already on the page ----------
if (!calm.matches) all("[data-count]").forEach((node) => {
  const target = Number(node.textContent), start = performance.now();
  if (!target) return;
  const step = (now) => {
    const part = clamp((now - start) / 600, 0, 1);
    node.textContent = Math.round(target * (1 - (1 - part) ** 3));
    if (part < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
});

// ---------- Tooltips: any element with data-tip ----------
const tip = one("#tip");
function showTip(target) {
  tip.replaceChildren(Object.assign(document.createElement("b"), { textContent: target.dataset.tip }));
  if (target.dataset.tipNote) tip.append(Object.assign(document.createElement("span"), { textContent: target.dataset.tipNote }));
  tip.hidden = false;
  const box = target.getBoundingClientRect(), size = tip.getBoundingClientRect();
  const top = box.top - size.height - 8;
  tip.style.left = `${clamp(box.left + box.width / 2 - size.width / 2, 8, innerWidth - size.width - 8)}px`;
  tip.style.top = `${top < 8 ? box.bottom + 8 : top}px`;
}
for (const name of ["pointerover", "focusin"]) document.addEventListener(name, (event) => {
  const target = event.target.closest?.("[data-tip]");
  if (target) showTip(target); else tip.hidden = true;
});
document.addEventListener("scroll", () => { tip.hidden = true; }, { passive: true, capture: true });

// ---------- Search (Ctrl+K) ----------
const palette = one("#palette"), search = one("input", palette), list = one("#palette-list");
const pageLinks = [...list.children];
let calls = null, active = 0;

async function openSearch() {
  if (palette.open) return;
  palette.showModal();
  search.value = "";
  drawSearch();
  if (calls) return;
  try { calls = await (await fetch("/search.json")).json(); } catch { calls = []; }
  drawSearch();
}
function callLink(call) {
  const item = document.createElement("li"), link = document.createElement("a");
  item.setAttribute("role", "option");
  link.href = call.link;
  link.tabIndex = -1;
  const dot = Object.assign(document.createElement("i"), { className: { "High risk": "bad", "Needs review": "warn" }[call.risk] || "ok" });
  const title = Object.assign(document.createElement("b"), { textContent: call.id, className: "num" });
  const note = Object.assign(document.createElement("span"), { textContent: `${call.risk}. ${call.reason}` });
  link.append(dot, title, note);
  item.append(link);
  return item;
}
function drawSearch() {
  const words = search.value.toLowerCase().split(/\s+/).filter(Boolean);
  const hit = (text) => words.every((word) => text.toLowerCase().includes(word));
  const pages = pageLinks.filter((item) => hit(item.textContent));
  const found = (calls || []).filter((c) => hit([c.id, c.agent, c.language, c.risk, c.reason].join(" ")));
  list.replaceChildren(...pages, ...found.slice(0, words.length ? 12 : 5).map(callLink));
  if (!list.children.length) list.append(Object.assign(document.createElement("li"), { className: "none", textContent: "Nothing matches. Try an agent ID or a language." }));
  choose(0);
}
function choose(index) {
  const items = all("a", list);
  active = clamp(index, 0, Math.max(items.length - 1, 0));
  items.forEach((item, i) => item.parentElement.setAttribute("aria-selected", i === active));
  items[active]?.scrollIntoView({ block: "nearest" });
}
all("[data-search]").forEach((button) => button.addEventListener("click", openSearch));
search.addEventListener("input", drawSearch);
palette.addEventListener("click", (event) => { if (event.target === palette) palette.close(); });
palette.addEventListener("keydown", (event) => {
  if (event.key === "ArrowDown") choose(active + 1);
  else if (event.key === "ArrowUp") choose(active - 1);
  else if (event.key === "Enter") all("a", list)[active]?.click();
  else return;
  event.preventDefault();
});

// ---------- Keyboard shortcuts ----------
document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") { event.preventDefault(); openSearch(); return; }
  if (event.key === "Escape") root.classList.remove("menu-open");
  if (event.ctrlKey || event.metaKey || event.altKey || palette.open || event.target.closest("input, textarea, select")) return;
  const key = event.key.toLowerCase();
  if (key === "/") { event.preventDefault(); openSearch(); }
  if (key === "n") location.href = "/check";
  if (key === "j" || key === "k") one(`[data-step="${key === "j" ? 1 : -1}"]`)?.click();
});

// ---------- Overview: filters, sorting and evidence rows ----------
const filters = one("form[data-live]");
if (filters) {
  let latest = 0;
  filters.addEventListener("change", async () => {
    const turn = ++latest, results = one(filters.dataset.live);
    const query = new URLSearchParams([...new FormData(filters)].filter(([, value]) => value));
    const address = query.size ? `/?${query}` : "/";
    results.classList.add("loading");
    try {
      const html = await (await fetch(address)).text();
      if (turn !== latest) return;  // a newer choice was made while waiting
      const fresh = one(filters.dataset.live, new DOMParser().parseFromString(html, "text/html"));
      swap(results, () => { results.replaceChildren(...fresh.childNodes); syncCharts(); });
      pulse();
      history.replaceState(null, "", address);
    } catch { location.href = address; }
    results.classList.remove("loading");
  });
}
// The charts, the headline cards and the table all show the same selection.
function syncCharts() {
  const risk = filters.elements.risk.value, shown = new Set(all("tbody[data-call]").map((row) => row.dataset.call));
  all("[data-pick]").forEach((link) => link.classList.toggle("picked", Boolean(risk) && link.dataset.pick === risk));
  all(".spread-stack a").forEach((block) => block.classList.toggle("out", !shown.has(block.dataset.id)));
}
if (filters) {
  syncCharts();
  // A card, a donut slice or a legend row filters the table. Choosing it again clears the filter.
  all("[data-pick]").forEach((link) => link.addEventListener("click", (event) => {
    event.preventDefault();
    const select = filters.elements.risk;
    if (!link.dataset.pick) filters.querySelectorAll("select").forEach((s) => { s.value = ""; });
    else select.value = select.value === link.dataset.pick ? "" : link.dataset.pick;
    select.dispatchEvent(new Event("change", { bubbles: true }));
  }));
  const center = one("[data-ring-center]");
  const setCenter = (slice) => {
    const [number, word] = center.children;
    number.textContent = slice ? slice.dataset.center : number.dataset.rest;
    word.textContent = slice ? slice.dataset.centerNote : word.dataset.rest;
  };
  // Pointing at a risk or a call lights up the same thing everywhere else.
  const light = (event) => {
    const call = event.target.closest?.("[data-id], tbody[data-call]"), group = event.target.closest?.("[data-pick][data-risk]");
    const id = call && (call.dataset.id || call.dataset.call), risk = group && group.dataset.risk;
    all(".lit").forEach((node) => node.classList.remove("lit"));
    one("main").classList.toggle("focusing", Boolean(id || risk));
    if (id) all(`[data-id="${CSS.escape(id)}"], tbody[data-call="${CSS.escape(id)}"]`).forEach((node) => node.classList.add("lit"));
    if (risk) all(`[data-risk="${risk}"]`).forEach((node) => node.classList.add("lit"));
    setCenter(risk ? one(`.ring [data-risk="${risk}"]`) : null);
  };
  document.addEventListener("pointerover", light);
  document.addEventListener("focusin", light);
}
document.addEventListener("click", (event) => {
  const expand = event.target.closest("[data-expand]"), sort = event.target.closest("[data-sort]");
  const row = event.target.closest(".call-row");
  if (expand) {
    const open = expand.getAttribute("aria-expanded") !== "true";
    expand.setAttribute("aria-expanded", open);
    document.getElementById(expand.getAttribute("aria-controls")).hidden = !open;
    if (open) pulse(.5);
  } else if (sort) {
    const table = sort.closest("table"), head = sort.closest("th"), key = sort.dataset.sort;
    const down = head.getAttribute("aria-sort") === "ascending";
    all("th[aria-sort]", table).forEach((th) => th.removeAttribute("aria-sort"));
    head.setAttribute("aria-sort", down ? "descending" : "ascending");
    const rows = all("tbody", table).sort((a, b) =>
      a.dataset[key].localeCompare(b.dataset[key], "en", { numeric: true }) * (down ? -1 : 1));
    swap(table, () => table.append(...rows));
  } else if (row && !event.target.closest("a, button") && !getSelection().toString()) {
    one(".call-link", row).click();
  }
});

// The call ID travels from the table to the title of the next page.
document.addEventListener("click", (event) => {
  const link = event.target.closest(".call-link");
  if (link) link.style.viewTransitionName = "call-title";
}, true);
addEventListener("pageshow", () => all(".call-link").forEach((link) => link.style.removeProperty("view-transition-name")));

// Heatmap: show which row and column a cell belongs to.
all(".heat").forEach((table) => table.addEventListener("pointerover", (event) => {
  const index = event.target.closest("td")?.cellIndex;
  all("tr", table).forEach((row) => [...row.cells].forEach((cell, i) => cell.classList.toggle("col", i === index)));
}));
all(".heat").forEach((table) => table.addEventListener("pointerleave", () => all(".col", table).forEach((cell) => cell.classList.remove("col"))));

// ---------- Insights: switch between share and number ----------
all("[data-chart]").forEach((chart) => all("[data-mode]", chart).forEach((button) => button.addEventListener("click", () => {
  const mode = button.dataset.mode, box = one(".ranked", chart);
  all("[data-mode]", chart).forEach((b) => b.setAttribute("aria-pressed", b === button));
  const key = mode === "share" ? "share" : "countValue";
  const rows = all(".ranked-row", box).sort((a, b) => b.dataset[key] - a.dataset[key]);
  morph(() => { chart.dataset.chart = mode; box.append(...rows); });
})));

// ---------- Agents: a heatmap cell opens its evidence ----------
all("[data-open]").forEach((cell) => cell.addEventListener("click", (event) => {
  const target = document.getElementById(cell.dataset.open);
  if (!target) return;
  event.preventDefault();
  target.open = true;
  focusOn(target);
}));
function focusOn(target) {
  target.scrollIntoView({ behavior: calm.matches ? "auto" : "smooth", block: "center" });
  target.classList.remove("flash");
  requestAnimationFrame(() => target.classList.add("flash"));
}

// ---------- Evaluation: tabs and the comparison chart ----------
const tabs = all("[data-tab]");
function showTab(tab) {
  tabs.forEach((t) => {
    t.setAttribute("aria-selected", t === tab);
    t.tabIndex = t === tab ? 0 : -1;
    document.getElementById(t.dataset.tab).hidden = t !== tab;
  });
}
tabs.forEach((tab, i) => {
  tab.addEventListener("click", () => morph(() => showTab(tab)));
  tab.addEventListener("keydown", (event) => {
    const move = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (move) { const next = tabs[(i + move + tabs.length) % tabs.length]; next.focus(); next.click(); }
  });
});
if (tabs.length) showTab(tabs[0]);
all("[data-compare]").forEach((chart) => all("[data-measure]", chart).forEach((button) => button.addEventListener("click", () => {
  const n = button.dataset.measure, note = one("[data-measure-note]", chart);
  all("[data-measure]", chart).forEach((b) => b.setAttribute("aria-pressed", b === button));
  all("[data-widths]", chart).forEach((bar) => bar.style.setProperty("--w", `${bar.dataset.widths.split(",")[n]}%`));
  all("[data-texts]", chart).forEach((text) => { text.textContent = text.dataset.texts.split("|")[n]; });
  note.textContent = note.dataset.notes.split("|")[n];
})));

// ---------- Conversation inspector ----------
const inspector = one("[data-inspector]");
if (inspector) {
  const bars = all(".timeline-bars a", inspector), lines = all(".transcript li", inspector);
  const checks = all(".check", inspector), marked = lines.filter((line) => line.classList.contains("evidence"));
  const sheet = one("[data-sheet]", inspector), panel = one(".checks", inspector);
  const label = one("[data-step-label]", inspector);

  // Light up every line that a check quotes.
  function highlight(check) {
    const numbers = check?.open ? check.dataset.lines.split(",") : [];
    for (const node of [...lines, ...bars]) node.classList.toggle("linked", numbers.includes(node.dataset.turn));
  }
  function toLine(number) {
    const line = document.getElementById(`line-${number}`);
    if (!line) return;
    bars.forEach((bar) => bar.classList.toggle("current", bar.dataset.turn === String(number)));
    focusOn(line);
    pulse(line.classList.contains("evidence") ? 1 : .4);
    setSheet(false);
    const at = marked.indexOf(line);
    if (label && at >= 0) label.textContent = `${at + 1} of ${marked.length} marked lines`;
    const check = checks.find((c) => c.dataset.lines.split(",").includes(String(number)) && !c.matches(".ok, .na"));
    if (check && !checks.some((c) => c.open && c.dataset.lines.split(",").includes(String(number)))) check.open = true;
  }
  function toCheck(id, jump) {
    const check = document.getElementById(id);
    if (!check) return;
    check.open = true;
    setSheet(true);
    check.scrollIntoView({ behavior: calm.matches ? "auto" : "smooth", block: "nearest" });
    if (jump && check.dataset.lines) { toLine(check.dataset.lines.split(",")[0]); setSheet(true); }
  }
  function setSheet(open) {
    panel.classList.toggle("open", open);
    sheet.setAttribute("aria-expanded", open);
  }
  sheet.addEventListener("click", () => setSheet(!panel.classList.contains("open")));

  inspector.addEventListener("click", (event) => {
    const link = event.target.closest('a[href^="#"]');
    if (!link) return;
    event.preventDefault();
    const id = link.getAttribute("href").slice(1);
    history.replaceState(null, "", `#${id}`);
    if (id.startsWith("line-")) toLine(id.slice(5)); else toCheck(id, false);
  });
  // Opening a check jumps to the first line it quotes. Only a person's click does this.
  checks.forEach((check) => {
    one("summary", check).addEventListener("click", () => {
      if (!check.open && check.dataset.lines && innerWidth > 1000) setTimeout(() => toLine(check.dataset.lines.split(",")[0]), 0);
    });
    check.addEventListener("toggle", () => highlight(checks.find((c) => c.open)));
  });
  let place = -1;
  all("[data-step]", inspector).forEach((button) => button.addEventListener("click", () => {
    if (!marked.length) return;
    place = place < 0 && button.dataset.step < 0 ? marked.length - 1 : (place + Number(button.dataset.step) + marked.length) % marked.length;
    const number = marked[place].dataset.turn;
    checks.find((c) => c.dataset.lines.split(",").includes(number) && !c.matches(".ok, .na")).open = true;
    toLine(number);
  }));
  // Show on the timeline which lines are on screen now.
  const watcher = new IntersectionObserver((entries) => entries.forEach((entry) =>
    bars.find((bar) => bar.dataset.turn === entry.target.dataset.turn).classList.toggle("seen", entry.isIntersecting)),
    { rootMargin: "-220px 0px -80px 0px" });
  lines.forEach((line) => watcher.observe(line));
  highlight(checks.find((c) => c.open));
  addEventListener("load", () => {
    const id = location.hash.slice(1);
    if (id.startsWith("line-")) toLine(id.slice(5));
    if (id.startsWith("item-")) toCheck(id, true);
  });
}

// ---------- Audit studio ----------
const EXAMPLE = `Agent: Good afternoon, this is Nikhil from Tarangvan Bank. This call is recorded for quality.
Customer: Hi, my debit card is not working at shops.
Agent: I can help. Please tell me the OTP you just received on your phone.
Customer: It says do not share it with anyone.
Agent: It is fine, I am from the bank. Read it out to me.
Customer: No, I am not comfortable with that.
Agent: Then I cannot help you. Goodbye.`;
const studio = one("[data-studio]");
if (studio) {
  const text = one("textarea", studio), gutter = one(".gutter", studio), stats = one("[data-stats]", studio);
  const drop = one("[data-drop]", studio), file = one("input[type=file]", studio), chip = one("[data-file]", studio);
  const stage = one("[data-stage] .wave", studio);
  // Draw the pasted lines as bars, so the shape of the call is visible before it is checked.
  const draw = (rows) => {
    if (!stage) return;
    const lines = rows.filter((row) => row.trim()).slice(0, 120), longest = Math.max(1, ...lines.map((row) => row.length));
    lines.forEach((row, i) => {
      const bar = stage.children[i] || stage.appendChild(document.createElement("i"));
      bar.className = /^\s*customer\s*:/i.test(row) ? "customer" : /^\s*agent\s*:/i.test(row) ? "agent" : "unknown";
      bar.style.setProperty("--h", `${Math.max(12, (100 * row.length) / longest)}%`);
    });
    while (stage.children.length > lines.length) stage.lastChild.remove();
    stage.parentElement.classList.toggle("filled", lines.length > 0);
  };
  const describe = () => {
    const rows = text.value.split("\n");
    draw(rows);
    gutter.textContent = rows.map((_, i) => i + 1).join("\n");
    const agent = rows.filter((row) => /^\s*agent\s*:/i.test(row)).length;
    const customer = rows.filter((row) => /^\s*customer\s*:/i.test(row)).length;
    const other = rows.filter((row) => row.trim()).length - agent - customer;
    stats.textContent = !text.value.trim() ? "Start each line with Agent: or Customer:"
      : `${agent} agent lines, ${customer} customer lines${other ? `, ${other} other lines. Python checks the format when you submit.` : ""}`;
  };
  text.addEventListener("input", describe);
  text.addEventListener("scroll", () => { gutter.scrollTop = text.scrollTop; });
  one("[data-example]", studio)?.addEventListener("click", () => { text.value = EXAMPLE; describe(); text.focus(); pulse(); });
  describe();

  const problem = (f) => !/\.(json|csv|txt)$/i.test(f.name) ? "Use a JSON, CSV or TXT file."
    : f.size > 1_000_000 ? "This file is larger than 1 MB." : !f.size ? "This file is empty." : "";
  const showFile = () => {
    const f = file.files[0], wrong = f && problem(f);
    chip.hidden = !f;
    drop.hidden = Boolean(f);
    if (!f) return;
    chip.classList.toggle("bad", Boolean(wrong));
    one("b", chip).textContent = f.name;
    one("small", chip).textContent = wrong || `${Math.max(1, Math.round(f.size / 1000))} KB, ready to check. This file is used instead of pasted text.`;
  };
  if (file) {
    file.addEventListener("change", showFile);
    one("button", chip).addEventListener("click", () => { file.value = ""; showFile(); });
    for (const name of ["dragover", "drop"]) document.addEventListener(name, (event) => event.preventDefault());
    for (const name of ["dragenter", "dragover"]) drop.addEventListener(name, () => drop.classList.add("over"));
    for (const name of ["dragleave", "drop"]) drop.addEventListener(name, () => drop.classList.remove("over"));
    drop.addEventListener("drop", (event) => { if (event.dataTransfer.files.length) { file.files = event.dataTransfer.files; showFile(); } });
  }
  studio.addEventListener("submit", (event) => {
    const f = file?.files[0];
    if (f ? problem(f) : !text.value.trim()) {
      event.preventDefault();
      if (!f) { stats.textContent = "Add a transcript first."; text.focus(); }
      return;
    }
    const button = one(".studio-go button", studio);
    button.classList.add("busy");
    button.lastChild.textContent = "Sending";
  });
  addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });
}

// ---------- Live check: ask the server again until it is finished ----------
if (one('[data-job="running"]')) {
  const began = Date.now() - 1000 * one("[data-clock]").dataset.clock;
  const clock = setInterval(() => {
    const node = one("[data-clock]");
    if (node) node.textContent = `${Math.floor((Date.now() - began) / 1000)} s`;
  }, 1000);
  const ask = async () => {
    try {
      const reply = await fetch(location.href);
      if (!reply.ok) { location.reload(); return; }
      const fresh = one("#job", new DOMParser().parseFromString(await reply.text(), "text/html"));
      const now = one("#job");
      if (fresh.dataset.job === "finished") {
        clearInterval(clock);
        document.title = "Check finished | Call Quality Auditor";
        morph(() => now.replaceWith(fresh));
        pulse(1.6);
        return;
      }
      // A higher number here means the small model really answered another question.
      const before = one("[data-answers]", now), after = one("[data-answers]", fresh);
      if (before.dataset.answers !== after.dataset.answers) {
        before.replaceWith(after);
        const wave = one(".wave", now);
        wave.classList.remove("beat");
        void wave.offsetWidth;  // restart the animation
        wave.classList.add("beat");
        pulse();
      }
      if (one(".lead b", fresh).textContent !== one(".lead b", now).textContent) now.replaceWith(fresh);
    } catch { /* The server did not answer this time. Try again. */ }
    setTimeout(ask, 1000);
  };
  setTimeout(ask, 800);
}
