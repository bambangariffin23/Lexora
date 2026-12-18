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

function renderBarRow(label, count, maxCount, barColor = "#2563eb") {
  const pct = maxCount > 0 ? Math.round((count / maxCount) * 100) : 0;
  return `
    <div style="margin-bottom:0.55rem;">
      <div class="row between" style="font-size:0.88rem;">
        <strong>${esc(label)}</strong>
        <span>${count}</span>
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
  const maxDaily = Math.max(1, ...data.daily_review_activity.map((d) => d.reviews_count));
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
        <h1>Analitik Kemajuan Belajar</h1>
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
        <span class="muted">Total Ulasan SRS</span>
        <div class="stat-value">${data.total_reviews}</div>
      </div>
      <div class="stat-card">
        <span class="muted">Tingkat Lulus Ulasan (q&ge;3)</span>
        <div class="stat-value">${data.review_pass_rate_percent !== null ? `${data.review_pass_rate_percent}%` : "-"}</div>
      </div>
      <div class="stat-card">
        <span class="muted">Rata-rata EF Aktif</span>
        <div class="stat-value">${data.average_easiness_factor !== null ? data.average_easiness_factor.toFixed(2) : "-"}</div>
      </div>
      <div class="stat-card">
        <span class="muted">Akurasi Latihan Grammar</span>
        <div class="stat-value">${data.grammar_accuracy_percent !== null ? `${data.grammar_accuracy_percent}%` : "-"}</div>
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card">
        <h3 style="margin-top:0;">Distribusi Penilaian SRS</h3>
        ${data.rating_distribution
          .map((r) => renderBarRow(r.rating, r.count, maxRating, ratingColors[r.rating] || "#2563eb"))
          .join("")}
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Aktivitas Ulasan 14 Hari Terakhir</h3>
        <div style="display:flex;align-items:flex-end;gap:4px;height:120px;padding-top:1rem;">
          ${data.daily_review_activity
            .map((d) => {
              const hPct = Math.round((d.reviews_count / maxDaily) * 100);
              const label = d.activity_date.slice(5);
              return `
                <div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:4px;" title="${esc(d.activity_date)}: ${d.reviews_count} ulasan">
                  <span style="font-size:0.7rem;color:var(--muted);">${d.reviews_count || ""}</span>
                  <div style="width:100%;height:78px;display:flex;align-items:flex-end;">
                    <div style="width:100%;height:${Math.max(4, hPct)}%;background:${d.reviews_count > 0 ? "#2563eb" : "#e2e8f0"};border-radius:4px 4px 0 0;"></div>
                  </div>
                  <span style="font-size:0.65rem;color:var(--muted);">${esc(label)}</span>
                </div>`;
            })
            .join("")}
        </div>
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card">
        <h3 style="margin-top:0;">Kata dengan Frekuensi &ldquo;Again&rdquo; Tertinggi (Faktual)</h3>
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
        <h3 style="margin-top:0;">Domain Terpisah: Grammar &amp; Error Notebook</h3>
        <p class="muted">Total percobaan grammar: <strong>${data.grammar_total_attempts}</strong> · Total catatan Error Notebook: <strong>${data.error_total_count}</strong></p>
        ${data.errors_by_category.map((c) => renderBarRow(c.category_name, c.count, maxErrCat, "#7c3aed")).join("")}
      </div>
    </div>

    <div class="card">
      <h3 style="margin-top:0;">Catatan Interpretasi Metrik</h3>
      <ul style="margin:0;padding-left:1.2rem;">
        ${data.metric_notes.map((n) => `<li class="muted">${esc(n)}</li>`).join("")}
      </ul>
    </div>
  `;
}
