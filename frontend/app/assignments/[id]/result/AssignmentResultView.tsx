"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import PracticeResultCard, { type PracticeResult } from "@/components/PracticeResultCard";
import { api, ApiError, mediaUrl } from "@/lib/api";
import { useLanguage } from "@/lib/language";

type AssignmentResult = {
  title: string;
  attempt_no: number;
  score: number | null;
} & (
  { kind: "practice" } & PracticeResult |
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
  const { t } = useLanguage();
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
          {result.kind === "practice" ? <PracticeResultCard result={result} /> : (
            <>
              <div className="card score-card">
                {result.score === null ? <p>{t("Đang chờ giáo viên chấm.")}</p> : (
                  <p className="score">{result.score}<span>/10</span></p>
                )}
              </div>
              <div className="card">
                <h2>{t("Bài đã nộp")}</h2>
                {result.kind === "writing" ? <blockquote className="essay-view">{result.text}</blockquote> :
                  result.audio_url ? <audio controls preload="none" src={mediaUrl(result.audio_url)} /> :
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
