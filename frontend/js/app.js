import { apiRequest, setCsrfToken } from "./api.js";
import { renderAnalytics } from "./analytics.js";
import { renderErrorDetail, renderErrorNotebook } from "./errors.js";
import { renderDrillSession, renderGrammarHub, renderGrammarMaterialDetail } from "./grammar.js";

const state = {
  user: null,
  view: "dashboard",
  authMode: "login",
  selectedId: null,
  references: {
    partsOfSpeech: [],
    tensePatterns: [],
    meanings: [],
    tags: [],
    sources: [],
    vocabularies: [],
  },
  vocabFilters: {
    q: "",
    status: "active",
    part_of_speech: "",
    is_stative: "",
    source_id: "",
    tag_id: "",
  },
  sourceFilters: {
    q: "",
    source_type: "",
    tag_id: "",
  },
  grammarTab: "materials",
};

const topbarEl = document.getElementById("topbar");
const viewRootEl = document.getElementById("view-root");
const bannerEl = document.getElementById("flash-banner");

function esc(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showBanner(message, type = "success") {
  bannerEl.textContent = message;
  bannerEl.className = `banner ${type}`;
  bannerEl.hidden = false;
}

function clearBanner() {
  bannerEl.hidden = true;
  bannerEl.textContent = "";
}

function safeUrl(url) {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.href : null;
  } catch {
    return null;
  }
}

function makeIdempotencyKey() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `rev-${Date.now()}-${Math.random().toString(36).slice(2, 11)}`;
}

function formatLocalDateTime(isoString, tzName) {
  if (!isoString) return "-";
  try {
    return new Intl.DateTimeFormat("id-ID", {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: tzName || "UTC",
    }).format(new Date(isoString));
  } catch {
    return isoString;
  }
}

async function loadSharedReferences() {
  const [pos, tenses, meanings, tags, sources, vocabs] = await Promise.all([
    apiRequest("/references/parts-of-speech"),
    apiRequest("/references/tense-patterns"),
    apiRequest("/meanings"),
    apiRequest("/tags"),
    apiRequest("/sources"),
    apiRequest("/vocabularies"),
  ]);
  state.references = {
    partsOfSpeech: pos,
    tensePatterns: tenses,
    meanings,
    tags,
    sources,
    vocabularies: vocabs,
  };
}

function updateNavActive() {
  topbarEl.hidden = !state.user;
  document.querySelectorAll("[data-nav]").forEach((btn) => {
    const target = btn.dataset.nav;
    const isMatch =
      state.view === target ||
      (target === "vocabularies" && state.view.startsWith("vocabulary")) ||
      (target === "sources" && state.view.startsWith("source")) ||
      (target === "grammar" && state.view.startsWith("grammar")) ||
      (target === "errors" && state.view.startsWith("error"));
    btn.classList.toggle("active", isMatch);
  });
}

async function navigate(view, selectedId = null) {
  clearBanner();
  state.view = view;
  state.selectedId = selectedId;
  await render();
}

function renderAuthView() {
  topbarEl.hidden = true;
  const detectedTz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  const isLogin = state.authMode === "login";

  viewRootEl.innerHTML = `
    <div class="auth-wrap card">
      <div class="brand" style="margin-bottom: 1rem;">
        <span class="brand-logo">L</span>
        <div>
          <h1 style="margin:0;font-size:1.3rem;">Lexora</h1>
          <span class="muted">Asisten Belajar Bahasa Inggris</span>
        </div>
      </div>

      <div class="tabs">
        <button type="button" class="btn ${isLogin ? "btn-primary" : ""}" id="tab-login">Masuk</button>
        <button type="button" class="btn ${!isLogin ? "btn-primary" : ""}" id="tab-register">Daftar Akun</button>
      </div>

      <form id="auth-form">
        <div class="form-group">
          <label for="auth-email">Email</label>
          <input id="auth-email" type="email" required placeholder="nama@contoh.com" />
        </div>
        <div class="form-group">
          <label for="auth-password">Kata Sandi</label>
          <input id="auth-password" type="password" required minlength="${isLogin ? 1 : 8}" placeholder="Minimal 8 karakter" />
        </div>
        ${
          isLogin
            ? ""
            : `
          <div class="form-group">
            <label for="auth-tz">Zona Waktu</label>
            <input id="auth-tz" type="text" required value="${esc(detectedTz)}" />
          </div>
          <div class="form-group">
            <label for="auth-goal">Target Kata Baru Harian</label>
            <input id="auth-goal" type="number" min="0" max="500" value="10" required />
          </div>
        `
        }
        <button type="submit" class="btn btn-primary" style="width:100%;">
          ${isLogin ? "Masuk" : "Buat Akun & Mulai Belajar"}
        </button>
      </form>
    </div>
  `;

  document.getElementById("tab-login").addEventListener("click", () => {
    state.authMode = "login";
    clearBanner();
    renderAuthView();
  });
  document.getElementById("tab-register").addEventListener("click", () => {
    state.authMode = "register";
    clearBanner();
    renderAuthView();
  });

  document.getElementById("auth-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    clearBanner();
    const email = document.getElementById("auth-email").value.trim();
    const password = document.getElementById("auth-password").value;
    try {
      let result;
      if (isLogin) {
        result = await apiRequest("/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
      } else {
        const timezone = document.getElementById("auth-tz").value.trim();
        const goal = Number(document.getElementById("auth-goal").value);
        result = await apiRequest("/auth/register", {
          method: "POST",
          body: JSON.stringify({
            email,
            password,
            timezone,
            default_daily_new_word_goal: goal,
          }),
        });
      }
      state.user = result.user;
      setCsrfToken(result.csrf_token);
      state.view = "dashboard";
      await render();
    } catch (err) {
      showBanner(err.message, "error");
    }
  });
}

async function renderDashboard() {
  const [summary, todayGoal, userSettings] = await Promise.all([
    apiRequest("/dashboard/summary"),
    apiRequest("/goals/today"),
    apiRequest("/settings"),
  ]);
  viewRootEl.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Dashboard Belajar</h1>
        <span class="muted">Akun: ${esc(state.user.email)} · Zona waktu: ${esc(summary.timezone)}</span>
      </div>
      <div class="row">
        <button type="button" class="btn btn-primary" id="dash-start-srs">Mulai Flashcard (${summary.due_reviews_count} jatuh tempo)</button>
        <button type="button" class="btn" id="dash-add-vocab">+ Tambah Kosakata</button>
        <button type="button" class="btn" id="dash-add-source">+ Tambah Sumber</button>
      </div>
    </div>

    <div class="grid grid-stats" style="margin-bottom: 1rem;">
      <div class="stat-card">
        <span class="muted">Total Kosakata</span>
        <div class="stat-value">${summary.total_vocabularies}</div>
      </div>
      <div class="stat-card">
        <span class="muted">Sudah Dipelajari (SRS)</span>
        <div class="stat-value">${summary.learned_vocabularies}</div>
      </div>
      <div class="stat-card">
        <span class="muted">Kata Baru Tersedia</span>
        <div class="stat-value">${summary.new_available_vocabularies}</div>
      </div>
      <div class="stat-card">
        <span class="muted">Ulasan Jatuh Tempo</span>
        <div class="stat-value">${summary.due_reviews_count}</div>
      </div>
      <div class="stat-card">
        <span class="muted">Review Selesai Hari Ini</span>
        <div class="stat-value">${summary.reviews_completed_today}</div>
      </div>
      <div class="stat-card">
        <span class="muted">Target Kata Baru Hari Ini</span>
        <div class="stat-value">${todayGoal.learned_today_count} / ${todayGoal.new_word_goal}</div>
      </div>
    </div>

    <div class="grid grid-2" style="margin-bottom:1rem;">
      <div class="card">
        <h3 style="margin-top:0;">Ringkasan Grammar (Terpisah dari SRS)</h3>
        <div class="row between">
          <span>Total Latihan Dikerjakan: <strong>${summary.grammar_total_attempts}</strong></span>
          <span>Benar: <strong>${summary.grammar_correct_attempts}</strong></span>
          <span>Akurasi: <strong>${summary.grammar_accuracy_percent !== null ? `${summary.grammar_accuracy_percent}%` : "-"}</strong></span>
        </div>
      </div>
      <div class="card">
        <h3 style="margin-top:0;">Ringkasan Error Notebook</h3>
        <div class="row between">
          <span>Total Catatan Kesalahan: <strong>${summary.error_total_count}</strong></span>
          <span>Kategori Terbanyak: <strong>${esc(summary.top_error_category || "-")}</strong></span>
        </div>
      </div>
    </div>

    <div class="card">
      <h3 style="margin-top:0;">Aktivitas Belajar Terbaru</h3>
      ${
        summary.recent_activities.length
          ? summary.recent_activities
              .map(
                (a) => `
              <div class="sub-box row between">
                <div>
                  <strong>${esc(a.title)}</strong>
                  <span class="muted"> — ${esc(a.detail)}</span>
                </div>
                <span class="muted">${esc(formatLocalDateTime(a.occurred_at, summary.timezone))}</span>
              </div>`
              )
              .join("")
          : `<p class="muted" style="margin:0;">Belum ada aktivitas belajar tercatat.</p>`
      }
    </div>

    <div class="grid grid-2">
      <div class="card">
        <h2 style="margin-top:0;">Target Kata Baru Hari Ini</h2>
        <p class="muted">Tanggal lokal: ${esc(todayGoal.goal_date)} ${todayGoal.is_override ? "(Override khusus)" : "(Bawaan)"}. Menurunkan target tidak menghapus ulasan jatuh tempo.</p>
        <form id="today-goal-form" class="row">
          <input id="today-goal-input" type="number" min="0" max="500" value="${todayGoal.new_word_goal}" style="max-width:130px;" required />
          <button type="submit" class="btn btn-primary btn-sm">Simpan Target Hari Ini</button>
        </form>
      </div>

      <div class="card">
        <h2 style="margin-top:0;">Preferensi Bawaan</h2>
        <form id="settings-form" class="grid grid-2">
          <div class="form-group" style="margin:0;">
            <label for="set-tz">Zona Waktu (IANA)</label>
            <input id="set-tz" type="text" value="${esc(userSettings.timezone)}" required />
          </div>
          <div class="form-group" style="margin:0;">
            <label for="set-goal">Target Bawaan / Hari</label>
            <input id="set-goal" type="number" min="0" max="500" value="${userSettings.default_daily_new_word_goal}" required />
          </div>
          <div style="grid-column: 1 / -1;">
            <button type="submit" class="btn btn-sm">Simpan Preferensi</button>
          </div>
        </form>
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card">
        <h2 style="margin-top:0;">Perpustakaan Kosakata</h2>
        <p class="muted">Kelola kata, arti (sistem & pribadi), bentuk kata (V1/V2/V3/V-ing), kolokasi, serta contoh kalimat.</p>
        <button type="button" class="btn btn-primary" id="dash-go-vocabs">Buka Daftar Kosakata</button>
      </div>
      <div class="card">
        <h2 style="margin-top:0;">Source Hub & Tags</h2>
        <p class="muted">Simpan artikel, video, buku, dan catatan belajar lalu hubungkan langsung dengan kosakata.</p>
        <button type="button" class="btn btn-primary" id="dash-go-sources">Buka Source Hub</button>
      </div>
    </div>
  `;

  document.getElementById("dash-start-srs").addEventListener("click", () => navigate("flashcards"));
  document.getElementById("dash-add-vocab").addEventListener("click", () => navigate("vocabulary-form"));
  document.getElementById("dash-add-source").addEventListener("click", () => navigate("source-form"));
  document.getElementById("dash-go-vocabs").addEventListener("click", () => navigate("vocabularies"));
  document.getElementById("dash-go-sources").addEventListener("click", () => navigate("sources"));

  document.getElementById("today-goal-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const val = Number(document.getElementById("today-goal-input").value);
      await apiRequest("/goals/today", { method: "PUT", body: JSON.stringify({ new_word_goal: val }) });
      await renderDashboard();
      showBanner("Target kata baru hari ini diperbarui.");
    } catch (err) {
      showBanner(err.message, "error");
    }
  });

  document.getElementById("settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const updated = await apiRequest("/settings", {
        method: "PATCH",
        body: JSON.stringify({
          timezone: document.getElementById("set-tz").value.trim(),
          default_daily_new_word_goal: Number(document.getElementById("set-goal").value),
        }),
      });
      state.user.timezone = updated.timezone;
      state.user.default_daily_new_word_goal = updated.default_daily_new_word_goal;
      await renderDashboard();
      showBanner("Preferensi akun diperbarui.");
    } catch (err) {
      showBanner(err.message, "error");
    }
  });
}

async function renderFlashcards() {
  const [queue, history] = await Promise.all([
    apiRequest("/srs/queue"),
    apiRequest("/srs/history?limit=10"),
  ]);

  const currentItem = queue.items[0] || null;
  let revealed = false;
  let cardShownAt = performance.now();
  let currentIdemKey = makeIdempotencyKey();
  let isSubmitting = false;

  function draw() {
    const v = currentItem ? currentItem.vocabulary : null;
    const prog = currentItem ? currentItem.srs_progress : null;

    viewRootEl.innerHTML = `
      <div class="page-header">
        <div>
          <h1>Flashcard &amp; SRS (SM-2)</h1>
          <span class="muted">
            Jatuh tempo: <strong>${queue.due_count}</strong> ·
            Kata baru tersedia: <strong>${queue.new_available_count}</strong> ·
            Kuota hari ini: <strong>${queue.learned_today_count} / ${queue.daily_goal}</strong>
          </span>
        </div>
        <button type="button" class="btn" id="fc-refresh">Muat Ulang Antrean</button>
      </div>

      ${
        !currentItem
          ? `
        <div class="card" style="text-align:center;padding:2rem 1rem;">
          <h2 style="margin-top:0;">Antrean Ulasan Selesai!</h2>
          <p class="muted">Tidak ada kartu jatuh tempo dan kuota kata baru hari ini telah terpenuhi (atau belum ada kata aktif baru).</p>
          <div class="row" style="justify-content:center;margin-top:1rem;">
            <button type="button" class="btn btn-primary" id="fc-go-vocab">Tambah Kosakata Baru</button>
            <button type="button" class="btn" id="fc-go-dash">Kembali ke Dashboard</button>
          </div>
        </div>
      `
          : `
        <div class="card" style="padding:1.5rem;">
          <div class="row between" style="margin-bottom:0.75rem;">
            <div class="row">
              <span class="badge ${currentItem.card_type === "due" ? "badge-warning" : "badge-primary"}">
                ${currentItem.card_type === "due" ? "Ulasan Jatuh Tempo" : "Kosakata Baru"}
              </span>
              ${v.part_of_speech ? `<span class="badge">${esc(v.part_of_speech)}</span>` : ""}
              ${v.is_stative ? `<span class="badge badge-warning">stative</span>` : ""}
            </div>
            ${
              prog
                ? `<span class="muted">Rep: ${prog.repetition} · EF: ${prog.easiness_factor.toFixed(2)} · Interval: ${prog.interval_days}h</span>`
                : `<span class="muted">Initial EF: 2.50</span>`
            }
          </div>

          <div style="text-align:center;padding:1.5rem 0.5rem;">
            <div style="font-size:2rem;font-weight:700;">${esc(v.word)}</div>
          </div>

          ${
            !revealed
              ? `
            <div style="text-align:center;margin-top:0.5rem;">
              <button type="button" class="btn btn-primary" id="fc-reveal">Tampilkan Jawaban &amp; Konteks</button>
            </div>
          `
              : `
            <hr class="divider" />
            <div class="grid grid-2">
              <div>
                <h3 style="margin-top:0;">Arti</h3>
                ${
                  v.meanings.length
                    ? v.meanings
                        .map(
                          (m) =>
                            `<div class="sub-box"><strong>${esc(m.meaning_id || "-")}</strong>${
                              m.meaning_en ? `<div class="muted">${esc(m.meaning_en)}</div>` : ""
                            }</div>`
                        )
                        .join("")
                    : `<p class="muted">Belum ada arti.</p>`
                }
                ${
                  v.forms.length
                    ? `<h3>Bentuk Kata</h3><div class="row">${v.forms
                        .map((f) => `<span class="badge">${esc(f.form_type)}: ${esc(f.form_value)}</span>`)
                        .join("")}</div>`
                    : ""
                }
              </div>
              <div>
                ${
                  v.collocations.length
                    ? `<h3 style="margin-top:0;">Kolokasi</h3>${v.collocations
                        .map((c) => `<div class="sub-box"><strong>${esc(c.phrase)}</strong>${c.meaning ? ` — ${esc(c.meaning)}` : ""}</div>`)
                        .join("")}`
                    : ""
                }
                <h3>Contoh Kalimat</h3>
                ${
                  v.examples.length
                    ? v.examples
                        .map(
                          (ex) =>
                            `<div class="sub-box"><div>${esc(ex.example_en)}</div>${
                              ex.example_id ? `<div class="muted">${esc(ex.example_id)}</div>` : ""
                            }</div>`
                        )
                        .join("")
                    : `<p class="muted">Belum ada contoh kalimat.</p>`
                }
              </div>
            </div>

            <hr class="divider" />
            <div style="text-align:center;">
              <p class="muted" style="margin-bottom:0.6rem;">Nilai seberapa mudah Anda mengingat kata ini:</p>
              <div class="row" style="justify-content:center;">
                <button type="button" class="btn btn-danger" data-rate="Again">Again (0)</button>
                <button type="button" class="btn" data-rate="Hard">Hard (3)</button>
                <button type="button" class="btn btn-primary" data-rate="Good">Good (4)</button>
                <button type="button" class="btn" style="border-color:var(--success);color:var(--success);" data-rate="Easy">Easy (5)</button>
              </div>
            </div>
          `
          }
        </div>
      `
      }

      <div class="card">
        <h3 style="margin-top:0;">Riwayat Ulasan Terakhir (${esc(state.user.timezone)})</h3>
        ${
          history.length
            ? history
                .map(
                  (h) => `
                <div class="sub-box row between">
                  <div>
                    <strong>${esc(h.word)}</strong>
                    <span class="badge">${esc(h.rating)} (q=${h.quality})</span>
                    <span class="muted">EF ${h.ef_before.toFixed(2)} &rarr; ${h.ef_after.toFixed(2)} · Interval ${h.interval_after}h</span>
                  </div>
                  <span class="muted">Berikutnya: ${esc(formatLocalDateTime(h.next_review_at_after, state.user.timezone))}</span>
                </div>`
                )
                .join("")
            : `<p class="muted" style="margin:0;">Belum ada riwayat ulasan.</p>`
        }
      </div>
    `;

    document.getElementById("fc-refresh").addEventListener("click", () => renderFlashcards());
    const goVocab = document.getElementById("fc-go-vocab");
    if (goVocab) goVocab.addEventListener("click", () => navigate("vocabulary-form"));
    const goDash = document.getElementById("fc-go-dash");
    if (goDash) goDash.addEventListener("click", () => navigate("dashboard"));

    const revealBtn = document.getElementById("fc-reveal");
    if (revealBtn) {
      revealBtn.addEventListener("click", () => {
        revealed = true;
        draw();
      });
    }

    viewRootEl.querySelectorAll("[data-rate]").forEach((btn) =>
      btn.addEventListener("click", async () => {
        if (isSubmitting || !currentItem) return;
        isSubmitting = true;
        viewRootEl.querySelectorAll("[data-rate]").forEach((b) => (b.disabled = true));
        const elapsedMs = Math.max(0, Math.round(performance.now() - cardShownAt));
        try {
          const res = await apiRequest("/srs/reviews", {
            method: "POST",
            body: JSON.stringify({
              vocabulary_id: currentItem.vocabulary.id,
              rating: btn.dataset.rate,
              response_time_ms: elapsedMs,
              idempotency_key: currentIdemKey,
            }),
          });
          showBanner(
            `${res.review_log.word}: ${res.review_log.rating} disimpan. Ulasan berikutnya: ${formatLocalDateTime(
              res.srs_progress.next_review_at,
              state.user.timezone
            )} (interval ${res.srs_progress.interval_days} hari).`
          );
          await renderFlashcards();
        } catch (err) {
          isSubmitting = false;
          viewRootEl.querySelectorAll("[data-rate]").forEach((b) => (b.disabled = false));
          showBanner(err.message, "error");
        }
      })
    );
  }

  draw();
}

async function renderVocabularyList() {
  await loadSharedReferences();
  const params = new URLSearchParams();
  if (state.vocabFilters.q) params.set("q", state.vocabFilters.q);
  if (state.vocabFilters.status) params.set("status", state.vocabFilters.status);
  if (state.vocabFilters.part_of_speech) params.set("part_of_speech", state.vocabFilters.part_of_speech);
  if (state.vocabFilters.is_stative !== "") params.set("is_stative", state.vocabFilters.is_stative);
  if (state.vocabFilters.source_id) params.set("source_id", state.vocabFilters.source_id);
  if (state.vocabFilters.tag_id) params.set("tag_id", state.vocabFilters.tag_id);

  const vocabs = await apiRequest(`/vocabularies?${params.toString()}`);

  viewRootEl.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Daftar Kosakata</h1>
        <span class="muted">${vocabs.length} entri ditampilkan</span>
      </div>
      <button type="button" class="btn btn-primary" id="btn-new-vocab">+ Tambah Kosakata</button>
    </div>

    <form class="card" id="vocab-filter-form">
      <div class="grid grid-3">
        <div class="form-group">
          <label for="vf-q">Cari Kata / Arti / Kolokasi</label>
          <input id="vf-q" type="text" value="${esc(state.vocabFilters.q)}" placeholder="mis. learn, pergi..." />
        </div>
        <div class="form-group">
          <label for="vf-status">Status</label>
          <select id="vf-status">
            <option value="active" ${state.vocabFilters.status === "active" ? "selected" : ""}>Aktif</option>
            <option value="archived" ${state.vocabFilters.status === "archived" ? "selected" : ""}>Arsip</option>
            <option value="all" ${state.vocabFilters.status === "all" ? "selected" : ""}>Semua</option>
          </select>
        </div>
        <div class="form-group">
          <label for="vf-pos">Kelas Kata</label>
          <select id="vf-pos">
            <option value="">Semua kelas kata</option>
            ${state.references.partsOfSpeech
              .map(
                (p) =>
                  `<option value="${esc(p)}" ${state.vocabFilters.part_of_speech === p ? "selected" : ""}>${esc(p)}</option>`
              )
              .join("")}
          </select>
        </div>
        <div class="form-group">
          <label for="vf-stative">Stative Verb</label>
          <select id="vf-stative">
            <option value="" ${state.vocabFilters.is_stative === "" ? "selected" : ""}>Semua</option>
            <option value="true" ${state.vocabFilters.is_stative === "true" ? "selected" : ""}>Hanya Stative</option>
            <option value="false" ${state.vocabFilters.is_stative === "false" ? "selected" : ""}>Non-Stative</option>
          </select>
        </div>
        <div class="form-group">
          <label for="vf-source">Sumber Belajar</label>
          <select id="vf-source">
            <option value="">Semua sumber</option>
            ${state.references.sources
              .map(
                (s) =>
                  `<option value="${esc(s.id)}" ${state.vocabFilters.source_id === s.id ? "selected" : ""}>${esc(s.title)}</option>`
              )
              .join("")}
          </select>
        </div>
        <div class="form-group">
          <label for="vf-tag">Tag</label>
          <select id="vf-tag">
            <option value="">Semua tag</option>
            ${state.references.tags
              .map(
                (t) => `<option value="${esc(t.id)}" ${state.vocabFilters.tag_id === t.id ? "selected" : ""}>${esc(t.name)}</option>`
              )
              .join("")}
          </select>
        </div>
      </div>
      <div class="row">
        <button type="submit" class="btn btn-primary btn-sm">Terapkan Filter</button>
        <button type="button" class="btn btn-sm" id="vf-reset">Reset</button>
      </div>
    </form>

    ${
      vocabs.length === 0
        ? `<div class="card"><p class="muted" style="margin:0;">Belum ada kosakata yang cocok dengan filter.</p></div>`
        : vocabs
            .map(
              (v) => `
          <article class="card">
            <div class="row between" style="margin-bottom:0.45rem;">
              <div class="row">
                <strong style="font-size:1.15rem;">${esc(v.word)}</strong>
                ${v.part_of_speech ? `<span class="badge badge-primary">${esc(v.part_of_speech)}</span>` : ""}
                ${v.is_stative ? `<span class="badge badge-warning">stative</span>` : ""}
                <span class="badge ${v.status === "active" ? "badge-success" : ""}">${esc(v.status)}</span>
              </div>
              <div class="row">
                <button type="button" class="btn btn-sm" data-vocab-detail="${esc(v.id)}">Detail</button>
                <button type="button" class="btn btn-sm" data-vocab-edit="${esc(v.id)}">Edit</button>
                <button type="button" class="btn btn-sm ${v.status === "active" ? "btn-danger" : ""}" data-vocab-toggle="${esc(v.id)}" data-vocab-status="${esc(v.status)}">
                  ${v.status === "active" ? "Arsipkan" : "Aktifkan"}
                </button>
              </div>
            </div>
            ${
              v.meanings.length
                ? `<div style="margin-bottom:0.4rem;">${v.meanings
                    .map(
                      (m) =>
                        `<div>${m.is_system ? `<span class="badge badge-system">Sistem</span> ` : ""}${esc(
                          m.meaning_id || m.meaning_en
                        )}${m.meaning_id && m.meaning_en ? ` <span class="muted">(${esc(m.meaning_en)})</span>` : ""}</div>`
                    )
                    .join("")}</div>`
                : `<div class="muted">Belum ada arti</div>`
            }
            <div class="row" style="margin-top:0.4rem;">
              ${v.sources.map((s) => `<span class="badge">${esc(s.title)}</span>`).join("")}
              ${v.tags.map((t) => `<span class="badge badge-primary">#${esc(t.name)}</span>`).join("")}
            </div>
          </article>
        `
            )
            .join("")
    }
  `;

  document.getElementById("btn-new-vocab").addEventListener("click", () => navigate("vocabulary-form"));

  document.getElementById("vocab-filter-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    state.vocabFilters = {
      q: document.getElementById("vf-q").value.trim(),
      status: document.getElementById("vf-status").value,
      part_of_speech: document.getElementById("vf-pos").value,
      is_stative: document.getElementById("vf-stative").value,
      source_id: document.getElementById("vf-source").value,
      tag_id: document.getElementById("vf-tag").value,
    };
    await renderVocabularyList();
  });

  document.getElementById("vf-reset").addEventListener("click", async () => {
    state.vocabFilters = { q: "", status: "active", part_of_speech: "", is_stative: "", source_id: "", tag_id: "" };
    await renderVocabularyList();
  });

  viewRootEl.querySelectorAll("[data-vocab-detail]").forEach((btn) =>
    btn.addEventListener("click", () => navigate("vocabulary-detail", btn.dataset.vocabDetail))
  );
  viewRootEl.querySelectorAll("[data-vocab-edit]").forEach((btn) =>
    btn.addEventListener("click", () => navigate("vocabulary-form", btn.dataset.vocabEdit))
  );
  viewRootEl.querySelectorAll("[data-vocab-toggle]").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const id = btn.dataset.vocabToggle;
      const action = btn.dataset.vocabStatus === "active" ? "archive" : "unarchive";
      try {
        await apiRequest(`/vocabularies/${id}/${action}`, { method: "POST" });
        await renderVocabularyList();
        showBanner(action === "archive" ? "Kosakata diarsipkan." : "Kosakata diaktifkan kembali.");
      } catch (err) {
        showBanner(err.message, "error");
      }
    })
  );
}

async function renderVocabularyDetail(vocabId) {
  const v = await apiRequest(`/vocabularies/${vocabId}`);

  viewRootEl.innerHTML = `
    <div class="page-header">
      <div class="row">
        <button type="button" class="btn btn-sm" id="vd-back">&larr; Kembali</button>
        <h1>${esc(v.word)}</h1>
        ${v.part_of_speech ? `<span class="badge badge-primary">${esc(v.part_of_speech)}</span>` : ""}
        ${v.is_stative ? `<span class="badge badge-warning">Stative Verb</span>` : ""}
        <span class="badge ${v.status === "active" ? "badge-success" : ""}">${esc(v.status)}</span>
      </div>
      <div class="row">
        <button type="button" class="btn btn-primary" id="vd-edit">Edit Kosakata</button>
        <button type="button" class="btn ${v.status === "active" ? "btn-danger" : ""}" id="vd-archive">
          ${v.status === "active" ? "Arsipkan" : "Aktifkan Kembali"}
        </button>
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card">
        <h3 style="margin-top:0;">Arti Kata</h3>
        ${
          v.meanings.length
            ? v.meanings
                .map(
                  (m) => `
                <div class="sub-box">
                  <div class="row between">
                    <strong>${esc(m.meaning_id || "-")}</strong>
                    <span class="badge ${m.is_system ? "badge-system" : ""}">${m.is_system ? "Sistem (Read-only)" : "Pribadi"}</span>
                  </div>
                  ${m.meaning_en ? `<div class="muted">${esc(m.meaning_en)}</div>` : ""}
                </div>`
                )
                .join("")
            : `<p class="muted">Belum ada arti.</p>`
        }
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Bentuk Kata (Forms)</h3>
        ${
          v.forms.length
            ? v.forms
                .map(
                  (f) =>
                    `<div class="sub-box row between"><strong>${esc(f.form_type)}</strong><span>${esc(f.form_value)}</span></div>`
                )
                .join("")
            : `<p class="muted">Belum ada bentuk kata tercatat.</p>`
        }
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card">
        <h3 style="margin-top:0;">Kolokasi</h3>
        ${
          v.collocations.length
            ? v.collocations
                .map(
                  (c) => `
                <div class="sub-box">
                  <strong>${esc(c.phrase)}</strong>
                  ${c.meaning ? `<div>${esc(c.meaning)}</div>` : ""}
                  ${c.notes ? `<div class="muted">${esc(c.notes)}</div>` : ""}
                </div>`
                )
                .join("")
            : `<p class="muted">Belum ada kolokasi.</p>`
        }
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Tautan Konteks</h3>
        <div class="form-group">
          <span class="muted">Sumber Belajar:</span>
          <div class="row">${v.sources.length ? v.sources.map((s) => `<span class="badge">${esc(s.title)}</span>`).join("") : `<span class="muted">-</span>`}</div>
        </div>
        <div class="form-group">
          <span class="muted">Pola Tenses:</span>
          <div class="row">${v.tense_patterns.length ? v.tense_patterns.map((tp) => `<span class="badge badge-primary">${esc(tp.name)}</span>`).join("") : `<span class="muted">-</span>`}</div>
        </div>
        <div class="form-group" style="margin-bottom:0;">
          <span class="muted">Tags:</span>
          <div class="row">${v.tags.length ? v.tags.map((t) => `<span class="badge">#${esc(t.name)}</span>`).join("") : `<span class="muted">-</span>`}</div>
        </div>
      </div>
    </div>

    <div class="card">
      <h3 style="margin-top:0;">Contoh Kalimat</h3>
      ${
        v.examples.length
          ? v.examples
              .map(
                (ex) => `
              <div class="sub-box">
                <div><strong>${esc(ex.example_en)}</strong></div>
                ${ex.example_id ? `<div>${esc(ex.example_id)}</div>` : ""}
                <div class="row" style="margin-top:0.35rem;">
                  ${ex.tense_pattern_name ? `<span class="badge badge-primary">${esc(ex.tense_pattern_name)}</span>` : ""}
                  ${ex.source_title ? `<span class="badge">${esc(ex.source_title)}</span>` : ""}
                  ${ex.notes ? `<span class="muted">${esc(ex.notes)}</span>` : ""}
                </div>
              </div>`
              )
              .join("")
          : `<p class="muted">Belum ada contoh kalimat.</p>`
      }
    </div>
  `;

  document.getElementById("vd-back").addEventListener("click", () => navigate("vocabularies"));
  document.getElementById("vd-edit").addEventListener("click", () => navigate("vocabulary-form", v.id));
  document.getElementById("vd-archive").addEventListener("click", async () => {
    const action = v.status === "active" ? "archive" : "unarchive";
    try {
      await apiRequest(`/vocabularies/${v.id}/${action}`, { method: "POST" });
      await renderVocabularyDetail(v.id);
      showBanner(action === "archive" ? "Kosakata diarsipkan." : "Kosakata diaktifkan kembali.");
    } catch (err) {
      showBanner(err.message, "error");
    }
  });
}

async function renderVocabularyForm(vocabId = null) {
  await loadSharedReferences();
  const existing = vocabId ? await apiRequest(`/vocabularies/${vocabId}`) : null;

  const selectedMeaningIds = new Set(existing ? existing.meanings.map((m) => m.id) : []);
  const selectedSourceIds = new Set(existing ? existing.sources.map((s) => s.id) : []);
  const selectedTagIds = new Set(existing ? existing.tags.map((t) => t.id) : []);
  const selectedTenseIds = new Set(existing ? existing.tense_patterns.map((tp) => tp.id) : []);

  const forms = existing ? existing.forms.map((f) => ({ ...f })) : [];
  const collocations = existing ? existing.collocations.map((c) => ({ ...c })) : [];
  const examples = existing ? existing.examples.map((ex) => ({ ...ex })) : [];
  const newMeanings = [];

  viewRootEl.innerHTML = `
    <div class="page-header">
      <h1>${existing ? "Edit Kosakata" : "Tambah Kosakata Baru"}</h1>
      <button type="button" class="btn" id="vf-cancel">Batal</button>
    </div>

    <form class="card" id="vocab-edit-form">
      <div class="grid grid-2">
        <div class="form-group">
          <label for="v-word">Kata (Word) *</label>
          <input id="v-word" type="text" required value="${esc(existing?.word || "")}" placeholder="mis. learn" />
        </div>
        <div class="form-group">
          <label for="v-pos">Kelas Kata (Opsional)</label>
          <input id="v-pos" type="text" list="pos-options" value="${esc(existing?.part_of_speech || "")}" placeholder="mis. verb, noun" />
          <datalist id="pos-options">
            ${state.references.partsOfSpeech.map((p) => `<option value="${esc(p)}"></option>`).join("")}
          </datalist>
        </div>
      </div>

      <div class="row" style="margin-bottom:1rem;">
        <label class="chip-check">
          <input id="v-stative" type="checkbox" ${existing?.is_stative ? "checked" : ""} />
          Tandai sebagai Stative Verb
        </label>
      </div>

      <hr class="divider" />
      <h3>Arti (Makna Sistem &amp; Pribadi)</h3>
      <div class="form-group">
        <label>Pilih Arti yang Tersedia</label>
        <div class="checkbox-list" id="meaning-checks">
          ${state.references.meanings
            .map(
              (m) => `
            <label class="chip-check">
              <input type="checkbox" value="${esc(m.id)}" ${selectedMeaningIds.has(m.id) ? "checked" : ""} />
              <span>${m.is_system ? "[Sistem] " : ""}${esc(m.meaning_id || m.meaning_en)}</span>
            </label>`
            )
            .join("")}
        </div>
      </div>
      <div id="new-meanings-box"></div>
      <button type="button" class="btn btn-sm" id="add-new-meaning-btn">+ Tambah Arti Pribadi Baru</button>

      <hr class="divider" />
      <div class="row between">
        <h3 style="margin:0;">Bentuk Kata (V1, V2, V3, V-ing, Variasi)</h3>
        <button type="button" class="btn btn-sm" id="add-form-btn">+ Tambah Bentuk</button>
      </div>
      <div id="forms-box" style="margin-top:0.6rem;"></div>

      <hr class="divider" />
      <div class="row between">
        <h3 style="margin:0;">Kolokasi</h3>
        <button type="button" class="btn btn-sm" id="add-colloc-btn">+ Tambah Kolokasi</button>
      </div>
      <div id="collocs-box" style="margin-top:0.6rem;"></div>

      <hr class="divider" />
      <div class="row between">
        <h3 style="margin:0;">Contoh Kalimat</h3>
        <button type="button" class="btn btn-sm" id="add-example-btn">+ Tambah Contoh</button>
      </div>
      <div id="examples-box" style="margin-top:0.6rem;"></div>

      <hr class="divider" />
      <h3>Tautan Sumber, Pola Tenses, &amp; Tags</h3>

      <div class="form-group">
        <label>Sumber Belajar</label>
        <div class="checkbox-list" id="source-checks">
          ${
            state.references.sources.length
              ? state.references.sources
                  .map(
                    (s) => `
                  <label class="chip-check">
                    <input type="checkbox" value="${esc(s.id)}" ${selectedSourceIds.has(s.id) ? "checked" : ""} />
                    <span>${esc(s.title)}</span>
                  </label>`
                  )
                  .join("")
              : `<span class="muted">Belum ada sumber di Source Hub.</span>`
          }
        </div>
      </div>

      <div class="form-group">
        <label>Pola Tenses (Kosakata)</label>
        <div class="checkbox-list" id="tense-checks">
          ${state.references.tensePatterns
            .map(
              (tp) => `
            <label class="chip-check">
              <input type="checkbox" value="${esc(tp.id)}" ${selectedTenseIds.has(tp.id) ? "checked" : ""} />
              <span>${esc(tp.name)}</span>
            </label>`
            )
            .join("")}
        </div>
      </div>

      <div class="form-group">
        <label>Tags</label>
        <div class="checkbox-list" id="vocab-tag-checks">
          ${state.references.tags
            .map(
              (t) => `
            <label class="chip-check">
              <input type="checkbox" value="${esc(t.id)}" ${selectedTagIds.has(t.id) ? "checked" : ""} />
              <span>#${esc(t.name)}</span>
            </label>`
            )
            .join("")}
        </div>
        <div class="row" style="margin-top:0.5rem;">
          <input id="quick-vocab-tag" type="text" placeholder="Buat tag baru cepat..." style="max-width:240px;" />
          <button type="button" class="btn btn-sm" id="quick-vocab-tag-btn">+ Buat Tag</button>
        </div>
      </div>

      <div class="row" style="margin-top:1.25rem;">
        <button type="submit" class="btn btn-primary">${existing ? "Simpan Perubahan" : "Simpan Kosakata"}</button>
      </div>
    </form>
  `;

  const newMeaningsBox = document.getElementById("new-meanings-box");
  const formsBox = document.getElementById("forms-box");
  const collocsBox = document.getElementById("collocs-box");
  const examplesBox = document.getElementById("examples-box");

  function renderSubBoxes() {
    newMeaningsBox.innerHTML = newMeanings
      .map(
        (m, idx) => `
        <div class="sub-box grid grid-2">
          <div class="form-group" style="margin:0;">
            <label>Arti Indonesia</label>
            <input type="text" data-nm-id="${idx}" value="${esc(m.meaning_id || "")}" placeholder="mis. belajar" />
          </div>
          <div class="form-group" style="margin:0;">
            <label>Arti Inggris</label>
            <div class="row">
              <input type="text" data-nm-en="${idx}" value="${esc(m.meaning_en || "")}" placeholder="mis. to gain knowledge" style="flex:1;" />
              <button type="button" class="btn btn-sm btn-danger" data-nm-del="${idx}">Hapus</button>
            </div>
          </div>
        </div>`
      )
      .join("");

    formsBox.innerHTML = forms
      .map(
        (f, idx) => `
        <div class="sub-box row">
          <input type="text" data-form-type="${idx}" value="${esc(f.form_type || "")}" placeholder="V1 / V2 / V3 / V-ing" style="width:140px;" />
          <input type="text" data-form-val="${idx}" value="${esc(f.form_value || "")}" placeholder="Nilai bentuk kata (mis. learned / learnt)" style="flex:1;" />
          <button type="button" class="btn btn-sm btn-danger" data-form-del="${idx}">Hapus</button>
        </div>`
      )
      .join("");

    collocsBox.innerHTML = collocations
      .map(
        (c, idx) => `
        <div class="sub-box grid grid-3">
          <input type="text" data-col-phrase="${idx}" value="${esc(c.phrase || "")}" placeholder="Frasa kolokasi *" />
          <input type="text" data-col-meaning="${idx}" value="${esc(c.meaning || "")}" placeholder="Arti kolokasi" />
          <div class="row">
            <input type="text" data-col-notes="${idx}" value="${esc(c.notes || "")}" placeholder="Catatan" style="flex:1;" />
            <button type="button" class="btn btn-sm btn-danger" data-col-del="${idx}">Hapus</button>
          </div>
        </div>`
      )
      .join("");

    examplesBox.innerHTML = examples
      .map(
        (ex, idx) => `
        <div class="sub-box">
          <div class="grid grid-2">
            <div class="form-group">
              <label>Kalimat Bahasa Inggris *</label>
              <input type="text" data-ex-en="${idx}" value="${esc(ex.example_en || "")}" placeholder="She has learned English." />
            </div>
            <div class="form-group">
              <label>Terjemahan Bahasa Indonesia</label>
              <input type="text" data-ex-id="${idx}" value="${esc(ex.example_id || "")}" placeholder="Dia telah belajar bahasa Inggris." />
            </div>
          </div>
          <div class="grid grid-3">
            <select data-ex-source="${idx}">
              <option value="">-- Sumber (opsional) --</option>
              ${state.references.sources
                .map((s) => `<option value="${esc(s.id)}" ${ex.source_id === s.id ? "selected" : ""}>${esc(s.title)}</option>`)
                .join("")}
            </select>
            <select data-ex-tense="${idx}">
              <option value="">-- Pola Tenses (opsional) --</option>
              ${state.references.tensePatterns
                .map(
                  (tp) =>
                    `<option value="${esc(tp.id)}" ${ex.tense_pattern_id === tp.id ? "selected" : ""}>${esc(tp.name)}</option>`
                )
                .join("")}
            </select>
            <div class="row">
              <input type="text" data-ex-notes="${idx}" value="${esc(ex.notes || "")}" placeholder="Catatan contoh" style="flex:1;" />
              <button type="button" class="btn btn-sm btn-danger" data-ex-del="${idx}">Hapus</button>
            </div>
          </div>
        </div>`
      )
      .join("");
  }

  function syncSubBoxInputs() {
    newMeanings.forEach((m, idx) => {
      const idEl = newMeaningsBox.querySelector(`[data-nm-id="${idx}"]`);
      const enEl = newMeaningsBox.querySelector(`[data-nm-en="${idx}"]`);
      if (idEl) m.meaning_id = idEl.value;
      if (enEl) m.meaning_en = enEl.value;
    });
    forms.forEach((f, idx) => {
      const tEl = formsBox.querySelector(`[data-form-type="${idx}"]`);
      const vEl = formsBox.querySelector(`[data-form-val="${idx}"]`);
      if (tEl) f.form_type = tEl.value;
      if (vEl) f.form_value = vEl.value;
    });
    collocations.forEach((c, idx) => {
      const pEl = collocsBox.querySelector(`[data-col-phrase="${idx}"]`);
      const mEl = collocsBox.querySelector(`[data-col-meaning="${idx}"]`);
      const nEl = collocsBox.querySelector(`[data-col-notes="${idx}"]`);
      if (pEl) c.phrase = pEl.value;
      if (mEl) c.meaning = mEl.value;
      if (nEl) c.notes = nEl.value;
    });
    examples.forEach((ex, idx) => {
      const enEl = examplesBox.querySelector(`[data-ex-en="${idx}"]`);
      const idEl = examplesBox.querySelector(`[data-ex-id="${idx}"]`);
      const srcEl = examplesBox.querySelector(`[data-ex-source="${idx}"]`);
      const tnsEl = examplesBox.querySelector(`[data-ex-tense="${idx}"]`);
      const nEl = examplesBox.querySelector(`[data-ex-notes="${idx}"]`);
      if (enEl) ex.example_en = enEl.value;
      if (idEl) ex.example_id = idEl.value;
      if (srcEl) ex.source_id = srcEl.value || null;
      if (tnsEl) ex.tense_pattern_id = tnsEl.value || null;
      if (nEl) ex.notes = nEl.value;
    });
  }

  renderSubBoxes();

  document.getElementById("vf-cancel").addEventListener("click", () =>
    existing ? navigate("vocabulary-detail", existing.id) : navigate("vocabularies")
  );

  document.getElementById("add-new-meaning-btn").addEventListener("click", () => {
    syncSubBoxInputs();
    newMeanings.push({ meaning_id: "", meaning_en: "" });
    renderSubBoxes();
  });
  document.getElementById("add-form-btn").addEventListener("click", () => {
    syncSubBoxInputs();
    forms.push({ form_type: "V1", form_value: "" });
    renderSubBoxes();
  });
  document.getElementById("add-colloc-btn").addEventListener("click", () => {
    syncSubBoxInputs();
    collocations.push({ phrase: "", meaning: "", notes: "" });
    renderSubBoxes();
  });
  document.getElementById("add-example-btn").addEventListener("click", () => {
    syncSubBoxInputs();
    examples.push({ example_en: "", example_id: "", notes: "", source_id: null, tense_pattern_id: null });
    renderSubBoxes();
  });

  viewRootEl.addEventListener("click", (e) => {
    const nmDel = e.target.closest("[data-nm-del]");
    if (nmDel) {
      syncSubBoxInputs();
      newMeanings.splice(Number(nmDel.dataset.nmDel), 1);
      renderSubBoxes();
    }
    const fDel = e.target.closest("[data-form-del]");
    if (fDel) {
      syncSubBoxInputs();
      forms.splice(Number(fDel.dataset.formDel), 1);
      renderSubBoxes();
    }
    const cDel = e.target.closest("[data-col-del]");
    if (cDel) {
      syncSubBoxInputs();
      collocations.splice(Number(cDel.dataset.colDel), 1);
      renderSubBoxes();
    }
    const eDel = e.target.closest("[data-ex-del]");
    if (eDel) {
      syncSubBoxInputs();
      examples.splice(Number(eDel.dataset.exDel), 1);
      renderSubBoxes();
    }
  });

  document.getElementById("quick-vocab-tag-btn").addEventListener("click", async () => {
    const input = document.getElementById("quick-vocab-tag");
    const name = input.value.trim();
    if (!name) return;
    try {
      const created = await apiRequest("/tags", { method: "POST", body: JSON.stringify({ name }) });
      state.references.tags.push(created);
      const container = document.getElementById("vocab-tag-checks");
      const label = document.createElement("label");
      label.className = "chip-check";
      label.innerHTML = `<input type="checkbox" value="${esc(created.id)}" checked /><span>#${esc(created.name)}</span>`;
      container.appendChild(label);
      input.value = "";
    } catch (err) {
      showBanner(err.message, "error");
    }
  });

  document.getElementById("vocab-edit-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    clearBanner();
    syncSubBoxInputs();

    const checkedIds = (containerId) =>
      Array.from(document.querySelectorAll(`#${containerId} input[type="checkbox"]:checked`)).map((el) => el.value);

    const payload = {
      word: document.getElementById("v-word").value.trim(),
      part_of_speech: document.getElementById("v-pos").value.trim() || null,
      is_stative: document.getElementById("v-stative").checked,
      meaning_ids: checkedIds("meaning-checks"),
      new_meanings: newMeanings.filter((m) => (m.meaning_id || "").trim() || (m.meaning_en || "").trim()),
      forms: forms.filter((f) => (f.form_type || "").trim() && (f.form_value || "").trim()),
      collocations: collocations.filter((c) => (c.phrase || "").trim()),
      examples: examples.filter((ex) => (ex.example_en || "").trim()),
      source_ids: checkedIds("source-checks"),
      tense_pattern_ids: checkedIds("tense-checks"),
      tag_ids: checkedIds("vocab-tag-checks"),
    };

    try {
      const saved = existing
        ? await apiRequest(`/vocabularies/${existing.id}`, { method: "PATCH", body: JSON.stringify(payload) })
        : await apiRequest("/vocabularies", { method: "POST", body: JSON.stringify(payload) });
      await navigate("vocabulary-detail", saved.id);
      showBanner(existing ? "Kosakata berhasil diperbarui." : "Kosakata berhasil ditambahkan.");
    } catch (err) {
      showBanner(err.message, "error");
    }
  });
}

async function renderSourceHub() {
  await loadSharedReferences();
  const params = new URLSearchParams();
  if (state.sourceFilters.q) params.set("q", state.sourceFilters.q);
  if (state.sourceFilters.source_type) params.set("source_type", state.sourceFilters.source_type);
  if (state.sourceFilters.tag_id) params.set("tag_id", state.sourceFilters.tag_id);

  const sources = await apiRequest(`/sources?${params.toString()}`);

  viewRootEl.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Source Hub</h1>
        <span class="muted">${sources.length} sumber belajar tersimpan</span>
      </div>
      <button type="button" class="btn btn-primary" id="btn-new-source">+ Tambah Sumber</button>
    </div>

    <div class="card">
      <div class="row between" style="margin-bottom:0.5rem;">
        <strong>Tags Anda</strong>
        <div class="row">
          <input id="new-tag-input" type="text" placeholder="Nama tag baru..." style="width:180px;" />
          <button type="button" class="btn btn-sm btn-primary" id="create-tag-btn">+ Tag</button>
        </div>
      </div>
      <div class="row">
        ${
          state.references.tags.length
            ? state.references.tags
                .map(
                  (t) => `
                  <span class="badge badge-primary">
                    #${esc(t.name)}
                    <button type="button" data-del-tag="${esc(t.id)}" style="border:0;background:transparent;cursor:pointer;font-weight:bold;color:inherit;" title="Hapus tag">&times;</button>
                  </span>`
                )
                .join("")
            : `<span class="muted">Belum ada tag.</span>`
        }
      </div>
    </div>

    <form class="card" id="source-filter-form">
      <div class="grid grid-3">
        <div class="form-group">
          <label for="sf-q">Cari Sumber</label>
          <input id="sf-q" type="text" value="${esc(state.sourceFilters.q)}" placeholder="Judul, deskripsi, catatan..." />
        </div>
        <div class="form-group">
          <label for="sf-type">Tipe Sumber</label>
          <select id="sf-type">
            <option value="">Semua tipe</option>
            ${["article", "video", "book", "note", "podcast", "course", "other"]
              .map(
                (tp) =>
                  `<option value="${tp}" ${state.sourceFilters.source_type === tp ? "selected" : ""}>${tp}</option>`
              )
              .join("")}
          </select>
        </div>
        <div class="form-group">
          <label for="sf-tag">Filter Tag</label>
          <select id="sf-tag">
            <option value="">Semua tag</option>
            ${state.references.tags
              .map(
                (t) => `<option value="${esc(t.id)}" ${state.sourceFilters.tag_id === t.id ? "selected" : ""}>${esc(t.name)}</option>`
              )
              .join("")}
          </select>
        </div>
      </div>
      <div class="row">
        <button type="submit" class="btn btn-primary btn-sm">Terapkan Filter</button>
        <button type="button" class="btn btn-sm" id="sf-reset">Reset</button>
      </div>
    </form>

    ${
      sources.length === 0
        ? `<div class="card"><p class="muted" style="margin:0;">Belum ada sumber belajar yang sesuai.</p></div>`
        : sources
            .map((s) => {
              const href = safeUrl(s.url);
              return `
                <article class="card">
                  <div class="row between">
                    <div class="row">
                      <strong style="font-size:1.08rem;">${esc(s.title)}</strong>
                      <span class="badge badge-primary">${esc(s.source_type)}</span>
                      <span class="badge">${s.vocabulary_count} kosakata</span>
                    </div>
                    <div class="row">
                      <button type="button" class="btn btn-sm" data-source-edit="${esc(s.id)}">Edit</button>
                      <button type="button" class="btn btn-sm btn-danger" data-source-del="${esc(s.id)}">Hapus</button>
                    </div>
                  </div>
                  ${s.description ? `<p style="margin:0.5rem 0 0.25rem;">${esc(s.description)}</p>` : ""}
                  ${s.notes ? `<p class="muted" style="margin:0.2rem 0;">Catatan: ${esc(s.notes)}</p>` : ""}
                  ${
                    href
                      ? `<div style="margin-top:0.35rem;"><a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(href)}</a></div>`
                      : s.url
                      ? `<div class="muted" style="margin-top:0.35rem;">URL: ${esc(s.url)}</div>`
                      : ""
                  }
                  <div class="row" style="margin-top:0.5rem;">
                    ${s.tags.map((t) => `<span class="badge badge-primary">#${esc(t.name)}</span>`).join("")}
                    ${s.vocabularies.map((v) => `<span class="badge">${esc(v.word)}</span>`).join("")}
                  </div>
                </article>`;
            })
            .join("")
    }
  `;

  document.getElementById("btn-new-source").addEventListener("click", () => navigate("source-form"));

  document.getElementById("create-tag-btn").addEventListener("click", async () => {
    const name = document.getElementById("new-tag-input").value.trim();
    if (!name) return;
    try {
      await apiRequest("/tags", { method: "POST", body: JSON.stringify({ name }) });
      await renderSourceHub();
      showBanner(`Tag "${name}" ditambahkan.`);
    } catch (err) {
      showBanner(err.message, "error");
    }
  });

  viewRootEl.querySelectorAll("[data-del-tag]").forEach((btn) =>
    btn.addEventListener("click", async () => {
      try {
        await apiRequest(`/tags/${btn.dataset.delTag}`, { method: "DELETE" });
        await renderSourceHub();
        showBanner("Tag dihapus.");
      } catch (err) {
        showBanner(err.message, "error");
      }
    })
  );

  document.getElementById("source-filter-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    state.sourceFilters = {
      q: document.getElementById("sf-q").value.trim(),
      source_type: document.getElementById("sf-type").value,
      tag_id: document.getElementById("sf-tag").value,
    };
    await renderSourceHub();
  });

  document.getElementById("sf-reset").addEventListener("click", async () => {
    state.sourceFilters = { q: "", source_type: "", tag_id: "" };
    await renderSourceHub();
  });

  viewRootEl.querySelectorAll("[data-source-edit]").forEach((btn) =>
    btn.addEventListener("click", () => navigate("source-form", btn.dataset.sourceEdit))
  );
  viewRootEl.querySelectorAll("[data-source-del]").forEach((btn) =>
    btn.addEventListener("click", async () => {
      try {
        await apiRequest(`/sources/${btn.dataset.sourceDel}`, { method: "DELETE" });
        await renderSourceHub();
        showBanner("Sumber belajar dihapus.");
      } catch (err) {
        showBanner(err.message, "error");
      }
    })
  );
}

async function renderSourceForm(sourceId = null) {
  await loadSharedReferences();
  const existing = sourceId ? await apiRequest(`/sources/${sourceId}`) : null;
  const selectedTagIds = new Set(existing ? existing.tags.map((t) => t.id) : []);
  const selectedVocabIds = new Set(existing ? existing.vocabularies.map((v) => v.id) : []);

  viewRootEl.innerHTML = `
    <div class="page-header">
      <h1>${existing ? "Edit Sumber Belajar" : "Tambah Sumber Belajar"}</h1>
      <button type="button" class="btn" id="src-cancel">Batal</button>
    </div>

    <form class="card" id="source-edit-form">
      <div class="grid grid-2">
        <div class="form-group">
          <label for="s-title">Judul Sumber *</label>
          <input id="s-title" type="text" required value="${esc(existing?.title || "")}" placeholder="mis. BBC Learning English" />
        </div>
        <div class="form-group">
          <label for="s-type">Tipe Sumber *</label>
          <select id="s-type" required>
            ${["article", "video", "book", "note", "podcast", "course", "other"]
              .map((tp) => `<option value="${tp}" ${existing?.source_type === tp ? "selected" : ""}>${tp}</option>`)
              .join("")}
          </select>
        </div>
      </div>

      <div class="form-group">
        <label for="s-url">URL (Opsional)</label>
        <input id="s-url" type="url" value="${esc(existing?.url || "")}" placeholder="https://..." />
      </div>

      <div class="form-group">
        <label for="s-desc">Deskripsi</label>
        <textarea id="s-desc" placeholder="Ringkasan materi sumber...">${esc(existing?.description || "")}</textarea>
      </div>

      <div class="form-group">
        <label for="s-notes">Catatan Belajar</label>
        <textarea id="s-notes" placeholder="Catatan tambahan...">${esc(existing?.notes || "")}</textarea>
      </div>

      <div class="form-group">
        <label>Tags</label>
        <div class="checkbox-list" id="src-tag-checks">
          ${state.references.tags
            .map(
              (t) => `
            <label class="chip-check">
              <input type="checkbox" value="${esc(t.id)}" ${selectedTagIds.has(t.id) ? "checked" : ""} />
              <span>#${esc(t.name)}</span>
            </label>`
            )
            .join("")}
        </div>
      </div>

      <div class="form-group">
        <label>Hubungkan dengan Kosakata</label>
        <div class="checkbox-list" id="src-vocab-checks">
          ${
            state.references.vocabularies.length
              ? state.references.vocabularies
                  .map(
                    (v) => `
                  <label class="chip-check">
                    <input type="checkbox" value="${esc(v.id)}" ${selectedVocabIds.has(v.id) ? "checked" : ""} />
                    <span>${esc(v.word)}${v.part_of_speech ? ` (${esc(v.part_of_speech)})` : ""}</span>
                  </label>`
                  )
                  .join("")
              : `<span class="muted">Belum ada kosakata tersimpan.</span>`
          }
        </div>
      </div>

      <button type="submit" class="btn btn-primary">${existing ? "Simpan Perubahan" : "Simpan Sumber"}</button>
    </form>
  `;

  document.getElementById("src-cancel").addEventListener("click", () => navigate("sources"));
  document.getElementById("source-edit-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    clearBanner();
    const checkedIds = (id) =>
      Array.from(document.querySelectorAll(`#${id} input[type="checkbox"]:checked`)).map((el) => el.value);

    const payload = {
      title: document.getElementById("s-title").value.trim(),
      source_type: document.getElementById("s-type").value,
      url: document.getElementById("s-url").value.trim() || null,
      description: document.getElementById("s-desc").value.trim() || null,
      notes: document.getElementById("s-notes").value.trim() || null,
      tag_ids: checkedIds("src-tag-checks"),
      vocabulary_ids: checkedIds("src-vocab-checks"),
    };

    try {
      if (existing) {
        await apiRequest(`/sources/${existing.id}`, { method: "PATCH", body: JSON.stringify(payload) });
      } else {
        await apiRequest("/sources", { method: "POST", body: JSON.stringify(payload) });
      }
      await navigate("sources");
      showBanner(existing ? "Sumber belajar diperbarui." : "Sumber belajar ditambahkan.");
    } catch (err) {
      showBanner(err.message, "error");
    }
  });
}

async function render() {
  if (!state.user) {
    renderAuthView();
    return;
  }

  updateNavActive();
  try {
    if (state.view === "dashboard") {
      await renderDashboard();
    } else if (state.view === "flashcards") {
      await renderFlashcards();
    } else if (state.view === "grammar") {
      await renderGrammarHub({ viewRootEl, state, navigate, showBanner, clearBanner });
    } else if (state.view === "grammar-material") {
      await renderGrammarMaterialDetail({ viewRootEl, state, navigate, showBanner, clearBanner }, state.selectedId);
    } else if (state.view === "grammar-drill") {
      await renderDrillSession({ viewRootEl, state, navigate, showBanner, clearBanner }, state.selectedId);
    } else if (state.view === "errors") {
      await renderErrorNotebook({ viewRootEl, state, navigate, showBanner, clearBanner });
    } else if (state.view === "error-detail") {
      await renderErrorDetail({ viewRootEl, state, navigate, showBanner, clearBanner }, state.selectedId);
    } else if (state.view === "analytics") {
      await renderAnalytics({ viewRootEl, state, navigate, showBanner, clearBanner });
    } else if (state.view === "vocabularies") {
      await renderVocabularyList();
    } else if (state.view === "vocabulary-detail") {
      await renderVocabularyDetail(state.selectedId);
    } else if (state.view === "vocabulary-form") {
      await renderVocabularyForm(state.selectedId);
    } else if (state.view === "sources") {
      await renderSourceHub();
    } else if (state.view === "source-form") {
      await renderSourceForm(state.selectedId);
    } else {
      await renderDashboard();
    }
  } catch (err) {
    if (err.status === 401) {
      state.user = null;
      setCsrfToken(null);
      renderAuthView();
      return;
    }
    showBanner(err.message, "error");
  }
}

document.querySelectorAll("[data-nav]").forEach((btn) =>
  btn.addEventListener("click", () => navigate(btn.dataset.nav))
);

document.getElementById("logout-btn").addEventListener("click", async () => {
  try {
    await apiRequest("/auth/logout", { method: "POST" });
  } finally {
    state.user = null;
    setCsrfToken(null);
    clearBanner();
    renderAuthView();
  }
});

async function init() {
  try {
    const me = await apiRequest("/auth/me");
    state.user = me.user;
    setCsrfToken(me.csrf_token);
  } catch {
    state.user = null;
    setCsrfToken(null);
  }
  await render();
}

init();
