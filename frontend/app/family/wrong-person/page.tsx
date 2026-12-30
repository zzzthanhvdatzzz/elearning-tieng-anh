"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type ActionInfo = { student_name: string; class_name: string; masked_email: string };

function WrongPersonContent() {
  const params = useSearchParams();
  const token = params.get("token") ?? "";
  const [info, setInfo] = useState<ActionInfo | null>(null);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) {
      setError("Thiếu mã xác thực trong đường dẫn.");
      return;
    }
    api<ActionInfo>(`/api/family/public/action?token=${encodeURIComponent(token)}`)
      .then(setInfo)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Liên kết không hợp lệ hoặc đã được xử lý."));
  }, [token]);

  async function reportNow() {
    setBusy(true);
    setError("");
    try {
      await api("/api/family/public/wrong-person", {
        method: "POST",
        body: JSON.stringify({ token }),
      });
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không thể xử lý yêu cầu.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" style={{ maxWidth: "600px", margin: "2rem auto" }}>
      <h1>Báo nhầm địa chỉ email phụ huynh</h1>
      {error && <div className="alert alert-error">{error}</div>}
      {done ? (
        <div className="alert alert-ok">
          Đã ghi nhận báo nhầm người. Hệ thống đã lập tức dừng gửi mọi báo cáo và thông báo cho giáo viên kiểm tra lại.
        </div>
      ) : info ? (
        <>
          <p>
            Nếu địa chỉ <strong>{info.masked_email}</strong> không phải là phụ huynh của em <strong>{info.student_name}</strong> ({info.class_name}), vui lòng bấm nút dưới đây để dừng gửi ngay lập tức.
          </p>
          <button type="button" className="btn danger" disabled={busy} onClick={reportNow}>
            {busy ? "Đang xử lý…" : "Xác nhận báo nhầm người & chặn gửi"}
          </button>
        </>
      ) : !error ? (
        <p className="muted">Đang kiểm tra liên kết…</p>
      ) : null}
    </section>
  );
}

export default function FamilyWrongPersonPage() {
  return (
    <Suspense fallback={<p className="muted">Đang tải…</p>}>
      <WrongPersonContent />
    </Suspense>
  );
}
