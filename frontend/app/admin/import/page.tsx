"use client";

import { useLanguage } from "@/lib/language";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError, API } from "@/lib/api";

type Lesson = { id: number; code: string; title: string };
type ImportResult = {
  added: number;
  valid_count?: number;
  dry_run?: boolean;
  review_status?: string;
  duplicates?: { row: number; prompt: string; reason: string }[];
  preview?: { row: number; qtype: string; skill: string; prompt: string; correct_key: string }[];
  errors: { row: number; reason: string }[];
};

export default function AdminImportPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [lessonId, setLessonId] = useState("");
  const [reviewStatus, setReviewStatus] = useState<"approved" | "draft">("approved");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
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

  async function runImport(file: File, dryRun: boolean) {
    setBusy(true);
    setError("");
    const fd = new FormData();
    fd.append("file", file);
    try {
      const url = `${API}/api/admin/import-upload?lesson_id=${lessonId}&dry_run=${dryRun ? "true" : "false"}&review_status=${reviewStatus}`;
      const res = await fetch(url, {
        method: "POST",
        body: fd,
        credentials: "include",
        headers: { "X-Requested-With": "fetch" },
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail ?? `Lỗi ${res.status}`);
      setResult(data as ImportResult);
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
        <label>{t("Bài học nhận câu hỏi")}
          <select value={lessonId} onChange={(e) => setLessonId(e.target.value)}>
            {lessons.map((l) => <option key={l.id} value={l.id}>{l.code}: {l.title}</option>)}
          </select>
        </label>
        <label>{t("Trạng thái duyệt sau khi nhập")}
          <select value={reviewStatus} onChange={(e) => setReviewStatus(e.target.value as "approved" | "draft")}>
            <option value="approved">{t("Đã duyệt (hiển thị ngay trong thư viện)")}</option>
            <option value="draft">{t("Bản nháp (chờ kiểm duyệt trước khi giao)")}</option>
          </select>
        </label>
        <label>{t("File Excel (.xlsx, tối đa 5 MB)")}
          <input
            type="file"
            accept=".xlsx,.xlsm"
            disabled={busy}
            onChange={(e) => {
              const f = e.target.files?.[0] ?? null;
              setSelectedFile(f);
              setResult(null);
            }}
          />
        </label>
        <div style={{ display: "flex", gap: ".6rem", flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn ghost"
            disabled={busy || !selectedFile}
            onClick={() => selectedFile && runImport(selectedFile, true)}
          >
            {busy ? t("Đang kiểm tra…") : t("Xem thử & kiểm tra trùng")}
          </button>
          <button
            type="button"
            className="btn"
            disabled={busy || !selectedFile}
            onClick={() => selectedFile && runImport(selectedFile, false)}
          >
            {busy ? t("Đang nhập…") : t("Nhập các dòng hợp lệ vào CSDL")}
          </button>
        </div>
        <p className="muted">
          {t("Cột bắt buộc: skill | prompt | option_a | option_b | option_c | option_d | correct_key | explanation. Tuỳ chọn thêm: qtype (mcq/true_false/fill_blank/matching), answer_payload, source_ref. Tự động phát hiện câu trùng và bỏ qua dòng lỗi.")}
        </p>
      </div>

      {result && (
        <div className="card">
          <div className="row-between" style={{ gap: ".6rem", flexWrap: "wrap" }}>
            <h2>{result.dry_run ? t("Kết quả xem thử (chưa lưu vào CSDL)") : t("Kết quả nhập câu hỏi")}</h2>
            {result.errors.length > 0 && (
              <button type="button" className="btn ghost sm" onClick={downloadErrorsCsv}>{t("Tải báo cáo lỗi (.csv)")}</button>
            )}
          </div>
          <p>
            <b>{result.dry_run ? (result.valid_count ?? 0) : result.added}</b>{" "}
            {result.dry_run ? t("dòng hợp lệ sẵn sàng nhập") : t("câu hợp lệ đã thêm")}
            {" · "}
            <b>{result.duplicates?.length ?? 0}</b> {t("dòng trùng bị bỏ qua")}
            {" · "}
            <b className="wrong">{result.errors.length}</b> {t("dòng lỗi")}
          </p>

          {result.dry_run && (result.valid_count ?? 0) > 0 && selectedFile && (
            <p>
              <button type="button" className="btn" disabled={busy} onClick={() => runImport(selectedFile, false)}>
                {t("Xác nhận nhập {1} câu hợp lệ", result.valid_count ?? 0)}
              </button>
            </p>
          )}

          {result.preview && result.preview.length > 0 && (
            <details open={Boolean(result.dry_run)} style={{ marginTop: ".6rem" }}>
              <summary>{t("Xem trước câu hợp lệ")} ({result.preview.length})</summary>
              <table className="table responsive-cards">
                <thead><tr><th>{t("Dòng")}</th><th>{t("Dạng")}</th><th>{t("Kỹ năng")}</th><th>{t("Câu hỏi")}</th></tr></thead>
                <tbody>
                  {result.preview.map((row) => (
                    <tr key={row.row}>
                      <td data-label={t("Dòng")}>{row.row}</td>
                      <td data-label={t("Dạng")}>{row.qtype}</td>
                      <td data-label={t("Kỹ năng")}>{row.skill}</td>
                      <td className="card-title-cell">{row.prompt}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </details>
          )}

          {result.duplicates && result.duplicates.length > 0 && (
            <details style={{ marginTop: ".6rem" }}>
              <summary>{t("Các dòng trùng bị bỏ qua")} ({result.duplicates.length})</summary>
              <table className="table">
                <thead><tr><th>{t("Dòng")}</th><th>{t("Câu hỏi")}</th></tr></thead>
                <tbody>
                  {result.duplicates.map((d, i) => <tr key={`${d.row}-${i}`}><td>{d.row}</td><td>{d.prompt}</td></tr>)}
                </tbody>
              </table>
            </details>
          )}

          {result.errors.length > 0 && (
            <table className="table" style={{ marginTop: ".6rem" }}>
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
