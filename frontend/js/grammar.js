import { apiRequest } from "./api.js";

function esc(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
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

function renderGrammarSubNav(activeTab) {
  return `
    <div class="page-header">
      <div>
        <h1>Grammar &amp; Tenses</h1>
        <span class="muted">Latihan dan statistik grammar terpisah sepenuhnya dari progres SRS kosakata.</span>
      </div>
    </div>
    <div class="tabs" style="max-width:560px;">
      <button type="button" class="btn ${activeTab === "materials" ? "btn-primary" : ""}" data-gtab="materials">Materi Grammar</button>
      <button type="button" class="btn ${activeTab === "drills" ? "btn-primary" : ""}" data-gtab="drills">Daftar Latihan</button>
      <button type="button" class="btn ${activeTab === "history" ? "btn-primary" : ""}" data-gtab="history">Statistik &amp; Riwayat</button>
    </div>
  `;
}

export async function renderGrammarHub(ctx) {
  const { viewRootEl, state, navigate, showBanner, clearBanner } = ctx;
  const tab = state.grammarTab || "materials";

  if (tab === "materials") {
    const materials = await apiRequest("/grammar/materials");
    viewRootEl.innerHTML = `
      ${renderGrammarSubNav("materials")}
      <div class="grid grid-2">
        ${materials
          .map(
            (m) => `
          <article class="card">
            <div class="row between" style="margin-bottom:0.4rem;">
              <strong style="font-size:1.1rem;">${esc(m.name)}</strong>
              <button type="button" class="btn btn-sm btn-primary" data-mat-id="${esc(m.id)}">Detail Materi</button>
            </div>
            <p style="margin:0.3rem 0;">${esc(m.description || "-")}</p>
            ${m.pattern ? `<div class="sub-box"><code>${esc(m.pattern)}</code></div>` : ""}
            <div class="row">
              <span class="badge">${m.linked_vocabularies_count} kosakata terkait</span>
              <span class="badge">${m.linked_examples_count} contoh kalimat Anda</span>
            </div>
          </article>
        `
          )
          .join("")}
      </div>
    `;

    viewRootEl.querySelectorAll("[data-mat-id]").forEach((btn) =>
      btn.addEventListener("click", () => navigate("grammar-material", btn.dataset.matId))
    );
  } else if (tab === "drills") {
    const drills = await apiRequest("/drills");
    viewRootEl.innerHTML = `
      ${renderGrammarSubNav("drills")}
      <div class="grid">
        ${drills
          .map(
            (d) => `
          <article class="card">
            <div class="row between">
              <div class="row">
                <strong style="font-size:1.08rem;">${esc(d.title)}</strong>
                <span class="badge ${d.is_system ? "badge-system" : "badge-primary"}">${d.is_system ? "Sistem" : "Pribadi"}</span>
                <span class="badge">${d.item_count} soal</span>
              </div>
              <div class="row">
                <button type="button" class="btn btn-sm btn-primary" data-drill-start="${esc(d.id)}" ${d.item_count === 0 ? "disabled" : ""}>Kerjakan Latihan</button>
                ${
                  !d.is_system
                    ? `<button type="button" class="btn btn-sm btn-danger" data-drill-del="${esc(d.id)}">Hapus</button>`
                    : ""
                }
              </div>
            </div>
            ${d.description ? `<p class="muted" style="margin:0.45rem 0 0;">${esc(d.description)}</p>` : ""}
          </article>
        `
          )
          .join("")}
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Buat Paket Latihan Pribadi</h3>
        <form id="custom-drill-form">
          <div class="grid grid-2">
            <div class="form-group">
              <label for="cd-title">Judul Latihan *</label>
              <input id="cd-title" type="text" required placeholder="mis. Latihan Irregular Verbs Pribadi" />
            </div>
            <div class="form-group">
              <label for="cd-qtype">Tipe Soal Pertama *</label>
              <select id="cd-qtype">
                <option value="cloze">Cloze (Melengkapi Kalimat)</option>
                <option value="slot_fill">Slot Filling (Pola Kalimat)</option>
                <option value="word_form">Bentuk Kata</option>
                <option value="self_assess">Penilaian Mandiri (Menyusun Kalimat)</option>
              </select>
            </div>
          </div>
          <div class="form-group">
            <label for="cd-desc">Deskripsi</label>
            <input id="cd-desc" type="text" placeholder="Catatan singkat tujuan latihan..." />
          </div>
          <div class="form-group">
            <label for="cd-prompt">Pertanyaan Soal Pertama *</label>
            <textarea id="cd-prompt" required placeholder="Contoh: Yesterday I ___ (go) to the library."></textarea>
          </div>
          <div class="grid grid-2">
            <div class="form-group">
              <label for="cd-answers">Jawaban yang Diterima (pisahkan dengan baris baru) *</label>
              <textarea id="cd-answers" required placeholder="went"></textarea>
            </div>
            <div class="form-group">
              <label for="cd-expl">Penjelasan Jawaban</label>
              <textarea id="cd-expl" placeholder="Penjelasan penggunaan pola/tense..."></textarea>
            </div>
          </div>
          <div class="row" style="margin-bottom:0.8rem;">
            <label class="chip-check">
              <input id="cd-ambig" type="checkbox" />
              Tandai sebagai soal ambigu (ambiguity_flag)
            </label>
          </div>
          <button type="submit" class="btn btn-primary btn-sm">Simpan Paket Latihan</button>
        </form>
      </div>
    `;

    viewRootEl.querySelectorAll("[data-drill-start]").forEach((btn) =>
      btn.addEventListener("click", () => navigate("grammar-drill", btn.dataset.drillStart))
    );
    viewRootEl.querySelectorAll("[data-drill-del]").forEach((btn) =>
      btn.addEventListener("click", async () => {
        try {
          await apiRequest(`/drills/${btn.dataset.drillDel}`, { method: "DELETE" });
          await renderGrammarHub(ctx);
          showBanner("Paket latihan dihapus.");
        } catch (err) {
          showBanner(err.message, "error");
        }
      })
    );

    document.getElementById("custom-drill-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      clearBanner();
      const answers = document
        .getElementById("cd-answers")
        .value.split("\n")
        .map((s) => s.trim())
        .filter(Boolean);
      try {
        await apiRequest("/drills", {
          method: "POST",
          body: JSON.stringify({
            title: document.getElementById("cd-title").value.trim(),
            description: document.getElementById("cd-desc").value.trim() || null,
            items: [
              {
                prompt: document.getElementById("cd-prompt").value.trim(),
                question_type: document.getElementById("cd-qtype").value,
                accepted_answers: answers,
                explanation: document.getElementById("cd-expl").value.trim() || null,
                ambiguity_flag: document.getElementById("cd-ambig").checked,
              },
            ],
          }),
        });
        await renderGrammarHub(ctx);
        showBanner("Paket latihan pribadi berhasil dibuat.");
      } catch (err) {
        showBanner(err.message, "error");
      }
    });
  } else {
    const [stats, history] = await Promise.all([
      apiRequest("/drills/stats"),
      apiRequest("/drills/attempts/history?limit=30"),
    ]);

    viewRootEl.innerHTML = `
      ${renderGrammarSubNav("history")}
      <div class="grid grid-stats" style="margin-bottom:1rem;">
        <div class="stat-card">
          <span class="muted">Total Percobaan</span>
          <div class="stat-value">${stats.total_attempts}</div>
        </div>
        <div class="stat-card">
          <span class="muted">Jawaban Benar</span>
          <div class="stat-value">${stats.correct_attempts}</div>
        </div>
        <div class="stat-card">
          <span class="muted">Perlu Perbaikan</span>
          <div class="stat-value">${stats.incorrect_attempts}</div>
        </div>
        <div class="stat-card">
          <span class="muted">Menunggu Self-Grade</span>
          <div class="stat-value">${stats.pending_self_grade}</div>
        </div>
        <div class="stat-card">
          <span class="muted">Akurasi Grammar</span>
          <div class="stat-value">${stats.accuracy_percent !== null ? `${stats.accuracy_percent}%` : "-"}</div>
        </div>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Riwayat Latihan (${esc(state.user.timezone)})</h3>
        ${
          history.length
            ? history
                .map((h) => {
                  const statusBadge =
                    h.is_correct === true
                      ? `<span class="badge badge-success">Benar</span>`
                      : h.is_correct === false
                      ? `<span class="badge" style="background:#fee2e2;color:#991b1b;">Salah</span>`
                      : `<span class="badge badge-warning">Menunggu Penilaian Mandiri</span>`;
                  return `
                    <div class="sub-box">
                      <div class="row between">
                        <div class="row">
                          <strong>${esc(h.drill_title)}</strong>
                          <span class="badge">${esc(h.question_type)}</span>
                          ${statusBadge}
                        </div>
                        <span class="muted">${esc(formatLocalDateTime(h.attempted_at, state.user.timezone))}</span>
                      </div>
                      <div style="margin-top:0.35rem;">Soal: ${esc(h.prompt)}</div>
                      <div>Jawaban Anda: <strong>${esc(h.submitted_answer)}</strong></div>
                      ${h.feedback ? `<div class="muted" style="margin-top:0.25rem;">${esc(h.feedback)}</div>` : ""}
                    </div>
                  `;
                })
                .join("")
            : `<p class="muted" style="margin:0;">Belum ada riwayat latihan grammar.</p>`
        }
      </div>
    `;
  }

  viewRootEl.querySelectorAll("[data-gtab]").forEach((btn) =>
    btn.addEventListener("click", async () => {
      state.grammarTab = btn.dataset.gtab;
      clearBanner();
      await renderGrammarHub(ctx);
    })
  );
}

export async function renderGrammarMaterialDetail(ctx, materialId) {
  const { viewRootEl, navigate } = ctx;
  const m = await apiRequest(`/grammar/materials/${materialId}`);
  const ref = m.reference_examples || {};

  viewRootEl.innerHTML = `
    <div class="page-header">
      <div class="row">
        <button type="button" class="btn btn-sm" id="gm-back">&larr; Materi Grammar</button>
        <h1>${esc(m.name)}</h1>
      </div>
    </div>

    <div class="card">
      <h3 style="margin-top:0;">Penjelasan Penggunaan &amp; Pola Kalimat</h3>
      <p>${esc(m.description || "-")}</p>
      ${m.pattern ? `<div class="sub-box"><strong>Pola:</strong> <code>${esc(m.pattern)}</code></div>` : ""}

      <div class="grid grid-3" style="margin-top:0.8rem;">
        <div class="sub-box">
          <strong>Kalimat Positif (+)</strong>
          ${(ref.positive || []).map((ex) => `<div>${esc(ex)}</div>`).join("") || `<div class="muted">-</div>`}
        </div>
        <div class="sub-box">
          <strong>Kalimat Negatif (-)</strong>
          ${(ref.negative || []).map((ex) => `<div>${esc(ex)}</div>`).join("") || `<div class="muted">-</div>`}
        </div>
        <div class="sub-box">
          <strong>Kalimat Interogatif (?)</strong>
          ${(ref.interrogative || []).map((ex) => `<div>${esc(ex)}</div>`).join("") || `<div class="muted">-</div>`}
        </div>
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card">
        <h3 style="margin-top:0;">Kosakata Anda Terkait Materi Ini</h3>
        ${
          m.vocabularies.length
            ? m.vocabularies
                .map(
                  (v) => `
                  <div class="sub-box row between">
                    <div><strong>${esc(v.word)}</strong> ${v.part_of_speech ? `<span class="badge">${esc(v.part_of_speech)}</span>` : ""}</div>
                    <button type="button" class="btn btn-sm" data-gm-vocab="${esc(v.id)}">Detail</button>
                  </div>`
                )
                .join("")
            : `<p class="muted">Belum ada kosakata pribadi yang ditautkan ke materi ini.</p>`
        }
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Contoh Kalimat Anda Terkait Materi Ini</h3>
        ${
          m.examples.length
            ? m.examples
                .map(
                  (ex) => `
                  <div class="sub-box">
                    <div><strong>${esc(ex.example_en)}</strong></div>
                    ${ex.example_id ? `<div class="muted">${esc(ex.example_id)}</div>` : ""}
                    <div class="muted" style="margin-top:0.25rem;">Kata: ${esc(ex.word)}</div>
                  </div>`
                )
                .join("")
            : `<p class="muted">Belum ada contoh kalimat Anda yang ditautkan ke materi ini.</p>`
        }
      </div>
    </div>
  `;

  document.getElementById("gm-back").addEventListener("click", () => {
    ctx.state.grammarTab = "materials";
    navigate("grammar");
  });
  viewRootEl.querySelectorAll("[data-gm-vocab]").forEach((btn) =>
    btn.addEventListener("click", () => navigate("vocabulary-detail", btn.dataset.gmVocab))
  );
}

export async function renderDrillSession(ctx, drillId) {
  const { viewRootEl, state, navigate, showBanner, clearBanner } = ctx;
  const [drill, errorCategories] = await Promise.all([
    apiRequest(`/drills/${drillId}`),
    apiRequest("/errors/categories"),
  ]);
  let currentIndex = 0;
  let lastResult = null;
  let errorLogSaved = false;
  let errorLogDismissed = false;

  function draw() {
    const item = drill.items[currentIndex];
    if (!item) {
      viewRootEl.innerHTML = `
        <div class="card" style="text-align:center;padding:2rem;">
          <h2>Latihan Selesai!</h2>
          <p class="muted">Anda telah menyelesaikan seluruh butir soal pada "${esc(drill.title)}".</p>
          <div class="row" style="justify-content:center;">
            <button type="button" class="btn btn-primary" id="ds-stats">Lihat Statistik &amp; Riwayat</button>
            <button type="button" class="btn" id="ds-list">Daftar Latihan</button>
          </div>
        </div>
      `;
      document.getElementById("ds-stats").addEventListener("click", () => {
        state.grammarTab = "history";
        navigate("grammar");
      });
      document.getElementById("ds-list").addEventListener("click", () => {
        state.grammarTab = "drills";
        navigate("grammar");
      });
      return;
    }

    viewRootEl.innerHTML = `
      <div class="page-header">
        <div class="row">
          <button type="button" class="btn btn-sm" id="ds-back">&larr; Daftar Latihan</button>
          <h1>${esc(drill.title)}</h1>
        </div>
        <span class="badge badge-primary">Soal ${currentIndex + 1} dari ${drill.items.length}</span>
      </div>

      <div class="card">
        <div class="row" style="margin-bottom:0.6rem;">
          <span class="badge">${esc(item.question_type)}</span>
          ${item.ambiguity_flag ? `<span class="badge badge-warning">Ambiguitas: lebih dari satu jawaban valid</span>` : ""}
        </div>

        ${
          item.ambiguity_flag
            ? `<div class="banner" style="background:#fffbeb;border-color:#fde68a;color:#92400e;">Peringatan: Soal ini memiliki lebih dari satu interpretasi tata bahasa yang dapat diterima.</div>`
            : ""
        }

        <p style="font-size:1.12rem;font-weight:600;">${esc(item.prompt)}</p>

        ${
          !lastResult
            ? `
          <form id="attempt-form">
            ${
              item.options && item.options.length
                ? `
              <div class="form-group">
                <label>Pilih Opsi atau Ketik Jawaban</label>
                <div class="checkbox-list" style="margin-bottom:0.5rem;">
                  ${item.options
                    .map(
                      (opt) =>
                        `<button type="button" class="btn btn-sm" data-opt-val="${esc(opt)}">${esc(opt)}</button>`
                    )
                    .join("")}
                </div>
              </div>
            `
                : ""
            }
            <div class="form-group">
              <label for="attempt-input">Jawaban Anda</label>
              <input id="attempt-input" type="text" required placeholder="Ketik jawaban Anda..." />
            </div>
            <button type="submit" class="btn btn-primary">Periksa &amp; Simpan Jawaban</button>
          </form>
        `
            : `
          <div class="sub-box">
            <div class="row between">
              <strong>Jawaban Anda: ${esc(lastResult.submitted_answer)}</strong>
              ${
                lastResult.is_correct === true
                  ? `<span class="badge badge-success">Benar</span>`
                  : lastResult.is_correct === false
                  ? `<span class="badge" style="background:#fee2e2;color:#991b1b;">Belum Tepat</span>`
                  : `<span class="badge badge-warning">Menunggu Penilaian Mandiri</span>`
              }
            </div>
            <p style="margin:0.5rem 0;">${esc(lastResult.feedback || "")}</p>
            <div class="muted">Jawaban diterima: ${esc(lastResult.accepted_answers.join(" / "))}</div>
          </div>

          ${
            lastResult.question_type === "self_assess" && lastResult.is_correct === null
              ? `
            <div class="row" style="margin:0.75rem 0;">
              <span class="muted">Konfirmasi penilaian mandiri:</span>
              <button type="button" class="btn btn-sm btn-primary" id="sg-true">Tandai Benar</button>
              <button type="button" class="btn btn-sm btn-danger" id="sg-false">Tandai Perlu Perbaikan</button>
            </div>
          `
              : ""
          }

          ${
            lastResult.is_correct === false && !errorLogSaved && !errorLogDismissed
              ? `
            <div class="card" style="background:#fffbeb;border-color:#fde68a;margin-top:0.85rem;">
              <h4 style="margin:0 0 0.4rem;">Catat Kesalahan ke Error Notebook?</h4>
              <p class="muted" style="margin-top:0;">Kesalahan belum disimpan otomatis. Konfirmasikan jika ingin menyimpannya ke Error Notebook.</p>
              <form id="confirm-error-form">
                <div class="grid grid-3">
                  <div class="form-group">
                    <label for="ce-cat">Kategori *</label>
                    <select id="ce-cat" required>
                      ${errorCategories.map((c) => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join("")}
                    </select>
                  </div>
                  <div class="form-group">
                    <label for="ce-wrong">Jawaban Salah *</label>
                    <input id="ce-wrong" type="text" required value="${esc(lastResult.submitted_answer)}" />
                  </div>
                  <div class="form-group">
                    <label for="ce-right">Jawaban Benar</label>
                    <input id="ce-right" type="text" value="${esc(lastResult.accepted_answers[0] || "")}" />
                  </div>
                </div>
                <div class="form-group">
                  <label for="ce-notes">Catatan</label>
                  <input id="ce-notes" type="text" value="${esc(lastResult.explanation || "")}" />
                </div>
                <div class="row">
                  <button type="submit" class="btn btn-primary btn-sm">Konfirmasi &amp; Simpan</button>
                  <button type="button" class="btn btn-sm" id="ce-cancel">Batalkan</button>
                </div>
              </form>
            </div>
          `
              : errorLogSaved
              ? `<div class="banner success" style="margin-top:0.75rem;">Kesalahan telah dikonfirmasi dan disimpan ke Error Notebook.</div>`
              : lastResult.is_correct === false && errorLogDismissed
              ? `<div class="muted" style="margin-top:0.6rem;">Pencatatan kesalahan dibatalkan.</div>`
              : ""
          }

          <div class="row" style="margin-top:0.85rem;">
            <button type="button" class="btn btn-primary" id="ds-next">
              ${currentIndex + 1 < drill.items.length ? "Soal Berikutnya &rarr;" : "Selesai &rarr;"}
            </button>
          </div>
        `
        }
      </div>
    `;

    document.getElementById("ds-back").addEventListener("click", () => {
      state.grammarTab = "drills";
      navigate("grammar");
    });

    viewRootEl.querySelectorAll("[data-opt-val]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const input = document.getElementById("attempt-input");
        if (input) input.value = btn.dataset.optVal;
      })
    );

    const attemptForm = document.getElementById("attempt-form");
    if (attemptForm) {
      attemptForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        clearBanner();
        const ans = document.getElementById("attempt-input").value.trim();
        try {
          lastResult = await apiRequest(`/drills/items/${item.id}/attempt`, {
            method: "POST",
            body: JSON.stringify({ submitted_answer: ans }),
          });
          draw();
        } catch (err) {
          showBanner(err.message, "error");
        }
      });
    }

    const sgTrue = document.getElementById("sg-true");
    if (sgTrue) {
      sgTrue.addEventListener("click", async () => {
        lastResult = await apiRequest(`/drills/attempts/${lastResult.id}/self-grade`, {
          method: "POST",
          body: JSON.stringify({ is_correct: true }),
        });
        draw();
      });
    }

    const sgFalse = document.getElementById("sg-false");
    if (sgFalse) {
      sgFalse.addEventListener("click", async () => {
        lastResult = await apiRequest(`/drills/attempts/${lastResult.id}/self-grade`, {
          method: "POST",
          body: JSON.stringify({ is_correct: false }),
        });
        draw();
      });
    }

    const confirmErrForm = document.getElementById("confirm-error-form");
    if (confirmErrForm) {
      confirmErrForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        clearBanner();
        try {
          await apiRequest("/errors", {
            method: "POST",
            body: JSON.stringify({
              error_category_id: document.getElementById("ce-cat").value,
              drill_attempt_id: lastResult.id,
              incorrect_answer: document.getElementById("ce-wrong").value.trim(),
              corrected_answer: document.getElementById("ce-right").value.trim() || null,
              notes: document.getElementById("ce-notes").value.trim() || null,
            }),
          });
          errorLogSaved = true;
          draw();
        } catch (err) {
          showBanner(err.message, "error");
        }
      });
    }

    const cancelErrBtn = document.getElementById("ce-cancel");
    if (cancelErrBtn) {
      cancelErrBtn.addEventListener("click", () => {
        errorLogDismissed = true;
        draw();
      });
    }

    const nextBtn = document.getElementById("ds-next");
    if (nextBtn) {
      nextBtn.addEventListener("click", () => {
        currentIndex += 1;
        lastResult = null;
        errorLogSaved = false;
        errorLogDismissed = false;
        draw();
      });
    }
  }

  draw();
}
