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

function renderBarRow(label, count, maxCount, barColor = "#2563eb", suffix = "") {
  const pct = maxCount > 0 ? Math.round((count / maxCount) * 100) : 0;
  return `
    <div style="margin-bottom:0.55rem;">
      <div class="row between" style="font-size:0.88rem;">
        <strong>${esc(label)}</strong>
        <span>${count}${esc(suffix)}</span>
      </div>
      <div style="height:10px;background:#e2e8f0;border-radius:999px;overflow:hidden;margin-top:0.2rem;">
        <div style="height:100%;width:${pct}%;background:${barColor};border-radius:999px;"></div>
      </div>
    </div>
  `;
}

export async function renderAnalytics(ctx) {
  const { viewRootEl } = ctx;
  const data = await apiRequest("/analytics/summary");

  const maxRating = Math.max(1, ...data.rating_distribution.map((r) => r.count));
  const maxInterval = Math.max(1, ...data.interval_distribution.map((b) => b.count));
  const maxDaily = Math.max(1, ...data.daily_review_activity.map((d) => d.reviews_count));
  const maxGoal = Math.max(
    1,
    ...data.goal_vs_achievement_14d.map((g) => Math.max(g.target_new_words, g.learned_new_words))
  );
  const maxGrammarDay = Math.max(1, ...data.daily_grammar_activity.map((g) => g.attempts_count));
  const maxErrCat = Math.max(1, ...data.errors_by_category.map((c) => c.count));

  const ratingColors = {
    Again: "#dc2626",
    Hard: "#d97706",
    Good: "#2563eb",
    Easy: "#059669",
  };

  viewRootEl.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Analitik &amp; Data Science</h1>
        <span class="muted">Zona waktu: ${esc(data.timezone)} · Metrik SRS dan Grammar dipisahkan secara tegas</span>
      </div>
      <div class="row">
        <a class="btn btn-primary btn-sm" href="/analytics/export.json" download="lexora_export.json">Unduh Snapshot JSON</a>
        <a class="btn btn-sm" href="/analytics/export.csv" download="lexora_vocabularies.csv">Unduh CSV Kosakata</a>
      </div>
    </div>

    <div class="grid grid-stats" style="margin-bottom:1rem;">
      <div class="stat-card">
        <span class="muted">Total Kosakata</span>
        <div class="stat-value">${data.total_vocabularies}</div>
      </div>
      <div class="stat-card">
        <span class="muted">Sudah Dipelajari (SRS)</span>
        <div class="stat-value">${data.learned_vocabularies}</div>
      </div>
      <div class="stat-card">
        <span class="muted">Total Review (Berhasil / Gagal)</span>
        <div class="stat-value">${data.total_reviews} <span class="muted" style="font-size:0.9rem;">(${data.review_passed_count}/${data.review_failed_count})</span></div>
      </div>
      <div class="stat-card">
        <span class="muted">Lulus Review (q&ge;3)</span>
        <div class="stat-value">${data.review_pass_rate_percent !== null ? `${data.review_pass_rate_percent}%` : "-"}</div>
      </div>
      <div class="stat-card">
        <span class="muted">Rata-rata EF (Delta/Review)</span>
        <div class="stat-value">
          ${data.ef_summary.average_ef !== null ? data.ef_summary.average_ef.toFixed(2) : "-"}
          <span class="muted" style="font-size:0.85rem;">(${
            data.ef_summary.average_delta_per_review !== null
              ? `${data.ef_summary.average_delta_per_review >= 0 ? "+" : ""}${data.ef_summary.average_delta_per_review}`
              : "-"
          })</span>
        </div>
      </div>
      <div class="stat-card">
        <span class="muted">Akurasi Latihan Grammar</span>
        <div class="stat-value">${data.grammar_accuracy_percent !== null ? `${data.grammar_accuracy_percent}%` : "-"}</div>
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card">
        <h3 style="margin-top:0;">Distribusi Penilaian Review SRS</h3>
        ${data.rating_distribution
          .map((r) => renderBarRow(r.rating, r.count, maxRating, ratingColors[r.rating] || "#2563eb"))
          .join("")}
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Distribusi Interval Pengulangan SRS (Deskriptif)</h3>
        ${data.interval_distribution
          .map((b) => renderBarRow(b.label, b.count, maxInterval, "#059669", " kata"))
          .join("")}
        ${
          data.ef_summary.min_ef !== null
            ? `<div class="muted" style="margin-top:0.4rem;">Rentang EF aktif: ${data.ef_summary.min_ef.toFixed(
                2
              )} – ${data.ef_summary.max_ef.toFixed(2)}</div>`
            : ""
        }
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card">
        <h3 style="margin-top:0;">Aktivitas Review Harian (14 Hari)</h3>
        <div style="display:flex;align-items:flex-end;gap:4px;height:125px;padding-top:1rem;">
          ${data.daily_review_activity
            .map((d) => {
              const hPct = Math.round((d.reviews_count / maxDaily) * 100);
              const label = d.activity_date.slice(5);
              return `
                <div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:4px;" title="${esc(
                  d.activity_date
                )}: ${d.reviews_count} ulasan (Lulus: ${d.passed_count}, Again: ${d.failed_count})">
                  <span style="font-size:0.7rem;color:var(--muted);">${d.reviews_count || ""}</span>
                  <div style="width:100%;height:78px;display:flex;align-items:flex-end;">
                    <div style="width:100%;height:${Math.max(4, hPct)}%;background:${
                d.reviews_count > 0 ? "#2563eb" : "#e2e8f0"
              };border-radius:4px 4px 0 0;"></div>
                  </div>
                  <span style="font-size:0.65rem;color:var(--muted);">${esc(label)}</span>
                </div>`;
            })
            .join("")}
        </div>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Target vs Pencapaian Kata Baru (14 Hari)</h3>
        <div style="display:flex;align-items:flex-end;gap:4px;height:125px;padding-top:1rem;">
          ${data.goal_vs_achievement_14d
            .map((g) => {
              const tPct = Math.round((g.target_new_words / maxGoal) * 100);
              const aPct = Math.round((g.learned_new_words / maxGoal) * 100);
              const label = g.activity_date.slice(5);
              return `
                <div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:4px;" title="${esc(
                  g.activity_date
                )}: Dipelajari ${g.learned_new_words} / Target ${g.target_new_words}">
                  <span style="font-size:0.7rem;color:var(--muted);">${g.learned_new_words || ""}</span>
                  <div style="width:100%;height:78px;display:flex;align-items:flex-end;gap:2px;">
                    <div style="flex:1;height:${Math.max(4, tPct)}%;background:#cbd5e1;border-radius:3px 3px 0 0;"></div>
                    <div style="flex:1;height:${Math.max(4, aPct)}%;background:${
                g.learned_new_words > 0 ? "#059669" : "#e2e8f0"
              };border-radius:3px 3px 0 0;"></div>
                  </div>
                  <span style="font-size:0.65rem;color:var(--muted);">${esc(label)}</span>
                </div>`;
            })
            .join("")}
        </div>
        <div class="muted" style="margin-top:0.35rem;">Abu-abu: Target harian · Hijau: Kata baru dipelajari</div>
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card">
        <h3 style="margin-top:0;">Perkembangan Latihan Grammar (14 Hari)</h3>
        <div style="display:flex;align-items:flex-end;gap:4px;height:125px;padding-top:1rem;">
          ${data.daily_grammar_activity
            .map((g) => {
              const hPct = Math.round((g.attempts_count / maxGrammarDay) * 100);
              const label = g.activity_date.slice(5);
              return `
                <div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:4px;" title="${esc(
                  g.activity_date
                )}: ${g.attempts_count} soal (Benar: ${g.correct_count}, Salah: ${g.incorrect_count})">
                  <span style="font-size:0.7rem;color:var(--muted);">${g.attempts_count || ""}</span>
                  <div style="width:100%;height:78px;display:flex;align-items:flex-end;">
                    <div style="width:100%;height:${Math.max(4, hPct)}%;background:${
                g.attempts_count > 0 ? "#7c3aed" : "#e2e8f0"
              };border-radius:4px 4px 0 0;"></div>
                  </div>
                  <span style="font-size:0.65rem;color:var(--muted);">${esc(label)}</span>
                </div>`;
            })
            .join("")}
        </div>
        <p class="muted" style="margin:0.5rem 0 0;">
          Total percobaan: <strong>${data.grammar_total_attempts}</strong> · Benar: <strong>${data.grammar_correct_attempts}</strong> · Salah: <strong>${data.grammar_incorrect_attempts}</strong> · Menunggu self-grade: <strong>${data.grammar_pending_self_grade}</strong>
        </p>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Distribusi Error Notebook &amp; Perbandingan Periode</h3>
        <p class="muted" style="margin-top:0;">
          Total catatan: <strong>${data.error_total_count}</strong> · Kategori terbanyak: <strong>${esc(
    data.top_error_category || "-"
  )}</strong>
        </p>
        ${data.errors_by_category.map((c) => renderBarRow(c.category_name, c.count, maxErrCat, "#7c3aed")).join("")}
        <div class="sub-box" style="margin-top:0.65rem;">
          <strong>Perbandingan 7 Hari:</strong> ${esc(data.error_period_comparison.note)}
        </div>
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card">
        <h3 style="margin-top:0;">Kandidat Kata Sulit (Leech Candidates — Deskriptif)</h3>
        ${
          data.again_heavy_vocabularies.length
            ? data.again_heavy_vocabularies
                .map(
                  (v) => `
                  <div class="sub-box row between">
                    <div>
                      <strong>${esc(v.word)}</strong>
                      ${v.part_of_speech ? `<span class="badge">${esc(v.part_of_speech)}</span>` : ""}
                    </div>
                    <div class="row">
                      <span class="badge" style="background:#fee2e2;color:#991b1b;">Again: ${v.again_count}x / ${v.total_reviews}</span>
                      <span class="muted">EF ${v.easiness_factor.toFixed(2)}</span>
                    </div>
                  </div>`
                )
                .join("")
            : `<p class="muted">Belum ada kata yang mendapat penilaian Again.</p>`
        }
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Materi / Latihan Grammar dengan Kesalahan Terbanyak</h3>
        ${
          data.grammar_mistakes_by_drill.length
            ? data.grammar_mistakes_by_drill
                .map(
                  (d) => `
                  <div class="sub-box row between">
                    <strong>${esc(d.drill_title)}</strong>
                    <span class="badge" style="background:#fee2e2;color:#991b1b;">${d.incorrect_count} salah / ${d.total_attempts} percobaan</span>
                  </div>`
                )
                .join("")
            : `<p class="muted">Belum ada kesalahan pada latihan grammar.</p>`
        }
      </div>
    </div>

    <div class="card">
      <h3 style="margin-top:0;">Definisi Metrik &amp; Batasan Interpretasi</h3>
      ${data.metric_definitions
        .map(
          (m) => `
          <div class="sub-box">
            <div class="row between">
              <strong>${esc(m.name)}</strong>
              <span class="badge">${esc(m.status)}</span>
            </div>
            <div class="muted">Sumber: <code>${esc(m.source)}</code> · Formula: <code>${esc(m.formula)}</code></div>
            <div class="muted">Batasan: ${esc(m.limitation)}</div>
          </div>`
        )
        .join("")}
    </div>
  `;
}
