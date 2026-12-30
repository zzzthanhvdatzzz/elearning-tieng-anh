"use client";

import { useLanguage } from "@/lib/language";
import { useTheme } from "@/lib/theme-context";
import { normalizeLanguage } from "@/lib/messages";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { api, hasRole, Me } from "@/lib/api";
import Bell from "@/components/Bell";

const ROLE_LABEL: Record<string, string> = {
  student: "Học sinh", teacher: "Giáo viên", admin: "Quản trị", parent: "Phụ huynh",
};

type NavItem = { href: string; label: string; mobileLabel?: string; match?: string[] };

function isExamRoute(pathname: string) {
  return ["/practice/", "/writing/", "/speaking/"].some(
    (p) => pathname === p || pathname.startsWith(p),
  ) || /^\/assignments\/\d+\/practice(\/|$)/.test(pathname);
}

function primaryItems(me: Me): NavItem[] {
  if (hasRole(me, "student") && me.role === "student") {
    return [
      { href: "/dashboard", label: "Tổng quan", mobileLabel: "Trang chủ" },
      { href: "/assignments", label: "Bài được giao", mobileLabel: "Bài tập" },
      { href: "/units", label: "Lộ trình", mobileLabel: "Tự học", match: ["/units", "/lesson"] },
      { href: `/reports/student/${me.id}`, label: "Báo cáo", mobileLabel: "Tiến độ", match: ["/reports/student"] },
    ];
  }
  if (hasRole(me, "teacher") && me.role === "teacher") {
    return [
      { href: "/dashboard", label: "Tổng quan", mobileLabel: "Tổng quan" },
      { href: "/teacher/classes", label: "Lớp", mobileLabel: "Lớp học" },
      {
        href: "/teacher/writing", label: "Chấm bài", mobileLabel: "Chấm bài",
        match: ["/teacher/writing", "/teacher/speaking"],
      },
      { href: "/teacher/videos", label: "Video", mobileLabel: "Video" },
    ];
  }
  if (me.role === "parent") {
    return [{ href: "/parent", label: "Báo cáo của con", mobileLabel: "Báo cáo", match: ["/parent"] }];
  }
  return [
    { href: "/dashboard", label: "Tổng quan", mobileLabel: "Tổng quan" },
    { href: "/admin/users", label: "Tài khoản", mobileLabel: "Tài khoản" },
    { href: "/admin/content", label: "Nội dung", mobileLabel: "Nội dung" },
    { href: "/admin/audit", label: "Nhật ký", mobileLabel: "Nhật ký" },
  ];
}

function NavInner() {
  const { language, setLanguage, t } = useLanguage();
  const { theme, toggleTheme } = useTheme();
  const [me, setMe] = useState<Me | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const accountMenuRef = useRef<HTMLDetailsElement>(null);
  const pathname = usePathname() || "/";

  useEffect(() => {
    setDrawerOpen(false);
    if (accountMenuRef.current) accountMenuRef.current.open = false;
    // Stop any playing lesson audio/video or speech synthesis when leaving a route.
    document.querySelectorAll<HTMLMediaElement>("audio, video").forEach((el) => {
      if (!el.paused) el.pause();
    });
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (pathname === "/login" || pathname === "/register") {
      setMe(null);
      return;
    }
    api<Me>("/api/me").then(setMe).catch(() => setMe(null));
  }, [pathname]);

  async function logout() {
    await api("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  }

  const isActive = (item: NavItem) => {
    const prefixes = item.match ?? [item.href];
    return prefixes.some((p) => pathname === p || pathname.startsWith(`${p}/`));
  };

  const name = me ? (me.full_name || me.email) : "";
  const shortName = name.trim().split(/\s+/).slice(-2).join(" ") || name;
  const initial = name.trim().charAt(0).toUpperCase() || "?";
  const roleNames = me
    ? Array.from(new Set([me.role, ...(me.extra_roles ?? [])]))
        .map((role) => t(ROLE_LABEL[role] ?? role))
        .join(" + ")
    : "";
  const items = me ? primaryItems(me) : [];
  const hideBottomBar = !me || isExamRoute(pathname);

  return (
    <>
      <header className={`topbar${isExamRoute(pathname) ? " topbar-focus" : ""}`}>
        <Link className="brand" href={me?.home ?? "/"}>English<span>Hub</span></Link>

        {me ? (
          <nav className="nav-desktop" aria-label={t("Điều hướng chính")}>
            {items.map((item) => (
              <Link key={item.href} className={isActive(item) ? "active" : ""} href={item.href}>
                {t(item.label)}
              </Link>
            ))}
            {hasRole(me, "teacher") && me.role !== "teacher" && (
              <Link className={pathname.startsWith("/teacher/videos") ? "active" : ""} href="/teacher/videos">
                {t("Video")}
              </Link>
            )}
            {hasRole(me, "admin") && (
              <>
                <Link className={pathname.startsWith("/admin/import") ? "active" : ""} href="/admin/import">
                  Import
                </Link>
                <Link className={pathname.startsWith("/admin/family-reports") ? "active" : ""} href="/admin/family-reports">
                  {t("Báo cáo tháng")}
                </Link>
              </>
            )}
          </nav>
        ) : (
          <nav className="nav-guest" aria-label={t("Tài khoản")}>
            <Link className={pathname === "/login" ? "active" : ""} href="/login">{t("Đăng nhập")}</Link>
            <Link className={pathname === "/register" ? "active" : ""} href="/register">{t("Đăng ký")}</Link>
          </nav>
        )}

        <div className="topbar-tools">
          {me && <Bell unread={me.unread ?? 0} />}
          <button
            type="button"
            className="theme-toggle"
            aria-label={t(theme === "dark" ? "Chuyển sang chế độ sáng" : "Chuyển sang chế độ tối")}
            title={t(theme === "dark" ? "Chuyển sang chế độ sáng" : "Chuyển sang chế độ tối")}
            onClick={toggleTheme}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              {theme === "dark" ? (
                <>
                  <circle cx="12" cy="12" r="4" />
                  <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" />
                </>
              ) : (
                <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
              )}
            </svg>
          </button>
          <select
            className="language-select"
            aria-label={t("Ngôn ngữ")}
            value={language}
            onChange={(event) => setLanguage(normalizeLanguage(event.target.value))}
          >
            <option value="vi" lang="vi">Tiếng Việt</option>
            <option value="en" lang="en">English</option>
          </select>

          {me && (
            <>
              <details className="account-menu" ref={accountMenuRef}>
                <summary className="who" title={`${name} · ${roleNames}`}>
                  <span className="avatar" aria-hidden>{initial}</span>
                  <span className="who-name">{shortName}</span>
                </summary>
                <div className="account-drop">
                  <div className="account-head">
                    <strong>{name}</strong>
                    <small className="muted">{roleNames}</small>
                  </div>
                  {hasRole(me, "student") && (
                    <Link href="/settings/parent-link">{t("Email phụ huynh")}</Link>
                  )}
                  {hasRole(me, "teacher") && (
                    <>
                      <Link href="/teacher/writing">{t("Chấm bài viết")}</Link>
                      <Link href="/teacher/speaking">{t("Chấm bài nói")}</Link>
                      <Link href="/teacher/videos">{t("Video bài giảng")}</Link>
                    </>
                  )}
                  {hasRole(me, "admin") && (
                    <>
                      <Link href="/admin/import">{t("Import câu hỏi")}</Link>
                      <Link href="/admin/family-reports">{t("Báo cáo tháng phụ huynh")}</Link>
                    </>
                  )}
                  <Link href="/notifications">{t("Thông báo")}</Link>
                  <Link href="/settings/password">{t("Đổi mật khẩu")}</Link>
                </div>
              </details>
              <button type="button" className="link nav-signout" onClick={logout}>
                {t("Đăng xuất")}
              </button>
              <button
                type="button"
                className="menu-toggle"
                aria-label={t("Mở menu tài khoản")}
                aria-expanded={drawerOpen}
                onClick={() => setDrawerOpen((v) => !v)}
              >
                {drawerOpen ? "✕" : "☰"}
              </button>
            </>
          )}
        </div>
      </header>

      {me && drawerOpen && (
        <div className="mobile-drawer" role="region" aria-label={t("Menu tài khoản")}>
          <div className="mobile-drawer-head">
            <span className="avatar" aria-hidden>{initial}</span>
            <div>
              <strong>{name}</strong>
              <div className="muted" style={{ fontSize: ".84rem" }}>{roleNames}</div>
            </div>
          </div>
          <div className="mobile-drawer-links">
            {hasRole(me, "student") && (
              <Link href="/settings/parent-link">{t("Email phụ huynh")}</Link>
            )}
            {hasRole(me, "teacher") && (
              <>
                <Link href="/teacher/writing">{t("Chấm bài viết")}</Link>
                <Link href="/teacher/speaking">{t("Chấm bài nói")}</Link>
                <Link href="/teacher/videos">{t("Video bài giảng")}</Link>
              </>
            )}
            {hasRole(me, "admin") && (
              <>
                <Link href="/admin/import">{t("Import câu hỏi")}</Link>
                <Link href="/admin/family-reports">{t("Báo cáo tháng phụ huynh")}</Link>
              </>
            )}
            <Link href="/notifications">{t("Thông báo")}</Link>
            <Link href="/settings/password">{t("Đổi mật khẩu")}</Link>
            <button type="button" className="btn danger sm" onClick={logout}>
              {t("Đăng xuất")}
            </button>
          </div>
        </div>
      )}

      {!hideBottomBar && items.length > 0 && (
        <nav className="bottom-nav" aria-label={t("Điều hướng nhanh")}>
          {items.map((item) => (
            <Link key={item.href} className={isActive(item) ? "active" : ""} href={item.href}>
              <span>{t(item.mobileLabel ?? item.label)}</span>
            </Link>
          ))}
        </nav>
      )}
    </>
  );
}

export default function Nav() {
  return (
    <Suspense fallback={<header className="topbar"><Link className="brand" href="/">English<span>Hub</span></Link></header>}>
      <NavInner />
    </Suspense>
  );
}
