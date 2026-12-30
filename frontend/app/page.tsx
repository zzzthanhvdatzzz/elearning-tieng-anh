"use client";

import { useLanguage } from "@/lib/language";

import { useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, Me } from "@/lib/api";

export default function Home() {
  const { t } = useLanguage();
  const router = useRouter();

  useEffect(() => {
    api<Me>("/api/me")
      .then((me) => router.replace(me.home))
      .catch(() => { /* chưa đăng nhập → giữ trang giới thiệu */ });
  }, [router]);

  return (
    <>
      <section className="meadow">
        <h1>{t("Học tiếng Anh qua bốn kỹ năng.")}</h1>
        <p>{t("Học tiếng Anh theo từng Unit, luyện bốn kỹ năng và nhận phản hồi từ giáo viên.")}</p>
        <div className="cta">
          <Link className="btn" href="/login">{t("Đăng nhập")}</Link>
          <Link href="/register">{t("Đăng ký tài khoản")}</Link>
        </div>
      </section>

      <div className="steps">
        <div className="card step">
          <span className="step-no">1</span>
          <strong>{t("Tham gia lớp")}</strong>
          <p className="muted">{t("Dùng mã lớp giáo viên cung cấp để mở ngay bài học và ôn từ vựng.")}</p>
        </div>
        <div className="card step">
          <span className="step-no">2</span>
          <strong>{t("Học bài và làm bài giao")}</strong>
          <p className="muted">{t("Học liệu theo Unit kèm tệp âm thanh nghe, trắc nghiệm chấm ngay và bài viết, bài nói giáo viên chấm.")}</p>
        </div>
        <div className="card step">
          <span className="step-no">3</span>
          <strong>{t("Theo dõi tiến độ rõ ràng")}</strong>
          <p className="muted">{t("Theo dõi bài cần nộp, điểm và nhận xét. Gia đình nhận báo cáo tháng qua email đã xác nhận.")}</p>
        </div>
      </div>

      <section className="card">
        <h2>{t("Học tập và đồng hành")}</h2>
        <ul className="lesson-list">
          <li><b>{t("Học sinh")}</b> {t("học bài có tệp âm thanh, làm bài giao đúng hạn, ghi âm bài nói và xem nhận xét.")}</li>
          <li><b>{t("Giáo viên")}</b> {t("tạo lớp, giao đề có xem trước, chấm rubric 4 tiêu chí, xử lý gia hạn và xuất bảng điểm.")}</li>
          <li><b>{t("Phụ huynh")}</b> {t("xác nhận email để nhận báo cáo tháng, không cần đăng nhập.")}</li>
          <li><b>{t("Quản trị")}</b> {t("quản lý tài khoản, học liệu, import câu hỏi từ Excel và nhật ký thao tác.")}</li>
        </ul>
      </section>

    </>
  );
}
