"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { api, hasRole, Me } from "@/lib/api";
import Bell from "@/components/Bell";

const ROLE_LABEL: Record<string, string> = {
  student: "Học sinh", teacher: "Giáo viên", parent: "Phụ huynh", admin: "Quản trị",
};

function NavLinks() {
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
        .map((r) => ROLE_LABEL[r] ?? r)
        .join(" + ")
    : "";

  return (
    <nav>
      {me ? (
        <>
          <Link className={cls("/dashboard")} href="/dashboard">Tổng quan</Link>
          {hasRole(me, "student") && (
            <>
              <Link className={cls("/units")} href="/units">Lộ trình</Link>
              <Link className={cls("/placement")} href="/placement">Đầu vào</Link>
              <Link className={cls("/assignments")} href="/assignments">Bài được giao</Link>
              <Link className={cls(`/reports/student/${me.id}`)} href={`/reports/student/${me.id}`}>Báo cáo</Link>
            </>
          )}
          {hasRole(me, "teacher") && (
            <>
              <Link className={cls("/teacher/classes")} href="/teacher/classes">Lớp</Link>
              <Link className={cls("/teacher/placement")} href="/teacher/placement">Chấm đầu vào</Link>
              <Link className={cls("/teacher/writing")} href="/teacher/writing">Chấm bài viết</Link>
              <Link className={cls("/teacher/speaking")} href="/teacher/speaking">Chấm bài nói</Link>
              <Link className={cls("/teacher/videos")} href="/teacher/videos">Video bài giảng</Link>
              <Link className={cls("/teacher/parents")} href="/teacher/parents">Phụ huynh</Link>
            </>
          )}
          {hasRole(me, "parent") && <Link className={cls("/parent")} href="/parent">Báo cáo của con</Link>}
          {hasRole(me, "admin") && (
            <>
              <Link className={cls("/admin/users")} href="/admin/users">Tài khoản</Link>
              <Link className={cls("/admin/content")} href="/admin/content">Nội dung</Link>
              <Link className={cls("/admin/import")} href="/admin/import">Import</Link>
              <Link className={cls("/admin/audit")} href="/admin/audit">Nhật ký</Link>
            </>
          )}
          <Link className={cls("/settings/password")} href="/settings/password">Mật khẩu</Link>
          <span className="who">
            <span className="avatar" aria-hidden>{initial}</span>
            {name} · {roleNames}
          </span>
          <Bell unread={me.unread ?? 0} />
          <button type="button" className="link" onClick={logout}>Đăng xuất</button>
        </>
      ) : (
        <>
          <Link className={cls("/login")} href="/login">Đăng nhập</Link>
          <Link className={cls("/register")} href="/register">Đăng ký</Link>
        </>
      )}
    </nav>
  );
}

export default function Nav() {
  return (
    <header className="topbar">
      <Link className="brand" href="/">English<span>Hub</span></Link>
      <Suspense fallback={<nav />}>
        <NavLinks />
      </Suspense>
    </header>
  );
}
