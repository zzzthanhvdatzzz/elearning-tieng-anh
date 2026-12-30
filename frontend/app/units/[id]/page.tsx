"use client";

import Vocabulary, { type Word } from "@/components/Vocabulary";
import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { api, ApiError, type UnitLessonItem } from "@/lib/api";
import { assignmentDeadline } from "@/lib/assignments";
import { LocalizedText, useLanguage } from "@/lib/language";
import { skillLabels } from "@/lib/messages";

type UnitOverviewData = {
  vocabulary: Word[];
  unit: { id: number; code: string; grade: number; title: string; percent: number };
  continue_lesson: { id: number; title: string; skill: string } | null;
  lessons: UnitLessonItem[];
  assignments: {
    id: number;
    title: string;
    kind: string;
    lesson_id: number | null;
    state: string;
    deadline: string | null;
    attempts_used: number;
    max_attempts: number;
    attempts_left: number;
    official_score: number | null;
    needs_action: boolean;
    overdue: boolean;
  }[];
};

function workHref(kind: string, lessonId: number | null, assignmentId: number) {
  if (!lessonId) return "/assignments";
  if (kind === "writing") return `/writing/${lessonId}?assignment_id=${assignmentId}`;
  if (kind === "speaking") return `/speaking/${lessonId}?assignment_id=${assignmentId}`;
  return `/practice/${lessonId}?assignment_id=${assignmentId}`;
}

function UnitDetailContent() {
  const { id } = useParams<{ id: string }>();
  const { t, locale } = useLanguage();
  const router = useRouter();
  const [data, setData] = useState<UnitOverviewData | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<UnitOverviewData>(`/api/units/${id}`)
      .then(setData)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Không tải được tổng quan Unit.");
      });
  }, [id, router]);

  if (error) return <div className="alert alert-error">{t(error)}</div>;
  if (!data) return <p className="muted">{t("Đang tải tổng quan Unit…")}</p>;

  const pendingAssignments = data.assignments.filter((a) => a.needs_action);

  return (
    <>
      <p className="muted" style={{ marginBottom: ".25rem" }}>
        <Link href="/units">{t("← Về lộ trình học")}</Link>
      </p>
      <h1 style={{ marginBottom: ".2rem" }}>
        Unit {data.unit.code.split("U").pop()} · {data.unit.title}
      </h1>
      <p className="muted" style={{ marginTop: 0 }}>
        {t("Khối")} {data.unit.grade} · {t("Tiến độ tự học")} {data.unit.percent}%
      </p>

      {!!data.vocabulary.length && <details className="card word-review">
        <summary>{t("Ôn nhanh từ vựng")} · {data.vocabulary.length} {t("từ (IPA & trọng âm)")}</summary>
        <Vocabulary key={data.unit.id} words={data.vocabulary} review />
      </details>}

      <section className="card">
        <div className="row-between" style={{ gap: ".75rem", flexWrap: "wrap", marginBottom: ".5rem" }}>
          <strong>{t("Hoạt động trong Unit")}</strong>
          <span>{data.unit.percent}%</span>
        </div>
        <div className="progress-track" style={{ marginBottom: ".9rem" }}>
          <div className={`progress-fill${data.unit.percent >= 100 ? " done" : ""}`} style={{ width: `${data.unit.percent}%` }} />
        </div>

        <ol className="lesson-list">
          {data.lessons.map((l) => {
            const statusText = l.percent >= 100
              ? t("Hoàn thành")
              : l.percent > 0
                ? `${l.percent}%`
                : t("Chưa học");
            const actionHref = l.is_unit_test ? `/practice/${l.id}` : `/lesson/${l.id}`;
            return (
              <li key={l.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: ".6rem", flexWrap: "wrap" }}>
                <div>
                  <Link href={actionHref}><strong>{l.title}</strong></Link>
                  <div className="muted" style={{ fontSize: ".88rem" }}>
                    {l.is_unit_test ? t("Kiểm tra cuối Unit") : t(skillLabels[l.skill] ?? l.skill)}
                    {l.question_count ? ` · ${l.question_count} ${t("câu")}` : ""}
                    {l.duration_min ? ` · ${l.duration_min} ${t("phút")}` : ""}
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: ".5rem" }}>
                  <span className={l.percent >= 100 ? "done" : "muted"}>{statusText}</span>
                  <Link className="btn ghost sm" href={l.skill === "writing" ? `/writing/${l.id}` : l.skill === "speaking" ? `/speaking/${l.id}` : `/practice/${l.id}`}>
                    {t("Tự luyện")}
                  </Link>
                </div>
              </li>
            );
          })}
        </ol>

        {data.continue_lesson && (
          <div style={{ marginTop: "1rem" }}>
            <Link className="btn" href={`/lesson/${data.continue_lesson.id}`}>
              {t("Tiếp tục:")} {data.continue_lesson.title}
            </Link>
          </div>
        )}
      </section>

      <section className="card">
        <div className="row-between" style={{ gap: ".75rem", flexWrap: "wrap" }}>
          <h2 style={{ margin: 0 }}>{t("Bài tập giáo viên giao trong Unit này")}</h2>
          <Link className="link" href="/assignments">{t("Xem tất cả bài giao")}</Link>
        </div>
        <p className="muted" style={{ marginTop: ".25rem" }}>
          {pendingAssignments.length > 0
            ? t("Có {1} bài cần hoàn thành (tách riêng khỏi phần tự luyện phía trên).", pendingAssignments.length)
            : t("Không có bài giáo viên giao nào đang cần làm trong Unit này.")}
        </p>
        {data.assignments.length > 0 && (
          <table className="table responsive-cards">
            <thead>
              <tr>
                <th>{t("Bài giao")}</th>
                <th>{t("Hạn nộp")}</th>
                <th>{t("Lượt")}</th>
                <th>{t("Điểm")}</th>
                <th>{t("Thao tác")}</th>
              </tr>
            </thead>
            <tbody>
              {data.assignments.map((a) => (
                <tr key={a.id}>
                  <td className="card-title-cell">
                    <strong>{a.title}</strong>
                    {a.overdue && <span className="tag warn" style={{ marginLeft: ".4rem" }}>{t("Quá hạn")}</span>}
                  </td>
                  <td data-label={t("Hạn nộp")}>{a.deadline ? assignmentDeadline(a.deadline, locale) : t("Không hạn")}</td>
                  <td data-label={t("Lượt")}>{a.attempts_used}/{a.max_attempts}</td>
                  <td data-label={t("Điểm")}>{a.official_score !== null ? `${a.official_score}/10` : "—"}</td>
                  <td data-label={t("Thao tác")}>
                    {a.needs_action ? (
                      <Link className="btn sm" href={workHref(a.kind, a.lesson_id, a.id)}>{t("Làm bài")}</Link>
                    ) : (
                      <Link className="btn ghost sm" href={`/assignments/${a.id}/result`}>{t("Xem kết quả")}</Link>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}

export default function UnitDetailPage() {
  return (
    <Suspense fallback={<p className="muted"><LocalizedText message="Đang tải tổng quan Unit…" /></p>}>
      <UnitDetailContent />
    </Suspense>
  );
}
