"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type Row = {
  id: number; student: string; title: string; kind: string;
  class_id?: number | null; class_name?: string; assignment_id?: number;
  words: number; has_audio: boolean; submitted_at: string;
  wait_hours?: number; attempt_no?: number; is_self?: boolean;
};
type Klass = { id: number; name: string };
type Detail = {
  id: number; kind: string; title: string; prompt?: string; student: string; text: string;
  has_audio: boolean; words: number; status: string;
  attempt_no?: number; late_days?: number; deadline?: string | null; submitted_at?: string;
  previous_feedback?: string | null; preview?: [number, number | null][]; is_self?: boolean;
  criteria: string[]; labels: Record<string, string>;
};

function parseScore(raw: string): number | null {
  const trimmed = raw.trim();
  if (trimmed === "") return null;
  const n = Number(trimmed);
  if (!Number.isFinite(n) || n < 0 || n > 2.5) return null;
  return n;
}

export default function TeacherWritingPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [classes, setClasses] = useState<Klass[]>([]);
  const [classId, setClassId] = useState("");
  const [assignmentId, setAssignmentId] = useState("");
  const [open, setOpen] = useState<Detail | null>(null);
  const [scores, setScores] = useState<Record<string, string>>({});
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [flash, setFlash] = useState("");
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const cid = params.get("class_id") ?? "";
    const aid = params.get("assignment_id") ?? "";
    const sid = Number(params.get("submission_id"));
    if (cid) setClassId(cid);
    if (aid) setAssignmentId(aid);
    api<{ items: Klass[] }>("/api/teacher/classes")
      .then((d) => setClasses(d.items))
      .catch(() => {});
    if (Number.isSafeInteger(sid) && sid > 0) {
      void openSubmission(sid);
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function load(nextClassId = classId, nextAssignmentId = assignmentId) {
    try {
      const qs = new URLSearchParams({ q });
      if (nextClassId) qs.set("class_id", nextClassId);
      if (nextAssignmentId) qs.set("assignment_id", nextAssignmentId);
      const d = await api<{ items: Row[] }>(`/api/teacher/submissions?${qs.toString()}`);
      setRows(d.items);
      return d.items;
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else if (err instanceof ApiError && err.status === 403) setError("Tài khoản này không phải giáo viên");
      else setError("Lỗi tải hàng đợi");
      return [];
    }
  }

  useEffect(() => { void load(classId, assignmentId); }, [q, classId, assignmentId]); // eslint-disable-line react-hooks/exhaustive-deps

  async function openSubmission(id: number) {
    setFlash("");
    setError("");
    try {
      const d = await api<Detail>(`/api/teacher/submissions/${id}`);
      setOpen(d);
      const init: Record<string, string> = {};
      d.criteria.forEach((c) => { init[c] = ""; });
      setScores(init);
      setComment("");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Lỗi mở bài");
    }
  }

  const parsedEntries = open
    ? open.criteria.map((c) => [c, parseScore(scores[c] ?? "")] as const)
    : [];
  const allEntered = open !== null && parsedEntries.every(([, v]) => v !== null);
  const rawTotal = allEntered
    ? Math.round(parsedEntries.reduce((acc, [, v]) => acc + (v ?? 0), 0) * 10) / 10
    : null;
  const previewFinal = rawTotal !== null && open?.preview
    ? (open.preview.find(([r]) => Math.abs(r - rawTotal) < 0.01)?.[1] ?? rawTotal)
    : rawTotal;

  async function submitGrade(openNext: boolean) {
    if (!open || busy) return;
    if (!allEntered || rawTotal === null) {
      setError("Cần nhập điểm hợp lệ (0–2,5) cho đủ bốn tiêu chí trước khi trả bài.");
      return;
    }
    if (rawTotal < 5.0 && !comment.trim()) {
      setError("Điểm dưới trung bình nên bắt buộc nhập nhận xét cho học sinh.");
      return;
    }
    setError("");
    setBusy(true);
    try {
      const numericScores = Object.fromEntries(parsedEntries.map(([c, v]) => [c, v as number]));
      const res = await api<{ final_score: number }>(`/api/teacher/submissions/${open.id}/grade`, {
        method: "POST",
        body: JSON.stringify({ ...numericScores, comment }),
      });
      const doneId = open.id;
      setFlash(t("Đã trả bài: {1}/10", res.final_score));
      const nextRows = await load(classId, assignmentId);
      const nextItem = openNext ? nextRows.find((r) => r.id !== doneId) : null;
      if (nextItem) {
        await openSubmission(nextItem.id);
      } else {
        setOpen(null);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Lỗi chấm bài");
    } finally {
      setBusy(false);
    }
  }

  function grade(e: React.FormEvent) {
    e.preventDefault();
    void submitGrade(false);
  }

  if (error && !rows) return <div className="alert alert-error">{t(error)}</div>;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t("Chấm bài viết")}</h1>
          <p className="sub-meta">{t("Hàng đợi bài viết chờ chấm của các lớp bạn phụ trách.")}</p>
        </div>
      </div>

      {/* Bộ chuyển nhanh giữa 3 loại bài chờ chấm */}
      <div className="rail" aria-label={t("Loại bài chờ chấm")}>
        <Link className="active" href="/teacher/writing">{t("Bài viết")}{rows ? ` (${rows.length})` : ""}</Link>
        <Link href="/teacher/speaking">{t("Bài nói")}</Link>
      </div>

      {flash && <div className="alert alert-ok" style={{ marginBottom: ".7rem" }}>{t(flash)}</div>}
      {error && <div className="alert alert-error" style={{ marginBottom: ".7rem" }}>{t(error)}</div>}

      {open ? (
        <>
          <p style={{ marginTop: 0 }}>
            <button type="button" className="link" onClick={() => setOpen(null)}>{t("← Về hàng đợi")}</button>
          </p>

          {/* Đặt bài làm song song tiêu chí trên máy tính để đối chiếu không cần cuộn */}
          <div className="split-grade">
            <div className="card" style={{ margin: 0 }}>
              <h2>{open.student}: {open.title}</h2>
              <p className="muted">
                {open.is_self ? `${t("Bài tự luyện")} · ` : ""}
                {open.attempt_no ? `${t("Lượt")} ${open.attempt_no} · ` : ""}
                {open.words}{" " + t("từ")}
                {open.words < 40 && <span className="wrong">{" " + t("· dưới 40 từ")}</span>}
                {open.submitted_at ? ` · ${t("Nộp lúc:")} ${open.submitted_at}` : ""}
                {open.deadline ? ` · ${t("Hạn:")} ${open.deadline}` : ""}
                {open.late_days ? <span className="wrong"> · {t("trễ {1} ngày", open.late_days)}</span> : null}
              </p>
              {open.prompt && (
                <details open style={{ marginBottom: ".6rem" }}>
                  <summary><strong>{t("Đề bài gốc")}</strong></summary>
                  <p style={{ whiteSpace: "pre-wrap" }}>{open.prompt}</p>
                </details>
              )}
              <blockquote className="essay-view" style={{ whiteSpace: "pre-wrap" }}>{open.text}</blockquote>
              {open.previous_feedback && (
                <p className="explain">{t("Nhận xét lượt trước:")} {open.previous_feedback}</p>
              )}
            </div>

            <form className="card form split-grade-sticky" style={{ margin: 0 }} onSubmit={grade}>
              <h2>{t("Chấm theo 4 tiêu chí (0 – 2,5 mỗi tiêu chí)")}</h2>
              {open.criteria.map((c) => (
                <label key={c}>
                  {t(open.labels[c] ?? c)}
                  <input
                    type="number"
                    min={0}
                    max={2.5}
                    step={0.25}
                    required
                    placeholder="0 – 2,5"
                    value={scores[c] ?? ""}
                    onChange={(e) => setScores((s) => ({ ...s, [c]: e.target.value }))}
                  />
                </label>
              ))}
              <p className="muted">
                {rawTotal !== null ? (
                  <>
                    {t("Tổng điểm 4 tiêu chí:")} <b>{rawTotal.toFixed(1)}/10</b>
                    {open.late_days ? (
                      <> · {t("Sau phạt trễ {1} ngày:", open.late_days)} <b>{previewFinal}/10</b></>
                    ) : null}
                  </>
                ) : t("Nhập đủ 4 tiêu chí để xem tổng điểm (0 là điểm hợp lệ).")}
              </p>
              <label>
                {t("Nhận xét (bắt buộc nếu tổng dưới 5,0)")}
                <textarea rows={3} value={comment} onChange={(e) => setComment(e.target.value)} />
              </label>
              <div style={{ display: "flex", gap: ".5rem", flexWrap: "wrap" }}>
                <button type="submit" className="btn" disabled={busy || !allEntered}>
                  {busy ? t("Đang lưu…") : t("Trả bài cho học sinh")}
                </button>
                {(rows?.length ?? 0) > 1 && (
                  <button
                    type="button"
                    className="btn ghost"
                    disabled={busy || !allEntered}
                    onClick={() => void submitGrade(true)}
                  >
                    {t("Trả & chấm tiếp →")}
                  </button>
                )}
              </div>
            </form>
          </div>
        </>
      ) : (
        <>
          <div className="card form" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: ".75rem" }}>
            <label style={{ margin: 0 }}>{t("Tìm học sinh")}
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("Tên hoặc email")} />
            </label>
            <label style={{ margin: 0 }}>{t("Lọc theo lớp")}
              <select value={classId} onChange={(e) => { setClassId(e.target.value); setAssignmentId(""); }}>
                <option value="">{t("Tất cả lớp")}</option>
                {classes.map((c) => <option key={c.id} value={String(c.id)}>{c.name}</option>)}
              </select>
            </label>
          </div>
          {assignmentId && (
            <p className="muted">
              {t("Đang lọc theo một bài giao cụ thể.")}{" "}
              <button type="button" className="link" onClick={() => setAssignmentId("")}>{t("Bỏ lọc bài giao")}</button>
            </p>
          )}
          {!rows && <p className="muted">{t("Đang tải hàng đợi…")}</p>}
          {rows && rows.length === 0 && <div className="card"><p>{t("Không có bài viết nào đang chờ chấm.")}</p></div>}
          {rows && rows.length > 0 && (
            <table className="table responsive-cards">
              <thead>
                <tr>
                  <th>{t("Học sinh")}</th>
                  <th>{t("Bài")}</th>
                  <th>{t("Số từ")}</th>
                  <th>{t("Đã chờ")}</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td className="card-title-cell">
                      <div>{r.student}</div>
                      <small className="muted">
                        {r.class_name ? `${r.class_name} · ` : ""}
                        {r.is_self ? t("Tự luyện") : t("Bài được giao")}
                      </small>
                    </td>
                    <td data-label={t("Bài")}>{r.title}</td>
                    <td data-label={t("Số từ")}>{r.words} {t("từ")}</td>
                    <td data-label={t("Đã chờ")}>{r.wait_hours !== undefined ? t("{1} giờ", r.wait_hours) : "—"}</td>
                    <td className="card-actions-cell">
                      <div className="assignment-actions">
                        <button type="button" className="btn sm" onClick={() => openSubmission(r.id)}>
                          {t("Chấm →")}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </>
  );
}
