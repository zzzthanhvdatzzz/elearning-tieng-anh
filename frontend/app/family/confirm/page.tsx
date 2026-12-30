"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { LocalizedText, useLanguage } from "@/lib/language";

type VerifyInfo = {
  student_name: string;
  class_name: string;
  parent_name: string;
  relation: string;
  masked_email: string;
};

function ConfirmContent() {
  const { t } = useLanguage();
  const params = useSearchParams();
  const token = params.get("token") ?? "";
  const [info, setInfo] = useState<VerifyInfo | null>(null);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) {
      setError("Thiếu mã xác nhận trong đường dẫn.");
      return;
    }
    api<VerifyInfo>(`/api/family/public/verify?token=${encodeURIComponent(token)}`)
      .then(setInfo)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Liên kết xác nhận không hợp lệ hoặc đã hết hạn."));
  }, [token]);

  async function confirmNow() {
    setBusy(true);
    setError("");
    try {
      await api("/api/family/public/confirm", {
        method: "POST",
        body: JSON.stringify({ token }),
      });
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Không thể xác nhận lúc này.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" style={{ maxWidth: "600px", margin: "2rem auto" }}>
      <h1>{t("Xác nhận nhận báo cáo học tập tháng")}</h1>
      {error && <div className="alert alert-error">{t(error)}</div>}
      {done ? (
        <>
          <div className="alert alert-ok">
            {t("Đã xác nhận thành công. Quý phụ huynh sẽ nhận báo cáo tổng kết học tập định kỳ vào 07:00 ngày 1 hàng tháng (theo giờ Việt Nam) mà không cần đăng nhập.")}
          </div>
          <p className="muted">
            {t("Mỗi email báo cáo đều có liên kết để dừng nhận hoặc báo nhầm bất cứ lúc nào.")}
          </p>
        </>
      ) : info ? (
        <>
          <p>
            {t("Kính gửi")} <strong>{info.parent_name || t(info.relation)}</strong> ({info.masked_email}),
          </p>
          <p>
            {t("Giáo viên phụ trách lớp")} <strong>{info.class_name}</strong> {t("và em")} <strong>{info.student_name}</strong> {t("đã đăng ký địa chỉ email của Quý phụ huynh để nhận báo cáo học tập tháng từ EnglishHub.")}
          </p>
          <p className="muted">
            {t("Việc mở trang này chưa tự động kích hoạt gửi báo cáo. Vui lòng bấm nút xác nhận bên dưới nếu thông tin trên là chính xác.")}
          </p>
          <div style={{ display: "flex", gap: ".6rem", flexWrap: "wrap", marginTop: "1rem" }}>
            <button type="button" className="btn" disabled={busy} onClick={confirmNow}>
              {busy ? t("Đang xác nhận…") : t("Đồng ý nhận báo cáo tháng")}
            </button>
            <Link className="btn ghost" href={`/family/wrong-person?token=${encodeURIComponent(token)}`}>
              {t("Báo nhầm người")}
            </Link>
            <Link className="btn ghost" href={`/family/unsubscribe?token=${encodeURIComponent(token)}`}>
              {t("Không nhận báo cáo")}
            </Link>
          </div>
        </>
      ) : !error ? (
        <p className="muted">{t("Đang kiểm tra liên kết xác nhận…")}</p>
      ) : null}
    </section>
  );
}

export default function FamilyConfirmPage() {
  return (
    <Suspense fallback={<p className="muted"><LocalizedText message="Đang tải…" /></p>}>
      <ConfirmContent />
    </Suspense>
  );
}
