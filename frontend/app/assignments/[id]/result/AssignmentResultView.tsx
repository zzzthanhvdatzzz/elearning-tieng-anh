"use client";

import { pauseOnExit } from "@/components/pauseOnExit";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import PracticeResultCard, { type PracticeResult } from "@/components/PracticeResultCard";
import { api, ApiError, mediaUrl } from "@/lib/api";
import { assignmentDeadline } from "@/lib/assignments";
import { useLanguage } from "@/lib/language";

type AssignmentResult = {
  title: string;
  policy?: string;
  status?: string;
  attempt_no: number;
  attempts_used?: number;
  official_score?: number | null;
  attempt_score?: number | null;
  score: number | null;
  raw_score?: number | null;
  late_days?: number;
  penalty_percent?: number;
  submitted_at?: string | null;
  on_time?: boolean;
} & (
  { kind: "practice" | "listening" | "reading" } & PracticeResult |
  {
    kind: "writing" | "speaking";
    text: string;
    audio_url: string | null;
    rubric: Record<string, number>;
    feedback: string;
    labels: Record<string, string>;
  }
);

export default function AssignmentResultView({ assignmentId }: { assignmentId: string }) {
  const { t, locale } = useLanguage();
  const router = useRouter();
  const [result, setResult] = useState<AssignmentResult | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<AssignmentResult>(`/api/assignments/${encodeURIComponent(assignmentId)}/result`)
      .then(setResult)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Không tải được kết quả bài làm.");
      });
  }, [assignmentId, router]);

  const policyLabel = result?.policy === "latest" ? t("Lấy điểm lượt cuối") : t("Lấy điểm cao nhất");

  return (
    <>
      <p className="muted"><Link href="/assignments">{t("← Về bài được giao")}</Link></p>
      <h1>{t("Kết quả bài làm")}</h1>
      {error ? <div className="alert alert-error">{t(error)}</div> : !result ? (
        <p className="muted">{t("Đang tải…")}</p>
      ) : (
        <>
          <h2>{result.title}</h2>
          <p className="muted">{t("Lượt làm gần nhất: {1}", result.attempt_no)}</p>
          <p className="muted">
            {t("Quy tắc tính điểm:")} <b>{policyLabel}</b>
            {result.official_score !== undefined && result.official_score !== null && (
              <> · {t("Điểm chính thức:")} <b>{result.official_score}/10</b></>
            )}
            {result.attempts_used ? ` · 1 ${t("bài")} · ${result.attempts_used} ${t("lượt")}` : ""}
            {result.submitted_at ? ` · ${assignmentDeadline(result.submitted_at, locale)}` : ""}
          </p>
          {"review" in result ? <PracticeResultCard result={result} /> : (
            <>
              <div className="card score-card">
                {result.status === "audio_removed" ? (
                  <p>{t("Bản ghi âm đã bị xoá trước khi chấm. Em có thể nộp bản mới nếu còn lượt.")}</p>
                ) : result.score === null ? (
                  <p>{t("Đang chờ giáo viên chấm.")}</p>
                ) : (
                  <>
                    <p className="score">{result.official_score ?? result.score}<span>/10</span></p>
                    {result.late_days ? (
                      <p className="wrong">
                        {t("Điểm gốc {1}/10 · nộp trễ {2} ngày (trừ {3}%) → điểm tính sổ {4}/10.",
                          result.raw_score ?? "—", result.late_days, result.penalty_percent ?? 0, result.attempt_score ?? result.score)}
                      </p>
                    ) : null}
                  </>
                )}
              </div>
              <div className="card">
                <h2>{t("Bài đã nộp")}</h2>
                {result.kind === "writing" ? <blockquote className="essay-view">{result.text}</blockquote> :
                  result.audio_url ? <audio ref={pauseOnExit} controls preload="none" src={mediaUrl(result.audio_url)} /> :
                    <p className="muted">{t("Không có bản ghi âm để nghe lại.")}</p>}
              </div>
              {Object.keys(result.rubric).length > 0 && (
                <div className="card">
                  <h2>{t("Nhận xét của giáo viên")}</h2>
                  <table className="table">
                    <thead><tr><th>{t("Tiêu chí")}</th><th>{t("Điểm (0–2,5)")}</th></tr></thead>
                    <tbody>
                      {Object.entries(result.rubric).map(([criterion, score]) => (
                        <tr key={criterion}><td>{t(result.labels[criterion] ?? criterion)}</td><td>{score}</td></tr>
                      ))}
                    </tbody>
                  </table>
                  {result.feedback && <p className="explain">{result.feedback}</p>}
                </div>
              )}
            </>
          )}
        </>
      )}
    </>
  );
}
