"use client";

import { useLanguage } from "@/lib/language";
import { localizeNotification } from "@/lib/messages";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { api } from "@/lib/api";

type Item = { id: number; title: string; body: string; is_read: boolean; at: string };

export default function Bell({ unread }: { unread: number }) {
  const { language, t, timestamp } = useLanguage();
  const pathname = usePathname();
  const [count, setCount] = useState(unread);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<Item[]>([]);

  useEffect(() => setCount(unread), [unread]);
  useEffect(() => setOpen(false), [pathname]);

  // Chuông tự cập nhật mỗi 30 giây và khi quay lại tab — để học sinh đang mở trang
  // vẫn thấy thông báo mới khi giáo viên vừa chấm bài, không phải F5.
  useEffect(() => {
    let alive = true;
    async function refresh() {
      if (document.visibilityState === "hidden") return;
      try {
        const data = await api<{ unread: number; items: Item[] }>("/api/notifications");
        if (!alive) return;
        setCount(data.unread);
        if (open) setItems(data.items);
      } catch {
        /* im lặng */
      }
    }
    const timer = setInterval(refresh, 30000);
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      alive = false;
      clearInterval(timer);
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [open]);

  async function toggle() {
    const next = !open;
    setOpen(next);
    if (!next) return;
    try {
      const data = await api<{ unread: number; items: Item[] }>("/api/notifications");
      setItems(data.items);
      setCount(data.unread);
    } catch {
      /* im lặng: không chặn thao tác chính khi API thông báo lỗi */
    }
  }

  async function markAll() {
    try {
      await api("/api/notifications/read", { method: "POST" });
      setItems((xs) => xs.map((x) => ({ ...x, is_read: true })));
      setCount(0);
    } catch {
      /* bỏ qua */
    }
  }

  return (
    <span style={{ position: "relative" }}>
      <button className="bell" onClick={toggle} aria-label={t("Thông báo ({1} chưa đọc)", count)} aria-expanded={open}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
          <path d="M13.73 21a2 2 0 0 1-3.46 0" />
        </svg>
        {count > 0 && <span className="bell-dot">{count > 9 ? "9+" : count}</span>}
      </button>
      {open && (
        <div className="bell-panel" role="dialog" aria-label={t("Danh sách thông báo")}>
          <div className="bell-head">
            <b>{t("Thông báo")}</b>
            {count > 0 && <button className="linkish" onClick={markAll}>{t("Đánh dấu đã đọc")}</button>}
          </div>
          {items.length === 0 ? (
            <p className="muted" style={{ padding: ".6rem .8rem" }}>{t("Chưa có thông báo nào.")}</p>
          ) : (
            <ul className="bell-list">
              {items.map((item) => {
                const { title, body } = localizeNotification(language, item.title, item.body);
                return (
                  <li key={item.id} className={item.is_read ? "" : "unread"}>
                    <b>{title}</b>
                    {body && <span>{body}</span>}
                    <em>{timestamp(item.at)}</em>
                  </li>
                );
              })}
            </ul>
          )}
          <Link className="bell-foot" href="/notifications">{t("Xem tất cả")}</Link>
        </div>
      )}
    </span>
  );
}
