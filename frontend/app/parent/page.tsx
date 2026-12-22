"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type Child = { student_id: number; name: string; status: string };

export default function ParentPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [items, setItems] = useState<Child[] | null>(null);
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [flash, setFlash] = useState("");

  async function load() {
    try {
      const d = await api<{ items: Child[] }>("/api/parent/children");
      setItems(d.items);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else setError(err instanceof ApiError ? err.message : "Lỗi tải dữ liệu");
    }
  }
  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function link(e: React.FormEvent) {
    e.preventDefault();
    setError(""); setFlash("");
    try {
      await api("/api/parent/link", { method: "POST", body: JSON.stringify({ student_email: email }) });
      setFlash("Đã gửi yêu cầu. Giáo viên duyệt thì bạn mới xem được báo cáo.");
      setEmail("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Gửi yêu cầu thất bại");
    }
  }

  async function unlink(id: number) {
    await api(`/api/parent/link/${id}`, { method: "DELETE" });
    load();
  }

  return (
    <>
      <h1>{t("Báo cáo của con")}</h1>
      {flash && <div className="alert" style={{ background: "#e8f6ef", color: "#1b7f4b" }}>{t(flash)}</div>}
      {error && <div className="alert alert-error">{t(error)}</div>}

      <div className="card form">
        <h2>{t("Liên kết với tài khoản của con")}</h2>
        <p className="muted">{t("Nhập email học sinh; giáo viên bộ môn duyệt trước khi bạn xem dữ liệu (BR3).")}</p>
        <form onSubmit={link}>
          <label>{t("Email của con")}<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required
                   placeholder="hs@truong.edu.vn" />
          </label>
          <button type="submit">{t("Gửi yêu cầu liên kết")}</button>
        </form>
      </div>

      {items && items.length > 0 && (
        <div className="card">
          <h2>{t("Các con (")}{items.length})</h2>
          <ul className="lesson-list">
            {items.map((c) => (
              <li key={c.student_id}>
                {c.status === "approved"
                  ? <Link href={`/parent/report/${c.student_id}`}>{c.name}</Link>
                  : <span>{c.name} <span className="muted">{t("(chờ duyệt)")}</span></span>}
                {" "}
                <button type="button" className="link" onClick={() => unlink(c.student_id)}>{t("Huỷ liên kết")}</button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {items && items.length === 0 && <div className="card"><p className="muted">{t("Chưa có liên kết nào.")}</p></div>}
    </>
  );
}
