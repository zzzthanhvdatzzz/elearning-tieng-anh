"use client";

import { useLanguage } from "@/lib/language";
import { assignmentDeadline, assignmentHref, type AssignmentLink } from "@/lib/assignments";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, hasRole, Me } from "@/lib/api";

type Any = Record<string, any>;
type PendingAssignment = AssignmentLink & { title: string; deadline: string | null; attempts_left: number };
type BadgeItem = { code: string; title: string; awarded_at?: string | null; description?: string; earned?: boolean };

const ROLE_LABEL: Record<string, string> = {
  student: "Học sinh", teacher: "Giáo viên", parent: "Phụ huynh", admin: "Quản trị",
};

function extractBadges(raw: unknown): { earned: BadgeItem[]; catalog: BadgeItem[] } {
  if (Array.isArray(raw)) return { earned: raw as BadgeItem[], catalog: [] };
  if (raw && typeof raw === "object") {
    const obj = raw as { earned?: BadgeItem[]; catalog?: BadgeItem[] };
    return {
      earned: Array.isArray(obj.earned) ? obj.earned : [],
      catalog: Array.isArray(obj.catalog) ? obj.catalog : [],
    };
  }
  return { earned: [], catalog: [] };
}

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
      {me && hasRole(me, "student") && <Link href="/settings/parent-link">{t("Mời hoặc huỷ liên kết phụ huynh")}</Link>}
      <header className="dashboard-welcome">
        <div className="dashboard-greeting">
          <p className="dashboard-label">{t("Góc học tập EnglishHub")}</p>
          <h1>{t("Xin chào,") + " "}{data.name}</h1>
          <p className="muted">
            {t(ROLE_LABEL[data.role] ?? data.role)}
            {data.cefr ? t(" · trình độ {1}", data.cefr) : ""}
            {data.klass ? t(" · lớp {1}", data.klass.name) : ""}
          </p>
        </div>
      </header>

      {extraRoles.length > 0 && (
        <div className="card">
          <strong>{t("Vai trò bổ sung (BR1):")}</strong>{" "}
              {extraRoles.map((role) => t(ROLE_LABEL[role] ?? role)).join(", ")}
          {" · "}
          {hasRole(me, "student") && data.role !== "student" && (
            <>
              <Link href="/units">{t("Lộ trình")}</Link>{" · "}
              <Link href="/assignments">{t("Bài được giao")}</Link>{" · "}
              <Link href="/placement">{t("Đầu vào")}</Link>{" · "}
            </>
          )}
          {hasRole(me, "teacher") && data.role !== "teacher" && (
            <>
              <Link href="/teacher/classes">{t("Lớp học")}</Link>{" · "}
              <Link href="/teacher/placement">{t("Chấm đầu vào")}</Link>{" · "}
            </>
          )}
          {hasRole(me, "admin") && data.role !== "admin" && (
            <>
              <Link href="/admin/users">{t("Tài khoản")}</Link>{" · "}
              <Link href="/admin/content">{t("Nội dung")}</Link>{" · "}
            </>
          )}
          {hasRole(me, "parent") && data.role !== "parent" && (
            <Link href="/parent">{t("Báo cáo của con")}</Link>
          )}
        </div>
      )}

      {data.role === "student" && <StudentDash d={data} />}
      {data.role === "teacher" && <TeacherDash d={data} />}
      {data.role === "parent" && <ParentDash d={data} />}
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

function StudentDash({ d }: { d: Any }) {
  const { t, locale, timestamp } = useLanguage();
  const { earned, catalog } = extractBadges(d.badges);

  return (
    <>
      <div className="grid-cards">
        <Stat value={d.summary.lessons_done} label={t("bài đã hoàn thành")} />
        <Stat value={Math.round(d.summary.total_seconds / 60)} label={t("phút đã học")} />
        <Stat value={d.todo_count} label={t("bài cần làm")} />
        {d.videos && d.videos.videos_total > 0 && (
          <Stat value={`${d.videos.videos_completed}/${d.videos.videos_total}`}
                label={t("video đã xem xong")} />
        )}
      </div>

      <div className="card nextup">
        <div className="row-between">
          <div>
            <h2>{t("Kiểm tra đầu vào (CEFR)")}</h2>
            <p className="muted">
              {d.cefr
                ? t("Trình độ hiện tại của bạn: {1}.", d.cefr)
                : t("Làm bài 25 câu trắc nghiệm + 1 bài viết để xác định trình độ CEFR.")}
            </p>
          </div>
          <Link className="btn" href="/placement">
            {d.cefr ? t("Xem kết quả đầu vào →") : t("Làm kiểm tra đầu vào →")}
          </Link>
        </div>
      </div>

      {(earned.length > 0 || catalog.length > 0) && (
        <div className="card">
          <h2>{t("Huy hiệu học tập")}</h2>
          {earned.length === 0 ? (
            <p className="muted">{t("Hoàn thành bài học đầu tiên hoặc đạt điểm ≥ 8,0 để nhận huy hiệu.")}</p>
          ) : (
            <div style={{ display: "flex", gap: ".5rem", flexWrap: "wrap" }}>
              {earned.map((b) => (
                <span key={b.code} className="badge" title={b.awarded_at ?? ""}>
                  ★ {t(b.title)}
                </span>
              ))}
            </div>
          )}
          {catalog.length > 0 && (
            <p className="muted" style={{ marginTop: ".6rem" }}>{t("Đã đạt") + " "}{earned.length}/{catalog.length}{" " + t("huy hiệu.")}</p>
          )}
        </div>
      )}

      {d.videos && d.videos.videos_total > 0 && (
        <div className="card">
          <div className="row-between">
            <h2>{t("Video bài giảng")}</h2>
            <Link className="link" href="/units">{t("Xem tất cả bài →")}</Link>
          </div>
          <div className="video-progress-track" style={{ marginBottom: ".6rem" }}>
            <div className={`video-progress-fill${d.videos.percent === 100 ? " done" : ""}`}
                 style={{ width: `${d.videos.percent}%` }} />
          </div>
          <p className="video-progress-text">{t("Đã xem xong") + " "}<b>{d.videos.videos_completed}/{d.videos.videos_total}</b>{" " + t("video bài giảng")}{d.videos.watched_seconds > 0 && t(" · tổng {1} phút", Math.round(d.videos.watched_seconds / 60))}
          </p>
          {d.videos.items.some((v: { completed: boolean }) => !v.completed) && (
            <ul className="lesson-list">
              {d.videos.items
                .filter((v: { completed: boolean }) => !v.completed)
                .slice(0, 3)
                .map((v: { lesson_id: number; title: string; percent: number }) => (
                  <li key={v.lesson_id}>
                    <span>{v.title}</span>
                    <span className="muted">{t("đã xem") + " "}{v.percent}%</span>
                    <Link className="link" href={`/lesson/${v.lesson_id}`}>{t("Xem tiếp →")}</Link>
                  </li>
                ))}
            </ul>
          )}
        </div>
      )}

      {d.next ? (
        <div className="card nextup">
          <p className="muted">{t("Bài tiếp theo ·") + " "}{d.next.unit}</p>
          <p><strong>{d.next.title}</strong></p>
          <Link className="btn" href={`/lesson/${d.next.id}`}>{t("Học ngay →")}</Link>
        </div>
      ) : (
        <div className="card">
          <p>{t("Bạn đã hoàn thành toàn bộ bài học hiện có.")}</p>
          <Link className="btn" href="/units">{t("Xem lộ trình")}</Link>
        </div>
      )}

      <div className="card">
        <h2>{t("Việc cần làm")}</h2>
        {d.todo.length === 0 ? (
          <p className="muted">{t("Không có bài nào đang chờ.") + " "}<Link href="/assignments">{t("Xem tất cả")}</Link></p>
        ) : (
          <ul className="lesson-list">
            {d.todo.map((assignment: PendingAssignment) => {
              const href = assignmentHref(assignment);
              return (
                <li key={assignment.id}>
                  {assignment.title}
                  {assignment.deadline && <span className="muted">{" " + t("· hạn") + " "}{assignmentDeadline(assignment.deadline, locale)}</span>}
                  <span className="skill">{t("còn") + " "}{assignment.attempts_left}{" " + t("lượt")}</span>
                  {href && <Link href={href}>{" "}{t("Làm bài →")}</Link>}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <div className="card">
        <h2>{t("Bài đã nộp gần đây")}</h2>
        {d.recent.length === 0 ? <p className="muted">{t("Chưa nộp bài nào.")}</p> : (
          <table className="table">
            <thead><tr><th>{t("Bài")}</th><th>{t("Điểm")}</th><th>{t("Trạng thái")}</th><th>{t("Lúc")}</th></tr></thead>
            <tbody>
              {d.recent.map((r: Any) => (
                <tr key={r.id}>
                  <td>{r.title}</td>
                  <td>{r.score ?? "—"}</td>
                  <td>{r.status === "graded" ? t("đã chấm") : t("chờ chấm")}</td>
                  <td>{timestamp(r.at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="card">
        <h2>{t("Lộ trình")}</h2>
        <ul className="lesson-list">
          {d.units.map((u: Any) => (
            <li key={u.id}>
              <Link href="/units">{u.title}</Link>
              <span className="muted"> · {u.lessons}{" " + t("bài · hoàn thành") + " "}{u.percent}%</span>
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}

function TeacherDash({ d }: { d: Any }) {
  const { t } = useLanguage();
  return (
    <>
      <div className="grid-cards">
        <Stat value={d.classes.length} label={t("lớp phụ trách")} />
        <Stat value={d.students} label={t("học sinh")} />
        <Stat value={d.pending_grading} label={t("bài chờ chấm")} />
        <Stat value={d.parent_requests} label={t("yêu cầu phụ huynh")} />
      </div>

      <div className="grid-actions dashboard-actions">
        <Link className="card action" href="/teacher/classes">
          <strong>{t("Lớp & giao bài")}</strong>
          <span className="muted">{t("Tạo lớp, thêm học sinh, giao bài có hạn")}</span>
        </Link>
        <Link className="card action" href="/teacher/placement">
          <strong>{t("Chấm kiểm tra đầu vào")} ({d.pending_placement ?? 0})</strong>
          <span className="muted">{t("Xác nhận trình độ CEFR hoặc mở lại bài")}</span>
        </Link>
        <Link className="card action" href="/teacher/writing">
          <strong>{t("Chấm bài viết")} ({d.pending_writing ?? 0})</strong>
          <span className="muted">{t("Chấm theo 4 tiêu chí, trả bài viết")}</span>
        </Link>
        <Link className="card action" href="/teacher/speaking">
          <strong>{t("Chấm bài nói")} ({d.pending_speaking ?? 0})</strong>
          <span className="muted">{t("Nghe bản ghi, chấm theo 4 tiêu chí")}</span>
        </Link>
        <Link className="card action" href="/teacher/parents">
          <strong>{t("Duyệt phụ huynh (")}{d.parent_requests})</strong>
          <span className="muted">{t("Xác nhận liên kết trước khi phụ huynh xem báo cáo")}</span>
        </Link>
      </div>

      <div className="card">
        <h2>{t("Lớp của tôi")}</h2>
        {d.classes.length === 0 ? <p className="muted">{t("Chưa có lớp.") + " "}<Link href="/teacher/classes">{t("Tạo lớp")}</Link></p> : (
          <table className="table">
            <thead><tr><th>{t("Lớp")}</th><th>{t("Khối")}</th><th>{t("Mã tham gia")}</th><th></th></tr></thead>
            <tbody>
              {d.classes.map((c: Any) => (
                <tr key={c.id}>
                  <td>{c.name}</td><td>{c.grade}</td><td><code>{c.join_code}</code></td>
                  <td><Link href="/teacher/classes">{t("Quản lý →")}</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}

function ParentDash({ d }: { d: Any }) {
  const { t } = useLanguage();
  const approved = d.children.filter((c: Any) => c.status === "approved");
  return (
    <>
      <div className="card">
        <h2>{t("Liên kết với con")}</h2>
        {d.children.length === 0 ? (
          <p className="muted">{t("Chưa có liên kết.") + " "}<Link href="/parent">{t("Gửi yêu cầu liên kết")}</Link></p>
        ) : (
          <ul className="lesson-list">
            {d.children.map((c: Any) => (
              <li key={c.id}>
                {c.status === "approved" ? <Link href={`/parent/report/${c.id}`}>{c.name}</Link> : c.name}
                <span className="skill">{c.status === "approved" ? t("đã duyệt") : t("chờ duyệt")}</span>
                {c.status === "approved" && <span className="muted"> · {c.minutes}{" " + t("phút học")}</span>}
              </li>
            ))}
          </ul>
        )}
        {approved.length > 0 && <p><Link className="btn" href={`/parent/report/${approved[0].id}`}>{t("Xem báo cáo →")}</Link></p>}
      </div>
      <div className="card">
        <p className="muted"><Link href="/parent">{t("Quản lý liên kết")}</Link></p>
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
        <Stat value={d.submissions} label={t("bài nộp")} />
      </div>
      <div className="grid-actions">
        <Link className="card action" href="/admin/users">
          <strong>{t("Quản lý tài khoản")}</strong>
          <span className="muted">{t("Tạo, khoá/mở, đặt lại mật khẩu, vai trò phụ")}</span>
        </Link>
        <Link className="card action" href="/admin/content">
          <strong>{t("Quản lý nội dung (F15)")}</strong>
          <span className="muted">{t("Thêm/sửa/xoá Unit, Bài học, Câu hỏi")}</span>
        </Link>
        <Link className="card action" href="/admin/import">
          <strong>{t("Import câu hỏi")}</strong>
          <span className="muted">{t("Nạp đề từ Excel, tải báo cáo lỗi")}</span>
        </Link>
      </div>
    </>
  );
}
