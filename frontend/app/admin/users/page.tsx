"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type Row = {
  id: number;
  email: string;
  full_name: string;
  role: string;
  extra_roles?: string[];
  active: boolean;
  last_login_at?: string | null;
  login_history?: string[];
};

const LABEL: Record<string, string> = {
  student: "Học sinh", teacher: "Giáo viên", parent: "Phụ huynh", admin: "Quản trị",
};

export default function AdminUsersPage() {
  const { t, locale } = useLanguage();
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [roles, setRoles] = useState<string[]>([]);
  const [filter, setFilter] = useState({ role: "", q: "" });
  const [form, setForm] = useState({ email: "", full_name: "", role: "teacher", password: "" });
  const [pwMap, setPwMap] = useState<Record<number, string>>({});
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [flash, setFlash] = useState("");
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [total, setTotal] = useState(0);

  async function load() {
    try {
      const qs = new URLSearchParams({ role: filter.role, q: filter.q, page: String(page) }).toString();
      const d = await api<{ items: Row[]; roles: string[]; total: number; pages: number }>(`/api/admin/users?${qs}`);
      setRows(d.items);
      setRoles(d.roles);
      setTotal(d.total);
      setPages(d.pages);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) router.replace("/login");
      else setError("Lỗi tải danh sách tài khoản");
    }
  }
  useEffect(() => { load(); }, [filter.role, filter.q, page]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setPage(1); }, [filter.role, filter.q]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError(""); setFlash("");
    try {
      await api("/api/admin/users", { method: "POST", body: JSON.stringify(form) });
      setFlash("Đã tạo tài khoản.");
      setForm({ email: "", full_name: "", role: "teacher", password: "" });
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Tạo tài khoản thất bại");
    }
  }

  async function toggle(id: number) {
    setError(""); setFlash("");
    try {
      await api(`/api/admin/users/${id}/toggle`, { method: "POST" });
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Thao tác thất bại");
    }
  }

  async function resetPassword(u: Row) {
    const nextPw = (pwMap[u.id] ?? "").trim();
    if (nextPw.length < 8) {
      setError(`Mật khẩu mới cho ${u.email} phải có ít nhất 8 ký tự.`);
      return;
    }
    setError(""); setFlash(""); setBusyId(u.id);
    try {
      await api(`/api/admin/users/${u.id}/reset-password`, {
        method: "POST",
        body: JSON.stringify({ new_password: nextPw }),
      });
      setPwMap((m) => ({ ...m, [u.id]: "" }));
      setFlash(`Đã đặt lại mật khẩu cho ${u.email}.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Đặt lại mật khẩu thất bại");
    } finally {
      setBusyId(null);
    }
  }

  async function toggleExtraRole(u: Row, role: string, checked: boolean) {
    const current = new Set(u.extra_roles ?? []);
    if (checked) current.add(role);
    else current.delete(role);
    const next = Array.from(current);
    setError(""); setFlash(""); setBusyId(u.id);
    try {
      await api(`/api/admin/users/${u.id}/roles`, {
        method: "POST",
        body: JSON.stringify({ extra_roles: next }),
      });
      setFlash(`Đã cập nhật vai trò phụ cho ${u.email}.`);
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Cập nhật vai trò thất bại");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <>
      <h1>{t("Tài khoản")}</h1>
      {flash && <div className="alert" style={{ background: "#e8f6ef", color: "#1b7f4b" }}>{t(flash)}</div>}
      {error && <div className="alert alert-error">{t(error)}</div>}

      <div className="card form">
        <h2>{t("Tạo tài khoản")}</h2>
        <form onSubmit={create}>
          <label>Email <input type="email" value={form.email}
                 onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))} required /></label>
          <label>{t("Họ tên") + " "}<input value={form.full_name}
                 onChange={(e) => setForm((f) => ({ ...f, full_name: e.target.value }))} /></label>
          <label>{t("Vai trò")}<select value={form.role} onChange={(e) => setForm((f) => ({ ...f, role: e.target.value }))}>
              {roles.map((r) => <option key={r} value={r}>{t(LABEL[r] ?? r)}</option>)}
            </select>
          </label>
          <label>{t("Mật khẩu ban đầu (≥ 8 ký tự)")}<input value={form.password} minLength={8} required
                   onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))} />
          </label>
          <button type="submit">{t("Tạo tài khoản")}</button>
        </form>
      </div>

      <div className="card form">
        <label>{t("Tìm theo email hoặc tên")}<input value={filter.q} onChange={(e) => setFilter((f) => ({ ...f, q: e.target.value }))} />
        </label>
        <label>{t("Lọc vai trò")}<select value={filter.role} onChange={(e) => setFilter((f) => ({ ...f, role: e.target.value }))}>
            <option value="">{t("— tất cả —")}</option>
            {roles.map((r) => <option key={r} value={r}>{t(LABEL[r] ?? r)}</option>)}
          </select>
        </label>
      </div>

      {rows && (
        <table className="table">
          <thead>
            <tr>
              <th>Email</th>
              <th>{t("Họ tên")}</th>
              <th>{t("Vai trò & Vai trò phụ (BR1)")}</th>
              <th>{t("Đăng nhập cuối")}</th>
              <th>{t("Trạng thái")}</th>
              <th>{t("Đặt lại mật khẩu")}</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((u) => (
              <tr key={u.id}>
                <td>{u.email}</td>
                <td>{u.full_name || "—"}</td>
                <td>
                  <div><b>{t(LABEL[u.role] ?? u.role)}</b></div>
                  {(u.extra_roles?.length ?? 0) > 0 && (
                    <div style={{ display: "flex", gap: ".25rem", flexWrap: "wrap", marginTop: ".25rem" }}>
                      {u.extra_roles!.map((er) => (
                        <span key={er} className="skill">{t(LABEL[er] ?? er)}</span>
                      ))}
                    </div>
                  )}
                  <div style={{ display: "flex", gap: ".5rem", flexWrap: "wrap", marginTop: ".3rem", fontSize: ".82rem" }}>
                    {roles.filter((r) => r !== u.role).map((r) => (
                      <label key={r} style={{ display: "inline-flex", alignItems: "center", gap: ".2rem", cursor: "pointer" }}>
                        <input
                          type="checkbox"
                          checked={(u.extra_roles ?? []).includes(r)}
                          disabled={busyId === u.id}
                          onChange={(e) => toggleExtraRole(u, r, e.target.checked)}
                        />
                        {t(LABEL[r] ?? r)}
                      </label>
                    ))}
                  </div>
                </td>
                <td className="muted">
                  {u.last_login_at ? new Date(u.last_login_at+"Z").toLocaleString(locale) : t("Chưa đăng nhập")}
                   <details><summary>{t("Lịch sử đăng nhập (90 ngày)")}</summary>
                   <ul>{(u.login_history??[]).map((at,i)=><li key={i}>{new Date(at).toLocaleString(locale)}</li>)}</ul></details>
                </td>
                <td>{u.active ? <span className="done">{t("đang hoạt động")}</span> : <span className="wrong">{t("đã khoá")}</span>}</td>
                <td>
                  <div style={{ display: "flex", gap: ".35rem", alignItems: "center" }}>
                    <input
                      type="password"
                      minLength={8}
                      placeholder={t("Mật khẩu mới (≥8)")}
                      value={pwMap[u.id] ?? ""}
                      onChange={(e) => setPwMap((m) => ({ ...m, [u.id]: e.target.value }))}
                      style={{ width: "135px", padding: ".35rem .5rem", borderRadius: "8px", border: "1px solid var(--line)" }}
                    />
                    <button
                      type="button"
                      className="link"
                      disabled={busyId === u.id}
                      onClick={() => resetPassword(u)}
                    >{t("Đặt lại")}</button>
                  </div>
                </td>
                <td>
                  <button type="button" className="link" onClick={() => toggle(u.id)}>
                    {u.active ? t("Khoá") : t("Mở khoá")}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {rows && total > 0 && (
        <div className="row-between" style={{ marginTop: ".8rem" }}>
          <span className="muted">{total}{" " + t("tài khoản · trang") + " "}{page}/{pages}</span>
          <span style={{ display: "flex", gap: ".5rem" }}>
            <button type="button" className="btn" disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}>{t("← Trước")}</button>
            <button type="button" className="btn" disabled={page >= pages}
                    onClick={() => setPage((p) => Math.min(pages, p + 1))}>{t("Sau →")}</button>
          </span>
        </div>
      )}
    </>
  );
}
