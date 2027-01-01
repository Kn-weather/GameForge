/* GameForge Web — the interview + the browser export (GFW2+GFW4, 0.9.14).
   The flow: a staged interview over the same question bank the desktop
   wizard uses (window.GFW_QUESTIONS), a review step that shows exactly
   what GAME_DESIGN.md will say, and a download built entirely in the
   browser: the GFW3 base-project package + the per-game save key + the
   parameterized documents from the parity-proven builders
   (window.GFW), zipped by JSZip. No server, no account, nothing
   uploaded — the answers live in localStorage until cleared. */
(function () {
  "use strict";
  var GF_VERSION = "0.9.15";        // steps with each GameForge release (tested)
  var Q = window.GFW_QUESTIONS;
  var B = window.GFW;
  var SAVE_KEY = "gameforge-web-interview-v1";
  var ENC = new TextEncoder();

  // ── state ───────────────────────────────────────────────────────────────
  var state = { name: "", answers: {}, stageId: "project", confirmed: false };

  function initAnswers() {
    Q.questions.forEach(function (q) {
      if (!(q.id in state.answers)) {
        state.answers[q.id] = [q.default !== undefined ? q.default : "", false];
      }
    });
  }

  function genreStageOf(genre) {
    var s = Q.genre_to_stage[genre];
    return s === undefined ? null : s;
  }
  function genreTitle(gs) {
    for (var i = 0; i < Q.genre_stages.length; i++) {
      if (Q.genre_stages[i].id === gs) return Q.genre_stages[i].title;
    }
    return gs;
  }
  function currentGenre() { return state.answers.genre[0]; }

  // The stage list: the project page, the fixed stages, and the chosen
  // genre's stage slotted between design and technical — the desktop
  // wizard's exact order.
  function stageList() {
    var list = [{ id: "project", title: "Your game", project: true }];
    var fixed = Q.stages.slice();
    var gs = genreStageOf(currentGenre());
    if (gs) fixed.splice(2, 0, { id: gs, title: genreTitle(gs) });
    fixed.forEach(function (s) {
      list.push({
        id: s.id, title: s.title,
        questions: Q.questions.filter(function (q) { return q.stage === s.id; })
      });
    });
    return list;
  }
  function stageIndex() {
    var list = stageList();
    for (var i = 0; i < list.length; i++) if (list[i].id === state.stageId) return i;
    return 0;
  }

  // A stage is complete when every required answer is non-empty (the
  // project stage requires the game name — the desktop's location has no
  // web equivalent; the download is the deliverable).
  function stageComplete(stage) {
    if (stage.project) return !!state.name.trim();
    return stage.questions.every(function (q) {
      return !q.required || !!String(state.answers[q.id][0]).trim();
    });
  }
  function firstIncomplete() {
    var list = stageList();
    for (var i = 0; i < list.length; i++) if (!stageComplete(list[i])) return list[i];
    return null;
  }

  // ── persistence (localStorage, guarded — private mode throws) ───────────
  function save() {
    try {
      localStorage.setItem(SAVE_KEY, JSON.stringify(
        { name: state.name, answers: state.answers, stageId: state.stageId }));
    } catch (e) { /* storage unavailable — the interview still works */ }
  }
  function restore() {
    try {
      var raw = localStorage.getItem(SAVE_KEY);
      if (!raw) return false;
      var data = JSON.parse(raw);
      if (!data || typeof data !== "object" || !data.answers) return false;
      state.name = typeof data.name === "string" ? data.name : "";
      state.answers = data.answers;
      state.stageId = typeof data.stageId === "string" ? data.stageId : "project";
      initAnswers();          // new bank questions get their defaults
      return true;
    } catch (e) { return false; }
  }
  function clearSaved() {
    try { localStorage.removeItem(SAVE_KEY); } catch (e) { /* nothing to do */ }
  }

  // ── DOM helpers ─────────────────────────────────────────────────────────
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  // ── the interview UI ────────────────────────────────────────────────────
  function renderProgress() {
    var list = stageList();
    var now = stageIndex();
    var ol = $("progress");
    ol.innerHTML = "";
    list.forEach(function (s, i) {
      var li = el("li", i < now ? "done" : i === now ? "now" : "", s.title);
      ol.appendChild(li);
    });
    var li = el("li", now === list.length ? "now" : "done", "Review");
    ol.appendChild(li);
  }

  function makeControl(q) {
    var value = String(state.answers[q.id][0]);
    var input;
    if (q.type === "choice" && !q.editable) {
      input = document.createElement("select");
      q.options.forEach(function (opt) {
        var o = document.createElement("option");
        o.value = opt; o.textContent = opt;
        if (opt === value) o.selected = true;
        input.appendChild(o);
      });
      input.addEventListener("change", function () { setAnswer(q.id, input.value); });
    } else if (q.type === "choice") {          // editable: an input + its options
      input = document.createElement("input");
      input.type = "text"; input.value = value;
      input.setAttribute("list", "dl-" + q.id);
      var dl = document.createElement("datalist");
      dl.id = "dl-" + q.id;
      q.options.forEach(function (opt) {
        var o = document.createElement("option"); o.value = opt; dl.appendChild(o);
      });
      input.addEventListener("input", function () { setAnswer(q.id, input.value); });
      return { input: input, extra: dl };
    } else {
      input = document.createElement("input");
      input.type = "text"; input.value = value;
      if (q.placeholder) input.placeholder = q.placeholder;
      input.addEventListener("input", function () { setAnswer(q.id, input.value); });
    }
    return { input: input };
  }

  function setAnswer(qid, value) {
    var prev = state.answers[qid] ? state.answers[qid][0] : undefined;
    state.answers[qid] = [value, true];       // only real user edits mark touched
    if (qid === "genre" && prev !== value) renderStage();   // the stage list follows the genre
    save();
    updatePager();
  }

  function renderStage() {
    var list = stageList();
    var idx = stageIndex();
    var stage = list[idx];
    $("stage-title").textContent = stage.title;
    var fields = $("stage-fields");
    fields.innerHTML = "";

    if (stage.project) {
      var box = el("div", "q");
      var lab = el("label", null, "The game's name ");
      lab.appendChild(el("span", "req", "*"));
      lab.setAttribute("for", "field-name");
      var name_ = document.createElement("input");
      name_.type = "text"; name_.id = "field-name"; name_.value = state.name;
      name_.placeholder = "e.g. Deep Rock Delve";
      name_.addEventListener("input", function () {
        state.name = name_.value; save(); updatePager();
      });
      box.appendChild(lab);
      box.appendChild(el("p", "help",
        "The folder, the save key and every document header carry this name. " +
        "You download the project as a zip — no location to pick here."));
      box.appendChild(name_);
      fields.appendChild(box);
    } else {
      stage.questions.forEach(function (q) {
        var box = el("div", "q");
        var lab = el("label", null, q.prompt + " ");
        if (q.required) lab.appendChild(el("span", "req", "*"));
        lab.setAttribute("for", "field-" + q.id);
        var made = makeControl(q);
        made.input.id = "field-" + q.id;
        box.appendChild(lab);
        if (q.help) box.appendChild(el("p", "help", q.help));
        box.appendChild(made.input);
        if (made.extra) box.appendChild(made.extra);
        fields.appendChild(box);
      });
    }
    renderProgress();
    updatePager();
    var first = fields.querySelector("input, select");
    if (first) first.focus({ preventScroll: true });
  }

  function updatePager() {
    var list = stageList();
    var idx = stageIndex();
    $("btn-back").disabled = idx === 0;
    var complete = stageComplete(list[idx]);
    $("btn-next").textContent = idx === list.length - 1 ? "Review the design" : "Next";
    $("btn-next").disabled = !complete;
    var err = $("stage-error");
    err.hidden = true;
  }

  function gotoStage(id) { state.stageId = id; renderStage(); }
  function advance() {
    var list = stageList();
    var idx = stageIndex();
    if (!stageComplete(list[idx])) {
      var err = $("stage-error");
      err.textContent = list[idx].project
        ? "Your game needs a name before the interview continues."
        : "This page needs an answer to the required question before it continues.";
      err.hidden = false;
      return;
    }
    if (idx + 1 >= list.length) { showView("review"); renderReview(); }
    else { state.stageId = list[idx + 1].id; renderStage(); window.scrollTo(0, 0); }
  }

  // ── the review ──────────────────────────────────────────────────────────
  function answerCell(q) {
    var a = state.answers[q.id];
    var v = B.cleanName(String(a[0])).trim();
    if (!v) return null;
    return { text: v, def: !a[1] };
  }

  function renderReview() {
    var bad = firstIncomplete();
    if (bad) {                   // an earlier page went incomplete — go back
      gotoStage(bad.id);
      return;
    }
    var body = $("review-body");
    body.innerHTML = "";
    stageList().forEach(function (stage) {
      var sec = el("div", "review-stage");
      var h = el("h2");
      h.appendChild(document.createTextNode(stage.title));
      var edit = el("button", "btn", "Edit");
      edit.type = "button";
      var sid = stage.id;
      edit.addEventListener("click", function () { gotoStage(sid); });
      h.appendChild(edit);
      sec.appendChild(h);
      var table = el("table", "review");
      var head = el("tr"); head.appendChild(el("th", null, "Question"));
      head.appendChild(el("th", null, "Answer"));
      var thead = el("thead"); thead.appendChild(head); table.appendChild(thead);
      var tbody = el("tbody");
      if (stage.project) {
        var r = el("tr");
        r.appendChild(el("th", null, "The game's name"));
        var td = el("td", null, B.cleanName(state.name).trim() || "(not answered)");
        r.appendChild(td); tbody.appendChild(r);
      } else {
        stage.questions.forEach(function (q) {
          var cell = answerCell(q);
          var row = el("tr");
          row.appendChild(el("th", null, q.prompt));
          if (!cell) {
            row.appendChild(el("td", "def", "(not answered)"));
          } else {
            var td2 = el("td", null, cell.text);
            if (cell.def) td2.appendChild(el("span", "def", " (default)"));
            row.appendChild(td2);
          }
          tbody.appendChild(row);
        });
      }
      table.appendChild(tbody);
      sec.appendChild(table);
      body.appendChild(sec);
    });
  }

  // ── the export (GFW4): the package + the builders, zipped in-browser ────
  function meta() {
    return { date: new Date().toISOString().slice(0, 10), gf: GF_VERSION };
  }

  var pkgCache = null;    // {bytes, manifest} — one fetch per visit

  function fetchPackage() {
    if (pkgCache) return Promise.resolve(pkgCache);
    return fetch("assets/base-project.manifest.json")
      .then(function (r) { if (!r.ok) throw new Error("manifest " + r.status); return r.json(); })
      .then(function (manifest) {
        return fetch("assets/" + manifest.package)
          .then(function (r) { if (!r.ok) throw new Error("package " + r.status); return r.arrayBuffer(); })
          .then(function (buf) {
            pkgCache = { bytes: buf, manifest: manifest };
            return pkgCache;
          });
      });
  }

  function sha256Hex(buf) {                 // crypto.subtle when the context allows
    if (!(window.crypto && window.crypto.subtle)) return Promise.resolve(null);
    return window.crypto.subtle.digest("SHA-256", buf).then(function (h) {
      return Array.prototype.map.call(new Uint8Array(h), function (b) {
        return ("0" + b.toString(16)).slice(-2);
      }).join("");
    }).catch(function () { return null; });
  }

  // Build the complete project as {path: bytes} — EXACTLY the files the
  // desktop wizard's create_project writes (the parity the suite holds
  // against tests/fixtures/gfw1 and the GFW3 simulation).
  function buildProjectFiles() {
    var name = B.cleanName(state.name.trim());
    var manifest = null;               // captured for the zip step below
    return fetchPackage().then(function (pkg) {
      manifest = pkg.manifest;
      return sha256Hex(pkg.bytes).then(function (hex) {
        var verification;
        if (hex === null) verification = "not-verified";
        else if (hex === pkg.manifest.package_sha256.slice(7)) verification = "sha256-ok";
        else return Promise.reject(new Error(
          "The base package failed its SHA-256 check — the download is corrupt. Reload the page."));
        verificationInfo = verification;
        return JSZip.loadAsync(pkg.bytes);
      });
    }).then(function (zip) {
      var files = {};
      var dirs = [];
      var entries = [];
      zip.forEach(function (rel, entry) {
        entries.push({ rel: rel, entry: entry });
      });
      var chain = Promise.resolve();
      entries.forEach(function (e) {
        chain = chain.then(function () {
          if (e.entry.dir) { dirs.push(e.rel); return; }
          return e.entry.async("uint8array").then(function (data) {
            files[e.rel] = data;
          });
        });
      });
      return chain.then(function () {
        var display = name;
        var key = B.saveKeyOf(display);
        files["game/main.js"] = ENC.encode(
          new TextDecoder().decode(files["game/main.js"])
            .split(manifest.save_key_template).join(key));
        files["project.yaml"] = ENC.encode(B.buildProjectYaml(display));
        files["version.txt"] = ENC.encode("v0.1.0");
        files["CHANGELOG.md"] = ENC.encode(B.buildChangelogMd(display));
        files["GAME_DESIGN.md"] = ENC.encode(B.buildDesignMd(interviewAnswers(), meta()));
        files["AI_CREATE_GAME.md"] = ENC.encode(B.buildPromptMd(interviewAnswers(), meta()));
        files["HANDOFF.md"] = ENC.encode(B.buildHandoffMd(display));
        return {
          files: files, dirs: dirs,
          zipName: B.sanitizeName(display) + "_GameForge_Handoff.zip",
          verification: verificationInfo
        };
      });
    });
  }

  var verificationInfo = "not-verified";

  // The answers as the builders see them: [value, touched] pairs with the
  // name folded in — the same shape the desktop wizard's collect() returns.
  function interviewAnswers() {
    var out = { name: [B.cleanName(state.name.trim()), true] };
    Object.keys(state.answers).forEach(function (k) { out[k] = state.answers[k]; });
    return out;
  }

  function renderDownload() {
    var status = $("pkg-status");
    status.textContent = "Preparing the package…";
    status.className = "note";
    $("dl-body").hidden = true;
    buildProjectFiles().then(function (proj) {
      var vNote = proj.verification === "sha256-ok"
        ? "package verified (SHA-256)"
        : "package not verified (SHA-256 needs HTTPS)";
      status.innerHTML = "";
      var b = el("span",
        proj.verification === "sha256-ok" ? "ok-badge" : "warn-badge", vNote);
      status.appendChild(document.createTextNode("Base "));
      status.appendChild(b);
      status.appendChild(document.createTextNode(" · " +
        (Object.keys(proj.files).length + proj.dirs.length) + " entries."));
      $("dl-line").textContent = proj.zipName + " — the complete " +
        B.cleanName(state.name.trim()) + " project: the engine, the working starter, " +
        "your design record and the AI brief.";
      currentZip = proj;
      var list = $("pkg-list");
      list.innerHTML = "";
      Object.keys(proj.files).sort().forEach(function (rel) {
        list.appendChild(el("li", null, rel));
      });
      $("dl-body").hidden = false;
    }).catch(function (err) {
      status.textContent = "The package could not be prepared: " + err.message +
        " (If you opened this page from the file system, serve it first: py -m http.server)";
      status.className = "note";
    });
  }

  var currentZip = null;

  function doDownload() {
    if (!currentZip) return;
    var zip = new JSZip();
    currentZip.dirs.slice().sort().forEach(function (d) {
      zip.folder(d.replace(/\/+$/, ""));
    });
    Object.keys(currentZip.files).sort().forEach(function (rel) {
      zip.file(rel, currentZip.files[rel]);
    });
    zip.generateAsync({ type: "blob", compression: "DEFLATE" })
      .then(function (blob) {
        var a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = currentZip.zipName;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 30000);
      });
  }

  function copyInstruction() {
    var text = $("ai-instruction").textContent;
    var done = function () {
      $("btn-copy").textContent = "Copied";
      setTimeout(function () { $("btn-copy").textContent = "Copy instruction"; }, 2000);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, done);
    } else {
      var ta = document.createElement("textarea");
      ta.value = text; document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); } catch (e) { /* best effort */ }
      ta.remove(); done();
    }
  }

  // ── views / nav ─────────────────────────────────────────────────────────
  var VIEWS = ["home", "interview", "review", "download", "desktop", "help"];
  function showView(id) {
    if (VIEWS.indexOf(id) < 0) id = "home";
    VIEWS.forEach(function (v) { $("view-" + v).hidden = v !== id; });
    var navs = document.querySelectorAll(".nav");
    for (var i = 0; i < navs.length; i++) {
      var btn = navs[i];
      if (btn.getAttribute("data-view") === id) btn.setAttribute("aria-current", "page");
      else btn.removeAttribute("aria-current");
    }
    if (id === "interview") renderStage();
    if (id === "review") renderReview();
    if (id === "download") renderDownload();
    window.scrollTo(0, 0);
  }

  // ── boot ────────────────────────────────────────────────────────────────
  function boot() {
    // icons: <img data-gi="name"> ← the engine registry's own set
    var icons = document.querySelectorAll("img[data-gi]");
    for (var i = 0; i < icons.length; i++) {
      var name = icons[i].getAttribute("data-gi");
      if (window.GFW_ICONS[name]) icons[i].src = window.GFW_ICONS[name];
    }
    $("gf-version").textContent = GF_VERSION;
    $("foot-version").textContent = GF_VERSION;

    var restored = restore();
    initAnswers();
    if (restored) {
      var note = $("save-note");
      note.textContent = "Saved answers restored from this browser — continue where you left off.";
      note.hidden = false;
    }

    var viewButtons = document.querySelectorAll("[data-view]");
    for (var b = 0; b < viewButtons.length; b++) {
      viewButtons[b].addEventListener("click", function (ev) {
        showView(ev.currentTarget.getAttribute("data-view"));
      });
    }
    $("stage-form").addEventListener("submit", function (ev) { ev.preventDefault(); advance(); });
    $("btn-back").addEventListener("click", function () {
      var list = stageList();
      var idx = stageIndex();
      if (idx > 0) { state.stageId = list[idx - 1].id; renderStage(); }
      else showView("home");
    });
    $("btn-clear").addEventListener("click", function () {
      clearSaved();
      state.name = ""; state.answers = {}; state.stageId = "project";
      initAnswers();
      var note = $("save-note");
      note.textContent = "Saved answers cleared.";
      note.hidden = false;
      renderStage();
    });
    $("btn-review-back").addEventListener("click", function () {
      var last = stageList().length - 1;
      state.stageId = stageList()[last].id;
      showView("interview");
    });
    $("btn-confirm").addEventListener("click", function () { showView("download"); });
    $("btn-download").addEventListener("click", doDownload);
    $("btn-copy").addEventListener("click", copyInstruction);
    $("btn-again").addEventListener("click", function () {
      clearSaved();
      state.name = ""; state.answers = {}; state.stageId = "project"; state.confirmed = false;
      initAnswers();
      showView("home");
    });
    showView("home");
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  // The testing surface (tests/test_gfw2_4.py drives these headless):
  // the same functions the buttons use — nothing extra, nothing hidden.
  window.GFW_APP = {
    version: GF_VERSION,
    state: state,
    setAnswer: function (qid, value) { setAnswer(qid, value); },
    setName: function (v) { state.name = v; save(); },
    stageList: stageList,
    stageComplete: stageComplete,
    buildProjectFiles: buildProjectFiles,
    interviewAnswers: interviewAnswers,
    meta: meta
  };
})();
