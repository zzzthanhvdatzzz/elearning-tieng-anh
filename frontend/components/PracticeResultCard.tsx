"use client";

import { Fragment } from "react";
import { useLanguage } from "@/lib/language";
import { assignmentDeadline } from "@/lib/assignments";

export type PracticeReviewItem = {
  question_id: number;
  qtype?: string;
  prompt: string;
  options?: string[];
  chosen: string;
  correct_key: string;
  is_correct: boolean | null;
  explanation: string;
};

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
  wrong_question_ids?: number[];
  review: PracticeReviewItem[];
};

export function renderUnderlined(text: string) {
  const parts = text.split(/(\[[A-Za-z]{1,4}\])/g);
  return parts.map((part, idx) =>
    /^\[[A-Za-z]{1,4}\]$/.test(part)
      ? <u key={idx} style={{ textUnderlineOffset: "3px", fontWeight: 700 }}>{part.slice(1, -1)}</u>
      : <Fragment key={idx}>{part}</Fragment>,
  );
}

function answerLabel(key: string, options?: string[], qtype?: string) {
  if (!key) return "—";
  if (qtype && qtype !== "mcq") return key;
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
          {result.answers_hidden
            ? t("Còn {1} lượt làm bài", result.attempts_left)
            : t("Đúng {1}/{2} câu · còn {3} lượt", result.correct, result.total, result.attempts_left)}
        </p>
        {result.answers_hidden && (
          <p className="muted">{t("Em có thể xem lại bài đã nộp sau khi dùng hết lượt làm bài.")}</p>
        )}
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
      {!result.answers_hidden && (
        <div className="card">
          <h2>{t("Xem lại từng câu")}</h2>
          {result.review.map((r, i) => (
            <div key={r.question_id} className={`q review ${r.is_correct === null ? "" : r.is_correct ? "ok" : "bad"}`}>
              <p><b>{i + 1}.</b> {renderUnderlined(r.prompt)}</p>
              <p className="muted">
                {t("Bạn chọn:") + " "}
                <b>{renderUnderlined(answerLabel(r.chosen, r.options, r.qtype))}</b>
                {" " + t("· Đáp án đúng:") + " "}
                <b className="done">{renderUnderlined(answerLabel(r.correct_key, r.options, r.qtype))}</b>{" "}
                {r.is_correct ? <span className="done">{t("✓ đúng")}</span> : <span className="wrong">{t("✗ sai")}</span>}
              </p>
              {r.explanation && (
                <p className="explain">{t("Giải thích:") + " "}{r.explanation}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </>
  );
}
