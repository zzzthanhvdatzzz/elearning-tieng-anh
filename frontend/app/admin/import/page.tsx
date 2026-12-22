"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError, API } from "@/lib/api";

type Lesson = { id: number; code: string; title: string };
type Result = { added: number; errors: { row: number; reason: string }[] };

export default function AdminImportPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [lessonId, setLessonId] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<{ items: Lesson[] }>("/api/admin/lessons")
      .then((d) => { setLessons(d.items); if (d.items[0]) setLessonId(String(d.items[0].id)); })
      .catch((err) => {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) router.replace("/login");
        else setError("Lỗi tải danh sách bài học");
      });
  }, [router]);

  async function upload(file: File) {
    setBusy(true); setError(""); setResult(null);
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch(`${API}/api/admin/import-upload?lesson_id=${lessonId}`, {
        method: "POST", body: fd, credentials: "include",
        headers: { "X-Requested-With": "fetch" },
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail ?? `Lỗi ${res.status}`);
      setResult(data as Result);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Import thất bại");
    } finally {
      setBusy(false);
    }
  }

  function downloadErrorsCsv() {
    if (!result || result.errors.length === 0) return;
    const esc = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const lines = [
      [t("Dòng"), t("Lý do")].map(esc).join(","),
      ...result.errors.map((e) => [e.row, t(e.reason)].map(esc).join(",")),
    ];
    const csv = "\uFEFF" + lines.join("\r\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "bao-cao-loi-import.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  return (
    <>
      <h1>{t("Import câu hỏi từ Excel")}</h1>
      {error && <div className="alert alert-error">{t(error)}</div>}

      <div className="card form">
        <label>{t("Bài học nhận câu hỏi")}<select value={lessonId} onChange={(e) => setLessonId(e.target.value)}>
            {lessons.map((l) => <option key={l.id} value={l.id}>{l.code} — {l.title}</option>)}
          </select>
        </label>
        <label>{t("File Excel (.xlsx, tối đa 5 MB)")}<input type="file" accept=".xlsx,.xlsm" disabled={busy}
                 onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); }} />
        </label>
        <p className="muted">{t("Cột bắt buộc: skill | prompt | option_a | option_b | option_c | option_d | correct_key | explanation. Dòng sai bị bỏ qua và liệt kê lý do.")}</p>
      </div>

      {result && (
        <div className="card">
          <div className="row-between">
            <h2>{t("Kết quả")}</h2>
            {result.errors.length > 0 && (
              <button type="button" className="btn" onClick={downloadErrorsCsv}>{t("Tải báo cáo lỗi (.csv)")}</button>
            )}
          </div>
          <p><b>{result.added}</b>{" " + t("câu hợp lệ đã thêm ·")}{" "}
            <b className="wrong">{result.errors.length}</b>{" " + t("dòng lỗi")}</p>
          {result.errors.length > 0 && (
            <table className="table">
              <thead><tr><th>{t("Dòng")}</th><th>{t("Lý do")}</th></tr></thead>
              <tbody>
                {result.errors.map((e, i) => <tr key={`${e.row}-${i}`}><td>{e.row}</td><td>{t(e.reason)}</td></tr>)}
              </tbody>
            </table>
          )}
        </div>
      )}
    </>
  );
}
