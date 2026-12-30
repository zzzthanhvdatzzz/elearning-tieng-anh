"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type Row = {
  id: number; student: string; klass: string; lesson: string; status: string;
  attempt_no: number; score: number | null; late_days: number; at: string; has_audio: boolean;
};

export default function SpeakingQueuePage() {
  const { t, timestamp } = useLanguage();
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [showGraded, setShowGraded] = useState(false);
  const [q, setQ] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ items: Row[] }>(`/api/teacher/speaking?only_pending=${!showGraded}`)
      .then((d) => setRows(d.items))
      .catch((e) => {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) router.replace("/login");
        else setError("Lỗi tải hàng đợi bài nói");
      });
  }, [showGraded, router]);

  const needle = q.trim().toLowerCase();
  const visible = (rows ?? []).filter(
    (r) => !needle || `${r.student} ${r.klass} ${r.lesson}`.toLowerCase().includes(needle),
  );

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t("Chấm bài nói")}</h1>
          <p className="sub-meta">{t("Hàng đợi bản ghi âm chờ chấm.")}</p>
        </div>
        <label className="muted" style={{ display: "flex", gap: ".4rem", alignItems: "center" }}>
          <input type="checkbox" checked={showGraded}
                 onChange={(e) => setShowGraded(e.target.checked)} style={{ width: "auto" }} />
          {t("Hiện cả bài đã chấm")}
        </label>
      </div>

      <div className="rail" aria-label={t("Loại bài chờ chấm")}>
        <Link href="/teacher/writing">{t("Bài viết")}</Link>
        <Link className="active" href="/teacher/speaking">{t("Bài nói")}{rows ? ` (${rows.length})` : ""}</Link>
      </div>

      <div className="card form">
        <label style={{ margin: 0 }}>{t("Tìm học sinh, lớp hoặc bài")}
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("Tên học sinh, lớp…")} />
        </label>
      </div>

      {error && <div className="alert alert-error">{t(error)}</div>}
      {!rows && <p className="muted">{t("Đang tải…")}</p>}
      {rows && visible.length === 0 && (
        <div className="card"><p className="muted">{t("Không có bài nói nào đang chờ chấm.")}</p></div>
      )}
      {rows && visible.length > 0 && (
        <table className="table responsive-cards">
          <thead>
            <tr><th>{t("Học sinh")}</th><th>{t("Lớp")}</th><th>{t("Bài")}</th><th>{t("Lượt")}</th><th>{t("Nộp lúc")}</th><th></th></tr>
          </thead>
          <tbody>
            {visible.map((r) => (
              <tr key={r.id}>
                <td className="card-title-cell">
                  <div>{r.student}</div>
                  <small className="muted">{r.klass} · {r.lesson}</small>
                </td>
                <td data-label={t("Lớp")}>{r.klass}</td>
                <td data-label={t("Bài")}>{r.lesson}</td>
                <td data-label={t("Lượt")}>
                  {r.attempt_no}{r.late_days ? <span className="wrong">{" " + t("· trễ") + " "}{r.late_days}{" " + t("ngày")}</span> : null}
                </td>
                <td data-label={t("Nộp lúc")}>{timestamp(r.at)}</td>
                <td className="card-actions-cell">
                  <div className="assignment-actions">
                    {r.status === "graded"
                      ? <Link className="btn ghost sm" href={`/teacher/speaking/${r.id}`}>{r.score}/10 · {t("Xem")}</Link>
                      : <Link className="btn sm" href={`/teacher/speaking/${r.id}`}>{t("Nghe & chấm")}</Link>}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
