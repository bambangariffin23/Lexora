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

export async function renderErrorNotebook(ctx) {
  const { viewRootEl, state, navigate, showBanner, clearBanner } = ctx;
  const filters = state.errorFilters || { q: "", error_category_id: "", groupByCategory: false };
  state.errorFilters = filters;

  const params = new URLSearchParams();
  if (filters.q) params.set("q", filters.q);
  if (filters.error_category_id) params.set("error_category_id", filters.error_category_id);

  const [categories, summary, errors] = await Promise.all([
    apiRequest("/errors/categories"),
    apiRequest("/errors/summary"),
    apiRequest(`/errors?${params.toString()}`),
  ]);

  function renderErrorCard(errItem) {
    return `
      <article class="card">
        <div class="row between" style="margin-bottom:0.4rem;">
          <div class="row">
            <span class="badge badge-primary">${esc(errItem.error_category_name)}</span>
            ${errItem.drill_title ? `<span class="badge">${esc(errItem.drill_title)}</span>` : `<span class="badge">Catatan Manual</span>`}
          </div>
          <div class="row">
            <span class="muted">${esc(formatLocalDateTime(errItem.created_at, state.user.timezone))}</span>
            <button type="button" class="btn btn-sm" data-err-detail="${esc(errItem.id)}">Detail</button>
            <button type="button" class="btn btn-sm btn-danger" data-err-del="${esc(errItem.id)}">Hapus</button>
          </div>
        </div>
        <div class="grid grid-2">
          <div class="sub-box">
            <span class="muted">Salah:</span>
            <div style="color:#b91c1c;font-weight:600;">${esc(errItem.incorrect_answer)}</div>
          </div>
          <div class="sub-box">
            <span class="muted">Perbaikan:</span>
            <div style="color:#047857;font-weight:600;">${esc(errItem.corrected_answer || "-")}</div>
          </div>
        </div>
        ${errItem.notes ? `<div class="muted" style="margin-top:0.35rem;">Catatan: ${esc(errItem.notes)}</div>` : ""}
      </article>
    `;
  }

  let listHtml = "";
  if (errors.length === 0) {
    listHtml = `<div class="card"><p class="muted" style="margin:0;">Belum ada catatan kesalahan yang sesuai filter.</p></div>`;
  } else if (filters.groupByCategory) {
    const groups = new Map();
    errors.forEach((e) => {
      if (!groups.has(e.error_category_name)) groups.set(e.error_category_name, []);
      groups.get(e.error_category_name).push(e);
    });
    listHtml = Array.from(groups.entries())
      .map(
        ([catName, items]) => `
        <h3 style="margin:1rem 0 0.5rem;">${esc(catName)} (${items.length})</h3>
        ${items.map(renderErrorCard).join("")}
      `
      )
      .join("");
  } else {
    listHtml = errors.map(renderErrorCard).join("");
  }

  viewRootEl.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Error Notebook</h1>
        <span class="muted">Catatan kesalahan terpisah dari penilaian SRS kosakata.</span>
      </div>
    </div>

    <div class="grid grid-stats" style="margin-bottom:1rem;">
      <div class="stat-card">
        <span class="muted">Total Kesalahan Tercatat</span>
        <div class="stat-value">${summary.total_errors}</div>
      </div>
      ${summary.by_category
        .map(
          (c) => `
          <div class="stat-card">
            <span class="muted">${esc(c.name)}</span>
            <div class="stat-value">${c.count}</div>
          </div>`
        )
        .join("")}
    </div>

    ${
      summary.frequent_mistakes.length
        ? `
      <div class="card">
        <h3 style="margin-top:0;">Ringkasan Kesalahan Tercatat Terbanyak (Faktual)</h3>
        <div class="row">
          ${summary.frequent_mistakes
            .map(
              (fm) =>
                `<span class="badge">${esc(fm.incorrect_answer)} (${esc(fm.error_category_name)}): ${fm.occurrences}x</span>`
            )
            .join("")}
        </div>
      </div>
    `
        : ""
    }

    <form class="card" id="error-filter-form">
      <div class="grid grid-3">
        <div class="form-group">
          <label for="ef-q">Cari Kata / Kalimat / Catatan</label>
          <input id="ef-q" type="text" value="${esc(filters.q)}" placeholder="mis. wrote, didn't..." />
        </div>
        <div class="form-group">
          <label for="ef-cat">Filter Kategori Sistem</label>
          <select id="ef-cat">
            <option value="">Semua kategori</option>
            ${categories
              .map(
                (c) =>
                  `<option value="${esc(c.id)}" ${filters.error_category_id === c.id ? "selected" : ""}>${esc(c.name)}</option>`
              )
              .join("")}
          </select>
        </div>
        <div class="form-group" style="justify-content:flex-end;">
          <label class="chip-check" style="margin-top:1.4rem;">
            <input id="ef-group" type="checkbox" ${filters.groupByCategory ? "checked" : ""} />
            Kelompokkan per kategori
          </label>
        </div>
      </div>
      <div class="row">
        <button type="submit" class="btn btn-primary btn-sm">Terapkan</button>
        <button type="button" class="btn btn-sm" id="ef-reset">Reset</button>
      </div>
    </form>

    <div class="card">
      <h3 style="margin-top:0;">Catat Kesalahan Manual</h3>
      <form id="manual-error-form">
        <div class="grid grid-3">
          <div class="form-group">
            <label for="me-cat">Kategori *</label>
            <select id="me-cat" required>
              ${categories.map((c) => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join("")}
            </select>
          </div>
          <div class="form-group">
            <label for="me-wrong">Jawaban / Kalimat Salah *</label>
            <input id="me-wrong" type="text" required placeholder="mis. She don't know" />
          </div>
          <div class="form-group">
            <label for="me-right">Perbaikan yang Benar</label>
            <input id="me-right" type="text" placeholder="mis. She doesn't know" />
          </div>
        </div>
        <div class="form-group">
          <label for="me-notes">Catatan / Penjelasan</label>
          <input id="me-notes" type="text" placeholder="Alasan kesalahan atau aturan terkait..." />
        </div>
        <button type="submit" class="btn btn-primary btn-sm">Simpan Catatan Kesalahan</button>
      </form>
    </div>

    ${listHtml}
  `;

  document.getElementById("error-filter-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    state.errorFilters = {
      q: document.getElementById("ef-q").value.trim(),
      error_category_id: document.getElementById("ef-cat").value,
      groupByCategory: document.getElementById("ef-group").checked,
    };
    await renderErrorNotebook(ctx);
  });

  document.getElementById("ef-reset").addEventListener("click", async () => {
    state.errorFilters = { q: "", error_category_id: "", groupByCategory: false };
    await renderErrorNotebook(ctx);
  });

  document.getElementById("manual-error-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    clearBanner();
    try {
      await apiRequest("/errors", {
        method: "POST",
        body: JSON.stringify({
          error_category_id: document.getElementById("me-cat").value,
          incorrect_answer: document.getElementById("me-wrong").value.trim(),
          corrected_answer: document.getElementById("me-right").value.trim() || null,
          notes: document.getElementById("me-notes").value.trim() || null,
        }),
      });
      await renderErrorNotebook(ctx);
      showBanner("Catatan kesalahan berhasil disimpan.");
    } catch (err) {
      showBanner(err.message, "error");
    }
  });

  viewRootEl.querySelectorAll("[data-err-detail]").forEach((btn) =>
    btn.addEventListener("click", () => navigate("error-detail", btn.dataset.errDetail))
  );
  viewRootEl.querySelectorAll("[data-err-del]").forEach((btn) =>
    btn.addEventListener("click", async () => {
      try {
        await apiRequest(`/errors/${btn.dataset.errDel}`, { method: "DELETE" });
        await renderErrorNotebook(ctx);
        showBanner("Catatan kesalahan dihapus.");
      } catch (err) {
        showBanner(err.message, "error");
      }
    })
  );
}

export async function renderErrorDetail(ctx, errorId) {
  const { viewRootEl, state, navigate, showBanner, clearBanner } = ctx;
  const [item, categories] = await Promise.all([
    apiRequest(`/errors/${errorId}`),
    apiRequest("/errors/categories"),
  ]);

  viewRootEl.innerHTML = `
    <div class="page-header">
      <div class="row">
        <button type="button" class="btn btn-sm" id="ed-back">&larr; Error Notebook</button>
        <h1>Detail Catatan Kesalahan</h1>
      </div>
      <button type="button" class="btn btn-danger btn-sm" id="ed-delete">Hapus Catatan</button>
    </div>

    <div class="card">
      <div class="row between" style="margin-bottom:0.75rem;">
        <span class="badge badge-primary">${esc(item.error_category_name)}</span>
        <span class="muted">Dicatat: ${esc(formatLocalDateTime(item.created_at, state.user.timezone))}</span>
      </div>

      ${
        item.drill_prompt
          ? `
        <div class="sub-box">
          <div class="muted">Terkait Latihan Grammar: <strong>${esc(item.drill_title || "-")}</strong></div>
          <div>Soal: ${esc(item.drill_prompt)}</div>
        </div>
      `
          : ""
      }

      <form id="ed-form" style="margin-top:0.85rem;">
        <div class="form-group">
          <label for="ed-cat">Kategori Kesalahan</label>
          <select id="ed-cat" required>
            ${categories
              .map(
                (c) =>
                  `<option value="${esc(c.id)}" ${c.id === item.error_category_id ? "selected" : ""}>${esc(c.name)}</option>`
              )
              .join("")}
          </select>
        </div>
        <div class="grid grid-2">
          <div class="form-group">
            <label for="ed-wrong">Jawaban / Kalimat Salah *</label>
            <input id="ed-wrong" type="text" required value="${esc(item.incorrect_answer)}" />
          </div>
          <div class="form-group">
            <label for="ed-right">Perbaikan yang Benar</label>
            <input id="ed-right" type="text" value="${esc(item.corrected_answer || "")}" />
          </div>
        </div>
        <div class="form-group">
          <label for="ed-notes">Penjelasan &amp; Catatan</label>
          <textarea id="ed-notes">${esc(item.notes || "")}</textarea>
        </div>
        <button type="submit" class="btn btn-primary">Simpan Perubahan</button>
      </form>
    </div>
  `;

  document.getElementById("ed-back").addEventListener("click", () => navigate("errors"));
  document.getElementById("ed-delete").addEventListener("click", async () => {
    try {
      await apiRequest(`/errors/${item.id}`, { method: "DELETE" });
      await navigate("errors");
      showBanner("Catatan kesalahan dihapus.");
    } catch (err) {
      showBanner(err.message, "error");
    }
  });
  document.getElementById("ed-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    clearBanner();
    try {
      await apiRequest(`/errors/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          error_category_id: document.getElementById("ed-cat").value,
          incorrect_answer: document.getElementById("ed-wrong").value.trim(),
          corrected_answer: document.getElementById("ed-right").value.trim() || null,
          notes: document.getElementById("ed-notes").value.trim() || null,
        }),
      });
      await renderErrorDetail(ctx, item.id);
      showBanner("Catatan kesalahan diperbarui.");
    } catch (err) {
      showBanner(err.message, "error");
    }
  });
}
