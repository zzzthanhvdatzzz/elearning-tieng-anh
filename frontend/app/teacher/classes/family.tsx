"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useLanguage } from "@/lib/language";
import styles from "./classes.module.css";

type ContactItem = {
  student_id: number;
  student_name: string;
  student_email: string;
  contact_id: number | null;
  parent_name: string;
  relation: string;
  email: string;
  masked_email: string;
  status: string;
  status_label: string;
  paused_reason: string | null;
  student_confirmed: boolean;
  teacher_approved: boolean;
  parent_confirmed: boolean;
  delivery_status: string | null;
  delivery_month: string | null;
  delivery_email: string | null;
  delivery_error: string | null;
  teacher_note: string;
  teacher_action_tip: string;
};

type ContactsResponse = {
  month_key: string;
  smtp_configured: boolean;
  counts: { total: number; verified: number; pending: number; missing: number; failed: number; stopped: number };
  items: ContactItem[];
};

type MonthlyPreviewResponse = {
  month_key: string;
  eligible: number;
  unverified: number;
  missing: number;
  smtp_configured: boolean;
  sample: { student_name: string; subject: string; body: string } | null;
};

const DELIVERY_LABEL: Record<string, string> = {
  not_configured: "Chưa cấu hình gửi (đã tạo .eml)",
  preview_created: "Đã tạo bản xem trước",
  accepted_by_smtp: "Máy chủ thư đã nhận",
  failed: "Gửi lỗi",
  cancelled: "Đã chặn gửi",
};

export default function FamilyContactsPanel({ classId }: { classId: number }) {
  const { t } = useLanguage();
  const [data, setData] = useState<ContactsResponse | null>(null);
  const [month, setMonth] = useState("");
  const [preview, setPreview] = useState<MonthlyPreviewResponse | null>(null);
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [editingStudent, setEditingStudent] = useState<number | null>(null);
  const [noteStudent, setNoteStudent] = useState<number | null>(null);
  const [formEmail, setFormEmail] = useState("");
  const [formName, setFormName] = useState("");
  const [formRelation, setFormRelation] = useState("Phụ huynh");
  const [noteText, setNoteText] = useState("");
  const [tipText, setTipText] = useState("");
  const [bulkText, setBulkText] = useState("");
  const [inviteUrl, setInviteUrl] = useState("");
  const [flash, setFlash] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (signal?: AbortSignal) => {
    setError("");
    try {
      const params = month ? `?month=${encodeURIComponent(month)}` : "";
      const res = await api<ContactsResponse>(`/api/teacher/classes/${classId}/family-contacts${params}`, { signal });
      setData(res);
    } catch (err) {
      if (!signal?.aborted) setError(err instanceof ApiError ? err.message : "Không tải được danh sách liên hệ gia đình.");
    }
  }, [classId, month]);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  async function saveContact(studentId: number, e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError(""); setFlash(""); setInviteUrl("");
    try {
      await api(`/api/teacher/classes/${classId}/family-contacts`, {
        method: "POST",
        body: JSON.stringify({ student_id: studentId, email: formEmail, parent_name: formName, relation: formRelation }),
      });
      setEditingStudent(null);
      setFlash("Đã lưu email phụ huynh. Hệ thống đã gửi thông báo để học sinh xác nhận trước khi mời phụ huynh.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không thể lưu email phụ huynh.");
    } finally { setBusy(false); }
  }

  async function runContactAction(contactId: number, action: "approve" | "resend" | "pause") {
    setBusy(true); setError(""); setFlash(""); setInviteUrl("");
    try {
      const res = await api<{ ok: boolean; confirm_url?: string }>(
        `/api/teacher/classes/${classId}/family-contacts/${contactId}/${action}`,
        { method: "POST", body: JSON.stringify({}) },
      );
      if (res.confirm_url) setInviteUrl(res.confirm_url);
      setFlash(
        action === "approve"
          ? "Đã duyệt liên hệ và tạo thư mời xác nhận trung tính (hiệu lực 48 giờ)."
          : action === "resend"
            ? "Đã tạo lại liên kết xác nhận mới (liên kết cũ hết hiệu lực)."
            : "Đã tạm dừng gửi báo cáo cho liên hệ này.",
      );
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Thao tác thất bại.");
    } finally { setBusy(false); }
  }

  async function saveNote(studentId: number, e: React.FormEvent) {
    e.preventDefault();
    if (!data) return;
    setBusy(true); setError(""); setFlash("");
    try {
      await api(`/api/teacher/classes/${classId}/monthly-notes/${studentId}`, {
        method: "PUT",
        body: JSON.stringify({ month_key: data.month_key, note: noteText, action_tip: tipText }),
      });
      setNoteStudent(null);
      setFlash("Đã lưu nhận xét tháng cho học sinh.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không lưu được nhận xét tháng.");
    } finally { setBusy(false); }
  }

  async function loadPreview(studentId?: number) {
    if (!data) return;
    setBusy(true); setError("");
    try {
      const q = new URLSearchParams({ month: data.month_key });
      if (studentId) q.set("student_id", String(studentId));
      const res = await api<MonthlyPreviewResponse>(`/api/teacher/classes/${classId}/monthly-preview?${q}`);
      setPreview(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không tạo được bản xem trước báo cáo tháng.");
    } finally { setBusy(false); }
  }

  async function submitBulk(e: React.FormEvent) {
    e.preventDefault();
    const rows = bulkText.trim().split(/\r?\n/).filter(Boolean).map((line) => {
      const [student_email = "", parent_email = "", parent_name = "", relation = "Phụ huynh"] = line.split(",").map((s) => s.trim());
      return { student_email, parent_email, parent_name, relation };
    });
    if (!rows.length) return;
    setBusy(true); setError(""); setFlash("");
    try {
      const res = await api<{ added: number; errors: { row: number; message: string }[] }>(
        `/api/teacher/classes/${classId}/family-contacts/bulk`,
        { method: "POST", body: JSON.stringify({ rows }) },
      );
      setFlash(
        t("Đã cập nhật {1} liên hệ gia đình.", res.added)
        + (res.errors.length ? ` ${t("Có {1} dòng lỗi.", res.errors.length)}` : ""),
      );
      if (!res.errors.length) setBulkText("");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không thể nhập danh sách email phụ huynh.");
    } finally { setBusy(false); }
  }

  if (!data) return <p className="muted">{t("Đang tải liên hệ gia đình…")}</p>;

  const needle = query.trim().toLowerCase();
  const visible = data.items.filter((item) => {
    if (needle && !`${item.student_name} ${item.student_email} ${item.email} ${item.parent_name}`.toLowerCase().includes(needle)) {
      return false;
    }
    if (filter === "missing") return item.status === "missing";
    if (filter === "pending") return ["pending_student", "pending_teacher", "pending_parent"].includes(item.status);
    if (filter === "verified") return item.status === "verified";
    if (filter === "failed") return item.delivery_status === "failed";
    if (filter === "stopped") return ["unsubscribed", "wrong_person", "paused"].includes(item.status);
    return true;
  });

  return (
    <div className={styles.workspace}>
      {flash && <p className={styles.note} role="status">{t(flash)}</p>}
      {inviteUrl && (
        <div className={styles.note}>
          <strong>{t("Liên kết xác nhận dùng thử (chưa cấu hình SMTP):")}</strong>{" "}
          <a href={inviteUrl} target="_blank" rel="noreferrer">{inviteUrl}</a>
        </div>
      )}
      {error && <p className="alert alert-error" role="alert">{t(error)}</p>}

      <section className="card">
        <div className={styles.row}>
          <div>
            <h2>{t("Liên hệ gia đình & báo cáo tháng")} ({data.month_key})</h2>
            <p className="muted" style={{ marginTop: 0 }}>
              {t("Phụ huynh không cần tạo tài khoản. Báo cáo tháng chốt hết ngày cuối tháng và gửi lúc 07:00 ngày 1 tháng kế tiếp (giờ Việt Nam) sau khi đủ 3 bước xác nhận.")}
            </p>
          </div>
          <button type="button" className="btn sm" disabled={busy} onClick={() => loadPreview()}>
            {t("Xem trước báo cáo tháng")}
          </button>
        </div>
        <label>{t("Kỳ báo cáo")}
          <input type="month" value={month || data.month_key} disabled={busy}
            onChange={(e) => {
              setMonth(e.target.value);
              setPreview(null);
              setNoteStudent(null);
            }} />
        </label>

        <div className={styles.kpi}>
          <div className={styles.kpiBox}>
            <div className={styles.kpiVal}>{data.counts.verified}</div>
            <div className={styles.kpiLab}>{t("Đủ điều kiện gửi")}</div>
          </div>
          <div className={styles.kpiBox}>
            <div className={styles.kpiVal}>{data.counts.pending}</div>
            <div className={styles.kpiLab}>{t("Chờ xác nhận")}</div>
          </div>
          <div className={styles.kpiBox}>
            <div className={styles.kpiVal}>{data.counts.missing}</div>
            <div className={styles.kpiLab}>{t("Thiếu email")}</div>
          </div>
          <div className={styles.kpiBox}>
            <div className={styles.kpiVal}>{data.counts.failed}</div>
            <div className={styles.kpiLab}>{t("Gửi lỗi")}</div>
          </div>
          <div className={styles.kpiBox}>
            <div className={styles.kpiVal}>{data.counts.stopped}</div>
            <div className={styles.kpiLab}>{t("Dừng / Tạm dừng")}</div>
          </div>
        </div>
      </section>

      {preview && (
        <section className="card">
          <div className={styles.row}>
            <h2>{t("Xem trước kỳ tháng")} {preview.month_key}</h2>
            <button type="button" className="link" onClick={() => setPreview(null)}>{t("Đóng xem trước")}</button>
          </div>
          <p className="muted" style={{ marginTop: 0 }}>
            {t("Đủ điều kiện gửi:")} <b>{preview.eligible}</b>
            {" · "}{t("Chưa đủ xác nhận:")} <b>{preview.unverified}</b>
            {" · "}{t("Thiếu email:")} <b>{preview.missing}</b>
            {" · "}{preview.smtp_configured ? t("SMTP đã cấu hình") : t("Chưa cấu hình SMTP (chỉ xuất thư xem trước .eml)")}
          </p>
          {preview.sample && (
            <div className={styles.item}>
              <p style={{ marginTop: 0 }}><strong>{preview.sample.subject}</strong></p>
              <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit", margin: 0, fontSize: ".92rem" }}>
                {preview.sample.body}
              </pre>
            </div>
          )}
        </section>
      )}

      <section className="card">
        <div className={styles.row} style={{ marginBottom: ".5rem" }}>
          <h2 style={{ margin: 0 }}>{t("Danh sách phụ huynh trong lớp")} ({visible.length}/{data.items.length})</h2>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t("Tìm học sinh hoặc email phụ huynh…")}
            aria-label={t("Tìm học sinh hoặc email phụ huynh")}
            style={{ maxWidth: "280px", width: "100%", padding: ".45rem .7rem", border: "1px solid var(--line)", borderRadius: "10px", font: "inherit" }}
          />
        </div>

        <div className={styles.chips}>
          {[
            ["all", t("Tất cả")],
            ["missing", `${t("Thiếu email")} (${data.counts.missing})`],
            ["pending", `${t("Chờ xử lý")} (${data.counts.pending})`],
            ["verified", `${t("Đã xác nhận")} (${data.counts.verified})`],
            ["failed", `${t("Gửi lỗi")} (${data.counts.failed})`],
            ["stopped", `${t("Dừng nhận")} (${data.counts.stopped})`],
          ].map(([k, label]) => (
            <button key={k} type="button" className={styles.chip} aria-pressed={filter === k} onClick={() => setFilter(k)}>
              {label}
            </button>
          ))}
        </div>

        {visible.map((item) => (
          <div key={item.student_id} className={styles.item}>
            <div className={styles.row}>
              <div>
                <strong>{item.student_name}</strong>{" "}
                <span className={`tag ${item.status === "verified" ? "ok" : item.status === "wrong_person" || item.delivery_status === "failed" ? "warn" : ""}`}>
                  {t(item.status_label)}
                </span>
                <div className="muted" style={{ fontSize: ".88rem", marginTop: ".2rem" }}>
                  {item.email
                    ? <>{item.parent_name ? `${item.parent_name} (${item.relation}) · ` : `${item.relation} · `}<code>{item.email}</code></>
                    : t("Chưa cập nhật email phụ huynh")}
                  {item.delivery_status && (
                    <> · {t("Kỳ")} {item.delivery_month}: {t(DELIVERY_LABEL[item.delivery_status] ?? item.delivery_status)}
                      {item.delivery_email !== item.masked_email && item.delivery_email ? ` (${item.delivery_email})` : ""}</>
                  )}
                  {item.paused_reason && <> · {item.paused_reason}</>}
                </div>
              </div>
              <div className={styles.chips}>
                {item.contact_id && item.status === "pending_teacher" && (
                  <button type="button" className="btn sm" disabled={busy}
                    onClick={() => runContactAction(item.contact_id!, "approve")}>
                    {t("Duyệt & gửi thư mời")}
                  </button>
                )}
                {item.contact_id && item.status === "pending_parent" && (
                  <button type="button" className="btn ghost sm" disabled={busy}
                    onClick={() => runContactAction(item.contact_id!, "resend")}>
                    {t("Gửi lại lời mời")}
                  </button>
                )}
                <button
                  type="button"
                  className="btn ghost sm"
                  onClick={() => {
                    if (editingStudent === item.student_id) {
                      setEditingStudent(null);
                    } else {
                      setEditingStudent(item.student_id);
                      setFormEmail(item.email);
                      setFormName(item.parent_name);
                      setFormRelation(item.relation || "Phụ huynh");
                    }
                  }}
                >
                  {item.email ? t("Sửa email") : t("Thêm email")}
                </button>
                <button
                  type="button"
                  className="btn ghost sm"
                  onClick={() => {
                    if (noteStudent === item.student_id) {
                      setNoteStudent(null);
                    } else {
                      setNoteStudent(item.student_id);
                      setNoteText(item.teacher_note);
                      setTipText(item.teacher_action_tip);
                    }
                  }}
                >
                  {t("Nhận xét tháng")}
                </button>
                {item.contact_id && ["verified", "pending_parent", "pending_student", "pending_teacher"].includes(item.status) && (
                  <button type="button" className="link" disabled={busy}
                    onClick={() => runContactAction(item.contact_id!, "pause")}>
                    {t("Dừng gửi")}
                  </button>
                )}
              </div>
            </div>

            {editingStudent === item.student_id && (
              <form className={styles.group} onSubmit={(e) => saveContact(item.student_id, e)}>
                <div className={styles.grid}>
                  <label>{t("Họ tên phụ huynh")}
                    <input value={formName} onChange={(e) => setFormName(e.target.value)} placeholder={t("VD: Nguyễn Văn An")} />
                  </label>
                  <label>{t("Quan hệ")}
                    <select value={formRelation} onChange={(e) => setFormRelation(e.target.value)}>
                      <option value="Bố">{t("Bố")}</option>
                      <option value="Mẹ">{t("Mẹ")}</option>
                      <option value="Người giám hộ">{t("Người giám hộ")}</option>
                      <option value="Phụ huynh">{t("Phụ huynh")}</option>
                    </select>
                  </label>
                  <label>{t("Email phụ huynh")}
                    <input type="email" required value={formEmail} onChange={(e) => setFormEmail(e.target.value)} placeholder="phuhuynh@gmail.com" />
                  </label>
                </div>
                <div className={styles.chips}>
                  <button type="submit" className="btn sm" disabled={busy}>{t("Lưu & gửi học sinh xác nhận")}</button>
                  <button type="button" className="link" onClick={() => setEditingStudent(null)}>{t("Huỷ")}</button>
                </div>
              </form>
            )}

            {noteStudent === item.student_id && (
              <form className={styles.group} onSubmit={(e) => saveNote(item.student_id, e)}>
                <label>{t("Nhận xét tháng")} ({data.month_key})
                  <textarea rows={2} value={noteText} onChange={(e) => setNoteText(e.target.value)}
                    placeholder={t("VD: Con tiến bộ rõ ở phần đọc hiểu, cần luyện nghe đều hơn.")} />
                </label>
                <label>{t("Gợi ý gia đình hỗ trợ")}
                  <input value={tipText} onChange={(e) => setTipText(e.target.value)}
                    placeholder={t("VD: Nhắc con nghe lại bài Unit 2 khoảng 10 phút mỗi tối.")} />
                </label>
                <div className={styles.chips}>
                  <button type="submit" className="btn sm" disabled={busy}>{t("Lưu nhận xét")}</button>
                  <button type="button" className="btn ghost sm" disabled={busy} onClick={() => loadPreview(item.student_id)}>
                    {t("Xem thư mẫu của em này")}
                  </button>
                  <button type="button" className="link" onClick={() => setNoteStudent(null)}>{t("Đóng")}</button>
                </div>
              </form>
            )}
          </div>
        ))}
      </section>

      <details className="card form">
        <summary><strong>{t("Nhập nhanh email phụ huynh theo danh sách")}</strong></summary>
        <form onSubmit={submitBulk} style={{ marginTop: ".6rem" }}>
          <label>{t("Mỗi dòng gồm: email_hoc_sinh, email_phu_huynh, ten_phu_huynh, quan_he")}
            <textarea rows={4} value={bulkText} onChange={(e) => setBulkText(e.target.value)}
              placeholder="an.nm@truong.edu.vn, bo.an@gmail.com, Nguyễn Văn An, Bố" />
          </label>
          <button type="submit" disabled={busy || !bulkText.trim()}>{t("Lưu danh sách liên hệ")}</button>
        </form>
      </details>
    </div>
  );
}
