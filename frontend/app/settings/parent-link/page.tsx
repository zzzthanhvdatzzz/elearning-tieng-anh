"use client";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useLanguage } from "@/lib/language";

export default function ParentLinkSettings() {
  const { t } = useLanguage();
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault(); setBusy(true); setCode(""); setMsg("");
    const revoke = ((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement)?.value === "revoke";
    try {
      const r = await api<{ code?: string }>(`/api/student/parent-invitations${revoke ? "/revoke" : ""}`, {
        method: "POST", body: JSON.stringify({ parent_email: email }) });
      setCode(r.code ?? ""); setMsg(revoke ? "Đã huỷ quyền liên kết." : "Mã dùng một lần, có hiệu lực 24 giờ. Chỉ gửi riêng cho phụ huynh này.");
    } catch (err) { setMsg(err instanceof ApiError ? err.message : "Không thể cập nhật liên kết."); }
    finally { setBusy(false); }
  }
  return <section className="card"><h1>{t("Mời hoặc huỷ liên kết phụ huynh")}</h1>
    <p>{t("Tạo mã cho tài khoản phụ huynh đã đăng ký. Sau khi phụ huynh nhập mã, giáo viên phải xác nhận.")}</p>
    <form onSubmit={submit}><label>{t("Email phụ huynh")}<input required type="email" value={email}
      onChange={e => {setEmail(e.target.value);setCode("");setMsg("");}} /></label>
      <button disabled={busy} value="issue">{t("Tạo mã mời")}</button>{" "}
      <button disabled={busy} value="revoke">{t("Huỷ mã và quyền xem của phụ huynh này")}</button></form>
    <p role="status">{t(msg)} {code && <code>{code}</code>}</p></section>;
}
