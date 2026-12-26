"use client";

import { useLanguage } from "@/lib/language";
import { localizeNotification } from "@/lib/messages";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type Item = { id: number; title: string; body: string; assignment_id?: number | null; is_read: boolean; at: string };

export default function Notifications() {
  const { language, t, timestamp } = useLanguage();
  const router = useRouter();
  const [items, setItems] = useState<Item[] | null>(null);
  const [error, setError] = useState("");

  function load() {
    api<{ unread: number; items: Item[] }>("/api/notifications")
      .then((d) => setItems(d.items))
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) router.replace("/login");
        else setError("Không tải được thông báo.");
      });
  }

  useEffect(load, [router]);

  async function markAll() {
    await api("/api/notifications/read", { method: "POST" });
    load();
  }

  if (error) return <div className="alert alert-error">{t(error)}</div>;
  if (!items) return <p className="muted">{t("Đang tải…")}</p>;

  return (
    <>
      <div className="row-between">
        <h1>{t("Thông báo")}</h1>
        {items.some((n) => !n.is_read) && (
          <button className="btn ghost" onClick={markAll}>{t("Đánh dấu tất cả đã đọc")}</button>
        )}
      </div>
      {items.length === 0 ? (
        <div className="card"><p className="muted">{t("Chưa có thông báo nào. Khi giáo viên giao bài hoặc trả điểm, thông báo sẽ xuất hiện ở đây.")}</p></div>
      ) : (
        <div className="card">
          <ul className="notice-list">
            {items.map((item) => {
              const { title, body } = localizeNotification(language, item.title, item.body);
              return (
                <li key={item.id} className={item.is_read ? "read" : "unread"}>
                  <div><b>{title}</b>{!item.is_read && <span className="pill">{t("mới")}</span>}</div>
                  {body && <p>{body}</p>}
                  {item.assignment_id && (
                    <p><Link href="/assignments">{t("Mở bài được giao →")}</Link></p>
                  )}
                  <em>{timestamp(item.at)}</em>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </>
  );
}
