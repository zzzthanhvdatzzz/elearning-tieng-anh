"use client";

import { useLanguage } from "@/lib/language";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, mediaUrl } from "@/lib/api";

type Question = { id: number; prompt: string; options: string[]; skill: string };
type Group = { key: string; label: string; questions: Question[] };
type PlacementResult = {
  submission?: {
    id?: number;
    status: string;
    attempt_no?: number;
    auto_score: number | null;
    teacher_score: number | null;
    final_score: number | null;
    cefr_proposed: string | null;
    essay?: string;
    submitted_at?: string;
  } | null;
  id?: number;
  status?: string;
  attempt_no?: number;
  auto_score?: number | null;
  teacher_score?: number | null;
  final_score?: number | null;
  cefr_proposed?: string | null;
  parts?: Record<string, number>;
  total_questions?: number;
  rubric?: Record<string, number>;
  labels?: Record<string, string>;
  feedback?: string;
};

type PlacementState = {
  submitted: boolean;
  reopened_reason?: string | null;
  klass?: { id: number; name: string; grade: number };
  audio_url?: string | null;
  reading?: string | null;
  groups?: Group[];
  result?: PlacementResult | null;
};

const LETTERS = ["A", "B", "C", "D"];
const SKILL_LABEL: Record<string, string> = {
  grammar: "Ngữ pháp",
  reading: "Đọc hiểu",
  listening: "Nghe",
};

function normalizeResult(res: PlacementResult | null | undefined) {
  if (!res) return null;
  const sub = res.submission ?? (res.status !== undefined ? {
    id: res.id,
    status: res.status,
    attempt_no: res.attempt_no,
    auto_score: res.auto_score ?? null,
    teacher_score: res.teacher_score ?? null,
    final_score: res.final_score ?? null,
    cefr_proposed: res.cefr_proposed ?? null,
  } : null);
  if (!sub) return null;
  return {
    submission: sub,
    parts: res.parts ?? {},
    total_questions: res.total_questions ?? 25,
    rubric: res.rubric ?? {},
    labels: res.labels ?? {},
    feedback: res.feedback ?? "",
  };
}

export default function PlacementPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [data, setData] = useState<PlacementState | null>(null);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [essay, setEssay] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api<PlacementState>("/api/placement")
      .then((d) => {
        setData(d);
        setError("");
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else if (err instanceof ApiError && err.status === 403) setError(err.message);
        else setError(err instanceof ApiError ? err.message : "Lỗi tải bài kiểm tra đầu vào");
      });
  }, [router]);

  useEffect(() => { load(); }, [load]);

  const totalQuestions = useMemo(
    () => (data?.groups ?? []).reduce((sum, g) => sum + g.questions.length, 0),
    [data]
  );
  const answered = Object.keys(answers).length;
  const words = essay.trim() ? essay.trim().split(/\s+/).length : 0;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api<{ ok: boolean; submission_id: number; result?: PlacementResult }>("/api/placement/submit", {
        method: "POST",
        body: JSON.stringify({ answers, essay }),
      });
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Nộp bài thất bại");
    } finally {
      setBusy(false);
    }
  }

  if (error && !data) return <div className="alert alert-error">{t(error)}</div>;
  if (!data) return <p className="muted">{t("Đang tải bài kiểm tra đầu vào…")}</p>;

  const norm = data.submitted ? normalizeResult(data.result) : null;
  if (data.submitted && norm) {
    const s = norm.submission;
    return (
      <>
        <p className="muted"><Link href="/dashboard">{t("← Về tổng quan")}</Link></p>
        <h1>{t("Kết quả kiểm tra đầu vào")}</h1>
        <div className="card">
          {s.attempt_no && <p className="muted">{t("Lượt làm bài: #")}{s.attempt_no}</p>}
          <p>
            <strong>{t("Điểm trắc nghiệm:")}</strong> {s.auto_score ?? "—"} / 10{" "}
            <span className="muted">({norm.total_questions}{" " + t("câu)")}</span>
          </p>

          {Object.keys(norm.parts).length > 0 && (
            <ul className="parts">
              {Object.entries(norm.parts).map(([skill, score]) => (
                <li key={skill}>
                  {t(SKILL_LABEL[skill] ?? skill)}: <strong>{score}</strong> / 10
                </li>
              ))}
            </ul>
          )}

          {s.status === "graded" ? (
            <>
              <p><strong>{t("Điểm bài viết:")}</strong> {s.teacher_score ?? "—"} / 10</p>
              <p><strong>{t("Điểm tổng hợp:")}</strong> {s.final_score ?? "—"} / 10</p>
              <p>
                <strong>{t("Trình độ CEFR đã xác nhận:")}</strong>{" "}
                <span className="badge">{s.cefr_proposed ?? "—"}</span>
              </p>
              {Object.keys(norm.rubric).length > 0 && (
                <table className="table" style={{ marginTop: "1rem" }}>
                  <thead><tr><th>{t("Tiêu chí viết")}</th><th>{t("Điểm (0–2,5)")}</th></tr></thead>
                  <tbody>
                    {Object.entries(norm.rubric).map(([k, v]) => (
                      <tr key={k}><td>{t(norm.labels[k] ?? k)}</td><td>{v}</td></tr>
                    ))}
                  </tbody>
                </table>
              )}
              {norm.feedback && <p className="explain">{t("Nhận xét của giáo viên:") + " "}{norm.feedback}</p>}
            </>
          ) : (
            <>
              <p><strong>{t("Bài viết:")}</strong>{" " + t("đang chờ giáo viên chấm.")}</p>
              <p className="muted">{t("Chưa có điểm bài viết thì hệ thống chưa xếp trình độ cuối cùng. Bạn sẽ nhận thông báo khi giáo viên chấm xong.")}</p>
            </>
          )}
        </div>
        <p style={{ display: "flex", gap: ".75rem", flexWrap: "wrap" }}>
          <Link className="btn" href="/units">{t("Vào lộ trình học →")}</Link>
          <Link className="btn" href="/dashboard">{t("Về tổng quan")}</Link>
        </p>
      </>
    );
  }

  return (
    <>
      <h1>{t("Kiểm tra đầu vào")}</h1>
      <p className="muted">
        {data.klass ? t("Lớp {1} (Khối {2}) · ", data.klass.name, data.klass.grade) : ""}
        {totalQuestions}{" " + t("câu trắc nghiệm + 1 bài viết khoảng 80 từ. Đã chọn") + " "}{answered}/{totalQuestions}{" " + t("câu.")}</p>

      {data.reopened_reason && (
        <div className="card" style={{ borderLeft: "4px solid var(--amber)" }}>
          <strong>{t("Lượt kiểm tra đầu vào đã được giáo viên mở lại")}</strong>
          <p className="muted">{t("Lý do:") + " "}{data.reopened_reason}</p>
        </div>
      )}

      {error && <div className="alert alert-error">{t(error)}</div>}

      <form onSubmit={submit} className="exam">
        {(data.groups ?? []).map((g) => (
          <section className="card" key={g.key}>
            <h2>{t(g.label)}</h2>
            {g.key === "reading" && data.reading && (
              <p lang="en" style={{ whiteSpace: "pre-line" }}>{data.reading}</p>
            )}
            {g.key === "listening" && data.audio_url && (
              <div style={{ margin: ".5rem 0 1rem" }}>
                <audio controls preload="none" src={mediaUrl(data.audio_url)} style={{ width: "100%" }}>{t("Trình duyệt không hỗ trợ phát audio.")}</audio>
              </div>
            )}
            {g.questions.map((q, qi) => (
              <fieldset className="q" key={q.id}>
                <legend><span className="qno">{qi + 1}.</span> {q.prompt}</legend>
                {q.options.map((opt, oi) => (
                  <label className="opt" key={oi}>
                    <input
                      type="radio"
                      name={`q_${q.id}`}
                      value={LETTERS[oi]}
                      checked={answers[q.id] === LETTERS[oi]}
                      onChange={() => setAnswers((a) => ({ ...a, [q.id]: LETTERS[oi] }))}
                    />
                    <span><b>{LETTERS[oi]}.</b> {opt}</span>
                  </label>
                ))}
              </fieldset>
            ))}
          </section>
        ))}

        <section className="card form">
          <h2>{t("Phần 4 — Bài viết (khoảng 80 từ)")}</h2>
          <p lang="en">Write about where you live or what you do in your free time. What are you proud of, and what would you like to improve?</p>
          <textarea
            rows={8}
            value={essay}
            onChange={(e) => setEssay(e.target.value)}
            placeholder="Write your paragraph here..."
          />
          <p className="muted">{t("Số từ:") + " "}<b>{words}</b> / 80
            {words < 40 && (
              <span className="wrong">{" " + t("· dưới 40 từ (nên viết thêm để giáo viên đánh giá chính xác)")}</span>
            )}
          </p>
        </section>

        <button type="submit" className="btn" disabled={busy || answered < totalQuestions}>
          {busy
            ? t("Đang nộp…")
            : answered < totalQuestions
              ? t("Còn {1} câu trắc nghiệm chưa chọn", totalQuestions - answered)
              : t("Nộp bài kiểm tra đầu vào")}
        </button>
      </form>
    </>
  );
}
