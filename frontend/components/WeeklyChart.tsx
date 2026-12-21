"use client";

import { useLanguage } from "@/lib/language";

/** Biểu đồ cột thuần CSS (không cần Chart.js) cho số phút học theo tuần. */
export default function WeeklyChart({
  data, unit = "phút",
}: {
  data: { label: string; minutes: number }[];
  unit?: string;
}) {
  const { t } = useLanguage();
  if (!data || data.length === 0) return <p className="muted">{t("Chưa có dữ liệu tuần.")}</p>;

  const max = Math.max(...data.map((d) => d.minutes), 1);
  const total = data.reduce((s, d) => s + d.minutes, 0);

  return (
    <>
      <div className="chart" role="img"
           aria-label={t("Số {1} học theo tuần: {2}", t(unit), data.map((d) => `${t(d.label)} ${d.minutes}`).join(", "))}>
        {data.map((d) => (
          <div className="chart-col" key={d.label} title={`${t(d.label)}: ${d.minutes} ${t(unit)}`}>
            <div className="chart-bar" style={{ height: `${Math.max(4, (d.minutes / max) * 120)}px` }} />
            <div className="chart-label">{d.minutes}</div>
          </div>
        ))}
      </div>
      <p className="muted" style={{ display: "flex", justifyContent: "space-between", margin: 0 }}>
        <span>{t(data[0].label)}</span>
        <span>{t("tổng") + " "}{total} {t(unit)}</span>
        <span>{t(data[data.length - 1].label)}</span>
      </p>
    </>
  );
}
