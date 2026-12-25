"use client";

import { useLanguage } from "@/lib/language";
import PracticeResultCard, { type PracticeResult } from "@/components/PracticeResultCard";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, mediaUrl } from "@/lib/api";

type Question = { id: number; prompt: string; options: string[] };
type Exam = {
  lesson: { id: number; title: string };
  materials?: {
    audio_url: string | null;
    listening_questions: number[];
    reading: string | null;
    reading_questions: number[];
  };
  assignment_id: number;
  attempts_left: number; max_attempts: number; questions: Question[];
};
const LETTERS = ["A", "B", "C", "D"];

export default function PracticeView({ lessonId, assignmentId }: { lessonId: string; assignmentId?: string }) {
  const { t } = useLanguage();
  const router = useRouter();
  const [exam, setExam] = useState<Exam | null>(null);
  const [result, setResult] = useState<PracticeResult | null>(null);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const query = assignmentId ? `?assignment_id=${encodeURIComponent(assignmentId)}` : "";
    api<Exam>(`/api/practice/${lessonId}${query}`)
      .then(setExam)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải đề");
      });
  }, [lessonId, assignmentId, router]);

  async function submit() {
    if (!exam) return;
    setBusy(true);
    setError("");
    try {
      const res = await api<PracticeResult>(`/api/practice/${lessonId}/submit?assignment_id=${exam.assignment_id}`, {
        method: "POST",
        body: JSON.stringify({ answers }),
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Nộp bài thất bại");
    } finally {
      setBusy(false);
    }
  }

  if (error && !exam) return <div className="alert alert-error">{t(error)}</div>;
  if (!exam) return <p className="muted">{t("Đang tải đề…")}</p>;

  if (result) {
    return (
      <>
        <p className="muted"><Link href={`/lesson/${lessonId}`}>{t("← Về bài học")}</Link></p>
        <h1>{t("Kết quả luyện tập")}</h1>
        <PracticeResultCard result={result} />
        {result.attempts_left > 0 && (
          <p>
            <button type="button" className="btn" onClick={() => {
              setExam({ ...exam, attempts_left: result.attempts_left });
              setResult(null);
              setAnswers({});
            }}>
              {t("Làm lại (còn {1} lượt)", result.attempts_left)}
            </button>
          </p>
        )}
      </>
    );
  }

  const answered = Object.keys(answers).length;
  const materials = exam.materials;

  return (
    <>
      <p className="muted"><Link href={`/lesson/${lessonId}`}>{t("← Về bài học")}</Link></p>
      <h1>{t("Luyện tập:") + " "}{exam.lesson.title}</h1>
      <p className="muted">
        {t("{1} câu · đã chọn {2}/{1} · còn {3} lượt", exam.questions.length, answered, exam.attempts_left)}
      </p>
      {error && <div className="alert alert-error">{t(error)}</div>}

      {materials?.audio_url && (
        <section className="card" aria-labelledby="practice-listening">
          <h2 id="practice-listening">{t("Phần nghe")}</h2>
          <p className="muted">{t("Nghe đoạn âm thanh này để trả lời câu {1}.", materials.listening_questions.join(", "))}</p>
          <audio controls preload="none" src={mediaUrl(materials.audio_url)} aria-labelledby="practice-listening" />
        </section>
      )}
      {materials?.reading && (
        <section className="card" aria-labelledby="practice-reading">
          <h2 id="practice-reading">{t("Bài đọc")}</h2>
          <p className="muted">{t("Đọc đoạn văn này để trả lời câu {1}.", materials.reading_questions.join(", "))}</p>
          <p lang="en" style={{ whiteSpace: "pre-line" }}>{materials.reading}</p>
        </section>
      )}

      {exam.questions.map((q, i) => (
        <fieldset className="q card" key={q.id}>
          <legend><b>{i + 1}.</b> {q.prompt}</legend>
          {q.options.map((opt, oi) => (
            <label className="opt" key={oi}>
              <input
                type="radio"
                name={`q_${q.id}`}
                value={LETTERS[oi]}
                checked={answers[q.id] === LETTERS[oi]}
                onChange={() => setAnswers((a) => ({ ...a, [q.id]: LETTERS[oi] }))}
              />{" "}
              <b>{LETTERS[oi]}.</b> {opt}
            </label>
          ))}
        </fieldset>
      ))}

      <button type="button" className="btn" onClick={submit}
              disabled={busy || exam.attempts_left <= 0 || answered < exam.questions.length}>
        {busy ? t("Đang chấm…") : answered < exam.questions.length
          ? t("Còn {1} câu chưa chọn", exam.questions.length - answered)
          : t("Nộp bài")}
      </button>
    </>
  );
}
