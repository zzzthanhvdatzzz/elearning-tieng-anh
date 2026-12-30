"use client";

import { useLanguage } from "@/lib/language";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, ApiError, Me } from "@/lib/api";

type Mode = "student" | "parent";

export default function RegisterPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("student");
  const [form, setForm] = useState({ full_name: "", email: "", password: "", password_confirmation: "", join_code: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const passwordsMatch = form.password_confirmation !== "" && form.password === form.password_confirmation;
  const passwordMismatch = form.password_confirmation !== "" && !passwordsMatch;

  function set(key: keyof typeof form) {
    return (e: React.ChangeEvent<HTMLInputElement>) =>
      setForm((f) => ({ ...f, [key]: e.target.value }));
  }

  function switchMode(next: Mode) {
    setMode(next);
    setError("");
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy || !passwordsMatch) return;
    setBusy(true);
    setError("");
    const { join_code, ...account } = form;
    try {
      if (mode === "student") {
        await api<Me>("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({ ...account, join_code }),
        });
        router.replace("/placement");    // AC1.3: đăng ký xong vào bài kiểm tra đầu vào
      } else {
        await api<Me>("/api/auth/register-parent", {
          method: "POST",
          body: JSON.stringify(account),
        });
        router.replace("/parent");       // phụ huynh vào thẳng trang gửi yêu cầu liên kết
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không kết nối được tới server");
      setBusy(false);
    }
  }

  const isStudent = mode === "student";

  return (
    <>
      <h1>{t("Đăng ký tài khoản")}</h1>
      <div className="tabs" role="tablist" aria-label={t("Chọn loại tài khoản")}>
        <button type="button" role="tab" aria-selected={isStudent}
                className={isStudent ? "tab active" : "tab"}
                onClick={() => switchMode("student")}>{t("Học sinh")}</button>
        <button type="button" role="tab" aria-selected={!isStudent}
                className={!isStudent ? "tab active" : "tab"}
                onClick={() => switchMode("parent")}>{t("Phụ huynh")}</button>
      </div>

      <p className="muted">
        {isStudent
          ? t("Cần mã lớp 6 ký tự do giáo viên cấp.")
          : t("Sau khi đăng ký, bạn gửi yêu cầu liên kết bằng email của con; giáo viên chủ nhiệm duyệt thì mới xem được báo cáo.")}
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
          <input type="password" name="password_confirmation" value={form.password_confirmation} onChange={set("password_confirmation")} required
            minLength={8} autoComplete="new-password" aria-invalid={passwordMismatch}
            aria-describedby={passwordMismatch ? "password-confirmation-error" : undefined} />
        </label>
        {passwordMismatch && <p id="password-confirmation-error" className="wrong" role="alert">
          {t("Mật khẩu nhập lại không khớp.")}
        </p>}
        {isStudent && (
          <label>{t("Mã lớp")}<input value={form.join_code} onChange={set("join_code")} required maxLength={6}
                   style={{ textTransform: "uppercase" }} placeholder="VD: 8A1X21" />
          </label>
        )}
        <button type="submit" disabled={busy || !passwordsMatch}>
          {busy ? t("Đang tạo…") : isStudent ? t("Tạo tài khoản học sinh") : t("Tạo tài khoản phụ huynh")}
        </button>
      </form>

      <p className="muted">{t("Đã có tài khoản?") + " "}<Link href="/login">{t("Đăng nhập")}</Link></p>
    </>
  );
}
