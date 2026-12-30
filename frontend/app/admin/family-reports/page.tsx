"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { useLanguage } from "@/lib/language";

type DeliveryRow = {
  id: number;
  month_key: string;
  student_name: string;
  recipient_email: string;
  status: string;
  attempts: number;
  last_error: string | null;
  sent_at: string | null;
};

type AdminFamilyResponse = {
  month_key: string;
  smtp_configured: boolean;
  contact_counts: Record<string, number>;
  delivery_counts: Record<string, number>;
  content_health: { units: number; approved_lessons: number; draft_lessons: number };
  deliveries: DeliveryRow[];
  active_contacts: { id: number; student_name: string; email: string; status_label: string }[];
};

const DELIVERY_STATUS_TEXT: Record<string, string> = {
  not_configured: "Chưa cấu hình SMTP (đã tạo .eml)",
  preview_created: "Đã tạo bản xem trước",
  accepted_by_smtp: "Máy chủ thư đã nhận",
  failed: "Gửi lỗi",
  cancelled: "Đã chặn gửi",
};

export default function AdminFamilyReportsPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [data, setData] = useState<AdminFamilyResponse | null>(null);
  const [monthKey, setMonthKey] = useState("");
  const [flash, setFlash] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (signal?: AbortSignal) => {
    setError("");
    try {
      const suffix = monthKey ? `?month=${encodeURIComponent(monthKey)}` : "";
      const res = await api<AdminFamilyResponse>(`/api/admin/family-reports${suffix}`, { signal });
      setData(res);
    } catch (err) {
      if (signal?.aborted) return;
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) router.replace("/login");
      else setError(err instanceof ApiError ? err.message : "Không tải được tình trạng báo cáo tháng.");
    }
  }, [monthKey, router]);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  async function runMonthly(send: boolean) {
    setBusy(true); setError(""); setFlash("");
    try {
      const res = await api<{ month: string; created: number; skipped: number; sent: number; failed: unknown[] }>(
        "/api/admin/family-reports/run",
        { method: "POST", body: JSON.stringify({ month_key: data?.month_key, send }) },
      );
      setFlash(
        t(
          "Kỳ {1}: tạo mới {2}, bỏ qua trùng {3}, máy chủ thư nhận {4}, lỗi {5}.",
          res.month,
          res.created,
          res.skipped,
          res.sent,
          res.failed.length,
        ),
      );
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Chạy tác vụ báo cáo tháng thất bại.");
    } finally { setBusy(false); }
  }

  async function pauseContact(id: number) {
    setBusy(true); setError(""); setFlash("");
    try {
      await api(`/api/admin/family-reports/contacts/${id}/pause`, { method: "POST" });
      setFlash("Đã tạm dừng gửi báo cáo cho liên hệ này.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Thao tác thất bại.");
    } finally { setBusy(false); }
  }

  async function retryDelivery(id: number) {
    setBusy(true); setError(""); setFlash("");
    try {
      const res = await api<{ ok: boolean; status: string }>(
        `/api/admin/family-reports/deliveries/${id}/retry`,
        { method: "POST" },
      );
      setFlash(
        t("Đã kiểm tra quyền và thử lại bản ghi #{1}: {2}.", id, t(DELIVERY_STATUS_TEXT[res.status] ?? res.status)),
      );
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Thử gửi lại thất bại.");
    } finally { setBusy(false); }
  }

  if (!data && !error) return <p className="muted">{t("Đang tải…")}</p>;

  return (
    <>
      <h1>{t("Báo cáo tháng phụ huynh & Sức khỏe học liệu")}</h1>
      <p className="muted" style={{ marginTop: 0 }}>
        {t("Tách biệt trạng thái cấu hình gửi, xem trước, máy chủ thư đã nhận và gửi lỗi. Không bao giờ suy ra người nhận đã đọc thư.")}
      </p>
      {flash && <div className="alert alert-ok" role="status">{flash}</div>}
      {error && <div className="alert alert-error" role="alert">{t(error)}</div>}

      {data && (
        <>
          <div className="grid-cards">
            <div className="stat-card">
              <div className="stat-value">{data.content_health.units}</div>
              <div className="stat-label">{t("Unit chương trình")}</div>
            </div>
            <div className="stat-card">
              <div className="stat-value">{data.content_health.approved_lessons}</div>
              <div className="stat-label">{t("Hoạt động đã duyệt")}</div>
            </div>
            <div className="stat-card">
              <div className="stat-value">{data.content_health.draft_lessons}</div>
              <div className="stat-label">{t("Bản nháp chờ duyệt")}</div>
            </div>
            <div className="stat-card">
              <div className="stat-value">{data.contact_counts.verified ?? 0}</div>
              <div className="stat-label">{t("Email phụ huynh đã xác nhận")}</div>
            </div>
            <div className="stat-card">
              <div className="stat-value">{data.delivery_counts.failed ?? 0}</div>
              <div className="stat-label">{t("Thư tháng gửi lỗi")}</div>
            </div>
          </div>

          <section className="card form">
            <div className="row-between" style={{ gap: ".75rem", flexWrap: "wrap" }}>
              <div>
                <h2 style={{ marginBottom: ".2rem" }}>{t("Chạy tác vụ chốt & gửi báo cáo tháng")}</h2>
                <p className="muted" style={{ marginTop: 0 }}>
                  {data.smtp_configured
                    ? t("SMTP đã cấu hình. Chạy lặp lại không tạo thư trùng.")
                    : t("Chưa cấu hình SMTP_HOST — hệ thống chỉ sinh tệp .eml xem trước và đánh dấu 'Chưa cấu hình SMTP'.")}
                </p>
              </div>
              <Link className="btn ghost sm" href="/admin/content">{t("Quản lý học liệu →")}</Link>
            </div>
            <div style={{ display: "flex", gap: ".6rem", alignItems: "end", flexWrap: "wrap" }}>
              <label style={{ margin: 0 }}>{t("Kỳ báo cáo")}
                <input type="month" value={monthKey || data.month_key} disabled={busy}
                  onChange={(e) => setMonthKey(e.target.value)} />
              </label>
              <button type="button" className="btn ghost" disabled={busy || (monthKey !== "" && monthKey !== data.month_key)} onClick={() => runMonthly(false)}>
                {t("Tạo bản xem trước")}
              </button>
              <button type="button" className="btn" disabled={busy || (monthKey !== "" && monthKey !== data.month_key)} onClick={() => runMonthly(true)}>
                {t("Chốt & gửi kỳ tháng")}
              </button>
            </div>
          </section>

          {data.active_contacts.length > 0 && (
            <section className="card">
              <h2>{t("Liên hệ gia đình")}</h2>
              <ul className="lesson-list">
                {data.active_contacts.map((c) => (
                  <li key={c.id} className="row-between">
                    <span><b>{c.student_name}</b> · {c.email} · {t(c.status_label)}</span>
                    <button type="button" className="btn ghost sm" disabled={busy} onClick={() => pauseContact(c.id)}>
                      {t("Tạm dừng gửi")}
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section className="card">
            <h2>{t("Lịch sử gửi báo cáo tháng")} {data.month_key} ({data.deliveries.length})</h2>
            {data.deliveries.length === 0 ? (
              <p className="muted">{t("Chưa có bản ghi gửi báo cáo tháng nào.")}</p>
            ) : (
              <table className="table responsive-cards">
                <thead>
                  <tr>
                    <th>{t("Kỳ")}</th>
                    <th>{t("Học sinh")}</th>
                    <th>{t("Email nhận")}</th>
                    <th>{t("Trạng thái")}</th>
                    <th>{t("Thao tác")}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.deliveries.map((d) => (
                    <tr key={d.id}>
                      <td data-label={t("Kỳ")}>{d.month_key}</td>
                      <td className="card-title-cell">{d.student_name}</td>
                      <td data-label={t("Email nhận")}><code>{d.recipient_email}</code></td>
                      <td data-label={t("Trạng thái")}>
                        <span className={`tag ${d.status === "accepted_by_smtp" ? "ok" : d.status === "failed" ? "warn" : ""}`}>
                          {t(DELIVERY_STATUS_TEXT[d.status] ?? d.status)}
                        </span>
                        {d.last_error && <div className="muted" style={{ fontSize: ".82rem" }}>{d.last_error}</div>}
                      </td>
                      <td data-label={t("Thao tác")}>
                        {(d.status === "failed" || d.status === "not_configured" || d.status === "preview_created") && (
                          <button type="button" className="btn ghost sm" disabled={busy} onClick={() => retryDelivery(d.id)}>
                            {t("Thử gửi lại")}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </>
      )}
    </>
  );
}
