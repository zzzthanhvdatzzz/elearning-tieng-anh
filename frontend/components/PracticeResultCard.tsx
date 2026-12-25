"use client";

import { useLanguage } from "@/lib/language";

export type PracticeResult = {
  score: number | null;
  correct: number;
  total: number;
  attempts_left: number;
  review: {
    question_id: number;
    prompt: string;
    options?: string[];
    chosen: string;
    correct_key: string;
    is_correct: boolean;
    explanation: string;
  }[];
};

function answerLabel(key: string, options?: string[]) {
  if (!key) return "—";
  const text = options?.[["A", "B", "C", "D"].indexOf(key)];
  return text ? `${key}. ${text}` : key;
}

export default function PracticeResultCard({ result }: { result: PracticeResult }) {
  const { t } = useLanguage();

  return (
    <>
      <div className="card score-card">
        <p className="score">{result.score ?? "—"}<span>/10</span></p>
        <p className="muted">
          {t("Đúng {1}/{2} câu · còn {3} lượt", result.correct, result.total, result.attempts_left)}
        </p>
      </div>
      <div className="card">
        <h2>{t("Xem lại từng câu")}</h2>
        {result.review.map((r, i) => (
          <div key={r.question_id} className={`q review ${r.is_correct ? "ok" : "bad"}`}>
            <p><b>{i + 1}.</b> {r.prompt}</p>
            <p className="muted">
              {t("Bạn chọn:") + " "}<b>{answerLabel(r.chosen, r.options)}</b>{" " + t("· Đáp án đúng:") + " "}
              <b className="done">{answerLabel(r.correct_key, r.options)}</b>
              {r.is_correct ? <span className="done">{t("✓ đúng")}</span> : <span className="wrong">{t("✗ sai")}</span>}
            </p>
            {r.explanation && <p className="explain">{t("Giải thích:") + " "}{r.explanation}</p>}
          </div>
        ))}
      </div>
    </>
  );
}
