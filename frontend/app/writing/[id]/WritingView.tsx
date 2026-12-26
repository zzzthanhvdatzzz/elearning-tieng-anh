"use client";

import { useLanguage } from "@/lib/language";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { assignmentDeadline } from "@/lib/assignments";

type State = {
  lesson: { id: number; title: string };
  title?: string;
  is_self?: boolean;
  policy?: string;
  deadline?: string | null;
  prompt: string;
  min_words: number;
  hard_min_words?: number;
  assignment_id: number | null;
  student_id: number;
  attempts_left: number;
  max_attempts: number;
  last: { id: number; text: string; status: string; score: number | null; attempt_no?: number; late_days?: number; submitted_at?: string | null } | null;
};
type Result = {
  submission: {
    id: number; text: string; status: string; score: number | null;
    raw_score?: number | null; late_days?: number; attempt_no: number; submitted_at?: string | null;
  } | null;
  rubric: Record<string, number>;
  feedback: string;
  labels: Record<string, string>;
  attempts_left: number;
};

const draftKeyFor = (state: State, lessonId: string) =>
  `draft-writing:${state.student_id}:${state.assignment_id ?? `self:${lessonId}`}`;

export default function WritingView({ lessonId, assignmentId }: { lessonId: string; assignmentId?: string }) {
  const { t, locale } = useLanguage();
  const router = useRouter();
  const [state, setState] = useState<State | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [savedAt, setSavedAt] = useState("");
  const [draftFailed, setDraftFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const textRef = useRef("");
  const stateRef = useRef<State | null>(null);
  const requestIdRef = useRef("");

  textRef.current = text;
  stateRef.current = state;

  const persistDraft = useCallback(() => {
    const s = stateRef.current;
    if (!s) return;
    try {
      localStorage.setItem(draftKeyFor(s, lessonId), textRef.current);
      setDraftFailed(false);
      setSavedAt(new Date().toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
    } catch {
      setDraftFailed(true);
    }
  }, [lessonId, locale]);

  useEffect(() => {
    requestIdRef.current = crypto.randomUUID();
    const query = assignmentId ? `?assignment_id=${encodeURIComponent(assignmentId)}` : "";
    api<State>(`/api/writing/${lessonId}${query}`)
      .then((s) => {
        setState(s);
        let saved: string | null = null;
        try {
          saved = localStorage.getItem(draftKeyFor(s, lessonId));
        } catch {
          setDraftFailed(true);
        }
        const initial = saved ?? (s.last && s.last.status !== "graded" ? s.last.text : "");
        setText(initial);
        textRef.current = initial;
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải đề");
      });
  }, [lessonId, assignmentId, router]);

  // AC8.1: lưu định kỳ mỗi 10 giây KỂ CẢ KHI ĐANG GÕ LIÊN TỤC (không đặt text vào dependency array),
  // đồng thời lưu ngay khi rời trang hoặc ẩn tab.
  useEffect(() => {
    if (!state || busy || result) return;
    const id = setInterval(() => {
      if (textRef.current.length > 0) persistDraft();
    }, 10000);
    const onLeave = () => {
      if (textRef.current.length > 0) persistDraft();
    };
    const onVisibility = () => {
      if (document.hidden && textRef.current.length > 0) persistDraft();
    };
    window.addEventListener("pagehide", onLeave);
    window.addEventListener("beforeunload", onLeave);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      clearInterval(id);
      window.removeEventListener("pagehide", onLeave);
      window.removeEventListener("beforeunload", onLeave);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [state, busy, result, persistDraft]);

  const words = text.trim() ? text.trim().split(/\s+/).length : 0;
  const hardMin = state?.hard_min_words ?? 20;

  async function submit() {
    if (!state || busy) return;
    setBusy(true);
    setError("");
    try {
      const targetId = assignmentId ?? (state.assignment_id ? String(state.assignment_id) : "");
      const query = targetId ? `?assignment_id=${encodeURIComponent(targetId)}` : "";
      const submitted = await api<{ assignment_id: number }>(`/api/writing/${lessonId}/submit${query}`, {
        method: "POST",
        body: JSON.stringify({ text, request_id: requestIdRef.current }),
      });
      try { localStorage.removeItem(draftKeyFor(state, lessonId)); } catch { /* ignore */ }
      requestIdRef.current = crypto.randomUUID();
      const resQuery = `?assignment_id=${submitted.assignment_id}`;
      const res = await api<Result>(`/api/writing/${lessonId}/result${resQuery}`);
      setResult(res);
    } catch (err) {
      persistDraft();
      setError(err instanceof ApiError ? err.message : "Nộp bài thất bại. Bản nháp đã được giữ lại để em gửi lại an toàn.");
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
        <p className="muted">
          <Link href={state.is_self ? `/lesson/${lessonId}` : "/assignments"}>
            {state.is_self ? t("← Về bài học") : t("← Về bài được giao")}
          </Link>
        </p>
        <h1>{t("Bài viết của tôi")}</h1>
        <div className="card">
          <p className="muted">
            {t("Biên nhận:")} #{s.id} · {t("Lượt")} {s.attempt_no}
            {s.submitted_at ? ` · ${t("Nhận lúc:")} ${assignmentDeadline(s.submitted_at, locale)}` : ""}
            {s.late_days ? ` · ${t("Trễ {1} ngày", s.late_days)}` : ""}
          </p>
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
          <div className="card">
            <p><strong>{t("Đã nộp thành công. Đang chờ giáo viên chấm.")}</strong></p>
          </div>
        )}
      </>
    );
  }

  return (
    <>
      <p className="muted">
        <Link href={state.is_self ? `/lesson/${lessonId}` : "/assignments"}>
          {state.is_self ? t("← Về bài học") : t("← Về bài được giao")}
        </Link>
      </p>
      <h1>{state.title || `${t("Luyện viết:")} ${state.lesson.title}`}</h1>
      <p className="muted">
        {state.is_self ? t("Chế độ tự luyện (không tính vào điểm bài giao)") : t("Bài được giao")}
        {" · "}
        {t("Lượt còn")} {state.attempts_left}/{state.max_attempts}
        {state.deadline ? ` · ${t("Hạn:")} ${assignmentDeadline(state.deadline, locale)}` : ""}
        {!state.is_self && ` · ${state.policy === "latest" ? t("Lấy điểm lượt cuối") : t("Lấy điểm cao nhất")}`}
      </p>
      {error && <div className="alert alert-error">{t(error)}</div>}
      {draftFailed && <div className="alert alert-error" role="alert">{t("Trình duyệt không cho phép lưu nháp tự động trên máy này.")}</div>}

      <div className="card">
        <h2>{t("Đề bài")}</h2>
        <p style={{ whiteSpace: "pre-wrap" }}>{state.prompt}</p>
        <p className="muted">
          {t("Viết khoảng {1} từ. Có thể nộp từ {2} từ. Nháp tự lưu mỗi 10 giây và khi rời trang.", state.min_words, hardMin)}
        </p>
      </div>

      <div className="card form">
        <textarea rows={12} value={text} onChange={(e) => setText(e.target.value)}
                  placeholder="Write your paragraph here..." />
        <p className="muted">
          {t("Số từ:") + " "}<b>{words}</b>
          {words < hardMin && <span className="wrong">{" " + t("(cần tối thiểu {1} từ để nộp)", hardMin)}</span>}
          {words >= hardMin && words < state.min_words && (
            <span className="muted">{" " + t("(khuyến nghị viết khoảng {1} từ)", state.min_words)}</span>
          )}
          {savedAt && <span> · {t("Đã lưu nháp lúc {1}", savedAt)}</span>}
        </p>
        <div style={{ display: "flex", gap: ".6rem", flexWrap: "wrap" }}>
          <button type="button" className="btn ghost" onClick={persistDraft} disabled={busy || !text}>
            {t("Lưu nháp ngay")}
          </button>
          <button type="button" className="btn" onClick={submit} disabled={busy || state.attempts_left <= 0 || words < hardMin}>
            {busy ? t("Đang nộp…") : t("Nộp bài")}
          </button>
        </div>
      </div>
    </>
  );
}
