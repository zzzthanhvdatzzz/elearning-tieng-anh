"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { API, api, ApiError } from "@/lib/api";

type Report = {
  klass: { id: number; name: string };
  students: number;
  class_avg: number | null;
  lesson_completion: { lesson_id: number; title: string; done: number; total: number; percent: number | null }[];
  assignment_summary?: {
    assignment_id: number;
    title: string;
    kind: string;
    policy: string;
    assigned: number;
    submitted: number;
    on_time: number;
    late: number;
    overdue_missing: number;
    awaiting_grade: number;
    graded: number;
  }[];
  rows: {
    id: number;
    name: string;
    submitted_assignments?: number;
    attempts: number;
    overdue_missing?: number;
    avg: number | null;
    minutes: number;
    reasons?: string[];
    needs_help: boolean;
  }[];
};

export default function ReportView({ classId }: { classId: string }) {
  const { t } = useLanguage();
  const router = useRouter();
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Report>(`/api/teacher/classes/${classId}/report`)
      .then(setReport)
      .catch((err) => {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải báo cáo");
      });
  }, [classId, router]);

  if (error) return <div className="alert alert-error">{t(error)}</div>;
  if (!report) return <p className="muted">{t("Đang tải báo cáo…")}</p>;

  const help = report.rows.filter((r) => r.needs_help);

  return (
    <>
      <p className="muted"><Link href={`/teacher/classes?class_id=${classId}`}>{t("← Về lớp của tôi")}</Link></p>
      <h1>{t("Báo cáo lớp") + " "}{report.klass.name}</h1>
      <p>{report.students}{" " + t("học sinh · điểm trung bình lớp")}{" "}
        <b>{report.class_avg ?? "—"}</b> / 10</p>

      {help.length > 0 && (
        <div className="card">
          <h2>{t("Cần hỗ trợ / can thiệp (")}{help.length})</h2>
          <ul>
            {help.map((r) => (
              <li key={r.id}>
                <b>{r.name}</b> — {r.reasons?.length ? r.reasons.join(" · ") : `${r.avg}/10`}
              </li>
            ))}
          </ul>
        </div>
      )}

      {report.assignment_summary && report.assignment_summary.length > 0 && (
        <section className="card">
          <h2>{t("Tình hình từng bài đã giao")}</h2>
          <table className="table">
            <thead>
              <tr>
                <th>{t("Bài giao")}</th>
                <th>{t("Đã nộp / Được giao")}</th>
                <th>{t("Quá hạn chưa nộp")}</th>
                <th>{t("Chờ chấm")}</th>
              </tr>
            </thead>
            <tbody>
              {report.assignment_summary.map((a) => (
                <tr key={a.assignment_id}>
                  <td>
                    <Link href={`/teacher/classes?class_id=${classId}&assignment_id=${a.assignment_id}`}>
                      {a.title}
                    </Link>
                  </td>
                  <td>{a.submitted}/{a.assigned} ({a.on_time} {t("đúng hạn")}, {a.late} {t("muộn")})</td>
                  <td className={a.overdue_missing > 0 ? "wrong" : ""}>{a.overdue_missing}</td>
                  <td>{a.awaiting_grade}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <div className="card">
        <h2>{t("Bảng tổng hợp học sinh")}</h2>
        {report.rows.length === 0 ? <p className="muted">{t("Lớp chưa có học sinh.")}</p> : (
          <table className="table">
            <thead>
              <tr>
                <th>{t("Học sinh")}</th>
                <th>{t("Bài đã nộp")}</th>
                <th>{t("Lượt nộp")}</th>
                <th>{t("Thiếu quá hạn")}</th>
                <th>{t("Điểm TB")}</th>
                <th>{t("Phút học")}</th>
              </tr>
            </thead>
            <tbody>
              {report.rows.map((r) => (
                <tr key={r.id}>
                  <td>{r.name}</td>
                  <td>{r.submitted_assignments ?? r.attempts}</td>
                  <td>{r.attempts}</td>
                  <td className={(r.overdue_missing ?? 0) > 0 ? "wrong" : ""}>{r.overdue_missing ?? 0}</td>
                  <td>{r.avg !== null && r.avg < 5 ? <span className="wrong">{r.avg}</span> : (r.avg ?? "—")}</td>
                  <td>{r.minutes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <section className="card">
        <h2>{t("Tiến độ học liệu theo bài học (tách riêng bài nộp)")}</h2>
        <ul>{report.lesson_completion.map((row) => (
          <li key={row.lesson_id}>{row.title}: {row.done}/{row.total}{" · "}{row.percent === null ? "—" : row.percent + "%"}</li>
        ))}</ul>
      </section>
      <p style={{ marginTop: "1rem" }}>
        <a className="btn ghost" href={`${API}/api/teacher/classes/${classId}/report.xlsx`}>{t("⬇ Tải bảng điểm (.xlsx)")}</a>
      </p>
    </>
  );
}
