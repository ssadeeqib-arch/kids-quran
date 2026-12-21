"use strict";
/* Quran for Kids — teacher recites, children repeat. Works offline once downloaded. */
const APP_VERSION = 5;
const AUDIO_BASE = "https://cdn.mp3quran.net/audio/muhammad-minshawi/r3/";
const AUDIO_CACHE = "kq-audio-v1";
const $ = (id) => document.getElementById(id);
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const pad3 = (n) => String(n).padStart(3, "0");
const audioUrl = (n) => AUDIO_BASE + pad3(n) + ".mp3";
const ls = {
  get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} },
};

let toastT = null;
function toast(msg) { const t = $("toast"); t.textContent = msg; t.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => (t.hidden = true), 3500); }
const DEFAULTS = { kq_rep: 1, kq_mode: "child", kq_rate: 1, kq_auto: true, kq_awake: false, kq_size: 0, kq_colors: true };
let SURAHS = [], TAJ = {}, TIMING = {}, saved = new Set(), savedBytes = 0;
const hueFor = (n) => ["#6a3fd1", "#ff6b57", "#19b394", "#2aa5ff", "#e8a400", "#d6409f"][n % 6];

/* ---------- tajweed rules (kid-friendly) ---------- */
const RULES = [
  ["madda_normal", "Natural stretch", "Hold the sound for 2 beats, like counting one-two.", "مَـٰ"],
  ["madda_permissible", "Flexible stretch", "Hold for 2, 4 or 6 beats. The teacher shows how long.", "ِي"],
  ["madda_necessary", "Long stretch", "Hold for 6 beats. A big, long sound.", "َا"],
  ["madda_obligatory", "Must-stretch", "Hold for 4 to 5 beats.", "ـَٰٓ"],
  ["ghunnah", "Nasal hum (ghunnah)", "Hum through the nose for 2 beats on ن or م with a shaddah.", "نّ"],
  ["qalaqah", "Echo (qalqalah)", "ق ط ب ج د with a sukoon bounce a little echo, like a small drum tap.", "قْ"],
  ["ikhafa", "Hide the noon (ikhfa)", "The noon sound is hidden softly, with a hum, before certain letters.", "نْ"],
  ["ikhafa_shafawi", "Hide the meem", "A meem with sukoon before ب is said softly with a lip hum.", "مْ"],
  ["iqlab", "Turn into meem (iqlab)", "Noon sound changes to a meem before ب.", "نْ"],
  ["idgham_ghunnah", "Join with a hum", "The noon joins the next letter and is hummed.", "نْ"],
  ["idgham_wo_ghunnah", "Join with no hum", "The noon joins the next letter smoothly, without humming.", "نْ"],
  ["idgham_shafawi", "Join the meem", "Meem with sukoon joins the next meem with a hum.", "مْ"],
  ["idgham_mutajanisayn", "Join similar letters", "Two letters with the same exit join together.", "طْ"],
  ["ham_wasl", "Silent letter", "Grey letters are not said when you read on without stopping.", "ٱ"],
];
const RULE_COLOR = { madda_normal: "#2f6bff", madda_permissible: "#6a48ff", madda_necessary: "#0b2a99", madda_obligatory: "#1737c4", ghunnah: "#f97316", qalaqah: "#e11d48", ikhafa: "#a21caf", ikhafa_shafawi: "#e11d8f", iqlab: "#0ea5e9", idgham_ghunnah: "#0d9488", idgham_wo_ghunnah: "#16a34a", idgham_shafawi: "#65a30d", idgham_mutajanisayn: "#7c8aa5", ham_wasl: "#9aa0a6" };
function keyItem(r) {
  const c = RULE_COLOR[r[0]];
  const d = el("div", "key");
  d.innerHTML = `<div class="sw" style="background:${c}"></div><div><b style="color:${c}">${r[1]}</b><span class="d">${r[2]}</span></div>`;
  return d;
}
function renderKeys(into) { into.innerHTML = ""; RULES.forEach((r) => into.appendChild(keyItem(r))); }

/* ---------- data ---------- */
async function loadJSON(path, fallback) {
  try { const r = await fetch(path, { cache: "no-cache" }); if (!r.ok) throw 0; return await r.json(); }
  catch (e) {
    try { const r = await fetch(path); if (r.ok) return await r.json(); } catch (e2) {}
    return fallback;
  }
}
async function refreshSaved() {
  saved = new Set(); savedBytes = 0;
  try {
    const c = await caches.open(AUDIO_CACHE);
    for (const req of await c.keys()) {
      const m = req.url.match(/\/(\d{3})\.mp3$/);
      if (m) saved.add(parseInt(m[1], 10));
    }
    const est = navigator.storage && navigator.storage.estimate ? await navigator.storage.estimate() : null;
    savedBytes = est ? est.usage || 0 : 0;
  } catch (e) {}
}

/* ---------- surah grid ---------- */
function renderGrid() {
  const q = $("search").value.trim().toLowerCase();
  const g = $("surahGrid"); g.innerHTML = "";
  SURAHS.forEach((s) => {
    if (q && !(String(s.n) === q || s.en.toLowerCase().includes(q) || s.ar.includes(q) || s.en.toLowerCase().replace(/[^a-z]/g, "").includes(q.replace(/[^a-z]/g, "")))) return;
    const b = el("button", "sc");
    b.innerHTML = `<span class="num" style="background:${hueFor(s.n)}">${s.n}</span><span class="dot ${saved.has(s.n) ? "on" : ""}" title="${saved.has(s.n) ? "Saved on this device" : "Needs internet"}"></span><div class="ar">${s.ar}</div><div class="en">${s.en}</div><div class="meta">${s.v} verses</div>`;
    b.onclick = () => openSurah(s.n, 0, true);
    g.appendChild(b);
  });
  const last = ls.get("kq_last", null);
  const r = $("resume");
  if (last && SURAHS[last.n - 1] && !q) {
    const s = SURAHS[last.n - 1];
    r.hidden = false;
    const where = TIMING[last.n] ? (last.i < (TIMING[last.n].b || 0) ? "Bismillah" : "verse " + (last.i - (TIMING[last.n].b || 0) + 1)) : fmtT(last.t || 0);
    r.innerHTML = `<span>Continue: <b>${s.en}</b> <small class="muted">· ${where}</small></span><button>Resume</button>`;
    r.querySelector("button").onclick = () => openSurah(last.n, last.i || 0, true, last.t || 0);
  } else r.hidden = true;
}

/* ---------- tabs ---------- */
function showView(v) {
  ["surahs", "downloads", "colours", "settings"].forEach((x) => ($("view-" + x).hidden = x !== v));
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.v === v));
  if (v === "downloads") renderDownloads();
  if (v === "surahs") refreshSaved().then(renderGrid);
  if (v === "settings") renderSettings();
  window.scrollTo(0, 0);
}

/* ---------- player ---------- */
const audio = $("audio");
const P = { n: 0, items: null, b: 0, i: 0, rep: 1, repeatMax: ls.get("kq_rep", 1), mode: ls.get("kq_mode", "child"), rate: ls.get("kq_rate", 1), auto: ls.get("kq_auto", true), playing: false, segs: [[0, 0]], si: 0, so: true, blobUrl: null, timer: null, token: 0 };
const REPEATS = [1, 2, 3, 5, 10, 0];
const SPEEDS = [0.75, 0.9, 1, 1.15, 1.3];
const repLabel = () => (P.repeatMax === 0 ? "Repeat ∞" : "Repeat ×" + P.repeatMax);

function verseText(s, idxInItems) {
  const k = idxInItems - P.b;
  if (k < 0) return null;
  return (TAJ[s.n] && TAJ[s.n][k]) || "";
}
function renderVerses() {
  const s = SURAHS[P.n - 1], box = $("verses"); box.innerHTML = "";
  const taj = TAJ[s.n];
  const count = P.items ? P.items.length : s.v;
  if (!taj) { box.appendChild(el("div", "note", "The verse text is still being prepared. Audio will play as normal.")); }
  for (let i = 0; i < count; i++) {
    const isB = P.items && i < P.b;
    const d = el("div", "v" + (isB ? " bism" : ""));
    d.dataset.i = i;
    if (isB) d.innerHTML = `<div class="tx">بِسْمِ ٱللَّهِ ٱلرَّحْمَـٰنِ ٱلرَّحِيمِ</div>`;
    else {
      const vn = i - P.b + 1;
      d.innerHTML = `<span class="bn">${vn}</span><div class="tx">${(taj && taj[vn - 1]) || ""}</div>`;
    }
    d.onclick = () => { if (P.items) playItem(i); else audio.play(); };
    box.appendChild(d);
  }
}
function markCurrent() {
  document.querySelectorAll("#verses .v").forEach((d) => {
    const on = P.items && Number(d.dataset.i) === P.i;
    d.classList.toggle("cur", !!on);
    const old = d.querySelector(".badge"); if (old) old.remove();
    if (on && P.repeatMax !== 1 && !d.classList.contains("bism")) d.appendChild(el("span", "badge", P.repeatMax === 0 ? "×" + P.rep : P.rep + "/" + P.repeatMax));
  });
  followCurrent();
  nowKey = ""; updateNow();
  $("cInfo").textContent = P.items ? (P.i < P.b ? "Bismillah" : "Verse " + (P.i - P.b + 1) + " of " + SURAHS[P.n - 1].v) : "";
}
/* ---------- "now reciting" indicator ---------- */
let nowKey = "";
const fmtT = (t) => { t = Math.max(0, Math.floor(t || 0)); const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), x = t % 60; return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(x).padStart(2, "0"); };
function whoNow() {
  // Who is speaking right now: the sheikh (teacher) or the children repeating.
  if (!P.items) return "";
  const t = audio.currentTime, v = P.items[P.i];
  if (v[0][3] === 0) return "";                          // this verse has no clean sheikh/children split: say nothing false
  for (const p of v) { if (t < p[1] + 0.05) return "sheikh"; if (t < p[2]) return "child"; }
  return "child";
}
function updateNow() {
  const box = $("now"); if (!box || $("player").hidden) return;
  const s = SURAHS[P.n - 1];
  let who = "", num = "", of = "", prog = 0, extra = "";
  if (P.items) {
    const isB = P.i < P.b;
    num = isB ? "Bismillah" : String(P.i - P.b + 1);
    of = isB ? "" : " of " + s.v;
    who = whoNow();
    const seg = P.segs[P.si] || P.segs[0], first = P.segs[0][0], last = P.segs[P.segs.length - 1][1];
    prog = last > first ? Math.min(1, Math.max(0, (audio.currentTime - first) / (last - first))) : 0;
    if (P.repeatMax !== 1) extra = P.repeatMax === 0 ? " · round " + P.rep : " · round " + P.rep + " of " + P.repeatMax;
  } else {
    num = "Playing straight through"; of = "";
    const d = audio.duration || 0; prog = d ? audio.currentTime / d : 0;
    extra = fmtT(audio.currentTime) + " / " + fmtT(d);
  }
  const key = [P.i, who, num, extra, Math.round(prog * 200), P.playing].join("|");
  if (key === nowKey) return; nowKey = key;
  $("nvNum").textContent = num; $("nvOf").textContent = of;
  const w = $("nWho");
  w.className = "who " + (who || "plain") + (P.playing ? " live" : "");
  w.innerHTML = who === "sheikh" ? '<i class="eq"><b></b><b></b><b></b></i>Sheikh reciting' : who === "child" ? '<i class="eq"><b></b><b></b><b></b></i>Children repeating' : (P.items ? '<i class="eq"><b></b><b></b><b></b></i>Reciting' : "Verse tracking is not ready for this surah yet");
  $("nExtra").textContent = extra;
  $("pFill").style.width = (prog * 100).toFixed(1) + "%";
  const cur = document.querySelector("#verses .v.cur");
  if (cur) { cur.classList.toggle("is-sheikh", who === "sheikh"); cur.classList.toggle("is-child", who === "child"); cur.classList.toggle("live", P.playing); }
}
let lastSave = 0;
function saveLast(force) {
  const now = Date.now();
  if (!P.n || (!force && now - lastSave < 1500)) return;
  if (audio.currentTime < 0.5 && !P.playing && !force) return;       // opened but never played: keep the older resume point
  lastSave = now;
  ls.set("kq_last", { n: P.n, i: P.i, t: Math.round(audio.currentTime * 10) / 10 });
}
function followCurrent() {
  const cur = document.querySelector("#verses .v.cur"), box = $("verses");
  if (!cur || !box) return;
  const c = cur.getBoundingClientRect(), b = box.getBoundingClientRect();
  const delta = c.height >= box.clientHeight - 16 ? c.top - b.top - 8 : c.top - b.top - (box.clientHeight - c.height) / 2;
  if (Math.abs(delta) > 4) box.scrollBy({ top: delta, behavior: Math.abs(delta) > box.clientHeight * 1.5 ? "instant" : "smooth" });   // far jump (resume, tap): no long glide
}
function segsFor(i) {
  const v = P.items[i];                                   // v = list of phrases [sheikhStart, sheikhEnd, childrenEnd]
  if (P.mode === "child" || !P.so) return [[v[0][0], v[v.length - 1][2]]];   // whole verse, children included
  return v.map((p) => (p[3] === 0 ? [p[0], p[0] + (p[1] - p[0]) * 0.5] : [p[0], p[1]]));   // sheikh phrases only (first half when the split is unknown)
}
function setSegs(i) { P.segs = segsFor(i); P.si = 0; }
function playItem(i, keepRep) {
  if (!P.items) return;
  P.i = Math.max(0, Math.min(P.items.length - 1, i));
  if (!keepRep) P.rep = 1;
  setSegs(P.i);
  audio.currentTime = P.segs[0][0];
  audio.play().catch(() => {});
  markCurrent();
}
function nextItem() {
  if (P.i + 1 < P.items.length) {
    P.i++; P.rep = 1; setSegs(P.i);
    // "Sheikh + Child" plays on without a jump; Sheikh-only jumps over the children
    if (Math.abs(audio.currentTime - P.segs[0][0]) > 0.6) audio.currentTime = P.segs[0][0];
    markCurrent();
  } else {
    audio.pause();
    const auto = P.auto;
    if (auto && P.n < 114) openSurah(P.n + 1, 0, true);
    else { setPlaying(false); P.i = 0; setSegs(0); audio.currentTime = P.segs[0][0]; markCurrent(); }
  }
}
function tick() {
  updateNow();
  if (!audio.paused) saveLast(false);
  if (!P.items || audio.paused) return;
  const seg = P.segs[P.si];
  if (audio.currentTime >= seg[1] - 0.03) {
    if (P.si + 1 < P.segs.length) { P.si++; audio.currentTime = P.segs[P.si][0]; return; }   // next sheikh phrase
    if (P.repeatMax === 0 || P.rep < P.repeatMax) { P.rep++; P.si = 0; audio.currentTime = P.segs[0][0]; markCurrent(); }
    else nextItem();
  }
}
let wake = null;
async function requestAwake() {
  if (!ls.get("kq_awake", false) || !("wakeLock" in navigator) || wake || $("player").hidden) return;
  try { wake = await navigator.wakeLock.request("screen"); wake.addEventListener("release", () => (wake = null)); } catch (e) {}
}
function releaseAwake() { try { if (wake) wake.release(); } catch (e) {} wake = null; }
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && P.playing) requestAwake(); });
function setPlaying(on) {
  P.playing = on; nowKey = ""; updateNow();
  if (on) requestAwake(); else releaseAwake();
  $("cPlay").textContent = on ? "⏸" : "▶";
  $("cPlay").setAttribute("aria-label", on ? "Pause" : "Play");
}
async function getSource(n) {
  try {
    const c = await caches.open(AUDIO_CACHE);
    const m = await c.match(audioUrl(n));
    if (m) { const b = await m.blob(); return { url: URL.createObjectURL(b), local: true }; }
  } catch (e) {}
  return { url: audioUrl(n), local: false };
}
async function openSurah(n, startIdx, autoplay, startT) {
  const my = ++P.token;
  const s = SURAHS[n - 1];
  audio.pause(); setPlaying(false);
  P.n = n; P.rep = 1;
  const t = TIMING[n];
  P.items = t ? t.v : null; P.b = t ? t.b : 0; P.so = t ? t.so !== 0 : true;
  P.i = Math.min(startIdx || 0, (P.items ? P.items.length : 1) - 1);
  if (!history.state || !history.state.player) history.pushState({ player: 1 }, "");
  $("player").hidden = false; document.body.style.overflow = "hidden";
  $("pAr").textContent = "سورة " + s.ar; $("pEn").textContent = s.n + ". " + s.en;
  const eff = !t || !P.so ? "child" : P.mode;
  $("mChild").classList.toggle("on", eff === "child"); $("mSheikh").classList.toggle("on", eff === "sheikh");
  $("cRepeat").textContent = repLabel(); $("cSpeed").textContent = P.rate + "×";
  const note = $("pNote");
  if (!t) { note.hidden = false; note.textContent = "Verse-by-verse controls for this surah are not ready yet. It plays straight through."; }
  else note.hidden = true;
  $("mChild").disabled = !t; $("mSheikh").disabled = !t || !P.so;
  renderVerses(); nowKey = ""; updateNow();
  const src = await getSource(n);
  if (my !== P.token) return;
  if (P.blobUrl) { URL.revokeObjectURL(P.blobUrl); P.blobUrl = null; }
  if (src.local) P.blobUrl = src.url;
  audio.src = src.url; audio.playbackRate = P.rate; audio.defaultPlaybackRate = P.rate;
  if (t && !src.local && !navigator.onLine) { note.hidden = false; note.textContent = "This surah is not saved on this device yet and there is no internet. Download it from the Offline tab."; }
  audio.onloadedmetadata = () => {
    if (my !== P.token) return;
    if (P.items) { setSegs(P.i); audio.currentTime = startT && P.i > 0 ? Math.max(P.segs[0][0], Math.min(startT, P.segs[P.segs.length - 1][1] - 0.3)) : P.segs[0][0]; markCurrent(); }
    else if (startT && startT < (audio.duration || 0) - 2) audio.currentTime = startT;
    if (autoplay) audio.play().catch(() => {});
  };
  audio.load();
  setMedia();
}
function closePlayer(fromPop) {
  if (fromPop !== true && history.state && history.state.player) { history.back(); return; }
  saveLast(true);
  audio.pause(); setPlaying(false); P.token++;
  $("player").hidden = true; document.body.style.overflow = "";
  releaseAwake();
  renderGrid();
}
function setMedia() {
  if (!("mediaSession" in navigator)) return;
  const s = SURAHS[P.n - 1];
  try {
    navigator.mediaSession.metadata = new MediaMetadata({ title: s.en, artist: "Quran for Kids", album: "Minshawi with children" });
    navigator.mediaSession.setActionHandler("play", () => audio.play());
    navigator.mediaSession.setActionHandler("pause", () => audio.pause());
    navigator.mediaSession.setActionHandler("nexttrack", () => P.items && playItem(P.i + 1));
    navigator.mediaSession.setActionHandler("previoustrack", () => P.items && playItem(P.i - 1));
  } catch (e) {}
}

/* ---------- downloads ---------- */
const DL = { running: false, stop: false };
const dataInfo = () => Object.keys(TAJ).length + " surahs with Tajweed text · " + Object.keys(TIMING).length + " with verse-by-verse timing";
const fmtMB = (b) => (b >= 1e9 ? (b / 1e9).toFixed(2) + " GB" : (b / 1e6).toFixed(0) + " MB");
async function downloadSurah(n, onProgress) {
  const url = audioUrl(n);
  const ctrl = new AbortController();
  DL.ctrl = ctrl;
  const r = await fetch(url, { mode: "cors", signal: ctrl.signal });
  if (!r.ok) throw new Error("HTTP " + r.status);
  const total = Number(r.headers.get("content-length")) || 0;
  const c = await caches.open(AUDIO_CACHE);
  const store = c.put(url, r.clone());                  // the browser streams it to disk, so big surahs do not fill memory
  store.catch(() => {});
  const reader = r.body.getReader(); let got = 0;
  try {
    for (;;) {
      if (DL.stop) { ctrl.abort(); throw new Error("stopped"); }
      const { done, value } = await reader.read();
      if (done) break;
      got += value.length;
      if (onProgress) onProgress(got, total);
    }
    await store;
  } catch (e) { try { await c.delete(url); } catch (e2) {} throw e; }
  if (total && got < total) { try { await c.delete(url); } catch (e) {} throw new Error("incomplete"); }
  saved.add(n);
}
async function renderDownloads() {
  await refreshSaved();
  const total = SURAHS.length, have = saved.size;
  $("dataInfo").textContent = dataInfo();
  if (!DL.running) {
    $("dlStatus").textContent = have === total ? "✓ Everything is saved on this device" : have + " of " + total + " surahs saved";
    $("dlBar").style.width = Math.round((have / total) * 100) + "%";
    $("dlAll").textContent = have === total ? "✓ All saved" : have ? "Download the " + (total - have) + " missing surahs" : "Download everything";
    $("dlAll").disabled = have === total;
    $("dlDetail").textContent = "";
  }
  try {
    const est = await navigator.storage.estimate();
    const persisted = navigator.storage.persisted ? await navigator.storage.persisted() : false;
    $("dlStorage").textContent = "Used " + fmtMB(est.usage || 0) + " · " + (persisted ? "protected from automatic clean-up" : "not yet protected from clean-up");
  } catch (e) {}
  const list = $("dlList"); list.innerHTML = "";
  SURAHS.forEach((s) => {
    const d = el("div", "li");
    d.innerHTML = `<div class="t"><b>${s.n}. ${s.en}</b><span class="ar">${s.ar}</span></div>`;
    const b = el("button", "s" + (saved.has(s.n) ? " del" : ""), saved.has(s.n) ? "Remove" : "Download");
    b.onclick = async () => {
      if (saved.has(s.n)) { const c = await caches.open(AUDIO_CACHE); await c.delete(audioUrl(s.n)); saved.delete(s.n); renderDownloads(); return; }
      b.textContent = "…"; b.disabled = true;
      try { await downloadSurah(s.n, (g, t) => (b.textContent = t ? Math.round((g / t) * 100) + "%" : fmtMB(g))); } catch (e) { toast("Could not download " + s.en + ": " + e.message); }
      renderDownloads();
    };
    d.appendChild(b); list.appendChild(d);
  });
}
async function downloadAll() {
  if (DL.running) return;
  DL.running = true; DL.stop = false;
  try { if (navigator.storage && navigator.storage.persist) await navigator.storage.persist(); } catch (e) {}
  $("dlAll").hidden = true; $("dlStop").hidden = false;
  let failed = 0;
  for (const s of SURAHS) {
    if (DL.stop) break;
    if (saved.has(s.n)) continue;
    $("dlStatus").textContent = "Downloading " + s.n + ". " + s.en + "…";
    try {
      await downloadSurah(s.n, (g, t) => {
        $("dlDetail").textContent = (t ? Math.round((g / t) * 100) + "% of " : "") + fmtMB(t || g);
      });
    } catch (e) {
      if (DL.stop) break;
      failed++;
      $("dlDetail").textContent = "Problem with " + s.en + " (" + e.message + "). Will go on and retry at the end.";
      await new Promise((r) => setTimeout(r, 1500));
    }
    $("dlBar").style.width = Math.round((saved.size / SURAHS.length) * 100) + "%";
  }
  // one retry pass for failures
  if (!DL.stop && failed) {
    for (const s of SURAHS) {
      if (DL.stop || saved.has(s.n)) continue;
      try { await downloadSurah(s.n); } catch (e) {}
    }
  }
  DL.running = false; $("dlAll").hidden = false; $("dlStop").hidden = true;
  await renderDownloads();
  refreshGridDots();
}
function refreshGridDots() { if (!$("player").hidden) return; renderGrid(); }

/* ---------- updates ---------- */
let updating = false;
async function checkForUpdate(manual) {
  if (updating || !navigator.onLine) { if (manual) toast("Connect to the internet to check."); return false; }
  try {
    const r = await fetch("version.json?t=" + Date.now(), { cache: "no-store" });
    if (!r.ok) throw 0;
    const v = (await r.json()).version;
    if (v > APP_VERSION) {
      let tried = null; try { tried = sessionStorage.getItem("kq_upd_try"); } catch (e) {}
      if (String(tried) === String(v)) { if (manual) toast("Update is still being published. Try again in a minute."); return false; }   // never loop
      try { sessionStorage.setItem("kq_upd_try", String(v)); } catch (e) {}
      await applyUpdate(); return true;
    }
    if (manual) toast("You have the latest version (" + APP_VERSION + ").");
  } catch (e) { if (manual) toast("Could not check. Are you online?"); }
  return false;
}
async function applyUpdate() {
  updating = true;
  try {
    const reg = navigator.serviceWorker && (await navigator.serviceWorker.getRegistration());
    if (reg) await reg.update();
    for (const k of await caches.keys()) if (k.startsWith("kq-shell-")) await caches.delete(k);   // audio is never touched
  } catch (e) {}
  if (P.playing && !$("player").hidden) {                  // never cut off a recitation: offer instead
    const b = $("updBar"); b.hidden = false; updating = false; return;
  }
  location.reload();
}

/* ---------- settings ---------- */
function applyLook() {
  document.body.classList.remove("sz1", "sz2");
  const z = ls.get("kq_size", 0); if (z) document.body.classList.add("sz" + z);
  document.body.classList.toggle("nocolor", ls.get("kq_colors", true) === false);
}
function syncControls() {
  $("cRepeat").textContent = repLabel(); $("cSpeed").textContent = P.rate + "×"; $("cAuto").checked = P.auto;
  const sh = P.mode === "sheikh" && P.so && !!P.items;
  $("mChild").classList.toggle("on", !sh); $("mSheikh").classList.toggle("on", sh);
}
function setMode(m) {
  P.mode = m; ls.set("kq_mode", m);
  if (P.items && !$("player").hidden) { const wasPlaying = !audio.paused; playItem(P.i); if (!wasPlaying) audio.pause(); }
  syncControls(); renderSettings();
}
function setRepeat(v) { P.repeatMax = v; ls.set("kq_rep", v); P.rep = 1; markCurrent(); syncControls(); renderSettings(); }
function setRate(v) { P.rate = v; ls.set("kq_rate", v); audio.playbackRate = v; syncControls(); renderSettings(); }
function setAuto(v) { P.auto = !!v; ls.set("kq_auto", !!v); syncControls(); renderSettings(); }
async function renderSettings() {
  document.querySelectorAll("#sMode button").forEach((b) => b.classList.toggle("on", b.dataset.v === P.mode));
  document.querySelectorAll("#sSize button").forEach((b) => b.classList.toggle("on", Number(b.dataset.v) === ls.get("kq_size", 0)));
  $("sRepeat").value = String(P.repeatMax); $("sSpeed").value = String(P.rate);
  $("sAuto").checked = P.auto; $("sAwake").checked = ls.get("kq_awake", false); $("sColors").checked = ls.get("kq_colors", true) !== false;
  $("sAwake").disabled = !("wakeLock" in navigator);
  $("sVer").textContent = "Version " + APP_VERSION;
  $("dataInfo2").textContent = dataInfo();
  await refreshSaved();
  let used = "";
  try { const e = await navigator.storage.estimate(); used = " · using " + fmtMB(e.usage || 0); } catch (e) {}
  $("sStore").textContent = saved.size + " of " + SURAHS.length + " surahs saved" + used;
}
function wireSettings() {
  document.querySelectorAll("#sMode button").forEach((b) => (b.onclick = () => setMode(b.dataset.v)));
  document.querySelectorAll("#sSize button").forEach((b) => (b.onclick = () => { ls.set("kq_size", Number(b.dataset.v)); applyLook(); renderSettings(); }));
  $("sRepeat").onchange = (e) => setRepeat(Number(e.target.value));
  $("sSpeed").onchange = (e) => setRate(Number(e.target.value));
  $("sAuto").onchange = (e) => setAuto(e.target.checked);
  $("sAwake").onchange = (e) => { ls.set("kq_awake", e.target.checked); if (!e.target.checked) releaseAwake(); };
  $("sColors").onchange = (e) => { ls.set("kq_colors", e.target.checked); applyLook(); };
  $("sGuide").onclick = () => { renderKeys($("sheetList")); $("sheet").hidden = false; };
  $("sOffline").onclick = () => showView("downloads");
  $("sClear").onclick = async () => {
    if (!saved.size) return toast("Nothing is saved on this device.");
    if (!confirm("Remove all " + saved.size + " downloaded surahs from this device?")) return;
    try { await caches.delete(AUDIO_CACHE); } catch (e) {}
    saved = new Set(); toast("Downloads removed."); renderSettings();
  };
  $("sForget").onclick = () => { try { localStorage.removeItem("kq_last"); } catch (e) {} toast("Done."); renderGrid(); };
  $("sReset").onclick = () => {
    if (!confirm("Put every setting back to normal?")) return;
    Object.keys(DEFAULTS).forEach((k) => ls.set(k, DEFAULTS[k]));
    P.repeatMax = 1; P.mode = "child"; P.rate = 1; P.auto = true; audio.playbackRate = 1;
    releaseAwake(); applyLook(); syncControls(); renderSettings(); toast("Settings reset.");
  };
  $("sUpdate").onclick = async () => { $("sUpdate").disabled = true; await checkForUpdate(true); $("sUpdate").disabled = false; };
  $("updGo").onclick = () => location.reload();
  $("updLater").onclick = () => ($("updBar").hidden = true);
  void 0;
}

/* ---------- wiring ---------- */
function wire() {
  document.querySelectorAll("#tabs button").forEach((b) => (b.onclick = () => showView(b.dataset.v)));
  $("search").oninput = renderGrid;
  $("pBack").onclick = () => closePlayer();
  window.addEventListener("popstate", () => { if (!$("player").hidden) closePlayer(true); });
  $("pKey").onclick = () => { renderKeys($("sheetList")); $("sheet").hidden = false; };
  $("sheetClose").onclick = () => ($("sheet").hidden = true);
  $("sheet").onclick = (e) => { if (e.target === $("sheet")) $("sheet").hidden = true; };
  $("cPlay").onclick = () => { if (audio.paused) { if (P.items && (audio.currentTime < P.segs[0][0] - 0.5 || audio.currentTime > P.segs[P.segs.length - 1][1] + 0.5)) { setSegs(P.i); audio.currentTime = P.segs[0][0]; } audio.play().catch(() => {}); } else audio.pause(); };
  $("cNext").onclick = () => P.items ? playItem(P.i + 1) : (audio.currentTime += 30);
  $("cPrev").onclick = () => P.items ? playItem(audio.currentTime - P.segs[0][0] > 2.5 ? P.i : P.i - 1) : (audio.currentTime -= 30);
  $("cRepeat").onclick = () => setRepeat(REPEATS[(REPEATS.indexOf(P.repeatMax) + 1) % REPEATS.length]);
  $("cSpeed").onclick = () => setRate(SPEEDS[(SPEEDS.indexOf(P.rate) + 1) % SPEEDS.length]);
  $("cAuto").onchange = (e) => setAuto(e.target.checked);
  $("mChild").onclick = () => setMode("child");
  $("mSheikh").onclick = () => setMode("sheikh");
  audio.addEventListener("play", () => setPlaying(true));
  audio.addEventListener("pause", () => { setPlaying(false); saveLast(true); });
  audio.addEventListener("timeupdate", tick);
  audio.addEventListener("loadedmetadata", () => { nowKey = ""; updateNow(); });   // keeps repeat accurate when the screen is off and timers slow down
  audio.addEventListener("ended", () => { if (!P.items && P.auto && P.n < 114) openSurah(P.n + 1, 0, true); });
  audio.addEventListener("error", () => { const n = $("pNote"); n.hidden = false; n.textContent = "The audio could not load. Check the internet, or download this surah from the Offline tab."; });
  P.timer = setInterval(tick, 40);
  $("dlAll").onclick = downloadAll;
  $("dlStop").onclick = () => { DL.stop = true; if (DL.ctrl) DL.ctrl.abort(); };
  document.addEventListener("keydown", (e) => {
    if ($("player").hidden) return;
    if (e.code === "Space") { e.preventDefault(); $("cPlay").click(); }
    if (e.code === "ArrowRight") $("cPrev").click();   // Arabic reads right to left: right = earlier
    if (e.code === "ArrowLeft") $("cNext").click();
    if (e.code === "Escape") closePlayer();
    if (e.target && /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) return;
  });
  let deferred = null;
  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); deferred = e; $("installBox").hidden = false; });
  $("installBtn").onclick = async () => { if (deferred) { deferred.prompt(); deferred = null; $("installBox").hidden = true; } };
  window.addEventListener("appinstalled", () => ($("installBox").hidden = true));
  window.addEventListener("pagehide", () => saveLast(true));
  wireSettings(); applyLook(); syncControls();
  renderKeys($("keyList"));
}

(async function init() {
  wire();
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
  [SURAHS, TAJ, TIMING] = await Promise.all([loadJSON("data/surahs.json", []), loadJSON("data/tajweed.json", {}), loadJSON("data/timing.json", {})]);
  await refreshSaved();
  renderGrid();
  checkForUpdate(false);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") checkForUpdate(false); });
  setInterval(() => checkForUpdate(false), 30 * 60 * 1000);
})();
