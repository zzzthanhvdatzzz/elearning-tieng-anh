"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { useLanguage } from "@/lib/language";

type Child = { student_id: number; name: string };

export default function ParentPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [children, setChildren] = useState<Child[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ items: Child[] }>("/api/parent/children").then(({items}) => setChildren(items)).catch((err) => {
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else if (err instanceof ApiError && err.status === 403) router.replace("/dashboard");
      else setError(err instanceof ApiError ? err.message : "Lỗi tải dữ liệu");
    });
  }, [router]);

  return (
    <>
      <h1>{t("Báo cáo của con")}</h1>
      {error && <p className="alert alert-error" role="alert">{t(error)}</p>}
      {!error && children === null && <p className="muted">{t("Đang tải báo cáo…")}</p>}
      {children && (
        <section className="card">
          {children.length === 0 ? (
            <p className="muted">{t("Chưa có liên kết nào được duyệt.")}</p>
          ) : (
            <ul className="lesson-list">
              {children.map((child) => (
                <li key={child.student_id}>
                  <Link href={`/parent/report/${child.student_id}`}>{child.name}</Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </>
  );
}
