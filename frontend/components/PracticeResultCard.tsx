"use client";

import { useLanguage } from "@/lib/language";
import { assignmentDeadline } from "@/lib/assignments";

export type PracticeResult = {
  submission_id?: number;
  attempt_no?: number;
  attempts_used?: number;
  submitted_at?: string | null;
  raw_score?: number | null;
  late_days?: number;
  penalty_percent?: number;
  score: number | null;
  attempt_score?: number | null;
  official_score?: number | null;
  policy?: string;
  is_self?: boolean;
  answers_hidden?: boolean;
  correct: number;
  total: number;
  attempts_left: number;
  review: {
    question_id: number;
    prompt: string;
    options?: string[];
    chosen: string;
    correct_key: string;
    is_correct: boolean | null;
    explanation: string;
  }[];
};

function answerLabel(key: string, options?: string[]) {
  if (!key) return "—";
  const text = options?.[["A", "B", "C", "D"].indexOf(key)];
  return text ? `${key}. ${text}` : key;
}

export default function PracticeResultCard({ result }: { result: PracticeResult }) {
  const { t, locale } = useLanguage();
  const displayScore = result.attempt_score ?? result.score;
  const hasPenalty = Boolean(result.late_days && result.late_days > 0);
  const policyText = result.policy === "latest" ? t("Lấy điểm lượt cuối") : t("Lấy điểm cao nhất");

  return (
    <>
      <div className="card score-card">
        <p className="score">{displayScore ?? "—"}<span>/10</span></p>
        <p className="muted">
          {t("Đúng {1}/{2} câu · còn {3} lượt", result.correct, result.total, result.attempts_left)}
        </p>
        {hasPenalty && (
          <p className="wrong">
            {t("Điểm gốc {1}/10 · nộp trễ {2} ngày (trừ {3}%) → điểm tính sổ {4}/10.",
              result.raw_score ?? "—", result.late_days, result.penalty_percent ?? 0, displayScore ?? 0)}
          </p>
        )}
        {!result.is_self && result.official_score !== undefined && result.official_score !== null && (
          <p className="muted">
            {t("Điểm chính thức ({1}):", policyText)} <b>{result.official_score}/10</b>
          </p>
        )}
        {result.submission_id && (
          <p className="muted">
            {t("Biên nhận:")} #{result.submission_id}
            {result.attempt_no ? ` · ${t("Lượt")} ${result.attempt_no}` : ""}
            {result.submitted_at ? ` · ${assignmentDeadline(result.submitted_at, locale)}` : ""}
          </p>
        )}
      </div>
      <div className="card">
        <h2>{t("Xem lại từng câu")}</h2>
        {result.answers_hidden && (
          <p className="muted">{t("Giáo viên đang ẩn đáp án cho đến khi hết lượt làm bài.")}</p>
        )}
        {result.review.map((r, i) => (
          <div key={r.question_id} className={`q review ${r.is_correct === null ? "" : r.is_correct ? "ok" : "bad"}`}>
            <p><b>{i + 1}.</b> {r.prompt}</p>
            <p className="muted">
              {t("Bạn chọn:") + " "}<b>{answerLabel(r.chosen, r.options)}</b>
              {!result.answers_hidden && (
                <>
                  {" " + t("· Đáp án đúng:") + " "}
                  <b className="done">{answerLabel(r.correct_key, r.options)}</b>{" "}
                  {r.is_correct ? <span className="done">{t("✓ đúng")}</span> : <span className="wrong">{t("✗ sai")}</span>}
                </>
              )}
            </p>
            {!result.answers_hidden && r.explanation && (
              <p className="explain">{t("Giải thích:") + " "}{r.explanation}</p>
            )}
          </div>
        ))}
      </div>
    </>
  );
}
