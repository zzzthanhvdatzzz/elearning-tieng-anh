import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { ASSIGNMENT_KIND_LABELS, isAssignmentKind, type AssignmentKind } from "@/lib/assignments";
import { stageAssignmentAudio } from "@/lib/upload";
import AuthoredQuestions, { type DraftQuestion } from "./AuthoredQuestions";
import { useLanguage } from "@/lib/language";
import type { Detail } from "./page";
import styles from "./classes.module.css";

type Material = {
  revision: string; writing_prompt: string; speaking_prompt: string;
};

type Draft = {
  title: string; lesson_id: string; kind: AssignmentKind; deadline: string; max_attempts: string; policy: string;
  hide_answers: boolean; student_ids: number[] | null; questions: DraftQuestion[]; reading: string;
  writing: string | null; speaking: string | null; request_id: string;
};

function restore(key: string, empty: Draft) {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return { draft: empty, failed: false };
    const d: Draft = { ...empty, ...JSON.parse(raw) };
    if ([d.title, d.lesson_id, d.deadline, d.max_attempts, d.request_id].every(s => typeof s === "string")
      && isAssignmentKind(d.kind) && ["best", "latest"].includes(d.policy)
      && [d.writing, d.speaking].every(s => s === null || typeof s === "string")
      && (d.student_ids === null || Array.isArray(d.student_ids) && d.student_ids.every(Number.isSafeInteger))
      && typeof d.reading === "string" && Array.isArray(d.questions)
      && d.questions.every(q => q && [q.id, q.prompt, q.correct_key, q.skill, q.explanation].every(v => typeof v === "string")
        && Array.isArray(q.options) && q.options.length === 4 && q.options.every(v => typeof v === "string"))
      && typeof d.hide_answers === "boolean") return { draft: d, failed: false };
  } catch { /* Report unavailable storage or a damaged draft below. */ }
  return { draft: empty, failed: true };
}

function toggle(ids: number[], id: number) {
  return ids.includes(id) ? ids.filter(n => n !== id) : [...ids, id];
}

export default function Composer({ detail, onDirty, onPublished, onRoster }: {
  detail: Detail; onDirty: (dirty: boolean) => void; onRoster: () => void;
  onPublished: (id: number, summary: string) => void;
}) {
  const { t } = useLanguage();
  const { klass, roster, lessons } = detail;
  const key = `englishhub.assignment.v3.${detail.teacher_id}.${klass.id}`;
  const empty: Draft = {
    title: "", lesson_id: String(lessons[0]?.id ?? ""), kind: "practice", deadline: "",
    max_attempts: "3", policy: "best", hide_answers: false, student_ids: null, questions: [], reading: "",
    writing: null, speaking: null, request_id: "",
  };
  // Mounted only after the teacher and class have been loaded on the client.
  const [{ draft, failed }, setDraft] = useState(() => restore(key, empty));
  const [material, setMaterial] = useState<Material | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const preview = useRef<HTMLDialogElement>(null);
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [audioPreview, setAudioPreview] = useState<string | null>(null);
  const staged = useRef<{ file: File; key: string } | null>(null);
  const { lesson_id, kind, student_ids, questions, reading } = draft;
  const lesson = lessons.find(l => String(l.id) === lesson_id);
  const quiz = kind === "practice" || kind === "listening" || kind === "reading";
  const fixedSkill = kind === "listening" || kind === "reading" ? kind : undefined;
  const showAudio = kind === "listening";
  const showReading = kind === "reading";
  const writing = kind === "writing";
  const instructions = writing ? draft.writing ?? material?.writing_prompt : draft.speaking ?? material?.speaking_prompt;
  const recipients = roster.filter(s => !student_ids || student_ids.includes(s.id));
  const stale = student_ids !== null && student_ids.length !== recipients.length;
  const needsAudio = showAudio && !audioFile;
  const needsReading = showReading && !reading.trim();
  const hasListeningQuestions = kind === "practice" && questions.some(q => q.skill === "listening");
  const hasReadingQuestions = kind === "practice" && questions.some(q => q.skill === "reading");
  const hasQuestions = questions.length > 0 && questions.every(q =>
    q.prompt.trim() && /^[ABCD]$/.test(q.correct_key) && q.options.every(o => o.trim())
    && new Set(q.options.map(o => o.trim())).size === 4,
  );
  const summary = [klass.name, t(ASSIGNMENT_KIND_LABELS[kind]), quiz ? t("{1} câu", questions.length) : lesson?.code,
    t("{1} người nhận", recipients.length)].filter(Boolean).join(" · ");
  const canPreview = draft.title.trim() && recipients.length && !stale
    && (quiz ? hasQuestions && !needsAudio && !needsReading && !hasListeningQuestions && !hasReadingQuestions
      : lesson && material && instructions?.trim());
  const path = `/api/teacher/classes/${klass.id}`;
  useEffect(() => { onDirty(Boolean(draft.request_id)); }, [draft.request_id, onDirty]);

  useEffect(() => {
    if (quiz || !lesson) return;
    let active = true;
    api<Material>(`${path}/lessons/${lesson.id}/question-options`)
      .then(m => { if (active) setMaterial(m); })
      .catch(() => { if (active) setLoadFailed(true); });
    return () => { active = false; };
  }, [path, lesson?.id, quiz, retry]);

  useEffect(() => {
    if (!audioFile) {
      setAudioPreview(null);
      return;
    }
    const url = URL.createObjectURL(audioFile);
    setAudioPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [audioFile]);

  function save(changes: Partial<Draft> | null) {
    const next = changes ? { ...draft, ...changes, request_id: crypto.randomUUID() } : empty;
    setError("");
    try {
      if (changes) localStorage.setItem(key, JSON.stringify(next));
      else localStorage.removeItem(key);
      setDraft({ draft: next, failed: false });
    } catch { setDraft({ draft: next, failed: true }); }
  }

  async function publish() {
    if (!canPreview || busy) return;
    setBusy(true);
    setError("");
    try {
      if (showAudio && audioFile && staged.current?.file !== audioFile) {
        staged.current = { file: audioFile, key: await stageAssignmentAudio(`${path}/assignment-audio`, audioFile) };
      }
      const result = await api<{ id: number }>(`${path}/assignments`, {
        method: "POST",
        body: JSON.stringify({
          title: draft.title.trim(), lesson_id: quiz ? null : lesson?.id, kind, policy: draft.policy, deadline: draft.deadline || null,
          max_attempts: Number(draft.max_attempts), request_id: draft.request_id, lesson_revision: quiz ? null : material?.revision,
          student_ids: recipients.map(s => s.id),
          authored_questions: quiz ? questions.map(({ id, ...question }) => ({
            ...question, skill: fixedSkill ?? question.skill,
          })) : null,
          reading: showReading ? reading.trim() : null, audio_key: showAudio && audioFile ? staged.current?.key : null,
          instructions: quiz ? "" : instructions?.trim(), hide_answers: quiz && draft.hide_answers,
        }),
      });
      preview.current?.close();
      save(null);
      setAudioFile(null);
      staged.current = null;
      onPublished(result.id, t("Đã giao bài · {1}", summary));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Chưa xác nhận được kết quả. Thử gửi lại cùng bản nháp.");
    } finally { setBusy(false); }
  }

  const materials = <>
    {showReading && reading.trim() && <details className={styles.item}><summary>{t("Đoạn đọc")}</summary>
      <p className={styles.text}>{reading}</p></details>}
    {showAudio && audioPreview && <audio preload="none" aria-label={t("Bài nghe")} controls src={audioPreview} />}
  </>;
  const criteria = writing
    ? t("Có thể nộp từ 20 từ. Chấm theo yêu cầu đề, ngữ pháp, từ vựng và liên kết câu.")
    : t("Gợi ý nói 45–60 giây. Chấm theo yêu cầu đề, phát âm, độ trôi chảy và từ vựng.");
  const policy = draft.policy === "best" ? t("Lấy điểm cao nhất") : t("Lấy điểm lượt cuối");
  const answers = draft.hide_answers ? t("Xem đáp án khi hết lượt") : t("Xem đáp án sau mỗi lượt");
  return <section className="card form">
    <div className={styles.row}>
      <h2>{t("Giao bài")}</h2>
      {draft.request_id && !failed && <small>{t("Đã lưu nháp trên máy này")}</small>}
    </div>
    {error && !preview.current?.open && <p role="alert" className="alert alert-error">{t(error)}</p>}
    {failed && <p role="alert">{t("Không thể đọc hoặc lưu nháp trên máy này.")}</p>}
    <form onSubmit={e => { e.preventDefault(); if (canPreview) preview.current?.showModal(); }}>
      <label>{t("Tên bài giao")}
        <input required maxLength={200} pattern=".*\S.*" placeholder={t("VD: Luyện tập Unit 1 — L1")}
          value={draft.title} onChange={e => save({title: e.target.value})} />
      </label>
      <div className={styles.grid}>
        {!quiz && <label>{t("Bài học")}
          <select required value={lesson?.id ?? ""} onChange={e => {
            if ((draft.writing || draft.speaking)
              && !confirm(t("Đổi bài học sẽ đặt lại câu hỏi và đề riêng. Tiếp tục?"))) return;
            setLoadFailed(false); setMaterial(null);
            save({ lesson_id: e.target.value, writing: null, speaking: null });
          }}>
            <option value="" disabled>{t("Chọn bài học")}</option>
            {lessons.map(l => <option key={l.id} value={l.id}>{l.code} — {l.title}</option>)}
          </select>
        </label>}
        <label>{t("Loại")}
          <select value={kind} onChange={e => {
            if (isAssignmentKind(e.target.value)) save({kind: e.target.value});
          }}>
            {Object.entries(ASSIGNMENT_KIND_LABELS).map(([value, label]) => (
              <option key={value} value={value}>{t(label)}</option>
            ))}
          </select>
        </label>
      </div>
      {!quiz && (loadFailed ? <p role="alert">{t("Không tải được học liệu.")} <button type="button" className="link"
        onClick={() => {setLoadFailed(false); setRetry(r => r + 1);}}>{t("Thử lại")}</button></p>
        : lesson && !material && <p role="status">{t("Đang tải…")}</p>)}
      {quiz ? <>
        <AuthoredQuestions questions={questions} showSkill={!fixedSkill} onChange={next => save({questions: next})} />
        {hasListeningQuestions && <p className="muted">{t("Chọn loại Nghe cho các câu hỏi cần file nghe.")}</p>}
        {hasReadingQuestions && <p className="muted">{t("Chọn loại Đọc cho các câu hỏi cần đoạn văn.")}</p>}
        {fixedSkill && <fieldset className={styles.group}>
          <legend>{t("Học liệu đính kèm")}</legend>
          {showReading && <label>{t("Đoạn đọc")}
            <textarea rows={4} maxLength={12000} value={reading} onChange={event => save({reading: event.target.value})} />
          </label>}
          {needsReading && <p className="muted">{t("Hãy nhập đoạn đọc cho câu hỏi đọc hiểu.")}</p>}
          {showAudio && <>
            <label>{t("File nghe (.mp3, .m4a, .wav, .ogg · tối đa 10 MB)")}
              <input key={audioFile?.name ?? ""} type="file" accept=".mp3,.m4a,.wav,.ogg"
                onChange={event => {
                  const file = event.target.files?.[0] ?? null;
                  setError("");
                  if (file && (!/\.(mp3|m4a|wav|ogg)$/i.test(file.name) || file.size === 0 || file.size > 10 * 1024 * 1024)) {
                    event.target.value = "";
                    setError(t("Định dạng hoặc dung lượng tệp không hợp lệ"));
                    return;
                  }
                  setAudioFile(file);
                  save({});
                }} />
            </label>
            {audioFile && <><div className={styles.row}>
              <span>{audioFile.name}</span>
              <button type="button" className="link" onClick={() => { setAudioFile(null); save({}); }}>{t("Bỏ file nghe")}</button>
            </div><small>{t("Tệp âm thanh cần chọn lại nếu tải lại trang.")}</small></>}
            {audioPreview && <audio preload="none" controls src={audioPreview} aria-label={t("Bài nghe")} />}
            {needsAudio && <p className="muted">{t("Hãy tải file nghe cho câu hỏi nghe.")}</p>}
          </>}
        </fieldset>}
      </> : <fieldset className={styles.group}>
        <legend>{writing ? t("Viết") : t("Nói")}</legend>
        <label>{t("Đề bài và ví dụ đầu ra")}
          <textarea rows={5} required disabled={!material} value={instructions ?? ""}
            onChange={e => save(writing ? { writing: e.target.value } : { speaking: e.target.value })} />
        </label>
        <small>{criteria}</small>
      </fieldset>}
      <div className={styles.grid}>
        <label>{t("Hạn nộp (giờ Việt Nam)")}
          <input type="datetime-local" value={draft.deadline} onChange={e => save({deadline: e.target.value})} />
        </label>
        <label>{t("Số lần làm tối đa")}
          <input required type="number" min={1} max={10} value={draft.max_attempts} onChange={e => save({max_attempts: e.target.value})} />
        </label>
        <label>{t("Điểm chính thức")}
          <select value={draft.policy} onChange={e => save({policy: e.target.value})}>
            <option value="best">{t("Lấy điểm cao nhất")}</option>
            <option value="latest">{t("Lấy điểm lượt cuối")}</option>
          </select>
        </label>
      </div>
      {quiz && <label className={styles.check}><input type="checkbox" checked={draft.hide_answers}
        onChange={e => save({hide_answers: e.target.checked})} />{t("Chỉ hiện đáp án khi hết lượt")}</label>}
      <fieldset className={styles.group}>
        <legend>{t("{1} người nhận", recipients.length)}</legend>
        {!roster.length ? <>
          <p>{t("Lớp trống. Thêm học sinh để giao bản nháp này.")}</p>
          <button type="button" className="link" onClick={onRoster}>{t("Thêm học sinh")}</button>
        </> : <>
          <label className={styles.check}><input type="checkbox" checked={!student_ids}
            onChange={e => save({student_ids: e.target.checked ? null : []})} />{t("Cả lớp")}</label>
          {student_ids && <div className={styles.grid}>{roster.map(s => <label className={styles.check} key={s.id}>
            <input type="checkbox" checked={student_ids.includes(s.id)} onChange={() => save({student_ids: toggle(student_ids, s.id)})} />
            <span>{s.name}<br /><small>{s.email}</small></span>
          </label>)}</div>}
        </>}
      </fieldset>
      {stale && <p role="alert">{t("Danh sách lớp hoặc câu hỏi đã thay đổi. Vui lòng chọn lại.")}</p>}
      <div className={styles.row}>
        <strong>{summary}</strong>
        <button type="submit" disabled={!canPreview}>{t("Xem trước")}</button>
      </div>
    </form>
    <dialog className={styles.modal} ref={preview} aria-labelledby="preview-title"
      onCancel={e => { if (busy) e.preventDefault(); }} onClose={() => setError("")}>
      <h2 id="preview-title">{draft.title}</h2>
      <div className={styles.note}>
        <strong>{summary}</strong>
        <details><summary>{t("Người nhận")}</summary>{recipients.map(s => <div key={s.id}>{s.name} · {s.email}</div>)}</details>
      </div>
      <p>{draft.deadline ? t("Hạn nộp (giờ Việt Nam)") + " " + draft.deadline.replace("T", " ") : t("Không có hạn nộp")}
        <br />{t("{1} lượt", draft.max_attempts)} · {policy}{quiz && " · " + answers}</p>
      <h3>{t("Học sinh sẽ thấy")}</h3>
      {quiz ? <>
        {materials}
        {questions.map((q, i) => <div key={q.id} className={styles.item}>
          <strong>{i + 1}. {q.prompt}</strong>
          <ol type="A">{q.options.map((o, index) => <li key={index}>{o}</li>)}</ol>
        </div>)}
      </> : <><p className={styles.text}>{instructions}</p><small>{criteria}</small></>}
      {error && <p role="alert" className="alert alert-error">{t(error)}</p>}
      <div className={styles.row}>
        <button type="button" disabled={busy} className="link" onClick={() => preview.current?.close()}>{t("Sửa bản nháp")}</button>
        <button type="button" disabled={busy || !canPreview} className="btn" onClick={publish}>
          {busy ? t("Đang gửi…") : student_ids ? t("Giao cho nhóm đã chọn") : t("Giao bài cho lớp")}
        </button>
      </div>
    </dialog>
  </section>;
}
