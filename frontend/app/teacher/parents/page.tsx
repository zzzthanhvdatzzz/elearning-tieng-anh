"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { useLanguage } from "@/lib/language";

type Row = { id: number; student: string; parent: string; parent_email: string; klass: string | null };
type ParentLinks = { items: Row[]; requests: Row[] | null };
type Action = "approve" | "reject" | "revoke";

export default function TeacherParentsPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [data, setData] = useState<ParentLinks | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      setData(await api<ParentLinks>("/api/staff/parent-links"));
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) router.replace("/login");
      else setError("Lỗi tải danh sách");
    }
  }

  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function manage(id: number, action: Action) {
    if (busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      if (action === "revoke") {
        await api(`/api/staff/parent-links/${id}/revoke`, { method: "POST" });
        setMessage("Đã huỷ quyền liên kết.");
      } else {
        await api(`/api/teacher/parent-requests/${id}`, {
          method: "POST", body: JSON.stringify({ approve: action === "approve" }),
        });
      }
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không thể cập nhật liên kết.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h1>{t("Liên kết phụ huynh")}</h1>
      {error && <div className="alert alert-error" role="alert">{t(error)}</div>}
      <div role="status">{message && <p>{t(message)}</p>}</div>
      {!data && !error && <p className="muted">{t("Đang tải…")}</p>}
      {data && [
        { key: "requests", rows: data.requests, title: "Yêu cầu liên kết phụ huynh", empty: "Không có yêu cầu nào đang chờ." },
        { key: "approved", rows: data.items, title: "Liên kết đã duyệt", empty: "Chưa có liên kết nào được duyệt." },
      ].map(({ key, rows, title, empty }) => rows && (
        <section className="card" key={key} aria-labelledby={`parent-links-${key}`}>
          <h2 id={`parent-links-${key}`}>{t(title)}</h2>
          {rows.length === 0 ? <p className="muted">{t(empty)}</p> : (
            <table className="table">
              <thead><tr><th>{t("Học sinh")}</th><th>{t("Lớp")}</th><th>{t("Phụ huynh")}</th><th></th></tr></thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <td>{row.student}</td>
                    <td>{row.klass ?? "—"}</td>
                    <td>
                      {row.parent}
                      {row.parent_email !== row.parent && <><br /><small className="muted">{row.parent_email}</small></>}
                    </td>
                    <td>
                      {key === "requests" ? <>
                        <button type="button" className="link" disabled={busy}
                          onClick={() => manage(row.id, "approve")}>{t("Duyệt")}</button>{" · "}
                        <button type="button" className="link" disabled={busy}
                          onClick={() => manage(row.id, "reject")}>{t("Từ chối")}</button>
                      </> : (
                        <button type="button" className="link" disabled={busy}
                          onClick={() => manage(row.id, "revoke")}>{t("Huỷ liên kết")}</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      ))}
    </>
  );
}
