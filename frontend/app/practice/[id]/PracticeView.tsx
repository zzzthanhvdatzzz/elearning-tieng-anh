"use client";

import { pauseOnExit } from "@/components/pauseOnExit";
import { useLanguage } from "@/lib/language";
import PracticeResultCard, { renderUnderlined, type PracticeResult } from "@/components/PracticeResultCard";
import { assignmentDeadline } from "@/lib/assignments";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, mediaUrl } from "@/lib/api";

type Question = {
  id: number;
  qtype?: string;
  skill?: string;
  prompt: string;
  options: string[];
  matching?: { left: string[]; right: string[] };
};

type AnswerValue = string | Record<string, string>;

type Exam = {
  lesson: { id: number | null; title: string; code?: string; is_unit_test?: boolean };
  title?: string;
  is_self?: boolean;
  policy?: string;
  deadline?: string | null;
  hide_answers?: boolean;
  materials?: {
    audio_url: string | null;
    listening_questions: number[];
    reading: string | null;
    reading_questions: number[];
  };
  assignment_id: number | null;
  attempts_left: number;
  max_attempts: number;
  questions: Question[];
};

type RetryCheckResult = {
  correct: number;
  total: number;
  score: number;
  answers_hidden: boolean;
  wrong_question_ids: number[];
  review: PracticeResult["review"];
};

const LETTERS = ["A", "B", "C", "D"];

function isQuestionAnswered(q: Question, val: AnswerValue | undefined): boolean {
  if (!val) return false;
  const qtype = q.qtype ?? "mcq";
  if (qtype === "matching") {
    if (typeof val !== "object") return false;
    const needed = q.matching?.left ?? [];
    return needed.length > 0 && needed.every((term) => Boolean(val[term]));
  }
  return typeof val === "string" && val.trim().length > 0;
}

export default function PracticeView({ lessonId, assignmentId }: { lessonId?: string; assignmentId?: string }) {
  const { t, locale } = useLanguage();
  const router = useRouter();
  const [exam, setExam] = useState<Exam | null>(null);
  const [result, setResult] = useState<PracticeResult | null>(null);
  const [answers, setAnswers] = useState<Record<number, AnswerValue>>({});
  const [retryIds, setRetryIds] = useState<number[] | null>(null);
  const [retryAnswers, setRetryAnswers] = useState<Record<number, AnswerValue>>({});
  const [retryResult, setRetryResult] = useState<RetryCheckResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const requestIdRef = useRef("");
  const endpoint = lessonId ? `/api/practice/${lessonId}` : `/api/assignments/${assignmentId}/practice`;
  const draftKey = `englishhub.quiz.v6.${lessonId ?? "standalone"}.${assignmentId ?? "self"}`;

  useEffect(() => {
    requestIdRef.current = crypto.randomUUID();
    const query = lessonId && assignmentId ? `?assignment_id=${encodeURIComponent(assignmentId)}` : "";
    api<Exam>(endpoint + query)
      .then((data) => {
        setExam(data);
        try {
          const saved = sessionStorage.getItem(draftKey);
          if (saved) {
            const parsed = JSON.parse(saved) as Record<string, AnswerValue>;
            const validIds = new Set(data.questions.map((q) => q.id));
            const restored: Record<number, AnswerValue> = {};
            for (const [k, v] of Object.entries(parsed)) {
              const id = Number(k);
              if (validIds.has(id) && v !== undefined && v !== null) restored[id] = v;
            }
            if (Object.keys(restored).length > 0) setAnswers(restored);
          }
        } catch {
          /* ignore storage error */
        }
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải đề");
      });
  }, [endpoint, lessonId, assignmentId, router, draftKey]);

  function setAnswer(questionId: number, value: AnswerValue, isRetry = false) {
    if (isRetry) {
      setRetryAnswers((prev) => ({ ...prev, [questionId]: value }));
      return;
    }
    setAnswers((prev) => {
      const next = { ...prev, [questionId]: value };
      try { sessionStorage.setItem(draftKey, JSON.stringify(next)); } catch { /* ignore */ }
      return next;
    });
  }

  function setMatchPair(questionId: number, leftTerm: string, rightVal: string, isRetry = false) {
    const setter = isRetry ? setRetryAnswers : setAnswers;
    setter((prev) => {
      const cur = typeof prev[questionId] === "object" && prev[questionId] !== null
        ? { ...(prev[questionId] as Record<string, string>) }
        : {};
      if (rightVal) cur[leftTerm] = rightVal;
      else delete cur[leftTerm];
      const next = { ...prev, [questionId]: cur };
      if (!isRetry) {
        try { sessionStorage.setItem(draftKey, JSON.stringify(next)); } catch { /* ignore */ }
      }
      return next;
    });
  }

  function jumpToQuestion(questionId: number) {
    const el = document.getElementById(`question-${questionId}`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
      const input = el.querySelector<HTMLElement>("input, select");
      input?.focus({ preventScroll: true });
    }
  }

  async function submit() {
    if (!exam || busy) return;
    setBusy(true);
    setError("");
    try {
      const targetId = assignmentId ?? (exam.assignment_id ? String(exam.assignment_id) : "");
      const query = lessonId && targetId ? `?assignment_id=${encodeURIComponent(targetId)}` : "";
      const res = await api<PracticeResult>(`${endpoint}/submit${query}`, {
        method: "POST",
        body: JSON.stringify({ answers, request_id: requestIdRef.current }),
      });
      try { sessionStorage.removeItem(draftKey); } catch { /* ignore */ }
      setResult(res);
      setRetryIds(null);
      setRetryResult(null);
      requestIdRef.current = crypto.randomUUID();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Nộp bài thất bại. Em có thể bấm nộp lại mà không bị trừ hai lượt.");
    } finally {
      setBusy(false);
    }
  }

  async function submitRetry() {
    if (!exam || !lessonId || !retryIds || busy) return;
    setBusy(true);
    setError("");
    try {
      const res = await api<RetryCheckResult>(`/api/practice/${lessonId}/retry-check`, {
        method: "POST",
        body: JSON.stringify({ answers: retryAnswers }),
      });
      setRetryResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không chấm được lượt ôn lại.");
    } finally {
      setBusy(false);
    }
  }

  function renderQuestionBody(q: Question, val: AnswerValue | undefined, isRetry = false) {
    const qtype = q.qtype ?? "mcq";
    if (qtype === "true_false") {
      const picked = typeof val === "string" ? val : "";
      return (
        <div className="tf-group" style={{ display: "flex", gap: ".6rem", flexWrap: "wrap", marginTop: ".35rem" }}>
          {[
            { value: "T", label: "True (Đúng)" },
            { value: "F", label: "False (Sai)" },
          ].map((opt) => (
            <label className="opt" key={opt.value} style={{ flex: "1 1 140px" }}>
              <input
                type="radio"
                name={`${isRetry ? "retry_" : "q_"}${q.id}`}
                value={opt.value}
                checked={picked === opt.value}
                onChange={() => setAnswer(q.id, opt.value, isRetry)}
              />{" "}
              <b>{t(opt.label)}</b>
            </label>
          ))}
        </div>
      );
    }

    if (qtype === "fill_blank") {
      const textVal = typeof val === "string" ? val : "";
      return (
        <div style={{ marginTop: ".45rem" }}>
          <input
            type="text"
            value={textVal}
            aria-label={t("Nhập câu trả lời cho câu hỏi")}
            placeholder={t("Nhập từ hoặc cụm từ tiếng Anh…")}
            autoComplete="off"
            onChange={(e) => setAnswer(q.id, e.target.value, isRetry)}
            style={{
              width: "100%",
              maxWidth: "420px",
              padding: ".6rem .75rem",
              border: "1px solid var(--line)",
              borderRadius: "10px",
              font: "inherit",
            }}
          />
        </div>
      );
    }

    if (qtype === "matching" && q.matching) {
      const currentMap = (typeof val === "object" && val !== null ? val : {}) as Record<string, string>;
      return (
        <div style={{ display: "grid", gap: ".55rem", marginTop: ".45rem" }}>
          {q.matching.left.map((term) => (
            <div
              key={term}
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.4fr)",
                gap: ".5rem",
                alignItems: "center",
              }}
            >
              <strong>{term}</strong>
              <select
                aria-label={term}
                value={currentMap[term] ?? ""}
                onChange={(e) => setMatchPair(q.id, term, e.target.value, isRetry)}
                style={{
                  width: "100%",
                  padding: ".5rem .65rem",
                  border: "1px solid var(--line)",
                  borderRadius: "10px",
                  font: "inherit",
                }}
              >
                <option value="">{t("— Chọn nghĩa phù hợp —")}</option>
                {q.matching?.right.map((meaning) => (
                  <option key={meaning} value={meaning}>{meaning}</option>
                ))}
              </select>
            </div>
          ))}
        </div>
      );
    }

    const picked = typeof val === "string" ? val : "";
    return q.options.map((opt, oi) => (
      <label className="opt" key={oi}>
        <input
          type="radio"
          name={`${isRetry ? "retry_" : "q_"}${q.id}`}
          value={LETTERS[oi]}
          checked={picked === LETTERS[oi]}
          onChange={() => setAnswer(q.id, LETTERS[oi], isRetry)}
        />{" "}
        <b>{LETTERS[oi]}.</b> {renderUnderlined(opt)}
      </label>
    ));
  }

  if (error && !exam) return <div className="alert alert-error">{t(error)}</div>;
  if (!exam) return <p className="muted">{t("Đang tải đề…")}</p>;

  const backHref = exam.is_self && lessonId ? `/lesson/${lessonId}` : "/assignments";
  const backLabel = exam.is_self && lessonId ? t("← Về bài học") : t("← Về bài được giao");

  if (result && lessonId && retryIds && retryIds.length > 0) {
    const retryQuestions = exam.questions.filter((q) => retryIds.includes(q.id));
    const allRetryDone = retryQuestions.every((q) => isQuestionAnswered(q, retryAnswers[q.id]));
    return (
      <>
        <p className="muted">
          <button type="button" className="link" onClick={() => { setRetryIds(null); setRetryResult(null); }}>
            {t("← Về bảng kết quả")}
          </button>
        </p>
        <h1>{t("Luyện lại câu sai")} ({retryQuestions.length})</h1>
        <p className="muted" style={{ marginTop: 0 }}>
          {t("Chế độ tự ôn lại các câu vừa làm sai — không ảnh hưởng lượt làm hoặc điểm bài được giao.")}
        </p>
        {error && <div className="alert alert-error">{t(error)}</div>}

        {retryResult ? (
          <>
            <div className="card score-card">
              <p className="score">{retryResult.correct}<span>/{retryResult.total}</span></p>
              <p className="muted">
                {retryResult.wrong_question_ids.length === 0
                  ? t("Em đã làm đúng tất cả các câu sai vừa rồi.")
                  : t("Còn {1} câu chưa đúng, em có thể thử lại ngay.", retryResult.wrong_question_ids.length)}
              </p>
            </div>
            <div className="card">
              {retryResult.review.map((r, i) => (
                <div key={r.question_id} className={`q review ${r.is_correct ? "ok" : "bad"}`}>
                  <p><b>{i + 1}.</b> {renderUnderlined(r.prompt)}</p>
                  <p className="muted">
                    {t("Bạn chọn:") + " "}<b>{renderUnderlined(r.chosen || "—")}</b>
                    {!retryResult.answers_hidden && (
                      <> · {t("Đáp án đúng:")} <b className="done">{renderUnderlined(r.correct_key)}</b></>
                    )}{" "}
                    {r.is_correct ? <span className="done">{t("✓ đúng")}</span> : <span className="wrong">{t("✗ sai")}</span>}
                  </p>
                  {!retryResult.answers_hidden && r.explanation && (
                    <p className="explain">{t("Giải thích:") + " "}{r.explanation}</p>
                  )}
                </div>
              ))}
            </div>
            <div style={{ display: "flex", gap: ".6rem", flexWrap: "wrap" }}>
              {retryResult.wrong_question_ids.length > 0 && (
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    setRetryIds(retryResult.wrong_question_ids);
                    setRetryAnswers({});
                    setRetryResult(null);
                  }}
                >
                  {t("Thử lại {1} câu còn sai", retryResult.wrong_question_ids.length)}
                </button>
              )}
              <button type="button" className="btn ghost" onClick={() => { setRetryIds(null); setRetryResult(null); }}>
                {t("Quay lại kết quả chính")}
              </button>
            </div>
          </>
        ) : (
          <>
            {retryQuestions.map((q, idx) => (
              <fieldset className="q card" key={q.id}>
                <legend><b>{idx + 1}.</b> {renderUnderlined(q.prompt)}</legend>
                {renderQuestionBody(q, retryAnswers[q.id], true)}
              </fieldset>
            ))}
            <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: ".75rem", flexWrap: "wrap" }}>
              <button type="button" className="btn ghost" onClick={() => setRetryIds(null)}>
                {t("Huỷ")}
              </button>
              <button type="button" className="btn" disabled={busy || !allRetryDone} onClick={submitRetry}>
                {busy ? t("Đang chấm…") : t("Kiểm tra lại câu sai")}
              </button>
            </div>
          </>
        )}
      </>
    );
  }

  if (result) {
    const wrongIds = result.answers_hidden
      ? []
      : (result.wrong_question_ids ?? result.review.filter((r) => r.is_correct === false).map((r) => r.question_id));
    const canRetryWrong = !result.answers_hidden && Boolean(lessonId) && wrongIds.length > 0;
    return (
      <>
        <p className="muted"><Link href={backHref}>{backLabel}</Link></p>
        <h1>{t("Kết quả luyện tập")}</h1>
        <PracticeResultCard result={result} />
        <div style={{ display: "flex", gap: ".6rem", flexWrap: "wrap", marginTop: ".8rem" }}>
          {canRetryWrong && (
            <button
              type="button"
              className="btn"
              onClick={() => {
                setRetryIds(wrongIds);
                setRetryAnswers({});
                setRetryResult(null);
              }}
            >
              {t("Luyện lại {1} câu sai", wrongIds.length)}
            </button>
          )}
          {result.attempts_left > 0 && (
            <button type="button" className={canRetryWrong ? "btn ghost" : "btn"} onClick={() => {
              setExam({ ...exam, attempts_left: result.attempts_left });
              setResult(null);
              setAnswers({});
              requestIdRef.current = crypto.randomUUID();
            }}>
              {t("Làm lại (còn {1} lượt)", result.attempts_left)}
            </button>
          )}
          <Link className="btn ghost" href={backHref}>
            {exam.is_self && lessonId ? t("Về bài học") : t("Về danh sách bài giao")}
          </Link>
        </div>
      </>
    );
  }

  const total = exam.questions.length;
  const answered = exam.questions.filter((q) => isQuestionAnswered(q, answers[q.id])).length;
  const missingList = exam.questions
    .map((q, idx) => ({ id: q.id, num: idx + 1, done: isQuestionAnswered(q, answers[q.id]) }))
    .filter((item) => !item.done);
  const pct = total > 0 ? Math.round((answered / total) * 100) : 0;
  const materials = exam.materials;
  const listenSet = new Set(materials?.listening_questions ?? []);
  const readSet = new Set(materials?.reading_questions ?? []);

  return (
    <>
      <p className="muted" style={{ marginBottom: ".25rem" }}>
        <Link href={backHref}>{backLabel}</Link>
      </p>
      <h1 style={{ marginBottom: ".25rem" }}>{t("Luyện tập:") + " "}{exam.lesson.title}</h1>
      <p className="muted" style={{ marginTop: 0 }}>
        {exam.is_self
          ? t("Chế độ tự luyện (không trừ lượt bài được giao)")
          : `${exam.title ?? t("Bài được giao")} · ${exam.policy === "latest" ? t("Lấy điểm lượt cuối") : t("Lấy điểm cao nhất")}`}
        {exam.deadline ? ` · ${t("Hạn:")} ${assignmentDeadline(exam.deadline, locale)}` : ""}
      </p>

      <div className="sticky-quiz-bar" aria-label={t("Tiến độ làm bài")}>
        <div className="row-between">
          <span style={{ fontSize: ".92rem", fontWeight: 700 }}>
            {t("Đã chọn {1}/{2}", answered, total)} · {t("còn")} {exam.attempts_left} {t("lượt")}
          </span>
          {missingList.length > 0 ? (
            <button
              type="button"
              className="btn ghost sm"
              onClick={() => jumpToQuestion(missingList[0].id)}
            >
              {t("Đến câu chưa chọn (Câu {1})", missingList[0].num)}
            </button>
          ) : (
            <span className="done" style={{ fontSize: ".88rem" }}>{t("Đã chọn đủ câu")}</span>
          )}
        </div>
        <div className="progress-track">
          <div className={`progress-fill${answered === total && total > 0 ? " done" : ""}`} style={{ width: `${pct}%` }} />
        </div>
        <div className="q-nav-chips">
          {exam.questions.map((q, idx) => {
            const isDone = isQuestionAnswered(q, answers[q.id]);
            return (
              <button
                key={q.id}
                type="button"
                className={`q-chip ${isDone ? "answered" : "unanswered"}`}
                aria-label={t("Câu {1}", idx + 1)}
                onClick={() => jumpToQuestion(q.id)}
              >
                {idx + 1}
              </button>
            );
          })}
        </div>
      </div>

      {error && <div className="alert alert-error">{t(error)}</div>}

      {materials?.audio_url && (
        <section id="section-listening" className="card" aria-labelledby="practice-listening">
          <h2 id="practice-listening">{t("Phần nghe")}</h2>
          {materials.listening_questions.length > 0 && (
            <p className="muted">{t("Nghe đoạn âm thanh này để trả lời câu {1}.", materials.listening_questions.join(", "))}</p>
          )}
          <audio ref={pauseOnExit} controls preload="none" src={mediaUrl(materials.audio_url)} aria-labelledby="practice-listening" style={{ width: "100%" }} />
        </section>
      )}
      {materials?.reading && (
        <section id="section-reading" className="card" aria-labelledby="practice-reading">
          <h2 id="practice-reading">{t("Bài đọc")}</h2>
          {materials.reading_questions.length > 0 && (
            <p className="muted">{t("Đọc đoạn văn này để trả lời câu {1}.", materials.reading_questions.join(", "))}</p>
          )}
          <p lang="en" style={{ whiteSpace: "pre-line" }}>{materials.reading}</p>
        </section>
      )}

      {exam.questions.map((q, i) => {
        const qNum = i + 1;
        return (
          <fieldset id={`question-${q.id}`} className="q card" key={q.id}>
            <legend><b>{qNum}.</b> {renderUnderlined(q.prompt)}</legend>
            {materials?.audio_url && listenSet.has(qNum) && (
              <p className="muted" style={{ margin: "0 0 .35rem", fontSize: ".85rem" }}>
                <a href="#section-listening">{t("↑ Nghe lại đoạn âm thanh")}</a>
              </p>
            )}
            {materials?.reading && readSet.has(qNum) && (
              <p className="muted" style={{ margin: "0 0 .35rem", fontSize: ".85rem" }}>
                <a href="#section-reading">{t("↑ Xem lại bài đọc")}</a>
              </p>
            )}
            {renderQuestionBody(q, answers[q.id], false)}
          </fieldset>
        );
      })}

      <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: ".75rem", flexWrap: "wrap" }}>
        <span className="muted">
          {missingList.length > 0
            ? t("Còn {1} câu chưa chọn: {2}", missingList.length, missingList.map((m) => m.num).join(", "))
            : t("Đã hoàn thành {1}/{1} câu. Bấm nộp bài để chấm ngay.", total)}
        </span>
        {missingList.length > 0 ? (
          <button
            type="button"
            className="btn ghost"
            onClick={() => jumpToQuestion(missingList[0].id)}
          >
            {t("Quay lại câu {1}", missingList[0].num)}
          </button>
        ) : (
          <button
            type="button"
            className="btn"
            onClick={submit}
            disabled={busy || exam.attempts_left <= 0}
          >
            {busy ? t("Đang chấm…") : t("Nộp bài")}
          </button>
        )}
      </div>
    </>
  );
}
