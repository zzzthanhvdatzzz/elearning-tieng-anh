"use client";

import { useLanguage } from "@/lib/language";
import { assignmentDeadline, assignmentHref } from "@/lib/assignments";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type Todo = {
  id: number; title: string; kind: string; lesson_id: number | null;
  deadline: string | null; max_attempts: number;
  attempts_used: number; attempts_left: number; best: number | null; overdue: boolean;
};

export default function AssignmentsPage() {
  const { t, locale } = useLanguage();
  const router = useRouter();
  const [items, setItems] = useState<Todo[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ items: Todo[] }>("/api/assignments")
      .then((d) => setItems(d.items))
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải danh sách");
      });
  }, [router]);

  if (error) return <div className="alert alert-error">{t(error)}</div>;
  if (!items) return <p className="muted">{t("Đang tải…")}</p>;

  return (
    <>
      <h1>{t("Bài được giao")}</h1>
      {items.length === 0 ? (
        <div className="card"><p>{t("Chưa có bài nào được giao cho lớp của bạn.")}</p></div>
      ) : (
        <table className="table">
          <thead>
            <tr><th>{t("Bài")}</th><th>{t("Hạn nộp")}</th><th>{t("Lượt")}</th><th>{t("Điểm cao nhất")}</th><th></th></tr>
          </thead>
          <tbody>
            {items.map((assignment) => {
              const href = assignmentHref(assignment);
              return (
                <tr key={assignment.id}>
                  <td>{assignment.title}</td>
                  <td>
                    {assignment.deadline ? assignmentDeadline(assignment.deadline, locale) : <span className="muted">{t("không hạn")}</span>}
                    {assignment.overdue && assignment.best === null && <span className="wrong">{" " + t("(quá hạn)")}</span>}
                  </td>
                  <td>{assignment.attempts_used}/{assignment.max_attempts}</td>
                  <td>{assignment.best ?? "—"}</td>
                  <td>
                    <div className="assignment-actions">
                      {assignment.attempts_left <= 0 ? (
                        <span className="wrong">{t("Hết lượt làm bài")}</span>
                      ) : !href ? (
                        <span className="muted">{t("Giáo viên chưa gắn bài học")}</span>
                      ) : assignment.attempts_used > 0 ? (
                        // Restart the exercise with a fresh page so a previously rendered result is cleared.
                        <a href={href} className="btn">{t("Làm lại")}</a>
                      ) : (
                        <Link href={href}>{t("Làm bài →")}</Link>
                      )}
                      {assignment.attempts_used > 0 && (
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
    </>
  );
}
