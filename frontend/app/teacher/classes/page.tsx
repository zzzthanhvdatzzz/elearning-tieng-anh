"use client";

import { useLanguage } from "@/lib/language";
import Composer, { type RemedialPreset } from "./composer";
import Assignments from "./assignments";
import FamilyContactsPanel from "./family";
import styles from "./classes.module.css";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type Klass = { id: number; name: string; grade: number; join_code: string; students: number };
export type Detail = {
  teacher_id: number;
  klass: { id: number; name: string; grade: number; join_code: string };
  roster: { id: number; name: string; email: string }[];
  lessons: {
    id: number;
    code: string;
    title: string;
    skill?: string;
    unit_id?: number;
    unit_code?: string;
    unit_title?: string;
    duration_min?: number;
    is_unit_test?: boolean;
    review_status?: string;
    question_count?: number;
    qtypes?: string[];
    has_audio?: boolean;
  }[];
  assignments: {
    id: number; title: string; kind: string; lesson_id: number | null; deadline: string | null; max_attempts: number;
    status: string; policy: string; instructions: string; assigned_count: number; submitted_count: number;
  }[];
};

export default function TeacherClassesPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [items, setItems] = useState<Klass[] | null>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [form, setForm] = useState({ name: "", grade: "8" });
  const [panel, setPanel] = useState("compose");
  const [assignmentId, setAssignmentId] = useState(0);
  const [remedialPreset, setRemedialPreset] = useState<RemedialPreset | null>(null);
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [added, setAdded] = useState(false);
  const [batchEmails, setBatchEmails] = useState("");
  const [batchResult, setBatchResult] = useState<{ added: number; errors: { row: number; message: string }[] } | null>(null);
  const [studentEmail, setStudentEmail] = useState("");
  const [error, setError] = useState("");
  const [flash, setFlash] = useState("");

  function handle(err: unknown, fallback: string) {
    if (err instanceof ApiError && (err.status === 401 || err.status === 403)) router.replace("/login");
    else setError(err instanceof ApiError ? err.message : fallback);
  }

  async function load() {
    try {
      const d = await api<{ items: Klass[] }>("/api/teacher/classes");
      setItems(d.items);
    } catch (err) { handle(err, "Lỗi tải danh sách lớp"); }
  }

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const id = Number(params.get("class_id"));
    if (Number.isSafeInteger(id) && id > 0) {
      const assignment = Number(params.get("assignment_id"));
      const tab = params.get("tab");
      const remedialStudents = (params.get("remedial_students") ?? "")
        .split(",").map(Number).filter((n) => Number.isSafeInteger(n) && n > 0);
      const remedialTitle = params.get("remedial_title") ?? "";
      const remedialLesson = Number(params.get("remedial_lesson"));
      if (remedialStudents.length > 0) {
        setPanel("compose");
        setRemedialPreset({
          token: Date.now(),
          title: remedialTitle || "Bài tập bổ trợ",
          lesson_id: Number.isSafeInteger(remedialLesson) && remedialLesson > 0 ? remedialLesson : null,
          student_ids: remedialStudents,
        });
      } else if (assignment > 0) {
        setPanel("published");
        setAssignmentId(assignment);
      } else if (tab === "published" || tab === "roster" || tab === "family") {
        setPanel(tab);
      }
      open(id, assignment);
    } else load();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function open(id: number, assignment = 0) {
    setBusy(true);
    setError("");
    try {
      const d = await api<Detail>(`/api/teacher/classes/${id}`);
      setDetail(d);
      if (!detail) {
        setFlash("");
        window.history.replaceState(null, "", `?class_id=${id}${assignment > 0 ? "&assignment_id=" + assignment : ""}`);
      }
    } catch (err) {
      handle(err, "Lỗi mở lớp");
      if (!detail) load();
    } finally { setBusy(false); }
  }

  function show(nextPanel: string, assignment = 0) {
    if (nextPanel !== "compose") document.querySelectorAll<HTMLMediaElement>("main audio").forEach(el => el.pause());
    setPanel(nextPanel);
    setAssignmentId(assignment);
    setError("");
    setFlash("");
    window.history.replaceState(
      null,
      "",
      detail && nextPanel !== "list"
        ? `?class_id=${detail.klass.id}${assignment ? "&assignment_id=" + assignment : nextPanel !== "compose" ? "&tab=" + nextPanel : ""}`
        : location.pathname,
    );
  }

  function back() {
    if (dirty && !confirm(t("Bạn đang soạn bài cho lớp này. Về danh sách lớp?"))) return;
    show("list");
    setPanel("compose");
    setDetail(null);
    setDirty(false);
    setAdded(false);
    setRemedialPreset(null);
    setBatchEmails("");
    setStudentEmail("");
    setBatchResult(null);
    load();
  }

  async function createClass(e: React.FormEvent) {
    e.preventDefault();
    setError(""); setFlash("");
    try {
      await api("/api/teacher/classes", { method: "POST", body: JSON.stringify(form) });
      setFlash("Đã tạo lớp và sinh mã tham gia.");
      setForm({ name: "", grade: "8" });
      load();
    } catch (err) { handle(err, "Tạo lớp thất bại"); }
  }

  async function addStudent(e: React.FormEvent) {
    e.preventDefault();
    if (!detail) return;
    setError(""); setFlash(""); setBusy(true);
    try {
      await api(`/api/teacher/classes/${detail.klass.id}/students`,
        { method: "POST", body: JSON.stringify({ email: studentEmail }) });
      setFlash("Đã thêm học sinh vào lớp.");
      setStudentEmail("");
      setAdded(true);
      await open(detail.klass.id);
    } catch (err) { handle(err, "Thêm học sinh thất bại"); }
    finally { setBusy(false); }
  }

  async function addBatch(e: React.FormEvent) {
    e.preventDefault();
    if (!detail) return;
    const emails = batchEmails.trim().split(/\r?\n/).map(line => line.trim());
    setBatchResult(null); setError(""); setFlash(""); setBusy(true);
    try {
      const r = await api<{ added: number; errors: { row: number; message: string }[] }>(
        `/api/teacher/classes/${detail.klass.id}/students/bulk`, { method: "POST", body: JSON.stringify({ emails }) });
      await open(detail.klass.id);
      setBatchResult(r);
      setAdded(r.added > 0);
      if (!r.errors.length) setBatchEmails("");
    } catch (err) { handle(err, "Không thể ghi danh danh sách."); }
    finally { setBusy(false); }
  }

  async function removeStudent(id: number) {
    if (!detail) return;
    if (!confirm(t("Xoá {1} khỏi lớp? Liên hệ báo cáo tháng của em này sẽ tạm dừng.", detail.roster.find(s => s.id === id)?.name))) return;
    setBusy(true);
    setError(""); setFlash("");
    try {
      await api(`/api/teacher/classes/${detail.klass.id}/students/${id}`, { method: "DELETE" });
      await open(detail.klass.id);
      setFlash("Đã xoá học sinh khỏi lớp.");
    } catch (err) { handle(err, "Không thể xoá học sinh."); }
    finally { setBusy(false); }
  }

  return (
    <div className={styles.workspace}>
      {!detail && <h1>{t("Lớp của tôi")}</h1>}
      {flash && <p className={styles.note} role="status">{t(flash)}</p>}
      {error && <p className="alert alert-error" role="alert">{t(error)}</p>}

      {!detail && (
        <>
          <details className="card form"><summary>{t("Tạo lớp mới")}</summary>
            <form onSubmit={createClass}>
              <label>{t("Tên lớp")}<input value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
                required placeholder={t("VD: 8A3 — Tiếng Anh")} />
              </label>
              <label>{t("Khối")}<select value={form.grade} onChange={(e) => setForm((f) => ({ ...f, grade: e.target.value }))}>
                <option value="8">{t("Khối 8 (THCS)")}</option>
                <option value="10">{t("Khối 10 (THPT)")}</option>
              </select>
              </label>
              <button type="submit">{t("Tạo lớp và sinh mã")}</button>
            </form>
          </details>

          {items && items.length === 0 && <div className="card"><p>{t("Bạn chưa có lớp nào.")}</p></div>}
          {items?.map(k => <section className={`card ${styles.row}`} key={k.id}>
            <div><h2>{k.name}</h2>
              {t("Khối")} {k.grade} · {t("Học sinh")} {k.students} · {t("Mã tham gia:")} <code>{k.join_code}</code>
            </div>
            <button type="button" className="btn" disabled={busy} onClick={() => open(k.id)}>{t("Quản lý →")}</button>
          </section>)}
        </>
      )}

      {detail && <>
        <div className={styles.row}>
          <button type="button" className="link" disabled={busy} onClick={back}>{t("← Về danh sách lớp")}</button>
          <Link href={`/teacher/classes/${detail.klass.id}/report`}>{t("Xem báo cáo lớp →")}</Link>
        </div>
        <div className={styles.row}>
          <h1>{detail.klass.name}</h1>
          <span>{t("Mã tham gia:")} <code>{detail.klass.join_code}</code></span>
        </div>
        <div className={styles.tabs}>
          {[
            ["compose", t("Giao bài")],
            ["published", t("Bài đã giao") + " (" + detail.assignments.length + ")"],
            ["roster", t("Học sinh") + " (" + detail.roster.length + ")"],
            ["family", t("Liên hệ gia đình")],
          ].map(([key, name]) => <button key={key} disabled={busy} type="button"
            aria-pressed={panel === key} onClick={() => show(key)}>{name}</button>)}
        </div>
        <div hidden={panel !== "compose"}>
          <Composer key={detail.klass.id} detail={detail} preset={remedialPreset} onDirty={setDirty}
            onRoster={() => show("roster")} onPublished={async (id, summary) => {
              setRemedialPreset(null);
              show("published", id);
              setFlash(summary);
              await open(detail.klass.id);
            }} />
        </div>
        {panel === "published" && (
          <Assignments
            detail={detail}
            current={assignmentId}
            select={id => show("published", id)}
            refresh={() => open(detail.klass.id)}
            onRemedial={(studentIds, title, lessonId) => {
              setRemedialPreset({ token: Date.now(), title, lesson_id: lessonId, student_ids: studentIds });
              show("compose");
            }}
          />
        )}
        {panel === "family" && <FamilyContactsPanel classId={detail.klass.id} />}
        {panel === "roster" && <fieldset className={styles.plain} disabled={busy}>
          {added && detail.assignments.some(a => a.status === "published") && <div className={styles.note}>
            <p>{t("Học sinh mới chưa nhận bài cũ. Chọn bài và đặt hạn giao bù nếu cần.")}</p>
            <button className="btn" type="button" onClick={() => show("published")}>{t("Chọn bài giao bù")}</button>
          </div>}
          <div className="card form">
            <h2>{t("Thêm học sinh")}</h2>
            <form onSubmit={addStudent}>
              <label>{t("Email học sinh (em đó phải tự đăng ký trước)")}<input type="email" value={studentEmail} onChange={(e) => setStudentEmail(e.target.value)}
                required placeholder="hs@truong.edu.vn" />
              </label>
              <button type="submit">{t("Thêm vào lớp")}</button>
            </form>
            <form onSubmit={addBatch}>
              <label>{t("Ghi danh theo danh sách: mỗi dòng một email đã đăng ký (tối đa 200 dòng).")}
                <textarea required rows={4} value={batchEmails} onChange={e => setBatchEmails(e.target.value)} /></label>
              <button type="submit">{t("Ghi danh danh sách")}</button>
            </form>
            {batchResult && <div role="status"><p>{t("Số học sinh đã thêm: {1}", batchResult.added)}</p>
              {batchResult.errors.map(row => <p key={row.row}>{t("Dòng {1}: {2}", row.row, t(row.message))}</p>)}</div>}
          </div>

          <div className="card">
            <div className={styles.row}>
              <h2>{t("Danh sách (")}{detail.roster.length})</h2>
              <button type="button" className="btn ghost sm" onClick={() => show("family")}>
                {t("Quản lý email phụ huynh →")}
              </button>
            </div>
            {detail.roster.length === 0 ? <p className="muted">{t("Chưa có học sinh nào.")}</p> : (
              detail.roster.map(r => <div className={styles.item} key={r.id}>
                <div className={styles.row}>
                  <div><strong>{r.name}</strong><br />{r.email}</div>
                  <button type="button" className="link" onClick={() => removeStudent(r.id)}>{t("Xoá khỏi lớp")}</button>
                </div>
              </div>)
            )}
          </div>
        </fieldset>}
      </>}
    </div>
  );
}
