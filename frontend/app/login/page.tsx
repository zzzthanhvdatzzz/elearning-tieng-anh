"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, ApiError, Me } from "@/lib/api";

export default function LoginPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Đã có phiên thì không hiện form nữa: đưa thẳng về trang đúng vai trò.
  // (Backend trả `home` cho từng vai trò: học sinh /units, giáo viên /teacher/classes,
  useEffect(() => {
    api<Me>("/api/me").then((me) => router.replace(me.home)).catch(() => {});
  }, [router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const me = await api<Me>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      router.replace(me.home);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không kết nối được tới server");
      setBusy(false);
    }
  }

  return (
    <>
      <h1>{t("Đăng nhập")}</h1>
      {error && <div className="alert alert-error">{t(error)}</div>}
      <form className="card form" onSubmit={submit}>
        <label>
          Email
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
        </label>
        <label>{t("Mật khẩu")}<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" />
        </label>
        <button type="submit" disabled={busy}>{busy ? t("Đang vào…") : t("Đăng nhập")}</button>
      </form>
      <p className="muted">
        {t("Chưa có tài khoản?") + " "}<Link href="/register">{t("Đăng ký bằng mã lớp")}</Link>
      </p>
      <p className="muted" style={{ fontSize: ".9rem" }}>
        {t("Dành cho 3 vai trò đăng nhập chính: Học sinh, Giáo viên và Quản trị viên. Phụ huynh không cần tạo tài khoản — nhận báo cáo học tập tháng qua email đã xác minh.")}
      </p>
    </>
  );
}
