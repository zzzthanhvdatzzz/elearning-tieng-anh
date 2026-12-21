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
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ items: Row[] }>(`/api/teacher/speaking?only_pending=${!showGraded}`)
      .then((d) => setRows(d.items))
      .catch((e) => {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) router.replace("/login");
        else setError("Lỗi tải hàng đợi bài nói");
      });
  }, [showGraded, router]);

  return (
    <>
      <div className="row-between">
        <h1>{t("Chấm bài nói")}</h1>
        <label className="muted" style={{ display: "flex", gap: ".4rem", alignItems: "center" }}>
          <input type="checkbox" checked={showGraded}
                 onChange={(e) => setShowGraded(e.target.checked)} style={{ width: "auto" }} />{t("Hiện cả bài đã chấm")}</label>
      </div>
      {error && <div className="alert alert-error">{t(error)}</div>}
      {!rows && <p className="muted">{t("Đang tải…")}</p>}
      {rows && rows.length === 0 && (
        <div className="card"><p className="muted">{t("Không có bài nói nào đang chờ chấm.")}</p></div>
      )}
      {rows && rows.length > 0 && (
        <table className="table">
          <thead>
            <tr><th>{t("Học sinh")}</th><th>{t("Lớp")}</th><th>{t("Bài")}</th><th>{t("Lượt")}</th><th>{t("Nộp lúc")}</th><th></th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{r.student}</td>
                <td>{r.klass}</td>
                <td>{r.lesson}</td>
                <td>{r.attempt_no}{r.late_days ? <span className="wrong">{" " + t("· trễ") + " "}{r.late_days}{" " + t("ngày")}</span> : null}</td>
                <td>{timestamp(r.at)}</td>
                <td>
                  {r.status === "graded"
                    ? <span className="done">{r.score}/10</span>
                    : <Link className="btn ghost sm" href={`/teacher/speaking/${r.id}`}>{t("Nghe & chấm")}</Link>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
