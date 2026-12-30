import type { CSSProperties } from "react";

export default function ProgressRing({ value, label }: { value: number; label: string }) {
  const percent = Number.isFinite(value) ? Math.min(100, Math.max(0, Math.round(value))) : 0;

  return (
    <div
      className="progress-ring"
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
      style={{ "--progress": `${percent}%` } as CSSProperties}
    >
      <span aria-hidden="true">{percent}%</span>
    </div>
  );
}
