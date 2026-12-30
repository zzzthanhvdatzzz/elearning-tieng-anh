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
  const [tab, setTab] = useState<"assignments" | "students" | "lessons">("assignments");
  const [error, setError] = useState("");

  useEffect(() => {
    api<Report>(`/api/teacher/classes/${classId}/report`)
      .then((d) => {
        setReport(d);
        if (!d.assignment_summary?.length) setTab("students");
      })
      .catch((err) => {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải báo cáo");
      });
  }, [classId, router]);

  if (error) return <div className="alert alert-error">{t(error)}</div>;
  if (!report) return <p className="muted">{t("Đang tải báo cáo…")}</p>;

  const help = report.rows.filter((r) => r.needs_help);
  const assignments = report.assignment_summary ?? [];
  const totalOverdue = assignments.reduce((acc, a) => acc + a.overdue_missing, 0);
  const totalAwaiting = assignments.reduce((acc, a) => acc + a.awaiting_grade, 0);

  return (
    <>
      <p className="muted" style={{ marginBottom: ".25rem" }}>
        <Link href={`/teacher/classes?class_id=${classId}`}>{t("← Về lớp của tôi")}</Link>
      </p>

      <div className="page-head">
        <div>
          <h1>{t("Báo cáo lớp")} {report.klass.name}</h1>
          <p className="sub-meta">
            {report.students} {t("học sinh")}.{" "}
            {report.class_avg !== null
              ? <>{t("Điểm trung bình lớp:")} <b>{report.class_avg}/10</b></>
              : t("Chưa có bài được chấm để tính điểm trung bình.")}
          </p>
        </div>
        <div style={{ display: "flex", gap: ".45rem", flexWrap: "wrap" }}>
          <a className="btn sm" href={`${API}/api/teacher/classes/${classId}/report.xlsx`}>
            {t("Tải bảng điểm (.xlsx)")}
          </a>
          <a className="btn ghost sm" href={`${API}/api/teacher/classes/${classId}/report.csv`}>
            {t("Xuất CSV")}
          </a>
        </div>
      </div>

      {/* Tóm tắt việc cần xử lý ngay */}
      <div className="card-list">
        {(totalOverdue > 0 || totalAwaiting > 0) && (
          <div className="item-card item-card-urgent">
            <div className="item-card-head">
              <strong>
                {totalAwaiting > 0 ? t("{1} bài chờ chấm", totalAwaiting) : t("0 bài chờ chấm")}
                {" · "}
                {totalOverdue > 0 ? t("{1} lượt quá hạn chưa nộp", totalOverdue) : t("Chưa có học sinh quá hạn")}
              </strong>
            </div>
            <div className="item-card-actions">
              {totalAwaiting > 0 && (
                <Link className="btn sm" href={`/teacher/writing?class_id=${classId}`}>{t("Mở hàng đợi chấm →")}</Link>
              )}
              {totalOverdue > 0 && (
                <Link className="btn ghost sm" href={`/teacher/classes?class_id=${classId}&tab=published`}>
                  {t("Xem bài quá hạn & nhắc nộp")}
                </Link>
              )}
            </div>
          </div>
        )}

        {help.length > 0 && (
          <div className="item-card">
            <div className="item-card-head">
              <h2 style={{ margin: 0 }}>{t("Cần hỗ trợ / can thiệp")} ({help.length})</h2>
              <Link
                className="btn sm"
                href={`/teacher/classes?class_id=${classId}&remedial_students=${help.map((r) => r.id).join(",")}&remedial_title=${encodeURIComponent(t("Bổ trợ lớp {1}", report.klass.name))}`}
              >
                {t("Giao bài bổ trợ nhóm này")}
              </Link>
            </div>
            <ul style={{ margin: ".35rem 0 0", paddingLeft: "1.2rem" }}>
              {help.map((r) => (
                <li key={r.id}>
                  <b>{r.name}:</b> {r.reasons?.length ? r.reasons.map((rs) => t(rs)).join(", ") : `${r.avg}/10`}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* Tách 3 góc nhìn: Bài giao | Học sinh | Học liệu */}
      <div className="rail" role="tablist" aria-label={t("Góc nhìn báo cáo lớp")}>
        <button type="button" className="rail-btn" aria-pressed={tab === "assignments"} onClick={() => setTab("assignments")}>
          {t("Bài giao")} ({assignments.length})
        </button>
        <button type="button" className="rail-btn" aria-pressed={tab === "students"} onClick={() => setTab("students")}>
          {t("Học sinh")} ({report.rows.length})
        </button>
        <button type="button" className="rail-btn" aria-pressed={tab === "lessons"} onClick={() => setTab("lessons")}>
          {t("Học liệu")} ({report.lesson_completion.length})
        </button>
      </div>

      {tab === "assignments" && (
        <section className="card">
          <h2>{t("Tình hình từng bài đã giao")}</h2>
          {assignments.length === 0 ? (
            <p className="muted">
              {t("Lớp chưa có bài giao chính thức nào.")}{" "}
              <Link href={`/teacher/classes?class_id=${classId}`}>{t("Giao bài ngay →")}</Link>
            </p>
          ) : (
            <table className="table responsive-cards">
              <thead>
                <tr>
                  <th>{t("Bài giao")}</th>
                  <th>{t("Đã nộp / Được giao")}</th>
                  <th>{t("Quá hạn chưa nộp")}</th>
                  <th>{t("Chờ chấm")}</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {assignments.map((a) => (
                  <tr key={a.assignment_id}>
                    <td className="card-title-cell">{a.title}</td>
                    <td data-label={t("Đã nộp / Được giao")}>
                      {a.submitted}/{a.assigned} ({a.on_time} {t("đúng hạn")}, {a.late} {t("muộn")})
                    </td>
                    <td data-label={t("Quá hạn chưa nộp")} className={a.overdue_missing > 0 ? "wrong" : ""}>
                      {a.overdue_missing}
                    </td>
                    <td data-label={t("Chờ chấm")}>{a.awaiting_grade}</td>
                    <td className="card-actions-cell">
                      <div className="assignment-actions">
                        <Link className="btn ghost sm" href={`/teacher/classes?class_id=${classId}&assignment_id=${a.assignment_id}`}>
                          {t("Xem chi tiết →")}
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {tab === "students" && (
        <section className="card">
          <h2>{t("Bảng tổng hợp học sinh")}</h2>
          {report.rows.length === 0 ? (
            <p className="muted">{t("Lớp chưa có học sinh.")}</p>
          ) : (
            <table className="table responsive-cards">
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
                    <td className="card-title-cell">
                      <Link href={`/reports/student/${r.id}`}>{r.name}</Link>
                    </td>
                    <td data-label={t("Bài đã nộp")}>{r.submitted_assignments ?? r.attempts}</td>
                    <td data-label={t("Lượt nộp")}>{r.attempts}</td>
                    <td data-label={t("Thiếu quá hạn")} className={(r.overdue_missing ?? 0) > 0 ? "wrong" : ""}>
                      {r.overdue_missing ?? 0}
                    </td>
                    <td data-label={t("Điểm TB")}>
                      {r.avg === null
                        ? <span className="muted">{t("Chưa có điểm")}</span>
                        : r.avg < 5
                          ? <span className="wrong">{r.avg}/10</span>
                          : `${r.avg}/10`}
                    </td>
                    <td data-label={t("Phút học")}>{r.minutes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {tab === "lessons" && (
        <section className="card">
          <h2>{t("Tiến độ học liệu theo bài học (tách riêng bài nộp)")}</h2>
          <p className="muted" style={{ marginTop: 0 }}>
            {t("Thống kê số học sinh đã mở và học nội dung từng bài, tách biệt hoàn toàn với việc nộp bài giao.")}
          </p>
          <div className="row-list">
            {report.lesson_completion.map((row) => (
              <div key={row.lesson_id} className="row-item">
                <div className="row-between">
                  <strong>{row.title}</strong>
                  <span className="muted">{row.done}/{row.total} ({row.percent === null ? "0%" : `${row.percent}%`})</span>
                </div>
                <div className="progress-track">
                  <div className={`progress-fill${row.percent === 100 ? " done" : ""}`} style={{ width: `${row.percent ?? 0}%` }} />
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
