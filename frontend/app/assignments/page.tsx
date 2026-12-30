"use client";

import { useLanguage } from "@/lib/language";
import { ASSIGNMENT_KIND_LABELS, assignmentDeadline, assignmentHref, isAssignmentKind } from "@/lib/assignments";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type Todo = {
  id: number; title: string; kind: string; lesson_id: number | null; standalone_practice?: boolean;
  status?: string; state?: string; policy?: string;
  deadline: string | null; max_attempts: number;
  credited?: boolean; attempts_used: number; attempts_left: number;
  best: number | null; official_score?: number | null; latest_score?: number | null;
  submitted?: boolean; on_time?: boolean; overdue: boolean;
  awaiting_grade?: boolean; needs_revision?: boolean;
};

const STATE_BADGE: Record<string, string> = {
  todo: "Cần làm",
  overdue: "(quá hạn)",
  awaiting_grade: "Đang chờ chấm",
  needs_revision: "Cần sửa lại",
  graded: "Đã trả điểm",
  withdrawn: "Đã thu hồi",
  exempt: "Được miễn",
};

export default function AssignmentsPage() {
  const { t, locale } = useLanguage();
  const router = useRouter();
  const [items, setItems] = useState<Todo[] | null>(null);
  const [tab, setTab] = useState<"all" | "todo" | "done">("all");
  const [highlightId, setHighlightId] = useState<number>(0);
  const [error, setError] = useState("");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const hl = Number(params.get("highlight"));
    if (Number.isSafeInteger(hl) && hl > 0) setHighlightId(hl);
    api<{ items: Todo[] }>("/api/assignments")
      .then((d) => setItems(d.items))
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải danh sách");
      });
  }, [router]);

  if (error) return <div className="alert alert-error">{t(error)}</div>;
  if (!items) return <p className="muted">{t("Đang tải…")}</p>;

  const needsAction = items.filter((a) => !a.submitted || a.needs_revision);
  const submittedItems = items.filter((a) => a.submitted && !a.needs_revision);
  const visible = tab === "todo" ? needsAction : tab === "done" ? submittedItems : items;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t("Bài được giao")}</h1>
          <p className="muted" style={{ margin: 0 }}>
            {t("{1} bài cần làm · {2} bài đã nộp", needsAction.length, submittedItems.length)}
          </p>
        </div>
      </div>

      {items.length > 0 && (
        <div className="rail" role="group" aria-label={t("Lọc bài được giao")}>
          <button type="button" className="rail-btn" aria-pressed={tab === "all"} onClick={() => setTab("all")}>
            {t("Tất cả")} ({items.length})
          </button>
          <button type="button" className="rail-btn" aria-pressed={tab === "todo"} onClick={() => setTab("todo")}>
            {t("Cần làm")} ({needsAction.length})
          </button>
          <button type="button" className="rail-btn" aria-pressed={tab === "done"} onClick={() => setTab("done")}>
            {t("Đã nộp")} ({submittedItems.length})
          </button>
        </div>
      )}

      {visible.length === 0 ? (
        <div className="card">
          <p>
            {items.length === 0
              ? t("Chưa có bài nào được giao cho lớp của bạn.")
              : t("Không có bài nào trong mục này.")}
          </p>
        </div>
      ) : (
        <table className="table responsive-cards">
          <thead>
            <tr>
              <th>{t("Bài")}</th>
              <th>{t("Hạn nộp")}</th>
              <th>{t("Lượt")}</th>
              <th>{t("Điểm chính thức")}</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {visible.map((assignment) => {
              const href = assignmentHref(assignment);
              const score = assignment.official_score ?? assignment.best;
              const isWithdrawn = assignment.status === "withdrawn" || assignment.state === "withdrawn";
              const isExempt = assignment.state === "exempt";
              const policyHint = assignment.policy === "latest" ? t("lượt cuối") : t("cao nhất");
              const stateKey = assignment.state ?? (assignment.overdue ? "overdue" : "todo");
              return (
                <tr key={assignment.id} style={highlightId === assignment.id ? { outline: "2px solid var(--blue)" } : undefined}>
                  <td className="card-title-cell">
                    <div>{t(assignment.title)}</div>
                    <small className={assignment.overdue || assignment.needs_revision ? "wrong" : "muted"}>
                      {isAssignmentKind(assignment.kind) ? `${t(ASSIGNMENT_KIND_LABELS[assignment.kind])} · ` : `${t(assignment.kind)} · `}
                      {t(STATE_BADGE[stateKey] ?? "")}
                      {assignment.credited && <b> · {t("Lượt đầu từ tự luyện")}</b>}
                      {assignment.policy ? ` · ${policyHint}` : ""}
                    </small>
                  </td>
                  <td data-label={t("Hạn nộp")}>
                    <span>
                      {assignment.deadline ? assignmentDeadline(assignment.deadline, locale) : <span className="muted">{t("Không hạn")}</span>}
                      {assignment.overdue && !assignment.submitted && <span className="wrong">{" " + t("(quá hạn)")}</span>}
                    </span>
                  </td>
                  <td data-label={t("Lượt")}>{assignment.attempts_used}/{assignment.max_attempts}</td>
                  <td data-label={t("Điểm chính thức")}>
                    {score !== null && score !== undefined
                      ? <b>{score}/10</b>
                      : assignment.awaiting_grade
                        ? <span className="muted">{t("Đang chờ chấm")}</span>
                        : "—"}
                  </td>
                  <td className="card-actions-cell">
                    <div className="assignment-actions">
                      {assignment.attempts_used > 0 && assignment.state === "graded" && (
                        <Link className="btn assignment-result" href={`/assignments/${assignment.id}/result`}>
                          {t("Xem kết quả")}
                        </Link>
                      )}
                      {isWithdrawn ? (
                        <span className="muted">{t("Đã thu hồi")}</span>
                      ) : isExempt ? (
                        <span className="muted">{t("Được miễn")}</span>
                      ) : assignment.attempts_left <= 0 ? (
                        <span className="wrong">{t("Hết lượt làm bài")}</span>
                      ) : !href ? (
                        <span className="muted">{t("Giáo viên chưa gắn bài học")}</span>
                      ) : assignment.needs_revision ? (
                        <a href={href} className="btn">{t("Sửa & nộp lại")}</a>
                      ) : assignment.attempts_used > 0 ? (
                        <a href={href} className="btn">{t("Làm lại")}</a>
                      ) : (
                        <Link className="btn" href={href}>{t("Làm bài →")}</Link>
                      )}
                      {assignment.attempts_used > 0 && assignment.state !== "graded" && (
                        <Link className="btn assignment-result" href={`/assignments/${assignment.id}/result`}>
                          {t("Xem kết quả")}
                        </Link>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}

      <div className="card" style={{ marginTop: "1rem" }}>
        <p className="muted" style={{ margin: 0 }}>
          {t("Muốn luyện thêm mà không trừ lượt bài giao?")}{" "}
          <Link href="/units"><strong>{t("Đến phần tự luyện →")}</strong></Link>
        </p>
      </div>
    </>
  );
}
