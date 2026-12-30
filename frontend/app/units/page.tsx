"use client";

import { useLanguage } from "@/lib/language";
import { skillLabels } from "@/lib/messages";
import ProgressRing from "@/components/ProgressRing";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, UnitsResponse } from "@/lib/api";

export default function UnitsPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [data, setData] = useState<UnitsResponse | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<UnitsResponse>("/api/units")
      .then(setData)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải lộ trình");
      });
  }, [router]);

  if (error) return <div className="alert alert-error">{t(error)}</div>;
  if (!data) return <p className="muted">{t("Đang tải lộ trình…")}</p>;

  return (
    <>
      <h1>{t("Lộ trình học")}</h1>
      <div className="card stats">
        <span><b>{data.summary.lessons_done}</b>{" " + t("bài hoàn thành")}</span>
        <span><b>{data.summary.lessons_started}</b>{" " + t("bài đã học")}</span>
        <span><b>{Math.round(data.summary.total_seconds / 60)}</b>{" " + t("phút học")}</span>
      </div>

      {data.next && (
        <div className="card nextup">
          <p className="muted">{t("Bài tiếp theo")}</p>
          <p><strong>{data.next.title}</strong></p>
          <p><Link className="btn" href={`/lesson/${data.next.id}`}>{t("Học tiếp →")}</Link></p>
        </div>
      )}

      {data.units.map((unit) => (
        <section className="card" key={unit.id}>
          <div className="unit-heading">
            <div>
              <h2><Link href={`/units/${unit.id}`}>{unit.title}</Link></h2>
              <p className="muted">
                Unit {unit.code.split("U").pop()} · {unit.lessons.length} {t("bài")}
                {unit.assigned_pending ? ` · ${unit.assigned_pending} ${t("bài giáo viên giao")}` : ""}
              </p>
              <p style={{ margin: ".45rem 0 0" }}>
                <Link className="btn ghost sm" href={`/units/${unit.id}`}>
                  {t("Mở tổng quan Unit")}
                </Link>
              </p>
            </div>
            <ProgressRing value={unit.percent} label={t("Tiến độ hoàn thành {1}", unit.title)} />
          </div>
          <ol className="lesson-list">
            {unit.lessons.map((l) => (
              <li key={l.id}>
                <Link href={`/lesson/${l.id}`}>{l.title}</Link>
                <span className="skill">
                  {l.is_unit_test ? t("Kiểm tra cuối Unit") : t(skillLabels[l.skill] ?? l.skill)}
                </span>
                {l.duration_min ? <span className="muted">{l.duration_min} {t("phút")}</span> : null}
                {l.percent >= 100 ? <span className="done">{t("✓ đã học")}</span>
                  : l.percent > 0 ? <span className="muted"> {l.percent}%</span> : null}
              </li>
            ))}
          </ol>
        </section>
      ))}

      {data.units.length === 0 && (
        <div className="alert alert-error">{t("Bạn chưa được ghi danh vào lớp nào, nên chưa có lộ trình.")}</div>
      )}
    </>
  );
}
