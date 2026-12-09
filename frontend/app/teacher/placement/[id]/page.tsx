"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type QuestionRow = {
  id: number;
  skill: string;
  prompt: string;
  chosen?: string | null;
  choice?: string | null;
  correct_key?: string;
  is_correct?: boolean;
};

type PlacementDetail = {
  id: number;
  status: string;
  attempt_no: number;
  student?: string | { name?: string; email?: string };
  klass?: string | { name?: string; grade?: number };
  auto_score: number | null;
  teacher_score: number | null;
  final_score: number | null;
  essay: string;
  parts: Record<string, number>;
  questions?: QuestionRow[];
  criteria: string[];
  labels: Record<string, string>;
  rubric?: Record<string, number>;
  feedback?: string;
  cefr_proposed?: string | null;
  student_cefr?: string | null;
};

const SKILL_LABEL: Record<string, string> = {
  grammar: "Ngữ pháp",
  reading: "Đọc hiểu",
  listening: "Nghe",
};

function nameOf(v: string | { name?: string; email?: string } | undefined): string {
  if (!v) return "";
  if (typeof v === "string") return v;
  return v.name || v.email || "";
}

function PlacementGradeInner() {
  const params = useParams<{ id: string }>();
  const submissionId = params?.id ?? "";
  const router = useRouter();

  const [d, setD] = useState<PlacementDetail | null>(null);
  const [scores, setScores] = useState<Record<string, number>>({
    task: 2,
    grammar: 2,
    vocab: 2,
    coherence: 2,
  });
  const [override, setOverride] = useState(0);
  const [comment, setComment] = useState("");
  const [reason, setReason] = useState("");
  const [reopenMode, setReopenMode] = useState<"retake" | "regrade">("retake");
  const [error, setError] = useState("");
  const [flash, setFlash] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    if (!submissionId) return;
    api<PlacementDetail>(`/api/teacher/placement/${submissionId}`)
      .then((data) => {
        setD(data);
        const init: Record<string, number> = {};
        for (const c of data.criteria) {
          init[c] = data.rubric?.[c] ?? 2;
        }
        setScores(init);
        setComment(data.feedback ?? "");
        if (data.status !== "graded") setReopenMode("retake");
      })
      .catch((e) => {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) router.replace("/login");
        else setError(e instanceof ApiError ? e.message : "Không tải được bài kiểm tra đầu vào");
      });
  }, [submissionId, router]);

  useEffect(() => { load(); }, [load]);

  const writingTotal = Object.values(scores).reduce((a, b) => a + (Number(b) || 0), 0);

  async function submitGrade(e: React.FormEvent) {
    e.preventDefault();
    if (!d) return;
    if (writingTotal < 5.0 && !comment.trim()) {
      setError("Điểm bài viết dưới 5,0 nên bắt buộc nhập nhận xét.");
      return;
    }
    setError("");
    setFlash("");
    setBusy(true);
    try {
      const res = await api<{ ok: boolean; cefr: string; final_score: number }>(
        `/api/teacher/placement/${submissionId}/grade`,
        {
          method: "POST",
          body: JSON.stringify({ ...scores, level_override: override, comment }),
        }
      );
      setFlash(`Đã xác nhận điểm ${res.final_score}/10 · CEFR ${res.cefr}.`);
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Chấm bài thất bại");
    } finally {
      setBusy(false);
    }
  }

  async function submitReopen(e: React.FormEvent) {
    e.preventDefault();
    if (reason.trim().length < 10) {
      setError("Lý do mở lại cần ít nhất 10 ký tự.");
      return;
    }
    setError("");
    setFlash("");
    setBusy(true);
    try {
      await api(`/api/teacher/placement/${submissionId}/reopen`, {
        method: "POST",
        body: JSON.stringify({ reason: reason.trim(), mode: reopenMode }),
      });
      setFlash(
        reopenMode === "retake"
          ? "Đã mở lại lượt làm bài cho học sinh (BR4)."
          : "Đã mở lại bài để chấm lại."
      );
      setReason("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không mở lại được bài");
    } finally {
      setBusy(false);
    }
  }

  if (error && !d) return <div className="alert alert-error">{error}</div>;
  if (!d) return <p className="muted">Đang tải…</p>;

  const essayWords = d.essay?.trim() ? d.essay.trim().split(/\s+/).length : 0;
  const studentLabel = nameOf(d.student) || `Bài nộp #${d.id}`;
  const klassLabel = nameOf(d.klass);

  return (
    <>
      <p className="muted"><Link href="/teacher/placement">← Hàng đợi đầu vào</Link></p>
      <h1>Chấm bài đầu vào — {studentLabel}</h1>
      <p className="muted">
        {klassLabel ? `${klassLabel} · ` : ""}Lượt #{d.attempt_no} · Trạng thái:{" "}
        <b>{d.status}</b>
        {d.student_cefr ? ` · CEFR hiện tại: ${d.student_cefr}` : ""}
      </p>

      {flash && <div className="alert" style={{ background: "#e8f6ef", color: "#1b7f4b" }}>{flash}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      <div className="card">
        <h2>Điểm trắc nghiệm: {d.auto_score ?? "—"} / 10</h2>
        {Object.keys(d.parts ?? {}).length > 0 && (
          <ul className="parts">
            {Object.entries(d.parts).map(([k, v]) => (
              <li key={k}>{SKILL_LABEL[k] ?? k}: <b>{v}</b> / 10</li>
            ))}
          </ul>
        )}
        <h2>Bài viết của học sinh ({essayWords} từ)</h2>
        {essayWords < 40 && <p className="wrong">Cảnh báo: bài viết dưới 40 từ.</p>}
        {d.essay ? (
          <blockquote className="essay-view">{d.essay}</blockquote>
        ) : (
          <p className="muted">Học sinh chưa viết bài.</p>
        )}
      </div>

      {d.questions && d.questions.length > 0 && (
        <div className="card">
          <details>
            <summary><b>Chi tiết {d.questions.length} câu trắc nghiệm</b></summary>
            <table className="table" style={{ marginTop: ".75rem" }}>
              <thead><tr><th>#</th><th>Kỹ năng</th><th>Câu hỏi</th><th>Chọn</th><th>Kết quả</th></tr></thead>
              <tbody>
                {d.questions.map((q, idx) => {
                  const picked = q.chosen ?? q.choice ?? "—";
                  return (
                    <tr key={q.id}>
                      <td>{idx + 1}</td>
                      <td>{SKILL_LABEL[q.skill] ?? q.skill}</td>
                      <td>{q.prompt}</td>
                      <td><b>{picked}</b></td>
                      <td>{q.is_correct ? <span className="done">✓</span> : <span className="wrong">✗</span>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </details>
        </div>
      )}

      {d.status === "awaiting_teacher" ? (
        <form className="card form" onSubmit={submitGrade}>
          <h2>Rubric bài viết — 4 tiêu chí (0–2,5 mỗi tiêu chí)</h2>
          {d.criteria.map((c) => (
            <label key={c}>
              {d.labels[c] ?? c}
              <input
                type="number"
                min={0}
                max={2.5}
                step={0.5}
                required
                value={scores[c] ?? 2}
                onChange={(e) => setScores((s) => ({ ...s, [c]: Number(e.target.value) }))}
              />
            </label>
          ))}
          <p className="muted">Tổng điểm viết tạm tính: <b>{writingTotal.toFixed(1)}</b> / 10</p>

          <label>
            Điều chỉnh trình độ CEFR (±1 bậc)
            <select value={override} onChange={(e) => setOverride(Number(e.target.value))}>
              <option value={0}>Giữ nguyên mức hệ thống đề xuất</option>
              <option value={1}>Nâng 1 bậc (+1)</option>
              <option value={-1}>Hạ 1 bậc (-1)</option>
            </select>
          </label>

          <label>
            Nhận xét {writingTotal < 5.0 ? <span className="wrong">(bắt buộc vì điểm viết &lt; 5,0)</span> : "(tuỳ chọn)"}
            <textarea rows={4} value={comment} onChange={(e) => setComment(e.target.value)} />
          </label>

          <button type="submit" disabled={busy}>
            {busy ? "Đang lưu…" : "Lưu điểm & xác nhận CEFR"}
          </button>
        </form>
      ) : (
        <div className="card">
          <h2>Kết quả đã chấm</h2>
          <p>
            Bài viết: <b>{d.teacher_score ?? "—"}</b>/10 · Tổng hợp: <b>{d.final_score ?? "—"}</b>/10 ·
            CEFR: <span className="badge">{d.cefr_proposed ?? "—"}</span>
          </p>
          {d.feedback && <p className="explain">Nhận xét: {d.feedback}</p>}
        </div>
      )}

      {(d.status === "graded" || d.status === "awaiting_teacher") && (
        <form className="card form" onSubmit={submitReopen}>
          <h2>Mở lại bài kiểm tra đầu vào (BR4)</h2>
          <p className="muted">
            Mở lại phải có lý do rõ ràng (≥ 10 ký tự) và được ghi vào nhật ký kiểm toán.
          </p>
          <label>
            Chế độ mở lại
            <select
              value={reopenMode}
              onChange={(e) => setReopenMode(e.target.value as "retake" | "regrade")}
            >
              <option value="retake">Mở lại cho học sinh làm lại (retake)</option>
              {d.status === "graded" && (
                <option value="regrade">Mở lại để giáo viên chấm lại (regrade)</option>
              )}
            </select>
          </label>
          <label>
            Lý do mở lại (≥ 10 ký tự)
            <input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Ví dụ: Học sinh gặp sự cố mạng khi làm phần nghe"
              minLength={10}
              required
            />
          </label>
          <button type="submit" disabled={busy || reason.trim().length < 10}>
            {busy ? "Đang xử lý…" : "Xác nhận mở lại"}
          </button>
        </form>
      )}
    </>
  );
}

export default function TeacherPlacementDetailPage() {
  return (
    <Suspense fallback={<p className="muted">Đang tải…</p>}>
      <PlacementGradeInner />
    </Suspense>
  );
}
