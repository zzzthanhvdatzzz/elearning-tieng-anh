"use client";

import { useLanguage } from "@/lib/language";
import { normalizeLanguage } from "@/lib/messages";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { api, hasRole, Me } from "@/lib/api";
import Bell from "@/components/Bell";

const ROLE_LABEL: Record<string, string> = {
  student: "Học sinh", teacher: "Giáo viên", parent: "Phụ huynh", admin: "Quản trị",
};

function NavLinks() {
  const { t } = useLanguage();
  const [me, setMe] = useState<Me | null>(null);
  const pathname = usePathname();

  useEffect(() => {
    api<Me>("/api/me").then(setMe).catch(() => setMe(null));
  }, [pathname]);

  async function logout() {
    await api("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  }

  const name = me ? (me.full_name || me.email) : "";
  const initial = name.trim().charAt(0).toUpperCase();
  const cls = (href: string) => (pathname === href || pathname.startsWith(`${href}/`) ? "active" : "");
  const roleNames = me
    ? Array.from(new Set([me.role, ...(me.extra_roles ?? [])]))
        .map((role) => t(ROLE_LABEL[role] ?? role))
        .join(" + ")
    : "";

  return (
    <nav>
      {me ? (
        <>
          <Link className={cls("/dashboard")} href="/dashboard">{t("Tổng quan")}</Link>
          {hasRole(me, "student") && (
            <>
              <Link className={cls("/units")} href="/units">{t("Lộ trình")}</Link>
              <Link className={cls("/placement")} href="/placement">{t("Đầu vào")}</Link>
              <Link className={cls("/assignments")} href="/assignments">{t("Bài được giao")}</Link>
              <Link className={cls(`/reports/student/${me.id}`)} href={`/reports/student/${me.id}`}>{t("Báo cáo")}</Link>
            </>
          )}
          {hasRole(me, "teacher") && (
            <>
              <Link className={cls("/teacher/classes")} href="/teacher/classes">{t("Lớp")}</Link>
              <Link className={cls("/teacher/placement")} href="/teacher/placement">{t("Chấm đầu vào")}</Link>
              <Link className={cls("/teacher/writing")} href="/teacher/writing">{t("Chấm bài viết")}</Link>
              <Link className={cls("/teacher/speaking")} href="/teacher/speaking">{t("Chấm bài nói")}</Link>
              <Link className={cls("/teacher/videos")} href="/teacher/videos">{t("Video bài giảng")}</Link>
            </>
          )}
          {(hasRole(me, "teacher") || hasRole(me, "admin")) && (
            <Link className={cls("/teacher/parents")} href="/teacher/parents">{t("Phụ huynh")}</Link>
          )}
          {hasRole(me, "parent") && <Link className={cls("/parent")} href="/parent">{t("Báo cáo của con")}</Link>}
          {hasRole(me, "admin") && (
            <>
              <Link className={cls("/admin/users")} href="/admin/users">{t("Tài khoản")}</Link>
              <Link className={cls("/admin/content")} href="/admin/content">{t("Nội dung")}</Link>
              <Link className={cls("/admin/import")} href="/admin/import">Import</Link>
              <Link className={cls("/admin/audit")} href="/admin/audit">{t("Nhật ký")}</Link>
            </>
          )}
          <Link className={cls("/settings/password")} href="/settings/password">{t("Mật khẩu")}</Link>
          <span className="who">
            <span className="avatar" aria-hidden>{initial}</span>
            {name} · {roleNames}
          </span>
          <Bell unread={me.unread ?? 0} />
          <button type="button" className="link" onClick={logout}>{t("Đăng xuất")}</button>
        </>
      ) : (
        <>
          <Link className={cls("/login")} href="/login">{t("Đăng nhập")}</Link>
          <Link className={cls("/register")} href="/register">{t("Đăng ký")}</Link>
        </>
      )}
    </nav>
  );
}

export default function Nav() {
  const { language, setLanguage, t } = useLanguage();
  return (
    <header className="topbar">
      <Link className="brand" href="/">English<span>Hub</span></Link>
      <Suspense fallback={<nav />}>
        <NavLinks />
      </Suspense>
      <select
        className="language-select"
        aria-label={t("Ngôn ngữ")}
        value={language}
        onChange={(event) => setLanguage(normalizeLanguage(event.target.value))}
      >
        <option value="vi" lang="vi">Tiếng Việt</option>
        <option value="en" lang="en">English</option>
      </select>
    </header>
  );
}
