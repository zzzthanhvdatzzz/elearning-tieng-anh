"use client";

import { useLanguage } from "@/lib/language";
import { assignmentDeadline, assignmentHref, type AssignmentLink } from "@/lib/assignments";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, hasRole, Me } from "@/lib/api";
import ProgressRing from "@/components/ProgressRing";

type Any = Record<string, any>;
type PendingAssignment = AssignmentLink & {
  title: string; deadline: string | null; attempts_left: number;
  state?: string; policy?: string; overdue?: boolean; needs_revision?: boolean;
};

const ROLE_LABEL: Record<string, string> = {
  student: "Học sinh", teacher: "Giáo viên", admin: "Quản trị",
};

export default function DashboardPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [data, setData] = useState<Any | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Me>("/api/me").then(setMe).catch(() => router.replace("/login"));
    api<Any>("/api/dashboard")
      .then(setData)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải tổng quan");
      });
  }, [router]);

  if (error) return <div className="alert alert-error">{t(error)}</div>;
  if (!data) return <p className="muted">{t("Đang tải…")}</p>;

  const extraRoles = (me?.extra_roles ?? []).filter((r) => r !== data.role);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>
            {data.role === "teacher" ? t("Hôm nay") : `${t("Xin chào,")} ${data.name}`}
          </h1>
          <p className="sub-meta">
            {data.klass ? data.klass.name : t(ROLE_LABEL[data.role] ?? data.role)}
          </p>
        </div>
        {data.role === "teacher" && (
          <Link className="btn ghost sm" href="/teacher/classes">{t("Quản lý lớp")}</Link>
        )}
      </div>

      {extraRoles.length > 0 && (
        <div className="card" style={{ padding: ".8rem 1rem" }}>
          <strong>{t("Vai trò bổ sung:")}</strong>{" "}
          {extraRoles.map((role) => t(ROLE_LABEL[role] ?? role)).join(", ")}
          {" · "}
          {hasRole(me, "student") && data.role !== "student" && (
            <>
              <Link href="/units">{t("Lộ trình")}</Link>{" · "}
              <Link href="/assignments">{t("Bài được giao")}</Link>{" · "}
            </>
          )}
          {hasRole(me, "teacher") && data.role !== "teacher" && (
            <>
              <Link href="/teacher/classes">{t("Lớp học")}</Link>{" · "}
            </>
          )}
          {hasRole(me, "admin") && data.role !== "admin" && (
            <>
              <Link href="/admin/users">{t("Tài khoản")}</Link>{" · "}
              <Link href="/admin/content">{t("Nội dung")}</Link>{" · "}
            </>
          )}
        </div>
      )}

      {data.role === "student" && <StudentDash d={data} me={me} />}
      {data.role === "teacher" && <TeacherDash d={data} />}
      {data.role === "admin" && <AdminDash d={data} />}
    </>
  );
}

function Stat({ value, label }: { value: React.ReactNode; label: string }) {
  return (
    <div className="stat-card">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

function StudentDash({ d, me }: { d: Any; me: Me | null }) {
  const { t, locale, timestamp, language } = useLanguage();
  const todoList: PendingAssignment[] = d.todo ?? [];
  const recentList: Any[] = d.recent ?? [];
  const pathProgress = d.path_progress;

  return (
    <>
      <section aria-label={t("Bài tập cần làm")}>
        <div className="row-between" style={{ marginBottom: ".4rem" }}>
          <h2 style={{ margin: 0 }}>{t("Bài tập cần làm")} ({d.todo_count})</h2>
          <Link href="/assignments">{t("Xem tất cả →")}</Link>
        </div>
        {todoList.length === 0 ? (
          <div className="item-card item-card-primary">
            <h3>{t("Không có bài nào đang chờ.")}</h3>
            {d.next ? (
              <>
                <p className="item-card-meta">
                  {t("Học tiếp:")} <b>{d.next.title}</b> ({d.next.unit}) · {t("Tự luyện · Không tính vào bài giao")}
                </p>
                <div className="item-card-actions">
                  <Link className="btn" href={`/lesson/${d.next.id}`}>{t("Học ngay →")}</Link>
                </div>
              </>
            ) : (
              <div className="item-card-actions">
                <Link className="btn ghost sm" href="/units">{t("Xem lộ trình")}</Link>
              </div>
            )}
          </div>
        ) : (
          <div className="card-list">
            {todoList.map((assignment) => {
              const href = assignmentHref(assignment);
              const urgent = Boolean(assignment.overdue || assignment.needs_revision);
              return (
                <div key={assignment.id} className={`item-card ${urgent ? "item-card-urgent" : "item-card-primary"}`}>
                  <div className="item-card-head">
                    <h3>{t(assignment.title)}</h3>
                    {assignment.needs_revision ? (
                      <span className="tag warn">{t("Cần sửa lại")}</span>
                    ) : assignment.overdue ? (
                      <span className="tag warn">{t("Quá hạn")}</span>
                    ) : (
                      <span className="tag">{t("còn")} {assignment.attempts_left} {t("lượt")}</span>
                    )}
                  </div>
                  <p className="item-card-meta">
                    {assignment.deadline
                      ? `${t("Hạn:")} ${assignmentDeadline(assignment.deadline, locale)}`
                      : t("Không có hạn nộp")}
                    {" · "}
                    {assignment.policy === "latest" ? t("Lấy điểm lượt cuối") : t("Lấy điểm cao nhất")}
                  </p>
                  {href && (
                    <div className="item-card-actions">
                      <Link className="btn" href={href}>
                        {assignment.needs_revision ? t("Sửa & nộp lại") : t("Làm bài →")}
                      </Link>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      <section className="card">
        <h2>{t("Phản hồi mới & Bài đã nộp gần đây")}</h2>
        {recentList.length === 0 ? (
          <p className="muted">{t("Chưa nộp bài nào.")}</p>
        ) : (
          <div className="row-list">
            {recentList.map((r: Any) => {
              const statusLabel = r.status === "graded"
                ? t("Đã chấm")
                : r.status === "audio_removed"
                  ? t("Đã xoá bản ghi")
                  : t("Chờ chấm");
              return (
                <div key={r.id} className="row-item">
                  <div className="item-card-head">
                    <div>
                      <strong>{t(r.title)}</strong>{" "}
                      <span className="tag">{r.is_self ? t("Tự luyện") : t("Bài giao")}</span>
                    </div>
                    {r.score !== null && r.score !== undefined ? (
                      <strong className={r.score < 5 ? "wrong" : "done"}>{r.score}/10</strong>
                    ) : (
                      <span className="muted">{statusLabel}</span>
                    )}
                  </div>
                  <div className="row-between" style={{ fontSize: ".88rem" }}>
                    <span className="muted">{statusLabel}, {timestamp(r.at)}</span>
                    {!r.is_self && r.assignment_id && (
                      <Link href={`/assignments/${r.assignment_id}/result`}>{t("Xem kết quả")}</Link>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {todoList.length > 0 && d.next && (
        <section className="card nextup">
          <div className="row-between">
            <div>
              <h2>{d.next.title}</h2>
              <p className="sub-meta">{d.next.unit} ({t("Tự luyện, không trừ lượt bài giao")})</p>
            </div>
            <Link className="btn ghost" href={`/lesson/${d.next.id}`}>{t("Học ngay")}</Link>
          </div>
        </section>
      )}

      <section className="card">
        <div className="row-between">
          <h2>{t("Tiến độ học tập")}</h2>
          {me && <Link href={`/reports/student/${me.id}`}>{t("Xem báo cáo chi tiết →")}</Link>}
        </div>
        <div className="grid-cards">
          {pathProgress && (
            <div className="stat-card path-progress-stat">
              <ProgressRing value={pathProgress.percent} label={t("Tiến độ cả lộ trình")} />
              <div>
                <strong>{t("Tiến độ cả lộ trình")}</strong>
                <div className="stat-label">
                  {t("{1}/{2} hoạt động đã hoàn thành", pathProgress.completed, pathProgress.total)}
                </div>
              </div>
            </div>
          )}
          <Stat
            value={d.summary.lessons_done}
            label={language === "en" && d.summary.lessons_done === 1 ? "lesson completed" : t("bài đã hoàn thành")}
          />
          <Stat
            value={Math.round(d.summary.total_seconds / 60)}
            label={language === "en" && Math.round(d.summary.total_seconds / 60) === 1 ? "minute studied" : t("phút đã học")}
          />
          {d.videos && d.videos.videos_total > 0 && (
            <Stat value={`${d.videos.videos_completed}/${d.videos.videos_total}`} label={t("video đã xem xong")} />
          )}
        </div>

        <ul className="lesson-list" style={{ marginTop: ".75rem" }}>
          {d.units.map((u: Any) => (
            <li key={u.id}>
              <Link href={`/units/${u.id}`}>{u.title}</Link>
              <span className="muted"> · {u.lessons} {t("hoạt động · hoàn thành")} {u.percent}%</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="card" style={{ padding: ".85rem 1rem" }}>
        <div className="row-between">
          <span className="muted">{t("Tài khoản & gia đình")}</span>
          <div style={{ display: "flex", gap: ".9rem", flexWrap: "wrap" }}>
            <Link href="/settings/parent-link">{t("Email phụ huynh nhận báo cáo tháng")}</Link>
          </div>
        </div>
      </section>
    </>
  );
}

function TeacherDash({ d }: { d: Any }) {
  const { t } = useLanguage();
  const pendingWriting = d.pending_writing ?? 0;
  const pendingSpeaking = d.pending_speaking ?? 0;
  const totalPending = d.pending_grading ?? (pendingWriting + pendingSpeaking);
  const firstQueueHref = pendingWriting > 0 ? "/teacher/writing" : "/teacher/speaking";

  return (
    <>
      <div className="card-list">
        {totalPending > 0 ? (
          <div className="item-card item-card-urgent">
            <div className="item-card-head">
              <div>
                <h2 style={{ margin: 0 }}>{t("{1} bài đang chờ chấm", totalPending)}</h2>
                <p className="item-card-meta">
                  {pendingWriting > 0 && `${t("Viết")}: ${pendingWriting}  `}
                  {pendingSpeaking > 0 && `· ${t("Nói")}: ${pendingSpeaking}  `}
                </p>
              </div>
              <Link className="btn" href={firstQueueHref}>{t("Chấm bài tiếp theo →")}</Link>
            </div>
            <div className="item-card-actions">
              {pendingWriting > 0 && <Link className="btn ghost sm" href="/teacher/writing">{t("Bài viết")} ({pendingWriting})</Link>}
              {pendingSpeaking > 0 && <Link className="btn ghost sm" href="/teacher/speaking">{t("Bài nói")} ({pendingSpeaking})</Link>}
            </div>
          </div>
        ) : (
          <div className="item-card item-card-primary">
            <div className="row-between">
              <span className="muted">{t("Không có bài nào đang chờ chấm.")}</span>
              <div style={{ display: "flex", gap: ".6rem", flexWrap: "wrap" }}>
                <Link href="/teacher/writing">{t("Bài viết")}</Link>
                <Link href="/teacher/speaking">{t("Bài nói")}</Link>
              </div>
            </div>
          </div>
        )}

        {(d.pending_family_contacts ?? 0) > 0 && (
          <div className="item-card">
            <div className="row-between">
              <div>
                <strong>{t("{1} email phụ huynh chờ đối chiếu và duyệt", d.pending_family_contacts)}</strong>
                <p className="item-card-meta">{t("Mở Lớp học → Liên hệ gia đình để duyệt và gửi thư xác nhận báo cáo tháng.")}</p>
              </div>
              <Link className="btn ghost sm" href={d.classes[0] ? `/teacher/classes?class_id=${d.classes[0].id}&tab=family` : "/teacher/classes"}>
                {t("Xem ngay →")}
              </Link>
            </div>
          </div>
        )}
      </div>

      <section style={{ marginTop: "1rem" }}>
        <div className="row-between" style={{ marginBottom: ".4rem" }}>
          <h2 style={{ margin: 0 }}>{t("Lớp của tôi")} ({d.classes.length} · {d.students} {t("học sinh")})</h2>
          <Link href="/teacher/classes">{t("Tất cả lớp →")}</Link>
        </div>

        {d.classes.length === 0 ? (
          <div className="card">
            <p className="muted">{t("Chưa có lớp.")} <Link href="/teacher/classes">{t("Tạo lớp")}</Link></p>
          </div>
        ) : (
          <div className="card-list">
            {d.classes.map((c: Any) => (
              <div key={c.id} className="item-card">
                <div className="item-card-head">
                  <div>
                    <h3>{c.name}</h3>
                    <p className="item-card-meta">
                      {t("Khối")} {c.grade}
                      {c.students !== undefined ? ` · ${c.students} ${t("học sinh")}` : ""}
                      {" · "}{t("Mã tham gia:")} <code>{c.join_code}</code>
                    </p>
                  </div>
                </div>
                <div className="item-card-actions">
                  <Link className="btn sm" href={`/teacher/classes?class_id=${c.id}`}>{t("Giao bài")}</Link>
                  <Link className="btn ghost sm" href={`/teacher/classes?class_id=${c.id}&tab=published`}>{t("Bài đã giao")}</Link>
                  <Link className="btn ghost sm" href={`/teacher/classes?class_id=${c.id}&tab=family`}>{t("Liên hệ gia đình")}</Link>
                  <Link className="btn ghost sm" href={`/teacher/classes/${c.id}/report`}>{t("Báo cáo")}</Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <div className="card" style={{ padding: ".85rem 1rem", marginTop: "1rem" }}>
        <div className="row-between">
          <span className="muted">{t("Công cụ khác")}</span>
          <div style={{ display: "flex", gap: ".9rem", flexWrap: "wrap" }}>
            <Link href="/teacher/videos">{t("Video bài giảng")}</Link>
          </div>
        </div>
      </div>
    </>
  );
}

function AdminDash({ d }: { d: Any }) {
  const { t } = useLanguage();
  return (
    <>
      <div className="grid-cards">
        <Stat value={d.users} label={t("tài khoản")} />
        <Stat value={d.students} label={t("học sinh")} />
        <Stat value={d.teachers} label={t("giáo viên")} />
        <Stat value={d.classes} label={t("lớp")} />
        <Stat value={d.approved_lessons ?? 0} label={t("hoạt động đã duyệt")} />
        <Stat value={d.verified_family_contacts ?? 0} label={t("email phụ huynh xác nhận")} />
      </div>
      <div className="grid-actions">
        <Link className="card action" href="/admin/users">
          <strong>{t("Quản lý tài khoản")}</strong>
          <span className="muted">{t("Tìm kiếm, tạo mới, khoá/mở, đặt lại mật khẩu")}</span>
        </Link>
        <Link className="card action" href="/admin/content">
          <strong>{t("Quản lý nội dung")}</strong>
          <span className="muted">{t("Duyệt học liệu, chỉnh sửa 4 Unit và ngân hàng câu hỏi")}</span>
        </Link>
        <Link className="card action" href="/admin/import">
          <strong>{t("Import câu hỏi")}</strong>
          <span className="muted">{t("Xem thử, phát hiện trùng và nạp từ Excel")}</span>
        </Link>
        <Link className="card action" href="/admin/family-reports">
          <strong>{t("Báo cáo tháng phụ huynh")}</strong>
          <span className="muted">
            {d.failed_monthly_deliveries ? t("{1} thư gửi lỗi cần kiểm tra", d.failed_monthly_deliveries) : t("Theo dõi gửi email tháng & sức khỏe học liệu")}
          </span>
        </Link>
      </div>
    </>
  );
}
