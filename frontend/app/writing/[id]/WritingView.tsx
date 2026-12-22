"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type State = {
  lesson: { id: number; title: string }; prompt: string; min_words: number;
  assignment_id: number; student_id: number;
  attempts_left: number; max_attempts: number;
  last: { id: number; text: string; status: string; score: number | null } | null;
};
type Result = {
  submission: { id: number; text: string; status: string; score: number | null; attempt_no: number } | null;
  rubric: Record<string, number>; feedback: string; labels: Record<string, string>;
  attempts_left: number;
};

const draftKeyFor = (state: State) => `draft-writing:${state.student_id}:${state.assignment_id}`;

export default function WritingView({ lessonId, assignmentId }: { lessonId: string; assignmentId?: string }) {
  const { t } = useLanguage();
  const router = useRouter();
  const [state, setState] = useState<State | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const query = assignmentId ? `?assignment_id=${encodeURIComponent(assignmentId)}` : "";
    api<State>(`/api/writing/${lessonId}${query}`)
      .then((s) => {
        setState(s);
        let saved = null;
        try { saved = localStorage.getItem(draftKeyFor(s)); } catch { /* Storage may be unavailable. */ }
        setText(saved ?? (s.last && s.last.status !== "graded" ? s.last.text : ""));
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải đề");
      });
  }, [lessonId, assignmentId, router]);

  // AC8.1: tự lưu nháp mỗi 10 giây
  useEffect(() => {
    if (!state || busy || result) return;
    const id = setInterval(() => {
      try { localStorage.setItem(draftKeyFor(state), text); } catch { /* Storage may be unavailable. */ }
    }, 10000);
    return () => clearInterval(id);
  }, [state, text, busy, result]);

  const words = text.trim() ? text.trim().split(/\s+/).length : 0;

  async function submit() {
    if (!state) return;
    setBusy(true);
    setError("");
    try {
      const query = `?assignment_id=${state.assignment_id}`;
      await api(`/api/writing/${lessonId}/submit${query}`, { method: "POST", body: JSON.stringify({ text }) });
      try { localStorage.removeItem(draftKeyFor(state)); } catch { /* Storage may be unavailable. */ }
      const res = await api<Result>(`/api/writing/${lessonId}/result${query}`);
      setResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Nộp bài thất bại");
    } finally {
      setBusy(false);
    }
  }

  if (error && !state) return <div className="alert alert-error">{t(error)}</div>;
  if (!state) return <p className="muted">{t("Đang tải…")}</p>;

  if (result?.submission) {
    const s = result.submission;
    return (
      <>
        <p className="muted"><Link href={`/lesson/${lessonId}`}>{t("← Về bài học")}</Link></p>
        <h1>{t("Bài viết của tôi")}</h1>
        <div className="card">
          <p className="muted">{t("Lượt") + " "}{s.attempt_no}</p>
          <blockquote className="essay-view" style={{ whiteSpace: "pre-wrap" }}>{s.text}</blockquote>
        </div>
        {s.score !== null ? (
          <>
            <div className="card score-card">
              <p className="score">{s.score}<span>/10</span></p>
              <p className="muted">{t("Điểm do giáo viên chấm theo 4 tiêu chí")}</p>
            </div>
            <div className="card">
              <h2>{t("Nhận xét của giáo viên")}</h2>
              <table className="table">
                <thead><tr><th>{t("Tiêu chí")}</th><th>{t("Điểm (0–2,5)")}</th></tr></thead>
                <tbody>
                  {Object.entries(result.rubric).map(([c, v]) => (
                    <tr key={c}><td>{t(result.labels[c] ?? c)}</td><td>{v}</td></tr>
                  ))}
                </tbody>
              </table>
              {result.feedback && <p className="explain">{result.feedback}</p>}
            </div>
          </>
        ) : (
          <div className="card"><p><strong>{t("Đang chờ giáo viên chấm.")}</strong></p></div>
        )}
      </>
    );
  }

  return (
    <>
      <p className="muted"><Link href={`/lesson/${lessonId}`}>{t("← Về bài học")}</Link></p>
      <h1>{t("Luyện viết:") + " "}{state.lesson.title}</h1>
      <p className="muted">{t("Lượt còn") + " "}{state.attempts_left}/{state.max_attempts}</p>
      {error && <div className="alert alert-error">{t(error)}</div>}

      <div className="card">
        <h2>{t("Đề bài")}</h2>
        <p>{state.prompt}</p>
        <p className="muted">{t("Tối thiểu") + " "}{state.min_words}{" " + t("từ. Nháp tự lưu trên máy này mỗi 10 giây.")}</p>
      </div>

      <div className="card form">
        <textarea rows={12} value={text} onChange={(e) => setText(e.target.value)}
                  placeholder="Write your paragraph here..." />
        <p className="muted">{t("Số từ:") + " "}{words}
          {words < state.min_words && <span className="wrong">{" " + t("(dưới") + " "}{state.min_words}{" " + t("từ, giáo viên sẽ nhắc)")}</span>}
        </p>
        <button type="button" className="btn" onClick={submit} disabled={busy || state.attempts_left <= 0 || words < 20}>
          {busy ? t("Đang nộp…") : t("Nộp bài")}
        </button>
      </div>
    </>
  );
}
