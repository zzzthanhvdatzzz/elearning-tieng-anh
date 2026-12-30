"use client";

import { pauseOnExit } from "@/components/pauseOnExit";
import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { API, api, ApiError } from "@/lib/api";

type Detail = {
  id: number; status: string; attempt_no: number; student: string; lesson: string;
  audio: string | null; audio_name: string | null; score: number | null; late_days: number;
  deadline: string | null; criteria: string[]; labels: Record<string, string>;
  rubric: Record<string, number>; feedback: string;
};

export default function GradeView({ submissionId }: { submissionId: string }) {
  const { t } = useLanguage();
  const router = useRouter();
  const [d, setD] = useState<Detail | null>(null);
  const [scores, setScores] = useState<Record<string, string>>({});
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [flash, setFlash] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  function load() {
    api<Detail>(`/api/teacher/speaking/${submissionId}`)
      .then((data) => {
        setD(data);
        setScores(Object.fromEntries(data.criteria.map((c) => [c, String(data.rubric[c] ?? "")])));
        setComment(data.feedback ?? "");
      })
      .catch((e) => {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) router.replace("/login");
        else setError("Không tải được bài nói này");
      });
  }
  useEffect(load, [submissionId]); // eslint-disable-line react-hooks/exhaustive-deps

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!d) return;
    if (!d.audio) {
      setError("Không thể chấm vì bản ghi âm đã bị xoá hoặc không tồn tại.");
      return;
    }
    const parsed: Record<string, number> = {};
    for (const c of d.criteria) {
      const raw = (scores[c] ?? "").trim();
      const val = raw === "" ? NaN : Number(raw);
      if (!Number.isFinite(val) || val < 0 || val > 2.5) {
        setError("Cần nhập điểm hợp lệ (0–2,5) cho đủ bốn tiêu chí.");
        return;
      }
      parsed[c] = val;
    }
    setError(""); setFlash(""); setBusy(true);
    try {
      const r = await api<{ final_score: number }>(`/api/teacher/speaking/${submissionId}/grade`, {
        method: "POST", body: JSON.stringify({ ...parsed, comment }),
      });
      setFlash(t("Đã chấm: {1}/10", r.final_score));
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Chấm thất bại");
    } finally {
      setBusy(false);
    }
  }

  async function reopen() {
    setError(""); setFlash(""); setBusy(true);
    try {
      await api(`/api/teacher/submissions/${submissionId}/reopen`, {
        method: "POST", body: JSON.stringify({ reason }),
      });
      setFlash("Đã mở lại bài. Chấm lại bên dưới.");
      setReason("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không mở lại được");
    } finally {
      setBusy(false);
    }
  }

  if (error && !d) return <div className="alert alert-error">{t(error)}</div>;
  if (!d) return <p className="muted">{t("Đang tải…")}</p>;

  const graded = d.status === "graded";

  return (
    <>
      <p className="muted"><Link href="/teacher/speaking">{t("← Hàng đợi bài nói")}</Link></p>
      <h1>{d.student}</h1>
      <p className="muted">{d.lesson}{" " + t("· lượt") + " "}{d.attempt_no}
        {d.deadline ? t(" · hạn {1}", d.deadline) : ""}{d.late_days ? t(" · nộp trễ {1} ngày", d.late_days) : ""}</p>

      {flash && <div className="alert alert-ok">{t(flash)}</div>}
      {error && <div className="alert alert-error">{t(error)}</div>}

      <div className="card">
        <h2>{t("Nghe bài nói")}</h2>
        {d.audio ? (
          <>
            <audio ref={pauseOnExit} controls preload="none" src={`${API}${d.audio}`} style={{ width: "100%" }}>{t("Trình duyệt không phát được tệp này.")}</audio>
            <p className="muted">{t("Tệp:") + " "}{d.audio_name}{" " + t("· chỉ bạn và chính học sinh nghe được.")}</p>
          </>
        ) : (
          <p className="muted">{t("Bài này không có tệp ghi âm.")}</p>
        )}
      </div>

      {graded ? (
        <div className="card">
          <h2>{t("Bài đã chấm —") + " "}{d.score}/10</h2>
          <p className="muted">{t("Muốn sửa điểm phải mở lại và ghi lý do (lưu vào nhật ký).")}</p>
          <label className="muted" style={{ display: "block", marginBottom: ".5rem" }}>
            <input value={reason} onChange={(e) => setReason(e.target.value)}
                   placeholder={t("Lý do mở lại (ít nhất 10 ký tự)")}
                   style={{ width: "100%", marginTop: ".3rem", padding: ".6rem" }} />
          </label>
          <button className="btn ghost" onClick={reopen} disabled={busy || reason.trim().length < 10}>{t("Mở lại để chấm lại")}</button>
        </div>
      ) : !d.audio ? (
        <div className="card">
          <p className="alert alert-error">{t("Không thể chấm bài này vì bản ghi âm đã bị xoá hoặc không truy cập được.")}</p>
        </div>
      ) : (
        <form className="card form" onSubmit={submit}>
          <h2>{t("Chấm 4 tiêu chí (0 – 2,5 mỗi tiêu chí)")}</h2>
          {d.criteria.map((c) => (
            <label key={c}>{t(d.labels[c] ?? c)}
              <input type="number" step="0.25" min="0" max="2.5" required placeholder="0 – 2,5"
                     value={scores[c] ?? ""}
                     onChange={(e) => setScores((s) => ({ ...s, [c]: e.target.value }))} />
            </label>
          ))}
          <label>{t("Nhận xét cho học sinh (bắt buộc nếu điểm dưới 5)")}<textarea rows={4} value={comment} onChange={(e) => setComment(e.target.value)} />
          </label>
          <button type="submit" disabled={busy || d.criteria.some((c) => (scores[c] ?? "").trim() === "")}>{busy ? t("Đang lưu…") : t("Lưu điểm")}</button>
        </form>
      )}
    </>
  );
}
