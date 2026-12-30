"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { LocalizedText, useLanguage } from "@/lib/language";

type ActionInfo = { student_name: string; class_name: string; masked_email: string };

function UnsubscribeContent() {
  const { t } = useLanguage();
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

  async function unsubscribeNow() {
    setBusy(true);
    setError("");
    try {
      await api("/api/family/public/unsubscribe", {
        method: "POST",
        body: JSON.stringify({ token }),
      });
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không thể dừng nhận báo cáo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" style={{ maxWidth: "600px", margin: "2rem auto" }}>
      <h1>{t("Dừng nhận báo cáo học tập tháng")}</h1>
      {error && <div className="alert alert-error">{t(error)}</div>}
      {done ? (
        <div className="alert alert-ok">
          {t("Đã dừng gửi báo cáo học tập tháng cho học sinh này. Nếu Quý phụ huynh đang nhận báo cáo cho con khác cùng địa chỉ email, các liên hệ đó không bị ảnh hưởng.")}
        </div>
      ) : info ? (
        <>
          <p>
            {t("Xác nhận dừng nhận email báo cáo học tập hàng tháng gửi tới")} <strong>{info.masked_email}</strong> {t("cho em")} <strong>{info.student_name}</strong> ({info.class_name}).
          </p>
          <p className="muted">
            {t("Thao tác này chỉ áp dụng riêng cho học sinh này và không yêu cầu đăng nhập.")}
          </p>
          <button type="button" className="btn danger" disabled={busy} onClick={unsubscribeNow}>
            {busy ? t("Đang xử lý…") : t("Dừng nhận báo cáo cho học sinh này")}
          </button>
        </>
      ) : !error ? (
        <p className="muted">{t("Đang kiểm tra liên kết…")}</p>
      ) : null}
    </section>
  );
}

export default function FamilyUnsubscribePage() {
  return (
    <Suspense fallback={<p className="muted"><LocalizedText message="Đang tải…" /></p>}>
      <UnsubscribeContent />
    </Suspense>
  );
}
