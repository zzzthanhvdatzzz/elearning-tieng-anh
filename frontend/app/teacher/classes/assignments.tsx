"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { api, ApiError } from "@/lib/api";
import { ASSIGNMENT_KIND_LABELS, assignmentDeadline, isAssignmentKind } from "@/lib/assignments";
import { useLanguage } from "@/lib/language";
import { skillLabels } from "@/lib/messages";
import type { Detail } from "./page";
import styles from "./classes.module.css";

type RecipientRow = {
  student_id: number;
  name: string;
  email: string;
  state: string;
  credited?: boolean;
  attempts_used: number;
  max_attempts: number;
  deadline: string | null;
  has_custom_deadline: boolean;
  has_custom_attempts: boolean;
  exempt: boolean;
  revision_after: number | null;
  official_score: number | null;
  latest_score: number | null;
  on_time: boolean;
  late_days: number;
  submitted_at: string | null;
  latest_submission_id: number | null;
  pending_submission_id: number | null;
  wait_hours: number;
};

type AssignmentDetailData = {
  assignment: {
    id: number;
    title: string;
    kind: string;
    source: string;
    status: string;
    policy: string;
    lesson_id: number | null;
    deadline: string | null;
    max_attempts: number;
    instructions: string;
    hide_answers: boolean;
  };
  summary: {
    assigned: number;
    exempt: number;
    submitted: number;
    on_time: number;
    late: number;
    missing: number;
    overdue_missing: number;
    custom_deadline: number;
    custom_attempts: number;
    graded: number;
    awaiting_grade: number;
    needs_revision: number;
    oldest_wait_hours: number;
  };
  recipients: RecipientRow[];
  unassigned: { id: number; name: string; email: string }[];
  item_analysis: {
    order: number;
    question_id: number;
    prompt: string;
    skill: string;
    correct: number;
    wrong: number;
    total: number;
    wrong_rate: number;
  }[];
};

const STATE_LABEL: Record<string, string> = {
  todo: "Chưa nộp",
  overdue: "Quá hạn chưa nộp",
  awaiting_grade: "Chờ chấm",
  needs_revision: "Cần sửa lại",
  graded: "Đã trả điểm",
  exempt: "Được miễn",
  withdrawn: "Đã thu hồi",
};

export default function Assignments({
  detail,
  current,
  select,
  refresh,
  onRemedial,
}: {
  detail: Detail;
  current: number;
  select: (id: number) => void;
  refresh: () => Promise<void> | void;
  onRemedial?: (studentIds: number[], title: string, lessonId?: number | null) => void;
}) {
  const { t, locale } = useLanguage();
  const [data, setData] = useState<AssignmentDetailData | null>(null);
  const [subTab, setSubTab] = useState<"students" | "items" | "settings">("students");
  const [filter, setFilter] = useState("all");
  const [studentQuery, setStudentQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [flash, setFlash] = useState("");
  const [editingStudent, setEditingStudent] = useState<number | null>(null);
  const [excDeadline, setExcDeadline] = useState("");
  const [excAttempts, setExcAttempts] = useState("");
  const [excReason, setExcReason] = useState("");
  const [catchupIds, setCatchupIds] = useState<number[]>([]);
  const [catchupDeadline, setCatchupDeadline] = useState("");
  const [classDeadline, setClassDeadline] = useState("");
  const [classAttempts, setClassAttempts] = useState("");
  const [classReason, setClassReason] = useState("");
  const [withdrawReason, setWithdrawReason] = useState("");

  const classId = detail.klass.id;
  const activeId = current || detail.assignments[0]?.id || 0;

  const loadDetail = useCallback(async (id: number) => {
    if (!id) {
      setData(null);
      return;
    }
    setError("");
    try {
      const res = await api<AssignmentDetailData>(`/api/teacher/classes/${classId}/assignments/${id}`);
      setData(res);
      setClassAttempts(String(res.assignment.max_attempts));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không tải được chi tiết bài giao.");
    }
  }, [classId]);

  useEffect(() => {
    if (activeId) void loadDetail(activeId);
    else setData(null);
  }, [activeId, loadDetail]);

  async function runAction(fn: () => Promise<string>) {
    setBusy(true);
    setError("");
    setFlash("");
    try {
      const msg = await fn();
      setFlash(msg);
      await loadDetail(activeId);
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Thao tác thất bại.");
    } finally {
      setBusy(false);
    }
  }

  async function remindMissing() {
    await runAction(async () => {
      const res = await api<{ reminded: number }>(
        `/api/teacher/classes/${classId}/assignments/${activeId}/remind`,
        { method: "POST" },
      );
      return t("Đã gửi nhắc nộp cho {1} học sinh.", res.reminded);
    });
  }

  async function saveClassUpdate(e: React.FormEvent) {
    e.preventDefault();
    if (!data) return;
    const payload: Record<string, unknown> = { reason: classReason };
    if (classDeadline) payload.deadline = classDeadline;
    const parsedAttempts = Number(classAttempts);
    if (parsedAttempts > data.assignment.max_attempts) payload.max_attempts = parsedAttempts;
    await runAction(async () => {
      await api(`/api/teacher/classes/${classId}/assignments/${activeId}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      setClassDeadline("");
      setClassReason("");
      return "Đã cập nhật bài giao và thông báo cho học sinh.";
    });
  }

  async function submitCatchup(e: React.FormEvent) {
    e.preventDefault();
    if (!catchupIds.length) return;
    await runAction(async () => {
      const res = await api<{ added: number }>(
        `/api/teacher/classes/${classId}/assignments/${activeId}/recipients`,
        {
          method: "POST",
          body: JSON.stringify({ student_ids: catchupIds, deadline: catchupDeadline || null }),
        },
      );
      setCatchupIds([]);
      setCatchupDeadline("");
      return t("Đã giao bù cho {1} học sinh.", res.added);
    });
  }

  async function saveRecipientException(studentId: number, extra: Record<string, unknown> = {}) {
    const payload: Record<string, unknown> = { reason: excReason, ...extra };
    if (!Object.keys(extra).length) {
      if (excDeadline) payload.deadline = excDeadline;
      if (excAttempts) payload.max_attempts = Number(excAttempts);
    }
    await runAction(async () => {
      await api(`/api/teacher/classes/${classId}/assignments/${activeId}/recipients/${studentId}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      setEditingStudent(null);
      setExcDeadline("");
      setExcAttempts("");
      setExcReason("");
      return "Đã cập nhật ngoại lệ cho học sinh.";
    });
  }

  async function withdraw() {
    if (!data) return;
    if (!confirm(t("Thu hồi bài giao này? Học sinh sẽ không thể nộp thêm."))) return;
    await runAction(async () => {
      await api(`/api/teacher/classes/${classId}/assignments/${activeId}/withdraw`, {
        method: "POST",
        body: JSON.stringify({ reason: withdrawReason }),
      });
      setWithdrawReason("");
      return "Đã thu hồi bài giao.";
    });
  }

  if (detail.assignments.length === 0) {
    return <div className="card"><p className="muted">{t("Chưa có bài nào được giao cho lớp này.")}</p></div>;
  }

  const needle = studentQuery.trim().toLowerCase();
  const filteredRecipients = (data?.recipients ?? []).filter((r) => {
    if (needle && !`${r.name} ${r.email}`.toLowerCase().includes(needle)) return false;
    if (filter === "all") return true;
    if (filter === "missing") return r.state === "todo" || r.state === "overdue";
    if (filter === "overdue") return r.state === "overdue";
    if (filter === "awaiting") return r.state === "awaiting_grade";
    if (filter === "revision") return r.state === "needs_revision";
    if (filter === "custom") return r.has_custom_deadline || r.has_custom_attempts || r.exempt;
    if (filter === "graded") return r.state === "graded";
    return true;
  });

  const isManualKind = data?.assignment.kind === "writing" || data?.assignment.kind === "speaking";
  const gradeHref = data?.assignment.kind === "speaking"
    ? "/teacher/speaking"
    : `/teacher/writing?class_id=${classId}&assignment_id=${activeId}`;
  const submitPct = data && data.summary.assigned > 0
    ? Math.round((data.summary.submitted / data.summary.assigned) * 100)
    : 0;
  const sortedItems = [...(data?.item_analysis ?? [])].sort((a, b) => b.wrong_rate - a.wrong_rate || a.order - b.order);

  return (
    <div className={styles.workspace}>
      {flash && <p className={styles.note} role="status">{t(flash)}</p>}
      {error && <p className="alert alert-error" role="alert">{t(error)}</p>}

      <section className="card">
        <h2>{t("Danh sách bài đã giao")}</h2>
        <div className={styles.chips}>
          {detail.assignments.map((a) => (
            <button
              key={a.id}
              type="button"
              className={styles.chip}
              aria-pressed={activeId === a.id}
              onClick={() => { select(a.id); setFilter("all"); setStudentQuery(""); setEditingStudent(null); setSubTab("students"); }}
            >
              {a.title} ({a.submitted_count}/{a.assigned_count})
              {a.status === "withdrawn" ? ` · ${t("Đã thu hồi")}` : ""}
            </button>
          ))}
        </div>
      </section>

      {data && (
        <>
          <section className="card">
            <div className={styles.row}>
              <div>
                <h2>{data.assignment.title}</h2>
                <p className="muted" style={{ marginTop: 0 }}>
                  {t(isAssignmentKind(data.assignment.kind) ? ASSIGNMENT_KIND_LABELS[data.assignment.kind] : data.assignment.kind)}
                  {" · "}
                  {data.assignment.policy === "latest" ? t("Lấy điểm lượt cuối") : t("Lấy điểm cao nhất")}
                  {" · "}
                  {data.assignment.deadline
                    ? `${t("Hạn chung:")} ${assignmentDeadline(data.assignment.deadline, locale)}`
                    : t("Không có hạn nộp")}
                  {" · "}
                  {t("{1} lượt", data.assignment.max_attempts)}
                  {data.assignment.status === "withdrawn" && <strong className="wrong"> · {t("Đã thu hồi")}</strong>}
                </p>
              </div>
              <div className={styles.chips}>
                {onRemedial && (() => {
                  const weakIds = data.recipients
                    .filter((r) => !r.exempt && (r.state === "overdue" || (r.official_score !== null && r.official_score < 5)))
                    .map((r) => r.student_id);
                  if (!weakIds.length) return null;
                  return (
                    <button
                      type="button"
                      className="btn ghost sm"
                      onClick={() => onRemedial(weakIds, t("Bổ trợ: {1}", data.assignment.title), data.assignment.lesson_id)}
                    >
                      {t("Giao bài bổ trợ ({1} em)", weakIds.length)}
                    </button>
                  );
                })()}
                {data.summary.missing > 0 && data.assignment.status === "published" && (
                  <button type="button" className="btn sm" disabled={busy} onClick={remindMissing}>
                    {t("Nhắc {1} học sinh chưa nộp", data.summary.missing)}
                  </button>
                )}
                {data.summary.awaiting_grade > 0 && (
                  <Link className="btn sm" href={gradeHref}>
                    {t("Chấm tiếp {1} bài", data.summary.awaiting_grade)}
                  </Link>
                )}
                {data.summary.custom_deadline > 0 && (
                  <button type="button" className="btn ghost sm" onClick={() => { setSubTab("students"); setFilter("custom"); }}>
                    {t("Xem {1} hạn riêng", data.summary.custom_deadline)}
                  </button>
                )}
              </div>
            </div>

            <div style={{ margin: ".5rem 0 .8rem" }}>
              <div className="row-between" style={{ fontSize: ".9rem" }}>
                <strong>{data.summary.submitted}/{data.summary.assigned} {t("học sinh đã nộp")} ({submitPct}%)</strong>
                <span className="muted">
                  {data.summary.on_time} {t("đúng hạn")} · {data.summary.late} {t("muộn")} · {data.summary.overdue_missing} {t("quá hạn")}
                </span>
              </div>
              <div className="progress-track">
                <div className={`progress-fill${submitPct === 100 ? " done" : ""}`} style={{ width: `${submitPct}%` }} />
              </div>
            </div>

            <div className={styles.kpi}>
              <div className={styles.kpiBox}>
                <div className={styles.kpiVal}>{data.summary.assigned}</div>
                <div className={styles.kpiLab}>{t("Học sinh được giao")}</div>
              </div>
              <div className={styles.kpiBox}>
                <div className={styles.kpiVal}>{data.summary.submitted}</div>
                <div className={styles.kpiLab}>{t("Đã nộp")}</div>
              </div>
              <div className={styles.kpiBox}>
                <div className={styles.kpiVal}>{data.summary.overdue_missing}</div>
                <div className={styles.kpiLab}>{t("Quá hạn chưa nộp")}</div>
              </div>
              <div className={styles.kpiBox}>
                <div className={styles.kpiVal}>{data.summary.graded}</div>
                <div className={styles.kpiLab}>{t("Đã trả điểm")}</div>
              </div>
              <div className={styles.kpiBox}>
                <div className={styles.kpiVal}>{data.summary.awaiting_grade}</div>
                <div className={styles.kpiLab}>
                  {t("Đang chờ chấm")}
                  {data.summary.oldest_wait_hours > 0 ? ` (${t("lâu nhất {1} giờ", data.summary.oldest_wait_hours)})` : ""}
                </div>
              </div>
            </div>
          </section>

          <div className="rail" role="tablist" aria-label={t("Chi tiết bài giao")}>
            <button type="button" className="rail-btn" aria-pressed={subTab === "students"} onClick={() => setSubTab("students")}>
              {t("Học sinh")} ({data.recipients.length})
            </button>
            {data.item_analysis.length > 0 && (
              <button type="button" className="rail-btn" aria-pressed={subTab === "items"} onClick={() => setSubTab("items")}>
                {t("Câu hỏi hay sai")} ({data.item_analysis.length})
              </button>
            )}
            {data.assignment.status === "published" && (
              <button type="button" className="rail-btn" aria-pressed={subTab === "settings"} onClick={() => setSubTab("settings")}>
                {t("Cài đặt & giao bù")}
              </button>
            )}
          </div>

          {subTab === "students" && (
            <section className="card">
              <div className={styles.row} style={{ marginBottom: ".5rem" }}>
                <h2 style={{ margin: 0 }}>{t("Theo dõi từng học sinh")} ({filteredRecipients.length}/{data.recipients.length})</h2>
                <input
                  type="search"
                  value={studentQuery}
                  onChange={(e) => setStudentQuery(e.target.value)}
                  placeholder={t("Tìm tên hoặc email học sinh…")}
                  aria-label={t("Tìm tên hoặc email học sinh")}
                  style={{ maxWidth: "280px", width: "100%", padding: ".45rem .7rem", border: "1px solid var(--line)", borderRadius: "10px", font: "inherit" }}
                />
              </div>
              <div className={styles.chips}>
                {[
                  ["all", t("Tất cả")],
                  ["missing", `${t("Chưa nộp")} (${data.summary.missing})`],
                  ["overdue", `${t("Quá hạn")} (${data.summary.overdue_missing})`],
                  ["awaiting", `${t("Chờ chấm")} (${data.summary.awaiting_grade})`],
                  ["revision", `${t("Cần sửa")} (${data.summary.needs_revision})`],
                  ["custom", `${t("Hạn riêng / Miễn")} (${data.summary.custom_deadline + data.summary.exempt})`],
                  ["graded", `${t("Đã trả")} (${data.summary.graded})`],
                ].map(([k, label]) => (
                  <button key={k} type="button" className={styles.chip}
                    aria-pressed={filter === k} onClick={() => setFilter(k)}>{label}</button>
                ))}
              </div>

              {filteredRecipients.length === 0 ? (
                <p className="muted">{t("Không có học sinh nào trong nhóm lọc này.")}</p>
              ) : (
                filteredRecipients.map((r) => (
                  <div key={r.student_id} className={styles.item}>
                    <div className={styles.row}>
                      <div>
                        <strong>{r.name}</strong>{" "}
                        <span className={`tag ${r.state === "overdue" || r.state === "needs_revision" ? "warn" : r.state === "graded" ? "ok" : ""}`}>
                          {t(STATE_LABEL[r.state] ?? r.state)}
                        </span>
                        <div className="meta-row muted" style={{ fontSize: ".88rem", marginTop: ".2rem" }}>
                          {r.credited && <span className="tag">{t("Lượt đầu từ tự luyện")}</span>}
                          <span>{t("Lượt:")} {r.attempts_used}/{r.max_attempts}</span>
                          {r.official_score !== null && <b>{r.official_score}/10</b>}
                          {r.has_custom_deadline && r.deadline && <span>{t("Hạn riêng:")} {assignmentDeadline(r.deadline, locale)}</span>}
                          {r.late_days > 0 && <span className="wrong">{t("trễ {1} ngày", r.late_days)}</span>}
                        </div>
                      </div>
                      <div className={styles.chips}>
                        {r.pending_submission_id && isManualKind && (
                          <Link
                            className="btn sm"
                            href={data.assignment.kind === "speaking"
                              ? `/teacher/speaking/${r.pending_submission_id}`
                              : `/teacher/writing?class_id=${classId}&assignment_id=${activeId}&submission_id=${r.pending_submission_id}`}
                          >
                            {t("Chấm bài →")}
                          </Link>
                        )}
                        {data.assignment.source === "teacher" && data.assignment.status === "published" && (
                          <button
                            type="button"
                            className="btn ghost sm"
                            onClick={() => {
                              setEditingStudent(editingStudent === r.student_id ? null : r.student_id);
                              setExcDeadline("");
                              setExcAttempts(String(r.max_attempts));
                              setExcReason("");
                            }}
                          >
                            {editingStudent === r.student_id ? t("Đóng") : t("Ngoại lệ / Gia hạn")}
                          </button>
                        )}
                      </div>
                    </div>

                    {editingStudent === r.student_id && (
                      <div className={styles.group}>
                        <p className="muted" style={{ marginTop: 0, fontSize: ".88rem" }}>
                          {r.email}
                          {r.deadline ? ` · ${t("Hạn hiện tại:")} ${assignmentDeadline(r.deadline, locale)}` : ""}
                        </p>
                        <div className={styles.grid}>
                          <label>{t("Dời hạn riêng (giờ Việt Nam)")}
                            <input type="datetime-local" value={excDeadline} onChange={(e) => setExcDeadline(e.target.value)} />
                          </label>
                          <label>{t("Tổng lượt riêng")}
                            <input type="number" min={1} max={100} value={excAttempts} onChange={(e) => setExcAttempts(e.target.value)} />
                          </label>
                          <label>{t("Lý do (lưu nhật ký)")}
                            <input value={excReason} onChange={(e) => setExcReason(e.target.value)} placeholder={t("VD: Nghỉ ốm có phép")} />
                          </label>
                        </div>
                        <div className={styles.chips}>
                          <button type="button" className="btn sm" disabled={busy}
                            onClick={() => saveRecipientException(r.student_id)}>{t("Lưu hạn / lượt riêng")}</button>
                          <button type="button" className="btn ghost sm" disabled={busy}
                            onClick={() => saveRecipientException(r.student_id, { exempt: !r.exempt })}>
                            {r.exempt ? t("Bỏ miễn bài") : t("Miễn bài")}
                          </button>
                          {r.attempts_used > 0 && (
                            <button type="button" className="btn ghost sm" disabled={busy}
                              onClick={() => saveRecipientException(r.student_id, { request_revision: true })}>
                              {t("Yêu cầu sửa & nộp lại")}
                            </button>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                ))
              )}
            </section>
          )}

          {subTab === "items" && data.item_analysis.length > 0 && (
            <section className="card">
              <h2>{t("Phân tích câu hỏi ở lượt nộp đầu tiên")}</h2>
              <p className="muted" style={{ marginTop: 0 }}>{t("Sắp xếp ưu tiên câu nhiều học sinh làm sai nhất.")}</p>
              <table className="table responsive-cards">
                <thead>
                  <tr><th>#</th><th>{t("Câu hỏi")}</th><th>{t("Kỹ năng")}</th><th>{t("Sai / Tổng")}</th></tr>
                </thead>
                <tbody>
                  {sortedItems.map((item) => (
                    <tr key={item.question_id}>
                      <td data-label="#">{item.order}</td>
                      <td className="card-title-cell">{item.order}. {item.prompt}</td>
                      <td data-label={t("Kỹ năng")}>{t(skillLabels[item.skill] ?? item.skill)}</td>
                      <td data-label={t("Sai / Tổng")} className={item.wrong_rate >= 50 ? "wrong" : ""}>
                        {item.wrong}/{item.total} ({item.wrong_rate}%)
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}

          {subTab === "settings" && data.assignment.status === "published" && (
            <>
              {data.unassigned.length > 0 && (
                <section className="card form">
                  <h2>{t("Giao bù cho học sinh mới vào lớp")} ({data.unassigned.length})</h2>
                  <form onSubmit={submitCatchup}>
                    <div className={styles.grid}>
                      {data.unassigned.map((s) => (
                        <label key={s.id} className={styles.check}>
                          <input
                            type="checkbox"
                            checked={catchupIds.includes(s.id)}
                            onChange={(e) => setCatchupIds((prev) =>
                              e.target.checked ? [...prev, s.id] : prev.filter((id) => id !== s.id))}
                          />
                          <span>{s.name}<br /><small className="muted">{s.email}</small></span>
                        </label>
                      ))}
                    </div>
                    <label>{t("Hạn nộp riêng cho nhóm giao bù (tuỳ chọn)")}
                      <input type="datetime-local" value={catchupDeadline} onChange={(e) => setCatchupDeadline(e.target.value)} />
                    </label>
                    <button type="submit" disabled={busy || !catchupIds.length}>{t("Giao bù bài này")}</button>
                  </form>
                </section>
              )}

              <section className="card form">
                <h2>{t("Điều chỉnh chung cho cả lớp")}</h2>
                <form onSubmit={saveClassUpdate}>
                  <div className={styles.grid}>
                    <label>{t("Đổi hạn nộp chung (giờ Việt Nam)")}
                      <input type="datetime-local" value={classDeadline} onChange={(e) => setClassDeadline(e.target.value)} />
                    </label>
                    <label>{t("Tăng tổng lượt cho cả lớp")}
                      <input type="number" min={data.assignment.max_attempts} max={100}
                        value={classAttempts} onChange={(e) => setClassAttempts(e.target.value)} />
                    </label>
                    <label>{t("Lý do điều chỉnh")}
                      <input value={classReason} onChange={(e) => setClassReason(e.target.value)} />
                    </label>
                  </div>
                  <button type="submit" disabled={busy}>{t("Lưu thay đổi chung")}</button>
                </form>

                <div className="danger-box">
                  <h3 style={{ marginTop: 0, color: "var(--red)" }}>{t("Thu hồi bài giao")}</h3>
                  <p className="muted" style={{ marginTop: 0 }}>
                    {t("Bài thu hồi sẽ ẩn khỏi danh sách cần làm của học sinh và không nhận bài nộp mới.")}
                  </p>
                  <label>{t("Lý do thu hồi (bắt buộc ≥ 10 ký tự nếu đã có học sinh nộp)")}
                    <input value={withdrawReason} onChange={(e) => setWithdrawReason(e.target.value)}
                      placeholder={t("VD: Giao nhầm đề Unit 1, thay bằng bài mới")} />
                  </label>
                  <button type="button" className="btn danger" disabled={busy} onClick={withdraw}>
                    {t("Thu hồi bài giao")}
                  </button>
                </div>
              </section>
            </>
          )}
        </>
      )}
    </div>
  );
}
