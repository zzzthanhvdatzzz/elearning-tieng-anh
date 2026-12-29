"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type Row = {
  id: number; student: string; title: string; kind: string;
  words: number; has_audio: boolean; submitted_at: string;
  wait_hours?: number; attempt_no?: number; is_self?: boolean;
};
type Detail = {
  id: number; kind: string; title: string; prompt?: string; student: string; text: string;
  has_audio: boolean; words: number; status: string;
  attempt_no?: number; late_days?: number; deadline?: string | null; submitted_at?: string;
  previous_feedback?: string | null; preview?: [number, number | null][]; is_self?: boolean;
  criteria: string[]; labels: Record<string, string>;
};

function parseScore(raw: string): number | null {
  const trimmed = raw.trim();
  if (trimmed === "") return null;
  const n = Number(trimmed);
  if (!Number.isFinite(n) || n < 0 || n > 2.5) return null;
  return n;
}

export default function TeacherWritingPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [open, setOpen] = useState<Detail | null>(null);
  const [scores, setScores] = useState<Record<string, string>>({});
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [flash, setFlash] = useState("");
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      const d = await api<{ items: Row[] }>(`/api/teacher/submissions?q=${encodeURIComponent(q)}`);
      setRows(d.items);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else if (err instanceof ApiError && err.status === 403) setError("Tài khoản này không phải giáo viên");
      else setError("Lỗi tải hàng đợi");
    }
  }

  useEffect(() => { load(); }, [q]); // eslint-disable-line react-hooks/exhaustive-deps

  async function openSubmission(id: number) {
    setFlash("");
    setError("");
    try {
      const d = await api<Detail>(`/api/teacher/submissions/${id}`);
      setOpen(d);
      // Không điền sẵn điểm mặc định — yêu cầu giáo viên chủ động nhập đủ 4 tiêu chí.
      const init: Record<string, string> = {};
      d.criteria.forEach((c) => { init[c] = ""; });
      setScores(init);
      setComment("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Lỗi mở bài");
    }
  }

  const parsedEntries = open
    ? open.criteria.map((c) => [c, parseScore(scores[c] ?? "")] as const)
    : [];
  const allEntered = open !== null && parsedEntries.every(([, v]) => v !== null);
  const rawTotal = allEntered
    ? Math.round(parsedEntries.reduce((acc, [, v]) => acc + (v ?? 0), 0) * 10) / 10
    : null;
  const previewFinal = rawTotal !== null && open?.preview
    ? (open.preview.find(([r]) => Math.abs(r - rawTotal) < 0.01)?.[1] ?? rawTotal)
    : rawTotal;

  async function grade(e: React.FormEvent) {
    e.preventDefault();
    if (!open || busy) return;
    if (!allEntered || rawTotal === null) {
      setError("Cần nhập điểm hợp lệ (0–2,5) cho đủ bốn tiêu chí trước khi trả bài.");
      return;
    }
    if (rawTotal < 5.0 && !comment.trim()) {
      setError("Điểm dưới trung bình nên bắt buộc nhập nhận xét cho học sinh.");
      return;
    }
    setError("");
    setBusy(true);
    try {
      const numericScores = Object.fromEntries(parsedEntries.map(([c, v]) => [c, v as number]));
      const res = await api<{ final_score: number }>(`/api/teacher/submissions/${open.id}/grade`, {
        method: "POST",
        body: JSON.stringify({ ...numericScores, comment }),
      });
      setFlash(`Đã trả bài: ${res.final_score}/10`);
      setOpen(null);
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Lỗi chấm bài");
    } finally {
      setBusy(false);
    }
  }

  if (error && !rows) return <div className="alert alert-error">{t(error)}</div>;

  return (
    <>
      <h1>{t("Chấm bài viết")}</h1>
      {flash && <div className="alert" style={{ background: "#e8f6ef", color: "#1b7f4b" }}>{t(flash)}</div>}
      {error && <div className="alert alert-error">{t(error)}</div>}

      {open ? (
        <>
          <p><button type="button" className="link" onClick={() => setOpen(null)}>{t("← Về hàng đợi")}</button></p>
          <div className="card">
            <h2>{open.student} — {open.title}</h2>
            <p className="muted">
              {open.is_self ? `${t("Bài tự luyện")} · ` : ""}
              {open.attempt_no ? `${t("Lượt")} ${open.attempt_no} · ` : ""}
              {open.words}{" " + t("từ")}
              {open.words < 40 && <span className="wrong">{" " + t("· dưới 40 từ")}</span>}
              {open.submitted_at ? ` · ${t("Nộp lúc:")} ${open.submitted_at}` : ""}
              {open.deadline ? ` · ${t("Hạn:")} ${open.deadline}` : ""}
              {open.late_days ? <span className="wrong"> · {t("trễ {1} ngày", open.late_days)}</span> : null}
            </p>
            {open.prompt && (
              <details open style={{ marginBottom: ".6rem" }}>
                <summary><strong>{t("Đề bài gốc")}</strong></summary>
                <p style={{ whiteSpace: "pre-wrap" }}>{open.prompt}</p>
              </details>
            )}
            <blockquote className="essay-view" style={{ whiteSpace: "pre-wrap" }}>{open.text}</blockquote>
            {open.previous_feedback && (
              <p className="explain">{t("Nhận xét lượt trước:")} {open.previous_feedback}</p>
            )}
          </div>
          <form className="card form" onSubmit={grade}>
            <h2>{t("Chấm theo 4 tiêu chí (0 – 2,5 mỗi tiêu chí)")}</h2>
            {open.criteria.map((c) => (
              <label key={c}>
                {t(open.labels[c] ?? c)}
                <input
                  type="number"
                  min={0}
                  max={2.5}
                  step={0.25}
                  required
                  placeholder="0 – 2,5"
                  value={scores[c] ?? ""}
                  onChange={(e) => setScores((s) => ({ ...s, [c]: e.target.value }))}
                />
              </label>
            ))}
            <p className="muted">
              {rawTotal !== null ? (
                <>
                  {t("Tổng điểm 4 tiêu chí:")} <b>{rawTotal.toFixed(1)}/10</b>
                  {open.late_days ? (
                    <> · {t("Sau phạt trễ {1} ngày:", open.late_days)} <b>{previewFinal}/10</b></>
                  ) : null}
                </>
              ) : t("Nhập đủ 4 tiêu chí để xem tổng điểm (0 là điểm hợp lệ).")}
            </p>
            <label>
              {t("Nhận xét (bắt buộc nếu tổng dưới 5,0)")}
              <textarea rows={4} value={comment} onChange={(e) => setComment(e.target.value)} />
            </label>
            <button type="submit" className="btn" disabled={busy || !allEntered}>
              {busy ? t("Đang lưu…") : t("Trả bài cho học sinh")}
            </button>
          </form>
        </>
      ) : (
        <>
          <div className="card form">
            <label>{t("Tìm học sinh")}
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("Tên hoặc email")} />
            </label>
          </div>
          {!rows && <p className="muted">{t("Đang tải hàng đợi…")}</p>}
          {rows && rows.length === 0 && <div className="card"><p>{t("Không có bài viết nào đang chờ chấm.")}</p></div>}
          {rows && rows.length > 0 && (
            <table className="table">
              <thead>
                <tr><th>{t("Học sinh")}</th><th>{t("Bài")}</th><th>{t("Số từ")}</th><th>{t("Đã chờ")}</th><th></th></tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td>{r.student}</td>
                    <td>{r.title}{r.is_self ? <span className="muted"> ({t("tự luyện")})</span> : null}</td>
                    <td>{r.words}</td>
                    <td>{r.wait_hours !== undefined ? t("{1} giờ", r.wait_hours) : "—"}</td>
                    <td><button type="button" className="link" onClick={() => openSubmission(r.id)}>{t("Chấm →")}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </>
  );
}
