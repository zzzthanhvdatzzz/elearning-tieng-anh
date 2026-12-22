"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type Row = {
  id: number;
  student: string | { name?: string; email?: string };
  klass: string | { name?: string; grade?: number };
  status: string;
  attempt_no: number;
  auto_score: number | null;
  final_score: number | null;
  cefr_proposed: string | null;
  submitted_at: string;
};

const STATUS_LABEL: Record<string, string> = {
  awaiting_teacher: "Chờ chấm",
  graded: "Đã chấm",
  reopened: "Đã mở lại",
};

function labelOf(val: string | { name?: string; email?: string } | undefined): string {
  if (!val) return "—";
  if (typeof val === "string") return val;
  return val.name || val.email || "—";
}

export default function TeacherPlacementQueuePage() {
  const { t, locale } = useLanguage();
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [showGraded, setShowGraded] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ items: Row[] } | Row[]>(`/api/teacher/placement?only_pending=${!showGraded}`)
      .then((d) => setRows(Array.isArray(d) ? d : d.items))
      .catch((e) => {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) router.replace("/login");
        else setError(e instanceof ApiError ? e.message : "Lỗi tải hàng đợi kiểm tra đầu vào");
      });
  }, [showGraded, router]);

  return (
    <>
      <div className="row-between">
        <h1>{t("Chấm kiểm tra đầu vào")}</h1>
        <label className="muted" style={{ display: "flex", gap: ".4rem", alignItems: "center" }}>
          <input
            type="checkbox"
            checked={showGraded}
            onChange={(e) => setShowGraded(e.target.checked)}
            style={{ width: "auto" }}
          />{t("Hiện cả bài đã chấm")}</label>
      </div>
      <p className="muted">{t("Chỉ hiển thị bài của các lớp bạn phụ trách (BR9).")}</p>

      {error && <div className="alert alert-error">{t(error)}</div>}
      {!rows && !error && <p className="muted">{t("Đang tải…")}</p>}
      {rows && rows.length === 0 && (
        <div className="card"><p className="muted">{t("Không có bài kiểm tra đầu vào nào trong danh sách.")}</p></div>
      )}
      {rows && rows.length > 0 && (
        <table className="table">
          <thead>
            <tr>
              <th>{t("Học sinh")}</th>
              <th>{t("Lớp")}</th>
              <th>{t("Lượt")}</th>
              <th>{t("Trắc nghiệm")}</th>
              <th>{t("Tổng")}</th>
              <th>{t("Trạng thái / CEFR")}</th>
              <th>{t("Nộp lúc")}</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{labelOf(r.student)}</td>
                <td>{labelOf(r.klass)}</td>
                <td>#{r.attempt_no}</td>
                <td>{r.auto_score ?? "—"}</td>
                <td>{r.final_score ?? "—"}</td>
                <td>
                  {r.status === "graded" ? (
                    <span className="done">{r.cefr_proposed ?? t("Đã chấm")}</span>
                  ) : (
                    <span className="skill">{t(STATUS_LABEL[r.status] ?? r.status)}</span>
                  )}
                </td>
                <td>{r.submitted_at ? new Date(r.submitted_at).toLocaleString(locale) : "—"}</td>
                <td>
                  <Link href={`/teacher/placement/${r.id}`}>
                    {r.status === "awaiting_teacher" ? t("Chấm →") : t("Xem / Mở lại →")}
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
