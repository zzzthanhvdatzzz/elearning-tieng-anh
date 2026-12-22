"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import WeeklyChart from "@/components/WeeklyChart";

type Report = {
  student: { id: number; name: string; cefr: string | null };
  minutes: number; submitted: number;
  videos?: { videos_total: number; videos_completed: number; watched_seconds: number; percent: number };
  skills: { skill: string; label: string; avg: number; count: number; weak: boolean }[];
  weakest: { label: string; avg: number } | null;
  weekly: { label: string; minutes: number }[];
};

export default function ReportView({ studentId }: { studentId: string }) {
  const { t } = useLanguage();
  const router = useRouter();
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Report>(`/api/parent/report/${studentId}`)
      .then(setReport)
      .catch((err) => {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) router.replace("/parent");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải báo cáo");
      });
  }, [studentId, router]);

  if (error) return <div className="alert alert-error">{t(error)}</div>;
  if (!report) return <p className="muted">{t("Đang tải báo cáo…")}</p>;

  return (
    <>
      <p className="muted"><Link href="/parent">{t("← Về trang phụ huynh")}</Link></p>
      <h1>{report.student.name}</h1>

      <div className="card stats">
        <span><b>{report.minutes}</b>{" " + t("phút học")}</span>
        {report.videos && report.videos.videos_total > 0 && (
          <span><b>{report.videos.videos_completed}/{report.videos.videos_total}</b>{" " + t("video đã xem xong")}</span>
        )}
        <span><b>{report.submitted}</b>{" " + t("bài đã nộp")}</span>
        <span><b>{report.student.cefr ?? t("chưa xếp")}</b>{" " + t("trình độ")}</span>
      </div>

      <div className="card">
        <h2>{t("Điểm theo kỹ năng")}</h2>
        {report.skills.length === 0 ? <p className="muted">{t("Chưa có bài nào được chấm.")}</p> : (
          <table className="table">
            <thead><tr><th>{t("Kỹ năng")}</th><th>{t("Điểm trung bình")}</th></tr></thead>
            <tbody>
              {report.skills.map((s) => (
                <tr key={s.skill}>
                  <td>{t(s.label)}</td>
                  <td>{s.weak ? <span className="wrong">{s.avg}</span> : s.avg}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {report.weakest && (
          <p className="explain">{t("Con đang yếu nhất ở") + " "}<b>{t(report.weakest.label)}</b>{t(". Nên nhắc con luyện thêm.")}</p>
        )}
      </div>

      <div className="card">
        <h2>{t("Thời gian học 6 tuần gần đây")}</h2>
        <WeeklyChart data={report.weekly} />
      </div>
    </>
  );
}
