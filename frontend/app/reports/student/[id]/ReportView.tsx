"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import WeeklyChart from "@/components/WeeklyChart";

type BadgeItem = { code: string; title: string; awarded_at?: string | null; earned?: boolean };
type Report = {
  student: { id: number; name: string; cefr: string | null };
  minutes: number;
  skills: { skill: string; label: string; avg: number; count: number; weak: boolean }[];
  weakest: { label: string; avg: number } | null;
  weekly: { label: string; minutes: number }[];
  recent: { title: string; score: number | null; status: string; at: string }[];
  badges?: BadgeItem[] | { earned?: BadgeItem[]; catalog?: BadgeItem[] };
};

export default function ReportView({ studentId }: { studentId: string }) {
  const { t, timestamp } = useLanguage();
  const router = useRouter();
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Report>(`/api/reports/student/${studentId}`)
      .then(setReport)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải báo cáo");
      });
  }, [studentId, router]);

  if (error) return <div className="alert alert-error">{t(error)}</div>;
  if (!report) return <p className="muted">{t("Đang tải báo cáo…")}</p>;

  const earnedBadges: BadgeItem[] = Array.isArray(report.badges)
    ? report.badges
    : (report.badges?.earned ?? []);

  return (
    <>
      <p className="muted"><Link href="/dashboard">{t("← Về tổng quan")}</Link></p>
      <h1>{t("Báo cáo của") + " "}{report.student.name}</h1>

      <div className="grid-cards">
        <div className="stat-card"><div className="stat-value">{report.minutes}</div><div className="stat-label">{t("phút đã học")}</div></div>
        <div className="stat-card"><div className="stat-value">{report.student.cefr ?? "—"}</div><div className="stat-label">{t("trình độ CEFR")}</div></div>
        <div className="stat-card"><div className="stat-value">{report.skills.length}</div><div className="stat-label">{t("kỹ năng đã có điểm")}</div></div>
      </div>

      <div className="card">
        <h2>{t("Huy hiệu đạt được")}</h2>
        {earnedBadges.length === 0 ? (
          <p className="muted">{t("Chưa có huy hiệu nào.")}</p>
        ) : (
          <div style={{ display: "flex", gap: ".5rem", flexWrap: "wrap" }}>
            {earnedBadges.map((b) => (
              <span key={b.code} className="badge" title={b.awarded_at ?? ""}>
                ★ {t(b.title)}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="card">
        <h2>{t("Điểm theo kỹ năng")}</h2>
        {report.skills.length === 0 ? <p className="muted">{t("Chưa có bài nào được chấm.")}</p> : (
          <table className="table">
            <thead><tr><th>{t("Kỹ năng")}</th><th>{t("Điểm trung bình")}</th><th>{t("Số bài")}</th></tr></thead>
            <tbody>
              {report.skills.map((s) => (
                <tr key={s.skill}>
                  <td>{t(s.label)}</td>
                  <td>{s.weak ? <span className="wrong">{s.avg}</span> : s.avg}</td>
                  <td>{s.count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {report.weakest && (
          <p className="explain">{t("Kỹ năng yếu nhất:") + " "}<b>{t(report.weakest.label)}</b> ({report.weakest.avg}{t("/10) — đây là căn cứ để gợi ý bài tiếp theo.")}</p>
        )}
      </div>

      <div className="card">
        <h2>{t("Thời gian học 6 tuần gần đây")}</h2>
        <WeeklyChart data={report.weekly} />
      </div>

      <div className="card">
        <h2>{t("Bài đã nộp gần đây")}</h2>
        {report.recent.length === 0 ? <p className="muted">{t("Chưa nộp bài nào.")}</p> : (
          <table className="table">
            <thead><tr><th>{t("Bài")}</th><th>{t("Điểm")}</th><th>{t("Trạng thái")}</th><th>{t("Nộp lúc")}</th></tr></thead>
            <tbody>
              {report.recent.map((r, i) => (
                <tr key={i}>
                  <td>{r.title}</td>
                  <td>{r.score ?? "—"}</td>
                  <td>{r.status === "graded" ? t("đã chấm") : t("chờ chấm")}</td>
                  <td>{timestamp(r.at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
