"use client";

import { useLanguage } from "@/lib/language";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, ApiError, Me } from "@/lib/api";

export default function RegisterPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
    password_confirmation: "",
    join_code: "",
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const passwordsMatch = form.password_confirmation !== "" && form.password === form.password_confirmation;
  const passwordMismatch = form.password_confirmation !== "" && !passwordsMatch;

  function set(key: keyof typeof form) {
    return (e: React.ChangeEvent<HTMLInputElement>) =>
      setForm((f) => ({ ...f, [key]: e.target.value }));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy || !passwordsMatch) return;
    setBusy(true);
    setError("");
    try {
      await api<Me>("/api/auth/register", {
        method: "POST",
        body: JSON.stringify(form),
      });
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không kết nối được tới server");
      setBusy(false);
    }
  }

  return (
    <>
      <h1>{t("Đăng ký tài khoản")}</h1>
      <p className="muted">
        {t("Nhập mã lớp 6 ký tự do giáo viên cấp để bắt đầu học.")}
      </p>

      {error && <div className="alert alert-error">{t(error)}</div>}

      <form className="card form" onSubmit={submit}>
        <label>{t("Họ và tên")}<input value={form.full_name} onChange={set("full_name")} required />
        </label>
        <label>Email
          <input type="email" value={form.email} onChange={set("email")} required autoComplete="email" />
        </label>
        <label>{t("Mật khẩu (tối thiểu 8 ký tự)")}
          <input type="password" name="password" value={form.password} onChange={set("password")}
            required minLength={8} autoComplete="new-password" />
        </label>
        <label>{t("Nhập lại mật khẩu")}
          <input type="password" name="password_confirmation" value={form.password_confirmation}
            onChange={set("password_confirmation")} required minLength={8} autoComplete="new-password"
            aria-invalid={passwordMismatch}
            aria-describedby={passwordMismatch ? "password-confirmation-error" : undefined} />
        </label>
        {passwordMismatch && (
          <p id="password-confirmation-error" className="wrong" role="alert">
            {t("Mật khẩu nhập lại không khớp.")}
          </p>
        )}
        <label>{t("Mã lớp")}<input value={form.join_code} onChange={set("join_code")} required maxLength={6}
          style={{ textTransform: "uppercase" }} placeholder="VD: 8A1X21" />
        </label>
        <button type="submit" disabled={busy || !passwordsMatch}>
          {busy ? t("Đang tạo…") : t("Tạo tài khoản học sinh")}
        </button>
      </form>

      <p className="muted">{t("Đã có tài khoản?") + " "}<Link href="/login">{t("Đăng nhập")}</Link></p>
    </>
  );
}
