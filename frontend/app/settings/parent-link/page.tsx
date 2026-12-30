"use client";

import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useLanguage } from "@/lib/language";
import styles from "./parent-link.module.css";

type Notice = { kind: "issued"; code: string } | { kind: "revoked" } | { kind: "error"; message: string };

export default function ParentLinkSettings() {
  const { t } = useLanguage();
  const [email, setEmail] = useState("");
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;

    const button = (e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const revoke = button?.value === "revoke";
    setBusy(true);
    setNotice(null);
    try {
      const result = await api<{ code?: string }>(`/api/student/parent-invitations${revoke ? "/revoke" : ""}`, {
        method: "POST",
        body: JSON.stringify({ parent_email: email }),
      });
      if (revoke) {
        setNotice({ kind: "revoked" });
      } else if (result.code) {
        setNotice({ kind: "issued", code: result.code });
      } else {
        setNotice({ kind: "error", message: "Không thể cập nhật liên kết." });
      }
    } catch (err) {
      setNotice({ kind: "error", message: err instanceof ApiError ? err.message : "Không thể cập nhật liên kết." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={`card ${styles.panel}`}>
      <h1>{t("Mời hoặc huỷ liên kết phụ huynh")}</h1>
      <p className="muted">
        {t("Tạo mã cho tài khoản phụ huynh đã đăng ký. Sau khi phụ huynh nhập mã, giáo viên phải xác nhận.")}
      </p>
      <form className="form" onSubmit={submit} aria-busy={busy}>
        <label>
          {t("Email phụ huynh")}
          <input
            required
            type="email"
            autoComplete="off"
            readOnly={busy}
            value={email}
            onChange={e => {
              setEmail(e.target.value);
              setNotice(null);
            }}
          />
        </label>
        <div className={styles.actions}>
          <button type="submit" disabled={busy} value="issue">{t("Tạo mã mời")}</button>
          <button type="submit" className={styles.revoke} disabled={busy} value="revoke">
            {t("Huỷ mã và quyền xem của phụ huynh này")}
          </button>
        </div>
      </form>
      <div role="status">
        {notice?.kind === "issued" && (
          <div className={styles.invitation}>
            <code>{notice.code}</code>
            <p className="muted">{t("Mã dùng một lần, có hiệu lực 24 giờ. Chỉ gửi riêng cho phụ huynh này.")}</p>
          </div>
        )}
        {notice?.kind === "revoked" && <p>{t("Đã huỷ quyền liên kết.")}</p>}
      </div>
      {notice?.kind === "error" && <p className="alert alert-error" role="alert">{t(notice.message)}</p>}
    </section>
  );
}
