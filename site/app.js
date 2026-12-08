/* AI News Lab - static single-page app (no build step). */
"use strict";

const app = document.getElementById("app");
const STORE_KEY = "newslab.progress.v1";
let INDEX = null;
const detailCache = new Map();
const tagFilter = new Set();

// ------------------------------------------------------------ utilities --
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtDate = (d) => new Date(d + "T00:00:00").toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
const shortDate = (iso) => iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "";
const keyOf = (date, slug) => `${date}/${slug}`;

function toast(msg) {
  let t = document.querySelector(".toast");
  if (!t) { t = document.createElement("div"); t.className = "toast"; document.body.appendChild(t); }
  t.textContent = msg; t.classList.add("show");
  clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 1600);
}

async function copy(text) {
  try { await navigator.clipboard.writeText(text); }
  catch { const ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove(); }
  toast("Copied!");
}

// -------------------------------------------------------------- storage --
const store = {
  all() { try { return JSON.parse(localStorage.getItem(STORE_KEY)) || {}; } catch { return {}; } },
  save(all) { localStorage.setItem(STORE_KEY, JSON.stringify(all)); },
  get(key) { return this.all()[key]; },
  update(key, fn) { const all = this.all(); all[key] = fn(all[key]); if (!all[key]) delete all[key]; this.save(all); return all[key]; },
};

function ensureEntry(d) {
  return store.update(keyOf(d.date, d.slug), (e) => e || {
    status: "started", steps: [], hints: [], startedAt: new Date().toISOString(),
    title: d.title, projectTitle: d.project.title, nSteps: d.project_doc.steps.length,
  });
}

function pct(e) {
  if (!e) return 0;
  if (e.status === "done") return 100;
  const n = e.nSteps || 1;
  return Math.round((e.steps.filter(Boolean).length / n) * 100);
}

// ----------------------------------------------------------------- data --
async function loadIndex() {
  if (INDEX) return INDEX;
  const r = await fetch("data/index.json", { cache: "no-cache" });
  if (!r.ok) throw new Error("No data yet");
  INDEX = await r.json();
  return INDEX;
}

async function loadDetail(date, slug) {
  const k = keyOf(date, slug);
  if (!detailCache.has(k)) {
    const r = await fetch(`data/${date}/${slug}.json`);
    if (!r.ok) throw new Error("Article not found");
    detailCache.set(k, await r.json());
  }
  return detailCache.get(k);
}

// ---------------------------------------------------------------- views --
function statusBadge(date, slug) {
  const e = store.get(keyOf(date, slug));
  if (!e) return "";
  return e.status === "done" ? `<span class="badge done">✓ done</span>` : `<span class="badge started">${pct(e)}%</span>`;
}

function card(date, a) {
  return `<a class="card" href="#/a/${date}/${a.slug}" data-tags="${esc(a.tags.join(" "))}">
    <div class="tags">${a.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</div>
    <h2>${esc(a.title)}</h2>
    <p>${esc(a.summary)}</p>
    <div class="proj-strip">
      <span>🛠️</span><span class="ptitle">${esc(a.project.title)}</span>
      <span class="badge ${esc(a.project.difficulty)}">${esc(a.project.difficulty)}</span>
      <span class="badge">⏱ ${a.project.est_minutes} min</span>
      <span class="badge">${esc(a.project.language)}</span>
      ${statusBadge(date, a.slug)}
    </div>
  </a>`;
}

function tagChips(articles) {
  const tags = [...new Set(articles.flatMap((a) => a.tags))].sort();
  if (tags.length < 2) return "";
  return `<div class="chips">${tags.map((t) => `<button class="chip ${tagFilter.has(t) ? "on" : ""}" data-tag="${esc(t)}">${esc(t)}</button>`).join("")}</div>`;
}

function bindChips(rerender) {
  app.querySelectorAll(".chip").forEach((b) => b.addEventListener("click", () => {
    const t = b.dataset.tag; tagFilter.has(t) ? tagFilter.delete(t) : tagFilter.add(t); rerender();
  }));
}

const passes = (a) => !tagFilter.size || a.tags.some((t) => tagFilter.has(t));

const plural = (n, word, words = word + "s") => `${n} ${n === 1 ? word : words}`;

async function viewDay(date) {
  const idx = await loadIndex();
  if (!idx.days.length) return emptyState();
  const day = date ? idx.days.find((d) => d.date === date) : idx.days[0];
  if (!day) { app.innerHTML = `<div class="empty">No lab for ${esc(date)}. <a href="#/archive">Browse the archive</a></div>`; return; }
  const isLatest = day.date === idx.days[0].date;
  const render = () => {
    const list = day.articles.filter(passes);
    app.innerHTML = `
      <h1 class="page">${isLatest ? "Today's lab" : "Lab"}</h1>
      <p class="sub">${fmtDate(day.date)} · ${plural(day.articles.length, "story", "stories")}, each with a hands-on project</p>
      ${tagChips(day.articles)}
      <div class="cards">${list.map((a) => card(day.date, a)).join("") || `<div class="empty">No stories match the selected tags.</div>`}</div>`;
    bindChips(render);
  };
  render();
}

function emptyState() {
  app.innerHTML = `<div class="empty"><p style="font-size:2.5rem;margin:0">⚗️</p>
    <p>No labs published yet. The first one arrives with the next daily run.</p></div>`;
}

function fileBlock(f, group) {
  if (f.binary) return `<div class="file"><div class="file-head">${esc(f.path)}</div><p class="muted">(binary file, see download)</p></div>`;
  return `<div class="file"><div class="file-head"><span>${esc(f.path)}</span>
    <button class="btn small" data-copy-file="${group}:${esc(f.path)}">Copy</button></div>
    <pre><code class="language-${esc(f.lang)}">${esc(f.content)}</code></pre></div>`;
}

async function viewArticle(date, slug, tab = "article") {
  const d = await loadDetail(date, slug);
  document.title = `${d.title} · AI News Lab`;
  const zipUrl = new URL(d.download, location.href).href;
  const zipName = d.download.split("/").pop();
  const oneLiner = `curl -LO ${zipUrl} && unzip ${zipName} && cd ${d.slug}`;

  const render = (which) => {
    const e = store.get(keyOf(date, slug));
    const p = d.project, doc = d.project_doc;
    const sourceHost = (() => { try { return new URL(d.source_url).hostname.replace(/^www\./, ""); } catch { return "source"; } })();
    const head = `<a class="back" href="#/${date === INDEX?.days[0]?.date ? "" : "day/" + date}">← ${fmtDate(date)}</a>
      <div class="meta-row">${d.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join("")}
        <a href="${esc(d.source_url)}" target="_blank" rel="noopener">${esc(sourceHost)} ↗</a>
        ${d.hn_id ? `<a href="${esc(d.hn_url)}" target="_blank" rel="noopener">HN discussion ↗</a>` : ""}</div>
      <div class="tabs">
        <button data-tab="article" class="${which === "article" ? "on" : ""}">📰 Article</button>
        <button data-tab="project" class="${which === "project" ? "on" : ""}">🛠️ Project ${e ? `(${pct(e)}%)` : ""}</button>
      </div>`;

    if (which === "article") {
      app.innerHTML = head + `<article class="prose">${d.article_html}</article>
        <div class="tryit"><h3>🛠️ Try it: ${esc(p.title)}</h3>
          <p class="muted" style="margin:.2rem 0 .7rem">${esc(p.difficulty)} · ~${p.est_minutes} min · ${esc(p.language)} · ${doc.steps.length} steps</p>
          <button class="btn primary" data-tab="project">${e ? "Continue project →" : "Start the project →"}</button></div>`;
    } else {
      const done = e?.status === "done";
      app.innerHTML = head + `
        <div class="prose"><h1>${esc(p.title)}</h1></div>
        <div class="meta-row"><span class="badge ${esc(p.difficulty)}">${esc(p.difficulty)}</span>
          <span class="badge">⏱ ~${p.est_minutes} min</span><span class="badge">${esc(p.language)}</span>
          ${p.prerequisites.length ? `<span class="muted">Needs: ${p.prerequisites.map(esc).join(", ")}</span>` : ""}</div>
        <div class="progress"><div style="width:${pct(e)}%"></div></div>
        <div class="actions">
          <a class="btn primary" href="${esc(d.download)}" download>⬇ Download starter</a>
          ${done ? `<button class="btn" data-act="reopen">↺ Mark not done</button>` : `<button class="btn" data-act="done">✓ Mark project done</button>`}
          ${e ? `<button class="btn" data-act="reset">Reset progress</button>` : ""}
        </div>
        <div class="cmd"><code>${esc(oneLiner)}</code><button class="btn small" data-copy="${esc(oneLiner)}">Copy</button></div>
        <div class="cmd"><code>${esc(p.run)}</code><button class="btn small" data-copy="${esc(p.run)}">Copy</button></div>
        <div class="prose">${doc.intro_html}</div>
        <h2>Steps</h2>
        ${doc.steps.map((s, i) => {
          const checked = !!e?.steps[i], hintOpen = !!e?.hints?.[i];
          return `<section class="step ${checked ? "done" : ""}">
            <label class="step-head"><input type="checkbox" data-step="${i}" ${checked ? "checked" : ""}>
              <span class="num">Step ${i + 1}</span><span class="t">${esc(s.title)}</span></label>
            <div class="step-body prose">${s.html}
              ${s.hint_html ? (hintOpen ? `<div class="hint">💡 ${s.hint_html}</div>` : `<button class="btn small" data-hint="${i}">💡 Show hint</button>`) : ""}
            </div></section>`;
        }).join("")}
        <div class="prose">${doc.after_html}</div>
        <h2>Files</h2>
        <details class="files" open><summary>📄 Starter files (${d.files.starter.length})</summary>${d.files.starter.map((f) => fileBlock(f, "starter")).join("")}</details>
        <details class="files"><summary>🧪 Tests (${d.files.tests.length})</summary>${d.files.tests.map((f) => fileBlock(f, "tests")).join("")}</details>
        <details class="files" id="solution"><summary>👀 Reveal solution (try first!)</summary>${d.files.solution.map((f) => fileBlock(f, "solution")).join("")}</details>`;
    }
    bind(which);
  };

  const bind = (which) => {
    app.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => {
      const t = b.dataset.tab;
      history.replaceState(null, "", `#/a/${date}/${slug}${t === "project" ? "/project" : ""}`);
      render(t); window.scrollTo({ top: 0 });
    }));
    app.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", () => copy(b.dataset.copy)));
    app.querySelectorAll("[data-copy-file]").forEach((b) => b.addEventListener("click", () => {
      const [group, ...rest] = b.dataset.copyFile.split(":");
      copy(d.files[group].find((f) => f.path === rest.join(":")).content);
    }));
    app.querySelectorAll("[data-step]").forEach((cb) => cb.addEventListener("change", () => {
      ensureEntry(d);
      const e = store.update(keyOf(date, slug), (e) => {
        e.steps[+cb.dataset.step] = cb.checked;
        const all = d.project_doc.steps.every((_, i) => e.steps[i]);
        if (all && e.status !== "done") { e.status = "done"; e.doneAt = new Date().toISOString(); }
        else if (!all && e.status === "done") { e.status = "started"; delete e.doneAt; }
        return e;
      });
      if (e.status === "done" && cb.checked) toast("🎉 Project complete!");
      render("project");
    }));
    app.querySelectorAll("[data-hint]").forEach((b) => b.addEventListener("click", () => {
      ensureEntry(d);
      store.update(keyOf(date, slug), (e) => { e.hints = e.hints || []; e.hints[+b.dataset.hint] = true; return e; });
      render("project");
    }));
    app.querySelectorAll("[data-act]").forEach((b) => b.addEventListener("click", () => {
      const act = b.dataset.act, k = keyOf(date, slug);
      if (act === "done") { ensureEntry(d); store.update(k, (e) => ({ ...e, status: "done", doneAt: new Date().toISOString() })); toast("🎉 Project complete!"); }
      if (act === "reopen") store.update(k, (e) => { e.status = "started"; delete e.doneAt; return e; });
      if (act === "reset" && confirm("Reset all progress for this project?")) store.update(k, () => undefined);
      render("project");
    }));
    const dl = app.querySelector("a[download]");
    if (dl) dl.addEventListener("click", () => ensureEntry(d));
  };

  render(tab);
}

let projFilter = "all";
async function viewProjects() {
  await loadIndex().catch(() => null);
  const all = store.all();
  const entries = Object.entries(all).sort((a, b) => (b[1].startedAt || "").localeCompare(a[1].startedAt || ""));
  const done = entries.filter(([, e]) => e.status === "done").length;
  const render = () => {
    const list = entries.filter(([, e]) => projFilter === "all" || e.status === projFilter);
    app.innerHTML = `<h1 class="page">My projects</h1>
      <p class="sub">Everything you've started, saved in this browser.</p>
      <div class="stats"><div class="stat"><b>${entries.length}</b><small>started</small></div>
        <div class="stat"><b>${done}</b><small>completed</small></div>
        <div class="stat"><b>${entries.length - done}</b><small>in progress</small></div></div>
      <div class="chips">${["all", "started", "done"].map((f) => `<button class="chip ${projFilter === f ? "on" : ""}" data-f="${f}">${f === "started" ? "in progress" : f}</button>`).join("")}</div>
      <div class="plist">${list.map(([k, e]) => {
        const [date, slug] = k.split("/");
        return `<a class="prow" href="#/a/${date}/${slug}/project">
          <div class="ring" style="--p:${pct(e)}"><span>${pct(e)}%</span></div>
          <div class="info"><b>${esc(e.projectTitle)}</b><small>${esc(e.title)}</small><br>
            <small>Started ${shortDate(e.startedAt)}${e.doneAt ? ` · finished ${shortDate(e.doneAt)}` : ""}</small></div>
          ${e.status === "done" ? `<span class="badge done">✓</span>` : ""}</a>`;
      }).join("") || `<div class="empty">${entries.length ? "Nothing here." : `No projects yet. <a href="#/">Pick one from today's lab</a>.`}</div>`}</div>`;
    app.querySelectorAll("[data-f]").forEach((b) => b.addEventListener("click", () => { projFilter = b.dataset.f; render(); }));
  };
  render();
}

async function viewArchive() {
  const idx = await loadIndex();
  if (!idx.days.length) return emptyState();
  const render = () => {
    const allArticles = idx.days.flatMap((d) => d.articles);
    app.innerHTML = `<h1 class="page">Archive</h1>
      <p class="sub">${plural(idx.days.length, "day")} · ${plural(allArticles.length, "project")}</p>
      ${tagChips(allArticles)}
      ${idx.days.map((d) => {
        const list = d.articles.filter(passes);
        return list.length ? `<div class="day-group"><h2>${fmtDate(d.date)}</h2><div class="cards">${list.map((a) => card(d.date, a)).join("")}</div></div>` : "";
      }).join("") || `<div class="empty">No stories match the selected tags.</div>`}`;
    bindChips(render);
  };
  render();
}

// --------------------------------------------------------------- router --
async function route() {
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  const nav = parts[0] === "projects" ? "projects" : parts[0] === "archive" ? "archive" : parts[0] === "a" || parts[0] === "day" ? "" : "today";
  document.querySelectorAll("[data-nav]").forEach((a) => a.classList.toggle("active", a.dataset.nav === nav));
  document.title = "AI News Lab";
  try {
    if (parts[0] === "a" && parts[1] && parts[2]) await viewArticle(parts[1], parts[2], parts[3] === "project" ? "project" : "article");
    else if (parts[0] === "day" && parts[1]) await viewDay(parts[1]);
    else if (parts[0] === "projects") await viewProjects();
    else if (parts[0] === "archive") await viewArchive();
    else await viewDay();
  } catch (err) {
    console.error(err);
    if (String(err.message).includes("No data")) emptyState();
    else app.innerHTML = `<div class="empty">Something went wrong: ${esc(err.message)}. <a href="#/">Go home</a></div>`;
  }
  if (!(parts[0] === "a")) window.scrollTo({ top: 0 });
}

window.addEventListener("hashchange", route);
route();
