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
  student: "Học sinh", teacher: "Giáo viên", admin: "Quản trị",
};

export default function AdminUsersPage() {
  const { t, locale } = useLanguage();
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [roles, setRoles] = useState<string[]>([]);
  const [filter, setFilter] = useState({ role: "", q: "" });
  const [showCreate, setShowCreate] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [form, setForm] = useState({ email: "", full_name: "", role: "teacher", password: "" });
  const [newPassword, setNewPassword] = useState("");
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
  useEffect(() => { void load(); }, [filter.role, filter.q, page]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setPage(1); }, [filter.role, filter.q]);

  const selected = rows?.find((u) => u.id === selectedId) ?? null;

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError(""); setFlash("");
    try {
      await api("/api/admin/users", { method: "POST", body: JSON.stringify(form) });
      setFlash("Đã tạo tài khoản.");
      setForm({ email: "", full_name: "", role: "teacher", password: "" });
      setShowCreate(false);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Tạo tài khoản thất bại");
    }
  }

  async function toggle(u: Row) {
    const msg = u.active
      ? t("Khoá tài khoản {1} ({2})?", u.full_name || u.email, u.email)
      : t("Mở khoá tài khoản {1} ({2})?", u.full_name || u.email, u.email);
    if (!confirm(msg)) return;
    setError(""); setFlash(""); setBusyId(u.id);
    try {
      await api(`/api/admin/users/${u.id}/toggle`, { method: "POST" });
      setFlash(u.active ? t("Đã khoá tài khoản {1}.", u.email) : t("Đã mở khoá tài khoản {1}.", u.email));
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Thao tác thất bại");
    } finally {
      setBusyId(null);
    }
  }

  async function resetPassword(u: Row) {
    const nextPw = newPassword.trim();
    if (nextPw.length < 8) {
      setError(t("Mật khẩu mới cho {1} phải có ít nhất 8 ký tự.", u.email));
      return;
    }
    setError(""); setFlash(""); setBusyId(u.id);
    try {
      await api(`/api/admin/users/${u.id}/reset-password`, {
        method: "POST",
        body: JSON.stringify({ new_password: nextPw }),
      });
      setNewPassword("");
      setFlash(t("Đã đặt lại mật khẩu cho {1}.", u.email));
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
      setFlash(t("Đã cập nhật vai trò bổ sung cho {1}.", u.email));
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Cập nhật vai trò thất bại");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t("Tài khoản")}</h1>
          <p className="muted" style={{ margin: ".1rem 0 0" }}>
            {t("Quản lý người dùng trong trường")} ({total})
          </p>
        </div>
        <button type="button" className="btn sm" onClick={() => setShowCreate((v) => !v)}>
          {showCreate ? t("Đóng biểu mẫu") : t("Tạo tài khoản")}
        </button>
      </div>

      {flash && <div className="alert alert-ok" style={{ marginBottom: ".7rem" }}>{t(flash)}</div>}
      {error && <div className="alert alert-error" style={{ marginBottom: ".7rem" }}>{t(error)}</div>}

      {/* Biểu mẫu tạo mới chỉ mở khi cần, không cản trở việc tìm kiếm */}
      {showCreate && (
        <section className="card form">
          <h2>{t("Tạo tài khoản mới")}</h2>
          <form onSubmit={create}>
            <label>Email
              <input type="email" value={form.email}
                onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))} required />
            </label>
            <label>{t("Họ tên")}
              <input value={form.full_name}
                onChange={(e) => setForm((f) => ({ ...f, full_name: e.target.value }))} />
            </label>
            <label>{t("Vai trò")}
              <select value={form.role} onChange={(e) => setForm((f) => ({ ...f, role: e.target.value }))}>
                {roles.map((r) => <option key={r} value={r}>{t(LABEL[r] ?? r)}</option>)}
              </select>
            </label>
            <label>{t("Mật khẩu ban đầu (tối thiểu 8 ký tự)")}
              <input value={form.password} minLength={8} required
                onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))} />
            </label>
            <div style={{ display: "flex", gap: ".5rem", flexWrap: "wrap" }}>
              <button type="submit">{t("Tạo tài khoản")}</button>
              <button type="button" className="btn ghost" onClick={() => setShowCreate(false)}>{t("Huỷ")}</button>
            </div>
          </form>
        </section>
      )}

      {/* Tìm kiếm và lọc vai trò đặt đầu trang */}
      <section className="card form" style={{ padding: "1rem 1.15rem" }}>
        <label style={{ margin: 0 }}>{t("Tìm theo email hoặc tên")}
          <input
            type="search"
            value={filter.q}
            onChange={(e) => setFilter((f) => ({ ...f, q: e.target.value }))}
            placeholder={t("Nhập tên hoặc email để tìm nhanh…")}
          />
        </label>
        <div className="rail" style={{ marginTop: ".65rem", marginBottom: 0 }}>
          <button type="button" className="rail-btn" aria-pressed={filter.role === ""}
            onClick={() => setFilter((f) => ({ ...f, role: "" }))}>{t("Tất cả")}</button>
          {roles.map((r) => (
            <button key={r} type="button" className="rail-btn" aria-pressed={filter.role === r}
              onClick={() => setFilter((f) => ({ ...f, role: r }))}>{t(LABEL[r] ?? r)}</button>
          ))}
        </div>
      </section>

      {/* Hồ sơ chi tiết người dùng khi chọn thao tác nhạy cảm */}
      {selected && (
        <section className="card form" aria-label={t("Hồ sơ tài khoản")}>
          <div className="row-between">
            <div>
              <h2 style={{ margin: 0 }}>{selected.full_name || selected.email}</h2>
              <p className="muted" style={{ margin: ".15rem 0 0" }}>
                {selected.email} ({t(LABEL[selected.role] ?? selected.role)}){" "}
                {selected.active ? <span className="done">{t("Đang hoạt động")}</span> : <span className="wrong">{t("Đã khoá")}</span>}
              </p>
            </div>
            <button type="button" className="btn ghost sm" onClick={() => { setSelectedId(null); setNewPassword(""); }}>
              {t("Đóng hồ sơ")}
            </button>
          </div>

          <div style={{ marginTop: ".85rem" }}>
            <strong style={{ display: "block", marginBottom: ".35rem" }}>{t("Vai trò bổ sung")}</strong>
            <div style={{ display: "flex", gap: ".8rem", flexWrap: "wrap" }}>
              {roles.filter((r) => r !== selected.role).map((r) => (
                <label key={r} style={{ display: "inline-flex", alignItems: "center", gap: ".35rem", margin: 0, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    style={{ width: "auto", margin: 0 }}
                    checked={(selected.extra_roles ?? []).includes(r)}
                    disabled={busyId === selected.id}
                    onChange={(e) => toggleExtraRole(selected, r, e.target.checked)}
                  />
                  {t(LABEL[r] ?? r)}
                </label>
              ))}
            </div>
          </div>

          <div style={{ marginTop: ".9rem" }}>
            <label style={{ margin: 0 }}>{t("Đặt lại mật khẩu mới (tối thiểu 8 ký tự)")}
              <div style={{ display: "flex", gap: ".5rem", flexWrap: "wrap", marginTop: ".35rem" }}>
                <input
                  type="password"
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder={t("Nhập mật khẩu mới…")}
                  style={{ flex: "1 1 200px", marginTop: 0 }}
                />
                <button type="button" className="btn sm" disabled={busyId === selected.id}
                  onClick={() => resetPassword(selected)}>{t("Đặt lại mật khẩu")}</button>
              </div>
            </label>
          </div>

          <details style={{ marginTop: ".85rem" }}>
            <summary style={{ cursor: "pointer", fontWeight: 600 }}>
              {t("Lịch sử đăng nhập (90 ngày)")}
              {selected.last_login_at ? `: ${new Date(selected.last_login_at + "Z").toLocaleString(locale, { timeZone: "Asia/Ho_Chi_Minh" })}` : ""}
            </summary>
            {(selected.login_history?.length ?? 0) === 0 ? (
              <p className="muted">{t("Chưa có dữ liệu đăng nhập.")}</p>
            ) : (
              <ul>
                {(selected.login_history ?? []).map((at, i) => (
                  <li key={i}>{new Date(at).toLocaleString(locale, { timeZone: "Asia/Ho_Chi_Minh" })}</li>
                ))}
              </ul>
            )}
          </details>

          <div className="danger-box">
            <div className="row-between">
              <span>{selected.active ? t("Khoá tài khoản này sẽ ngắt phiên đăng nhập ngay lập tức.") : t("Mở khoá để người dùng đăng nhập trở lại.")}</span>
              <button type="button" className={selected.active ? "btn danger sm" : "btn sm"} disabled={busyId === selected.id}
                onClick={() => toggle(selected)}>
                {selected.active ? t("Khoá tài khoản") : t("Mở khoá tài khoản")}
              </button>
            </div>
          </div>
        </section>
      )}

      {rows && rows.length === 0 && (
        <div className="card"><p className="muted">{t("Không tìm thấy tài khoản phù hợp.")}</p></div>
      )}

      {rows && rows.length > 0 && (
        <table className="table responsive-cards">
          <thead>
            <tr>
              <th>{t("Họ tên")}</th>
              <th>Email</th>
              <th>{t("Vai trò")}</th>
              <th>{t("Trạng thái")}</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((u) => (
              <tr key={u.id}>
                <td className="card-title-cell">
                  <div>{u.full_name || "—"}</div>
                  <small className="muted">{u.email}</small>
                </td>
                <td data-label="Email">{u.email}</td>
                <td data-label={t("Vai trò")}>
                  <span>
                    <b>{t(LABEL[u.role] ?? u.role)}</b>
                    {(u.extra_roles?.length ?? 0) > 0 && (
                      <> ({u.extra_roles!.map((er) => t(LABEL[er] ?? er)).join(", ")})</>
                    )}
                  </span>
                </td>
                <td data-label={t("Trạng thái")}>
                  {u.active ? <span className="done">{t("Đang hoạt động")}</span> : <span className="wrong">{t("Đã khoá")}</span>}
                </td>
                <td className="card-actions-cell">
                  <div className="assignment-actions">
                    <button
                      type="button"
                      className={selectedId === u.id ? "btn sm" : "btn ghost sm"}
                      onClick={() => {
                        setSelectedId(selectedId === u.id ? null : u.id);
                        setNewPassword("");
                      }}
                    >
                      {selectedId === u.id ? t("Đang xem hồ sơ") : t("Xem hồ sơ")}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {rows && total > 0 && (
        <div className="row-between" style={{ marginTop: ".8rem" }}>
          <span className="muted">{total} {t("tài khoản")}, {t("trang")} {page}/{pages}</span>
          <span style={{ display: "flex", gap: ".5rem" }}>
            <button type="button" className="btn ghost sm" disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}>{t("Trước")}</button>
            <button type="button" className="btn ghost sm" disabled={page >= pages}
              onClick={() => setPage((p) => Math.min(pages, p + 1))}>{t("Sau")}</button>
          </span>
        </div>
      )}
    </>
  );
}
