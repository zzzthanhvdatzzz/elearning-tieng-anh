"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useLanguage } from "@/lib/language";

type FamilyContactInfo = {
  id: number;
  parent_name: string;
  relation: string;
  masked_email: string;
  status: string;
  status_label: string;
  proposed_by: string;
  paused_reason: string | null;
  can_confirm: boolean;
};

export default function ParentLinkSettings() {
  const { t } = useLanguage();
  const [contact, setContact] = useState<FamilyContactInfo | null>(null);
  const [parentName, setParentName] = useState("");
  const [relation, setRelation] = useState("Phụ huynh");
  const [familyEmail, setFamilyEmail] = useState("");
  const [confirmUrl, setConfirmUrl] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);


  const load = useCallback(async () => {
    try {
      const res = await api<{ contact: FamilyContactInfo | null }>("/api/student/family-contact");
      setContact(res.contact);
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function proposeFamily(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError(""); setStatusMsg(""); setConfirmUrl("");
    try {
      await api("/api/student/family-contact", {
        method: "POST",
        body: JSON.stringify({ email: familyEmail, parent_name: parentName, relation }),
      });
      setFamilyEmail("");
      setStatusMsg("Đã gửi đề xuất email phụ huynh tới giáo viên lớp để đối chiếu và duyệt. Báo cáo chưa được gửi cho đến khi phụ huynh xác nhận.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không thể cập nhật email phụ huynh.");
    } finally { setBusy(false); }
  }

  async function confirmTeacherProposal() {
    setBusy(true); setError(""); setStatusMsg(""); setConfirmUrl("");
    try {
      const res = await api<{ ok: boolean; confirm_url?: string }>("/api/student/family-contact/confirm", {
        method: "POST",
      });
      if (res.confirm_url) setConfirmUrl(res.confirm_url);
      setStatusMsg("Đã xác nhận thông tin phụ huynh. Hệ thống đã gửi thư mời xác nhận trung tính tới địa chỉ email này.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không thể xác nhận thông tin.");
    } finally { setBusy(false); }
  }

  async function pauseReporting() {
    setBusy(true); setError(""); setStatusMsg("");
    try {
      await api("/api/student/family-contact/pause", { method: "POST" });
      setStatusMsg("Đã tạm dừng gửi báo cáo học tập tháng tới địa chỉ phụ huynh.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không thể tạm dừng gửi báo cáo.");
    } finally { setBusy(false); }
  }

  return (
    <>
      <h1>{t("Email phụ huynh nhận báo cáo tháng")}</h1>
      <p className="muted" style={{ marginTop: 0 }}>
        {t("Phụ huynh không cần tạo tài khoản. Không bắt buộc nhập email phụ huynh để học. Hệ thống chỉ gửi báo cáo tháng sau khi em xác nhận, giáo viên đối chiếu duyệt và phụ huynh bấm đồng ý trong thư mời.")}
      </p>

      {error && <div className="alert alert-error">{t(error)}</div>}
      {statusMsg && <div className="alert alert-ok" role="status">{t(statusMsg)}</div>}
      {confirmUrl && (
        <div className="card">
          <strong>{t("Liên kết xác nhận dùng thử:")}</strong>{" "}
          <a href={confirmUrl} target="_blank" rel="noreferrer">{confirmUrl}</a>
        </div>
      )}

      <section className="card">
        <h2>{t("Thông tin phụ huynh hiện tại")}</h2>
        {!contact ? (
          <p className="muted">{t("Chưa có địa chỉ email phụ huynh nào được đăng ký.")}</p>
        ) : (
          <div>
            <p>
              <strong>{contact.parent_name || contact.relation}</strong> ({contact.relation}) ·{" "}
              <code>{contact.masked_email}</code> ·{" "}
              <span className={`tag ${contact.status === "verified" ? "ok" : ""}`}>{t(contact.status_label)}</span>
            </p>
            {contact.paused_reason && <p className="muted">{contact.paused_reason}</p>}
            <div style={{ display: "flex", gap: ".6rem", flexWrap: "wrap", marginTop: ".6rem" }}>
              {contact.can_confirm && (
                <button type="button" className="btn" disabled={busy} onClick={confirmTeacherProposal}>
                  {t("Xác nhận đúng email gia đình em")}
                </button>
              )}
              {["verified", "pending_parent", "pending_teacher"].includes(contact.status) && (
                <button type="button" className="btn ghost" disabled={busy} onClick={pauseReporting}>
                  {t("Tạm dừng nhận báo cáo")}
                </button>
              )}
            </div>
          </div>
        )}
      </section>

      <section className="card form">
        <h2>{contact ? t("Đề xuất đổi email phụ huynh") : t("Đề xuất email phụ huynh")}</h2>
        <form onSubmit={proposeFamily}>
          <label>{t("Họ và tên phụ huynh")}
            <input value={parentName} onChange={(e) => setParentName(e.target.value)} placeholder={t("VD: Nguyễn Văn An")} />
          </label>
          <label>{t("Quan hệ")}
            <select value={relation} onChange={(e) => setRelation(e.target.value)}>
              <option value="Bố">{t("Bố")}</option>
              <option value="Mẹ">{t("Mẹ")}</option>
              <option value="Người giám hộ">{t("Người giám hộ")}</option>
              <option value="Phụ huynh">{t("Phụ huynh")}</option>
            </select>
          </label>
          <label>{t("Email phụ huynh")}
            <input required type="email" value={familyEmail} onChange={(e) => setFamilyEmail(e.target.value)} placeholder="phuhuynh@gmail.com" />
          </label>
          <button type="submit" disabled={busy}>
            {contact ? t("Gửi yêu cầu đổi email cho giáo viên duyệt") : t("Gửi đề xuất cho giáo viên duyệt")}
          </button>
        </form>
      </section>

    </>
  );
}
