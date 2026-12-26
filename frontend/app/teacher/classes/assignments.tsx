"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { api, ApiError } from "@/lib/api";
import { assignmentDeadline } from "@/lib/assignments";
import { useLanguage } from "@/lib/language";
import { skillLabels } from "@/lib/messages";
import type { Detail } from "./page";
import styles from "./classes.module.css";

type RecipientRow = {
  student_id: number;
  name: string;
  email: string;
  state: string;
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

const KIND_LABEL: Record<string, string> = {
  practice: "Trắc nghiệm",
  writing: "Viết",
  speaking: "Nói",
};

export default function Assignments({
  detail,
  current,
  select,
  refresh,
}: {
  detail: Detail;
  current: number;
  select: (id: number) => void;
  refresh: () => Promise<void> | void;
}) {
  const { t, locale } = useLanguage();
  const [data, setData] = useState<AssignmentDetailData | null>(null);
  const [filter, setFilter] = useState("all");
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

  const filteredRecipients = (data?.recipients ?? []).filter((r) => {
    if (filter === "all") return true;
    if (filter === "missing") return r.state === "todo" || r.state === "overdue";
    if (filter === "overdue") return r.state === "overdue";
    if (filter === "awaiting") return r.state === "awaiting_grade";
    if (filter === "revision") return r.state === "needs_revision";
    if (filter === "custom") return r.has_custom_deadline || r.has_custom_attempts || r.exempt;
    if (filter === "graded") return r.state === "graded";
    return true;
  });

  const gradeHref = data?.assignment.kind === "speaking" ? "/teacher/speaking" : "/teacher/writing";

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
              onClick={() => { select(a.id); setFilter("all"); setEditingStudent(null); }}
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
                <p className="muted">
                  {t(KIND_LABEL[data.assignment.kind] ?? data.assignment.kind)}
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
                {data.summary.missing > 0 && data.assignment.status === "published" && (
                  <button type="button" className="btn" disabled={busy} onClick={remindMissing}>
                    {t("Nhắc {1} học sinh chưa nộp", data.summary.missing)}
                  </button>
                )}
                {data.summary.awaiting_grade > 0 && (
                  <Link className="btn" href={gradeHref}>
                    {t("Chấm tiếp {1} bài", data.summary.awaiting_grade)}
                  </Link>
                )}
                {data.summary.custom_deadline > 0 && (
                  <button type="button" className="btn ghost" onClick={() => setFilter("custom")}>
                    {t("Xem {1} hạn riêng", data.summary.custom_deadline)}
                  </button>
                )}
              </div>
            </div>

            <div className={styles.kpi}>
              <div className={styles.kpiBox}>
                <div className={styles.kpiVal}>{data.summary.assigned}</div>
                <div className={styles.kpiLab}>{t("Học sinh được giao")}</div>
              </div>
              <div className={styles.kpiBox}>
                <div className={styles.kpiVal}>{data.summary.submitted}</div>
                <div className={styles.kpiLab}>
                  {t("Đã nộp")} ({data.summary.on_time} {t("đúng hạn")}, {data.summary.late} {t("muộn")})
                </div>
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

          <section className="card">
            <h2>{t("Theo dõi từng học sinh")} ({filteredRecipients.length}/{data.recipients.length})</h2>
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
                      <strong>{r.name}</strong> <span className="muted">· {r.email}</span><br />
                      <span className={r.state === "overdue" ? "wrong" : r.state === "graded" ? "done" : "muted"}>
                        {t(STATE_LABEL[r.state] ?? r.state)}
                      </span>
                      {" · "}
                      {t("Lượt:")} {r.attempts_used}/{r.max_attempts}
                      {r.official_score !== null && <> · <b>{t("Điểm chính thức:")} {r.official_score}/10</b></>}
                      {r.latest_score !== null && r.latest_score !== r.official_score && (
                        <span className="muted"> ({t("lượt gần nhất:")} {r.latest_score})</span>
                      )}
                      {r.deadline && (
                        <span className="muted">
                          {" · "}
                          {r.has_custom_deadline ? t("Hạn riêng:") : t("Hạn:")} {assignmentDeadline(r.deadline, locale)}
                        </span>
                      )}
                      {r.late_days > 0 && <span className="wrong"> · {t("trễ {1} ngày", r.late_days)}</span>}
                    </div>
                    {data.assignment.source === "teacher" && data.assignment.status === "published" && (
                      <button
                        type="button"
                        className="link"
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

                  {editingStudent === r.student_id && (
                    <div className={styles.group}>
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
                        <button type="button" className="btn" disabled={busy}
                          onClick={() => saveRecipientException(r.student_id)}>{t("Lưu hạn / lượt riêng")}</button>
                        <button type="button" className="btn ghost" disabled={busy}
                          onClick={() => saveRecipientException(r.student_id, { exempt: !r.exempt })}>
                          {r.exempt ? t("Bỏ miễn bài") : t("Miễn bài")}
                        </button>
                        {r.attempts_used > 0 && (
                          <button type="button" className="btn ghost" disabled={busy}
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

          {data.item_analysis.length > 0 && (
            <section className="card">
              <h2>{t("Phân tích câu hỏi ở lượt nộp đầu tiên")}</h2>
              <table className="table">
                <thead>
                  <tr><th>#</th><th>{t("Câu hỏi")}</th><th>{t("Kỹ năng")}</th><th>{t("Sai / Tổng")}</th></tr>
                </thead>
                <tbody>
                  {data.item_analysis.map((item) => (
                    <tr key={item.question_id}>
                      <td>{item.order}</td>
                      <td>{item.prompt}</td>
                      <td>{t(skillLabels[item.skill] ?? item.skill)}</td>
                      <td className={item.wrong_rate >= 50 ? "wrong" : ""}>
                        {item.wrong}/{item.total} ({item.wrong_rate}%)
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}

          {data.unassigned.length > 0 && data.assignment.status === "published" && (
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
                      <span>{s.name}<br /><small>{s.email}</small></span>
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

          {data.assignment.status === "published" && (
            <details className="card form">
              <summary><strong>{t("Điều chỉnh chung hoặc thu hồi bài giao")}</strong></summary>
              <form onSubmit={saveClassUpdate} style={{ marginTop: ".75rem" }}>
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
              <hr style={{ margin: "1rem 0", borderColor: "var(--line-2)" }} />
              <label>{t("Lý do thu hồi (bắt buộc ≥ 10 ký tự nếu đã có học sinh nộp)")}
                <input value={withdrawReason} onChange={(e) => setWithdrawReason(e.target.value)}
                  placeholder={t("VD: Giao nhầm đề Unit 1, thay bằng bài mới")} />
              </label>
              <button type="button" className="btn ghost" disabled={busy} onClick={withdraw}>
                {t("Thu hồi bài giao")}
              </button>
            </details>
          )}
        </>
      )}
    </div>
  );
}
