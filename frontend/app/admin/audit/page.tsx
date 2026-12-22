"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type Row = {
  id: number; at: string; actor: string; action: string;
  action_label: string; target: string; detail: string;
};

export default function AuditPage() {
  const { t, timestamp } = useLanguage();
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [actions, setActions] = useState<Record<string, string>>({});
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ items: Row[]; actions: Record<string, string> }>(`/api/admin/audit?action=${filter}`)
      .then((d) => { setRows(d.items); setActions(d.actions); })
      .catch((e) => {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) router.replace("/login");
        else setError("Lỗi tải nhật ký");
      });
  }, [filter, router]);

  return (
    <>
      <h1>{t("Nhật ký hoạt động")}</h1>
      <p className="muted">{t("Ghi lại các thao tác nhạy cảm: khoá tài khoản, duyệt phụ huynh, chấm và mở lại bài. Không lưu nội dung bài làm của học sinh.")}</p>
      {error && <div className="alert alert-error">{t(error)}</div>}

      <div className="card form">
        <label>{t("Lọc theo loại")}<select value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">{t("— tất cả —")}</option>
            {Object.entries(actions).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}
          </select>
        </label>
      </div>

      {!rows && <p className="muted">{t("Đang tải…")}</p>}
      {rows && rows.length === 0 && <div className="card"><p className="muted">{t("Chưa có ghi nhận nào.")}</p></div>}
      {rows && rows.length > 0 && (
        <table className="table">
          <thead><tr><th>{t("Lúc")}</th><th>{t("Người làm")}</th><th>{t("Việc")}</th><th>{t("Đối tượng")}</th><th>{t("Chi tiết")}</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{timestamp(r.at)}</td><td>{r.actor || "—"}</td>
                <td>{t(r.action_label)}</td><td>{r.target}</td><td>{t(r.detail)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
