"""Run Lexora Data Science EDA pipeline (Pandas, NumPy, Matplotlib) on an exported JSON snapshot.

Usage:
    python analytics/scripts/run_eda_pipeline.py <path-to-snapshot.json>
"""

import json
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


def run_eda_pipeline(snapshot_path: Path, report_dir: Path) -> tuple[Path, list[Path]]:
    """Process a single-user JSON snapshot and emit factual report + Matplotlib PNG charts."""
    data = json.loads(snapshot_path.read_text(encoding="utf-8"))
    user_info = data.get("user", {})
    tz_name = user_info.get("timezone", "UTC")
    default_goal = int(user_info.get("default_daily_new_word_goal", 10))

    df_vocab = pd.DataFrame(data.get("vocabularies", []))
    df_srs = pd.DataFrame(data.get("srs_progress", []))
    df_reviews = pd.DataFrame(data.get("review_logs", []))
    df_drills = pd.DataFrame(data.get("drill_attempts", []))
    df_errors = pd.DataFrame(data.get("error_logs", []))
    df_goals = pd.DataFrame(data.get("daily_goals", []))

    charts_dir = report_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    generated_charts: list[Path] = []

    # 1. Daily Learning & Review Activity chart
    fig, ax = plt.subplots(figsize=(8, 4))
    if not df_reviews.empty:
        rev_dt = pd.to_datetime(df_reviews["reviewed_at"], utc=True).dt.tz_convert(tz_name)
        df_reviews["local_date"] = rev_dt.dt.date
        df_reviews["passed"] = df_reviews["quality"] >= 3
        daily = df_reviews.groupby("local_date").agg(
            total=("id", "count"),
            passed=("passed", "sum"),
        )
        daily["failed"] = daily["total"] - daily["passed"]
        daily[["passed", "failed"]].plot(kind="bar", stacked=True, ax=ax, color=["#2563eb", "#dc2626"])
        ax.set_ylabel("Jumlah Ulasan")
        ax.set_xlabel("Tanggal Lokal")
    else:
        ax.text(0.5, 0.5, "Belum ada data ulasan SRS", ha="center", va="center")
    ax.set_title("Aktivitas Review SRS Harian (Berhasil vs Again)")
    plt.tight_layout()
    p1 = charts_dir / "daily_learning_activity.png"
    fig.savefig(p1, dpi=120)
    plt.close(fig)
    generated_charts.append(p1)

    # 2. SRS Interval Distribution chart
    fig, ax = plt.subplots(figsize=(7, 4))
    bucket_labels = ["1 hari", "2-6 hari", "7-21 hari", ">21 hari"]
    if not df_srs.empty:
        bins = [0, 1, 6, 21, np.inf]
        cats = pd.cut(df_srs["interval_days"], bins=bins, labels=bucket_labels, right=True)
        counts = cats.value_counts().reindex(bucket_labels, fill_value=0)
        counts.plot(kind="bar", ax=ax, color="#059669")
        ax.set_ylabel("Jumlah Kosakata")
    else:
        ax.bar(bucket_labels, [0, 0, 0, 0], color="#cbd5e1")
    ax.set_title("Distribusi Interval Pengulangan SRS")
    plt.tight_layout()
    p2 = charts_dir / "srs_interval_distribution.png"
    fig.savefig(p2, dpi=120)
    plt.close(fig)
    generated_charts.append(p2)

    # 3. Error Categories Distribution chart
    fig, ax = plt.subplots(figsize=(7, 4))
    if not df_errors.empty:
        err_counts = df_errors["category"].value_counts()
        err_counts.plot(kind="barh", ax=ax, color="#7c3aed")
        ax.set_xlabel("Jumlah Catatan")
    else:
        ax.text(0.5, 0.5, "Belum ada catatan Error Notebook", ha="center", va="center")
    ax.set_title("Distribusi Kategori Kesalahan (Error Notebook)")
    plt.tight_layout()
    p3 = charts_dir / "error_categories_distribution.png"
    fig.savefig(p3, dpi=120)
    plt.close(fig)
    generated_charts.append(p3)

    # 4. Grammar Progress chart
    fig, ax = plt.subplots(figsize=(8, 4))
    if not df_drills.empty:
        drill_dt = pd.to_datetime(df_drills["attempted_at"], utc=True).dt.tz_convert(tz_name)
        df_drills["local_date"] = drill_dt.dt.date
        graded = df_drills[df_drills["is_correct"].notna()].copy()
        if not graded.empty:
            graded["benar"] = graded["is_correct"] == True  # noqa: E712
            graded["salah"] = graded["is_correct"] == False  # noqa: E712
            g_daily = graded.groupby("local_date")[["benar", "salah"]].sum()
            g_daily.plot(kind="bar", ax=ax, color=["#059669", "#dc2626"])
            ax.set_ylabel("Jumlah Percobaan")
        else:
            ax.text(0.5, 0.5, "Semua percobaan menunggu penilaian mandiri", ha="center", va="center")
    else:
        ax.text(0.5, 0.5, "Belum ada data latihan grammar", ha="center", va="center")
    ax.set_title("Perkembangan Latihan Grammar (Terpisah dari SRS)")
    plt.tight_layout()
    p4 = charts_dir / "grammar_progress.png"
    fig.savefig(p4, dpi=120)
    plt.close(fig)
    generated_charts.append(p4)

    # 5. Goal vs Achievement chart
    fig, ax = plt.subplots(figsize=(8, 4))
    if not df_srs.empty:
        srs_dt = pd.to_datetime(df_srs["created_at"], utc=True).dt.tz_convert(tz_name)
        df_srs["learned_date"] = srs_dt.dt.date.astype(str)
        learned_daily = df_srs.groupby("learned_date")["id"].count().rename("tercapai")
        goal_map = (
            dict(zip(df_goals["goal_date"], df_goals["new_word_goal"])) if not df_goals.empty else {}
        )
        comp = learned_daily.to_frame()
        comp["target"] = [goal_map.get(d, default_goal) for d in comp.index]
        comp[["target", "tercapai"]].plot(kind="bar", ax=ax, color=["#94a3b8", "#2563eb"])
        ax.set_ylabel("Kosakata Baru")
    else:
        ax.text(0.5, 0.5, "Belum ada kata baru yang dipelajari", ha="center", va="center")
    ax.set_title("Perbandingan Target Kata Baru Harian vs Pencapaian")
    plt.tight_layout()
    p5 = charts_dir / "goal_vs_achievement.png"
    fig.savefig(p5, dpi=120)
    plt.close(fig)
    generated_charts.append(p5)

    # Compute factual summary metrics
    total_reviews = int(len(df_reviews))
    passed_reviews = int((df_reviews["quality"] >= 3).sum()) if not df_reviews.empty else 0
    pass_rate = round((passed_reviews / total_reviews) * 100, 1) if total_reviews > 0 else None
    avg_ef = round(float(np.mean(df_srs["easiness_factor"])), 2) if not df_srs.empty else None
    avg_ef_delta = (
        round(float(np.mean(df_reviews["ef_after"] - df_reviews["ef_before"])), 4)
        if not df_reviews.empty
        else None
    )

    graded_drills = df_drills[df_drills["is_correct"].notna()] if not df_drills.empty else pd.DataFrame()
    grammar_acc = (
        round(float((graded_drills["is_correct"] == True).mean() * 100), 1)  # noqa: E712
        if not graded_drills.empty
        else None
    )

    report_lines = [
        "# Lexora Data Science EDA Report",
        "",
        f"- Snapshot timestamp (UTC): `{data.get('exported_at_utc', '-')}`",
        f"- User timezone: `{tz_name}`",
        "",
        "## 1. Kosakata & SRS (Faktual)",
        f"- Total kosakata: **{len(df_vocab)}**",
        f"- Kosakata pernah dipelajari (`srs_progress`): **{len(df_srs)}**",
        f"- Total ulasan (`review_logs`): **{total_reviews}** (Berhasil `q>=3`: {passed_reviews}, Gagal `q<3`: {total_reviews - passed_reviews})",
        f"- Tingkat keberhasilan ulasan faktual: **{pass_rate if pass_rate is not None else 'N/A'}%**",
        f"- Rata-rata EF aktif: **{avg_ef if avg_ef is not None else 'N/A'}** | Rata-rata delta EF per ulasan: **{avg_ef_delta if avg_ef_delta is not None else 'N/A'}**",
        "",
        "## 2. Grammar & Error Notebook (Domain Terpisah)",
        f"- Total percobaan grammar: **{len(df_drills)}** (dinilai: {len(graded_drills)})",
        f"- Akurasi latihan grammar: **{grammar_acc if grammar_acc is not None else 'N/A'}%**",
        f"- Total catatan Error Notebook: **{len(df_errors)}**",
        "",
        "## 3. Grafik yang Dihasilkan",
    ] + [f"- `{p.name}`" for p in generated_charts] + [
        "",
        "## 4. Batasan Interpretasi",
        "- Tingkat keberhasilan ulasan (`quality >= 3`) mengukur hasil sesi review aktual, bukan model kurva lupa jangka panjang.",
        "- Tidak ada ambang leech atau formula penguasaan permanen yang ditetapkan sebelum keputusan Tahap 8.",
    ]

    report_path = report_dir / "eda_summary.md"
    report_path.write_text("\n".join(report_lines), encoding="utf-8")
    return report_path, generated_charts


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python analytics/scripts/run_eda_pipeline.py <path-to-snapshot.json>")
        sys.exit(1)
    src = Path(sys.argv[1])
    rep, charts = run_eda_pipeline(src, Path(__file__).resolve().parents[1] / "reports")
    print(f"EDA report generated: {rep}")
    for c in charts:
        print(f"Chart generated: {c}")
