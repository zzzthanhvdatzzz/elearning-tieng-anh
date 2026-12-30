"use client";

import { pauseOnExit } from "@/components/pauseOnExit";
import { useEffect, useRef, useState } from "react";
import { api, ApiError, mediaUrl } from "@/lib/api";
import { ASSIGNMENT_KIND_LABELS, isAssignmentKind, type AssignmentKind } from "@/lib/assignments";
import { stageAssignmentAudio } from "@/lib/upload";
import { renderUnderlined } from "@/components/PracticeResultCard";
import AuthoredQuestions, { type DraftQuestion } from "./AuthoredQuestions";
import { useLanguage } from "@/lib/language";
import { skillLabels } from "@/lib/messages";
import type { Detail } from "./page";
import styles from "./classes.module.css";

type Material = {
  revision: string;
  reading: string | null;
  audio_url: string | null;
  duration_min?: number;
  is_unit_test?: boolean;
  review_status?: string;
  source_meta?: { source?: string; version?: string; reviewer?: string; teacher_note?: string } | null;
  writing_prompt: string;
  speaking_prompt: string;
  credit_candidates?: number[];
  items: {
    id: number;
    qtype?: string;
    prompt: string;
    skill: string;
    options: string[];
    correct_key: string;
    explanation: string;
  }[];
};

type SourceMode = "library" | "authored";

type Draft = {
  title: string;
  source_mode: SourceMode;
  lesson_id: string;
  kind: AssignmentKind;
  deadline: string;
  max_attempts: string;
  policy: string;
  accept_practice?: boolean;
  question_ids: number[] | null;
  student_ids: number[] | null;
  questions: DraftQuestion[];
  reading: string;
  writing: string | null;
  speaking: string | null;
  request_id: string;
};

export type RemedialPreset = {
  token: number;
  title: string;
  lesson_id?: number | null;
  student_ids: number[];
  kind?: string;
};

function restore(key: string, empty: Draft) {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return { draft: empty, failed: false };
    const d: Draft = { ...empty, ...JSON.parse(raw) };
    if (
      [d.title, d.lesson_id, d.deadline, d.max_attempts, d.request_id, d.reading].every((s) => typeof s === "string")
      && (d.source_mode === "library" || d.source_mode === "authored")
      && isAssignmentKind(d.kind)
      && ["best", "latest"].includes(d.policy)
      && [d.writing, d.speaking].every((s) => s === null || typeof s === "string")
      && [d.student_ids, d.question_ids].every((ids) => ids === null || (Array.isArray(ids) && ids.every(Number.isSafeInteger)))
      && Array.isArray(d.questions)
      && d.questions.every((q) =>
        q
        && [q.id, q.prompt, q.correct_key, q.skill, q.explanation].every((v) => typeof v === "string")
        && Array.isArray(q.options) && q.options.length === 4 && q.options.every((v) => typeof v === "string"),
      )
    ) {
      return { draft: d, failed: false };
    }
  } catch { /* Report unavailable storage or a damaged draft below. */ }
  return { draft: empty, failed: true };
}

function toggle(ids: number[], id: number) {
  return ids.includes(id) ? ids.filter((n) => n !== id) : [...ids, id];
}

export default function Composer({ detail, preset, onDirty, onPublished, onRoster }: {
  detail: Detail;
  preset?: RemedialPreset | null;
  onDirty: (dirty: boolean) => void;
  onRoster: () => void;
  onPublished: (id: number, summary: string) => void;
}) {
  const { t } = useLanguage();
  const { klass, roster, lessons } = detail;
  const key = `englishhub.assignment.v6.${detail.teacher_id}.${klass.id}`;
  const empty: Draft = {
    title: "",
    source_mode: "library",
    lesson_id: String(lessons[0]?.id ?? ""),
    kind: "practice",
    deadline: "",
    max_attempts: "3",
    policy: "best",
    accept_practice: true,
    question_ids: null,
    student_ids: null,
    questions: [],
    reading: "",
    writing: null,
    speaking: null,
    request_id: "",
  };

  const [{ draft, failed }, setDraft] = useState(() => restore(key, empty));
  const [unitFilter, setUnitFilter] = useState<string>("all");
  const [skillFilter, setSkillFilter] = useState<string>("all");
  const [activitySearch, setActivitySearch] = useState("");
  const [material, setMaterial] = useState<Material | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const [rosterSearch, setRosterSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const preview = useRef<HTMLDialogElement>(null);
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [audioPreview, setAudioPreview] = useState<string | null>(null);
  const staged = useRef<{ file: File; key: string } | null>(null);

  const { lesson_id, kind, student_ids, question_ids, questions: authoredList, reading } = draft;
  const lesson = lessons.find((l) => String(l.id) === lesson_id) ?? lessons[0];
  const quiz = kind === "practice" || kind === "listening" || kind === "reading";
  const isAuthored = quiz && draft.source_mode === "authored";
  const fixedSkill = kind === "listening" || kind === "reading" ? kind : undefined;
  const showAuthoredAudio = isAuthored && kind === "listening";
  const showAuthoredReading = isAuthored && kind === "reading";
  const writing = kind === "writing";
  const instructions = writing ? draft.writing ?? material?.writing_prompt : draft.speaking ?? material?.speaking_prompt;

  const libraryQuestions = material?.items.filter((q) => !question_ids || question_ids.includes(q.id)) ?? [];
  const eligibleCredit = !isAuthored && kind === "practice" && !!material && !lesson?.is_unit_test
    && draft.policy === "best" && libraryQuestions.length === material.items.length;
  const acceptPractice = eligibleCredit && draft.accept_practice !== false;
  const recipients = roster.filter((s) => !student_ids || student_ids.includes(s.id));
  const qualifiedCount = eligibleCredit
    ? recipients.filter((s) => material?.credit_candidates?.includes(s.id)).length
    : 0;

  const needsAudio = showAuthoredAudio && !audioFile;
  const needsReading = showAuthoredReading && !reading.trim();
  const hasListeningQuestions = isAuthored && kind === "practice" && authoredList.some((q) => q.skill === "listening");
  const hasReadingQuestions = isAuthored && kind === "practice" && authoredList.some((q) => q.skill === "reading");
  const hasValidAuthored = authoredList.length > 0 && authoredList.every((q) =>
    q.prompt.trim()
    && /^[ABCD]$/.test(q.correct_key)
    && q.options.every((o) => o.trim())
    && new Set(q.options.map((o) => o.trim())).size === 4,
  );

  const uniqueUnits = Array.from(
    new Map(lessons.filter((l) => l.unit_code).map((l) => [l.unit_code!, { code: l.unit_code!, title: l.unit_title ?? l.unit_code! }])).values(),
  );
  const searchNeedle = activitySearch.trim().toLowerCase();
  const filteredLessons = lessons.filter((l) => {
    if (unitFilter !== "all" && l.unit_code !== unitFilter) return false;
    if (skillFilter === "unit_test" && !l.is_unit_test) return false;
    if (skillFilter !== "all" && skillFilter !== "unit_test" && l.skill !== skillFilter) return false;
    if (searchNeedle && !`${l.code} ${l.title} ${l.unit_title ?? ""}`.toLowerCase().includes(searchNeedle)) return false;
    return true;
  });

  const needle = rosterSearch.trim().toLowerCase();
  const visibleRoster = needle
    ? roster.filter((s) => `${s.name} ${s.email}`.toLowerCase().includes(needle))
    : roster;

  const stale = (student_ids !== null && student_ids.length !== recipients.length)
    || (!isAuthored && quiz && !!material && question_ids !== null && question_ids.length !== libraryQuestions.length);

  const summary = [
    klass.name,
    t(ASSIGNMENT_KIND_LABELS[kind]),
    isAuthored ? t("{1} câu", authoredList.length) : lesson?.code,
    !isAuthored && quiz ? t("{1} câu", libraryQuestions.length) : null,
    t("{1} người nhận", recipients.length),
  ].filter(Boolean).join(" · ");

  const canPreview = Boolean(
    draft.title.trim()
    && recipients.length > 0
    && !stale
    && (isAuthored
      ? (hasValidAuthored && !needsAudio && !needsReading && !hasListeningQuestions && !hasReadingQuestions)
      : (lesson && material && (quiz ? libraryQuestions.length > 0 : Boolean(instructions?.trim())))),
  );

  const path = `/api/teacher/classes/${klass.id}`;

  useEffect(() => { onDirty(Boolean(draft.request_id)); }, [draft.request_id, onDirty]);

  useEffect(() => {
    if (!preset) return;
    const validIds = preset.student_ids.filter((id) => roster.some((s) => s.id === id));
    const targetLesson = preset.lesson_id && lessons.some((l) => l.id === preset.lesson_id)
      ? String(preset.lesson_id)
      : draft.lesson_id || String(lessons[0]?.id ?? "");
    const nextKind: AssignmentKind = preset.kind && isAssignmentKind(preset.kind) ? preset.kind : "practice";
    const next: Draft = {
      ...draft,
      source_mode: "library",
      title: preset.title || draft.title,
      lesson_id: targetLesson,
      accept_practice: false,
      kind: nextKind,
      student_ids: validIds.length ? validIds : null,
      question_ids: null,
      request_id: crypto.randomUUID(),
    };
    setDraft({ draft: next, failed: false });
    try { localStorage.setItem(key, JSON.stringify(next)); } catch { /* ignore */ }
  }, [preset?.token]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (isAuthored || !lesson) return;
    let active = true;
    setMaterial(null);
    setLoadFailed(false);
    api<Material>(`${path}/lessons/${lesson.id}/question-options`)
      .then((m) => { if (active) setMaterial(m); })
      .catch(() => { if (active) setLoadFailed(true); });
    return () => { active = false; };
  }, [path, lesson?.id, isAuthored, retry]);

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

  function pickLesson(nextId: string) {
    if (nextId === lesson_id) return;
    if ((draft.writing || draft.speaking || question_ids?.length)
      && !confirm(t("Đổi bài học sẽ đặt lại câu hỏi và đề riêng. Tiếp tục?"))) return;
    const picked = lessons.find((l) => String(l.id) === nextId);
    const autoKind: AssignmentKind = picked?.skill === "writing"
      ? "writing"
      : picked?.skill === "speaking"
        ? "speaking"
        : "practice";
    save({
      accept_practice: autoKind === "practice" && !picked?.is_unit_test,
      lesson_id: nextId,
      kind: autoKind,
      question_ids: null,
      writing: null,
      speaking: null,
    });
  }

  async function publish() {
    if (!canPreview || busy) return;
    setBusy(true);
    setError("");
    try {
      if (showAuthoredAudio && audioFile && staged.current?.file !== audioFile) {
        staged.current = { file: audioFile, key: await stageAssignmentAudio(`${path}/assignment-audio`, audioFile) };
      }
      const payload = isAuthored
        ? {
            title: draft.title.trim(),
            lesson_id: null,
            kind,
            policy: draft.policy,
            deadline: draft.deadline || null,
            max_attempts: Number(draft.max_attempts),
            request_id: draft.request_id,
            lesson_revision: null,
            student_ids: recipients.map((s) => s.id),
            authored_questions: authoredList.map(({ id, ...q }) => ({ ...q, skill: fixedSkill ?? q.skill })),
            reading: showAuthoredReading ? reading.trim() : null,
            audio_key: showAuthoredAudio && audioFile ? staged.current?.key : null,
            accept_practice: false,
            instructions: "",
          }
        : {
            title: draft.title.trim(),
            lesson_id: lesson!.id,
            kind,
            policy: draft.policy,
            deadline: draft.deadline || null,
            max_attempts: Number(draft.max_attempts),
            request_id: draft.request_id,
            lesson_revision: material!.revision,
            student_ids: recipients.map((s) => s.id),
            question_ids: quiz ? libraryQuestions.map((q) => q.id) : null,
            accept_practice: acceptPractice,
            instructions: quiz ? "" : instructions?.trim(),
          };

      const result = await api<{ id: number; credited?: number }>(`${path}/assignments`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      preview.current?.close();
      save(null);
      setAudioFile(null);
      staged.current = null;
      onPublished(
        result.id,
        t("Đã giao bài · {1}", summary)
        + (result.credited ? " · " + t("Đã công nhận {1} bài tự luyện", result.credited) : ""),
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Chưa xác nhận được kết quả. Thử gửi lại cùng bản nháp.");
    } finally { setBusy(false); }
  }

  const libraryMaterials = material && (
    <>
      {kind !== "listening" && material.reading && (
        <details className={styles.item}>
          <summary>{t("Đoạn đọc")}</summary>
          <p className={styles.text}>{material.reading}</p>
        </details>
      )}
      {kind !== "reading" && material.audio_url && (
        <audio ref={pauseOnExit} preload="none" aria-label={t("Bài nghe")} controls src={mediaUrl(material.audio_url)} style={{ width: "100%" }} />
      )}
    </>
  );

  const authoredMaterials = (
    <>
      {showAuthoredReading && reading.trim() && (
        <details className={styles.item}>
          <summary>{t("Đoạn đọc")}</summary>
          <p className={styles.text}>{reading}</p>
        </details>
      )}
      {showAuthoredAudio && audioPreview && (
        <audio ref={pauseOnExit} preload="none" aria-label={t("Bài nghe")} controls src={audioPreview} style={{ width: "100%" }} />
      )}
    </>
  );

  const criteria = writing
    ? t("Có thể nộp từ 20 từ. Chấm theo yêu cầu đề, ngữ pháp, từ vựng và liên kết câu.")
    : t("Gợi ý nói 45–60 giây. Chấm theo yêu cầu đề, phát âm, độ trôi chảy và từ vựng.");
  const policy = draft.policy === "best" ? t("Lấy điểm cao nhất") : t("Lấy điểm lượt cuối");

  return (
    <section className="card form">
      <div className={styles.row}>
        <h2>{t("Giao bài")}</h2>
        {draft.request_id && !failed && <small className="muted">{t("Đã lưu nháp trên máy này")}</small>}
      </div>
      {error && !preview.current?.open && <p role="alert" className="alert alert-error">{t(error)}</p>}
      {failed && <p role="alert">{t("Không thể đọc hoặc lưu nháp trên máy này.")}</p>}

      <form onSubmit={(e) => {
        e.preventDefault();
        if (canPreview) {
          e.currentTarget.querySelectorAll<HTMLMediaElement>("audio").forEach((el) => el.pause());
          preview.current?.showModal();
        }
      }}>
        <fieldset className={styles.group}>
          <legend>{t("1. Nội dung bài tập")} ({t("Khối")} {klass.grade})</legend>
          <div className={styles.grid}>
            <label>{t("Tên bài giao")}
              <input required maxLength={200} pattern=".*\S.*" placeholder={t("VD: Luyện tập Unit 1: L1")}
                value={draft.title} onChange={(e) => save({ title: e.target.value })} />
            </label>
            <label>{t("Loại")}
              <select value={kind} onChange={(e) => {
                if (!isAssignmentKind(e.target.value)) return;
                const nextKind = e.target.value;
                const nextIsQuiz = nextKind === "practice" || nextKind === "listening" || nextKind === "reading";
                save({
                  kind: nextKind,
                  source_mode: nextIsQuiz ? draft.source_mode : "library",
                });
              }}>
                {Object.entries(ASSIGNMENT_KIND_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>{t(label)}</option>
                ))}
              </select>
            </label>
          </div>

          {quiz && (
            <div className={styles.radioRow} role="radiogroup" aria-label={t("Nguồn bài tập")} style={{ marginTop: ".5rem" }}>
              <label className={styles.radioPill}>
                <input
                  type="radio"
                  name="assignment-source"
                  checked={draft.source_mode === "library"}
                  onChange={() => save({ source_mode: "library" })}
                />
                {t("Từ thư viện Unit")}
              </label>
              <label className={styles.radioPill}>
                <input
                  type="radio"
                  name="assignment-source"
                  checked={draft.source_mode === "authored"}
                  onChange={() => save({ source_mode: "authored", accept_practice: false })}
                />
                {t("Tự soạn bài tập")}
              </label>
            </div>
          )}

          {isAuthored ? (
            <div style={{ marginTop: ".5rem" }}>
              <AuthoredQuestions
                questions={authoredList}
                showSkill={!fixedSkill}
                onChange={(next) => save({ questions: next })}
              />
              {hasListeningQuestions && <p className="muted">{t("Chọn loại Nghe cho các câu hỏi cần file nghe.")}</p>}
              {hasReadingQuestions && <p className="muted">{t("Chọn loại Đọc cho các câu hỏi cần đoạn văn.")}</p>}
              {fixedSkill && (
                <fieldset className={styles.group}>
                  <legend>{t("Học liệu đính kèm")}</legend>
                  {showAuthoredReading && (
                    <label>{t("Đoạn đọc")}
                      <textarea rows={4} maxLength={12000} value={reading}
                        onChange={(event) => save({ reading: event.target.value })} />
                    </label>
                  )}
                  {needsReading && <p className="muted">{t("Hãy nhập đoạn đọc cho câu hỏi đọc hiểu.")}</p>}
                  {showAuthoredAudio && (
                    <>
                      <label>{t("File nghe (.mp3, .m4a, .wav, .ogg · tối đa 10 MB)")}
                        <input
                          key={audioFile?.name ?? ""}
                          type="file"
                          accept=".mp3,.m4a,.wav,.ogg"
                          onChange={(event) => {
                            const file = event.target.files?.[0] ?? null;
                            setError("");
                            if (file && (!/\.(mp3|m4a|wav|ogg)$/i.test(file.name) || file.size === 0 || file.size > 10 * 1024 * 1024)) {
                              event.target.value = "";
                              setError(t("Định dạng hoặc dung lượng tệp không hợp lệ"));
                              return;
                            }
                            setAudioFile(file);
                            save({});
                          }}
                        />
                      </label>
                      {audioFile && (
                        <>
                          <div className={styles.row}>
                            <span>{audioFile.name}</span>
                            <button type="button" className="link" onClick={() => { setAudioFile(null); save({}); }}>
                              {t("Bỏ file nghe")}
                            </button>
                          </div>
                          <small>{t("Tệp âm thanh cần chọn lại nếu tải lại trang.")}</small>
                        </>
                      )}
                      {audioPreview && (
                        <audio ref={pauseOnExit} preload="none" controls src={audioPreview} aria-label={t("Bài nghe")} style={{ width: "100%" }} />
                      )}
                      {needsAudio && <p className="muted">{t("Hãy tải file nghe cho câu hỏi nghe.")}</p>}
                    </>
                  )}
                </fieldset>
              )}
            </div>
          ) : (
            <>
              {uniqueUnits.length > 0 && (
                <div className={styles.grid} style={{ marginTop: ".45rem" }}>
                  <label>{t("Lọc theo Unit")}
                    <select value={unitFilter} onChange={(e) => setUnitFilter(e.target.value)}>
                      <option value="all">{t("Tất cả Unit khối")} {klass.grade}</option>
                      {uniqueUnits.map((u) => <option key={u.code} value={u.code}>{u.code}: {u.title}</option>)}
                    </select>
                  </label>
                  <label>{t("Lọc theo kỹ năng")}
                    <select value={skillFilter} onChange={(e) => setSkillFilter(e.target.value)}>
                      <option value="all">{t("Tất cả kỹ năng")}</option>
                      <option value="vocab">{t("Từ vựng")}</option>
                      <option value="phonetics">{t("Phát âm / Ngữ âm")}</option>
                      <option value="grammar">{t("Ngữ pháp")}</option>
                      <option value="listening">{t("Nghe")}</option>
                      <option value="reading">{t("Đọc hiểu")}</option>
                      <option value="writing">{t("Viết")}</option>
                      <option value="speaking">{t("Nói")}</option>
                      <option value="unit_test">{t("Kiểm tra cuối Unit")}</option>
                    </select>
                  </label>
                  <label>{t("Tìm hoạt động")}
                    <input type="search" value={activitySearch} onChange={(e) => setActivitySearch(e.target.value)}
                      placeholder={t("VD: Leisure, Phonetics, Test…")} />
                  </label>
                </div>
              )}

              <label>{t("Bài học (đã duyệt)")}
                <select required value={lesson?.id ?? ""} onChange={(e) => pickLesson(e.target.value)}>
                  <option value="" disabled>{t("Chọn bài học")}</option>
                  {filteredLessons.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.code}: {l.title} ({l.question_count ?? 0} {t("câu")} · {l.duration_min ?? 10} {t("phút")})
                    </option>
                  ))}
                  {lesson && !filteredLessons.some((l) => l.id === lesson.id) && (
                    <option value={lesson.id}>{lesson.code}: {lesson.title}</option>
                  )}
                </select>
              </label>

              {lesson && (
                <p className="muted" style={{ margin: ".35rem 0", fontSize: ".88rem" }}>
                  <strong>{lesson.title}</strong><br />
                  {lesson.is_unit_test ? t("Kiểm tra cuối Unit") : t(skillLabels[lesson.skill ?? ""] ?? lesson.skill ?? "")}
                  {" · "}{lesson.duration_min ?? 10} {t("phút")}
                  {" · "}{lesson.question_count ?? 0} {t("câu hỏi")}
                  {lesson.has_audio ? ` · ${t("Có tệp âm thanh")}` : ""}
                </p>
              )}

              {loadFailed ? (
                <p role="alert">
                  {t("Không tải được học liệu.")}{" "}
                  <button type="button" className="link" onClick={() => { setLoadFailed(false); setRetry((r) => r + 1); }}>
                    {t("Thử lại")}
                  </button>
                </p>
              ) : lesson && !material && <p role="status">{t("Đang tải…")}</p>}

              {quiz ? (
                <div style={{ marginTop: ".5rem" }}>
                  <label className={styles.check}>
                    <input type="checkbox" checked={question_ids !== null}
                      onChange={(e) => save({ question_ids: e.target.checked ? [] : null })} />
                    {t("Chọn từng câu thay vì toàn bộ bài học")}
                  </label>
                  {libraryMaterials}
                  {material && (!material.items.length ? <p>{t("Bài học chưa có câu hỏi.")}</p> : (
                    <details key={String(!!question_ids)} open={!!question_ids} style={{ marginTop: ".4rem" }}>
                      <summary>
                        {t("Xem câu hỏi và đáp án (chỉ giáo viên thấy)")} · <b>{libraryQuestions.length}/{material.items.length}</b>
                      </summary>
                      {material.items.map((q, i) => (
                        <div key={q.id} className={styles.item}>
                          <label className={styles.check}>
                            <input type="checkbox" disabled={!question_ids}
                              checked={!question_ids || question_ids.includes(q.id)}
                              onChange={() => save({ question_ids: toggle(question_ids ?? [], q.id) })} />
                            <span>{i + 1}. {renderUnderlined(q.prompt)}</span>
                          </label>
                          <details>
                            <summary>{t(skillLabels[q.skill] ?? q.skill)} · {q.qtype ?? "mcq"} · {t("Đáp án và giải thích")}</summary>
                            {q.options.length > 0 && (
                              <ol type="A">{q.options.map((o, index) => <li key={index}>{renderUnderlined(o)}</li>)}</ol>
                            )}
                            <strong>{t("Đáp án đúng:")} {q.correct_key}</strong> {q.explanation}
                          </details>
                        </div>
                      ))}
                    </details>
                  ))}
                </div>
              ) : (
                <div style={{ marginTop: ".5rem" }}>
                  <label>{t("Đề bài dành cho học sinh")}
                    <textarea rows={4} required disabled={!material} value={instructions ?? ""}
                      onChange={(e) => save(writing ? { writing: e.target.value } : { speaking: e.target.value })} />
                  </label>
                  <small className="muted">{criteria}</small>
                </div>
              )}
            </>
          )}
        </fieldset>

        <fieldset className={styles.group}>
          <legend>{t("2. Người nhận")} ({recipients.length}/{roster.length})</legend>
          {!roster.length ? (
            <>
              <p>{t("Lớp trống. Thêm học sinh để giao bản nháp này.")}</p>
              <button type="button" className="link" onClick={onRoster}>{t("Thêm học sinh")}</button>
            </>
          ) : (
            <>
              <div className={styles.radioRow}>
                <label className={styles.radioPill}>
                  <input type="radio" name="recipient-scope" checked={!student_ids}
                    onChange={() => save({ student_ids: null })} />
                  {t("Cả lớp")} ({roster.length})
                </label>
                <label className={styles.radioPill}>
                  <input type="radio" name="recipient-scope" checked={Boolean(student_ids)}
                    onChange={() => save({ student_ids: student_ids ?? [] })} />
                  {t("Chọn nhóm / học sinh")}
                </label>
              </div>

              {student_ids && (
                <>
                  <input
                    type="search"
                    value={rosterSearch}
                    onChange={(e) => setRosterSearch(e.target.value)}
                    placeholder={t("Tìm học sinh theo tên hoặc email…")}
                    aria-label={t("Tìm học sinh")}
                  />
                  {recipients.length > 0 && (
                    <div className={styles.chips}>
                      {recipients.map((s) => (
                        <button key={s.id} type="button" className={styles.chip} aria-pressed="true"
                          onClick={() => save({ student_ids: toggle(student_ids, s.id) })}>
                          {s.name} ×
                        </button>
                      ))}
                    </div>
                  )}
                  <div className={styles.rosterPick}>
                    {visibleRoster.length === 0 ? (
                      <p className="muted" style={{ margin: ".3rem 0" }}>{t("Không tìm thấy học sinh phù hợp.")}</p>
                    ) : visibleRoster.map((s) => (
                      <label className={styles.check} key={s.id}>
                        <input type="checkbox" checked={student_ids.includes(s.id)}
                          onChange={() => save({ student_ids: toggle(student_ids, s.id) })} />
                        <span>{s.name}<br /><small className="muted">{s.email}</small></span>
                      </label>
                    ))}
                  </div>
                </>
              )}
            </>
          )}
        </fieldset>

        <fieldset className={styles.group}>
          <legend>{t("3. Hạn nộp & quy định")}</legend>
          <label>{t("Hạn nộp (giờ Việt Nam)")}
            <input type="datetime-local" value={draft.deadline} onChange={(e) => save({ deadline: e.target.value })} />
          </label>
          {eligibleCredit && (
            <label className={styles.check}>
              <input type="checkbox" checked={acceptPractice}
                onChange={(e) => save({ accept_practice: e.target.checked })} />
              <span>
                {t("Công nhận tự luyện từ 8/10")}<br />
                <small>
                  {t("Chỉ xét đề trùng khớp đã làm trước khi giao. Tính là lượt đầu tiên, học sinh không cần làm lại.")}
                  {qualifiedCount > 0 ? ` ${t("Hiện có {1}/{2} học sinh đã đạt từ 8/10 ở tự luyện.", qualifiedCount, recipients.length)}` : ""}
                </small>
              </span>
            </label>
          )}
          <details style={{ marginTop: ".5rem" }}>
            <summary style={{ cursor: "pointer", fontWeight: 600 }}>
              {t("Quy định làm bài:")} {t("{1} lượt", draft.max_attempts)} · {policy}
              {quiz ? ` · ${t("Xem lại bài khi hết lượt")}` : ""} ({t("Tuỳ chỉnh")})
            </summary>
            <div className={styles.grid} style={{ marginTop: ".5rem" }}>
              <label>{t("Số lần làm tối đa")}
                <input required type="number" min={1} max={10} value={draft.max_attempts}
                  onChange={(e) => save({ max_attempts: e.target.value })} />
              </label>
              <label>{t("Điểm chính thức")}
                <select value={draft.policy} onChange={(e) => save({ policy: e.target.value })}>
                  <option value="best">{t("Lấy điểm cao nhất")}</option>
                  <option value="latest">{t("Lấy điểm lượt cuối")}</option>
                </select>
              </label>
            </div>
          </details>
        </fieldset>

        {stale && <p role="alert">{t("Danh sách lớp hoặc câu hỏi đã thay đổi. Vui lòng chọn lại.")}</p>}
        <div className={styles.row} style={{ marginTop: ".75rem" }}>
          <strong>{summary}</strong>
          <button type="submit" disabled={!canPreview}>{t("Xem trước")}</button>
        </div>
      </form>

      <dialog className={styles.modal} ref={preview} aria-labelledby="preview-title"
        onCancel={(e) => { if (busy) e.preventDefault(); }}
        onClose={(e) => { e.currentTarget.querySelectorAll<HTMLMediaElement>("audio").forEach((el) => el.pause()); setError(""); }}>
        <div className={styles.modalHead}>
          <h2 id="preview-title">{draft.title}</h2>
          <button type="button" className="link" disabled={busy} aria-label={t("Đóng")}
            onClick={() => preview.current?.close()}>✕</button>
        </div>
        <div className={styles.modalBody}>
          <div className={styles.note}>
            <strong>{summary}</strong>
            <details style={{ marginTop: ".35rem" }}>
              <summary>{t("Người nhận")} ({recipients.length})</summary>
              {recipients.map((s) => <div key={s.id}>{s.name} · {s.email}</div>)}
            </details>
          </div>
          <p style={{ marginTop: ".75rem" }}>
            {draft.deadline ? `${t("Hạn nộp (giờ Việt Nam)")}: ${draft.deadline.replace("T", " ")}` : t("Không có hạn nộp")}
            {acceptPractice && (
              <>
                <br />
                <strong>
                  {t("Công nhận tự luyện từ 8/10")}
                  {qualifiedCount > 0 ? ` (${qualifiedCount}/${recipients.length})` : ""}
                </strong>
              </>
            )}
            <br />
            {t("{1} lượt", draft.max_attempts)} · {policy}
            {quiz && ` · ${t("Xem lại bài khi hết lượt")}`}
          </p>
          <h3>{t("Học sinh sẽ thấy")}</h3>
          {isAuthored ? (
            <>
              {authoredMaterials}
              {authoredList.map((q, i) => (
                <div key={q.id} className={styles.item}>
                  <strong>{i + 1}. {q.prompt}</strong>
                  <ol type="A">{q.options.map((o, index) => <li key={index}>{o}</li>)}</ol>
                </div>
              ))}
            </>
          ) : quiz ? (
            <>
              {libraryMaterials}
              {libraryQuestions.map((q, i) => (
                <div key={q.id} className={styles.item}>
                  <strong>{i + 1}. {renderUnderlined(q.prompt)}</strong>
                  {q.options.length > 0
                    ? <ol type="A">{q.options.map((o, index) => <li key={index}>{renderUnderlined(o)}</li>)}</ol>
                    : <p className="muted" style={{ margin: ".25rem 0 0" }}>
                        {q.qtype === "fill_blank" ? t("Dạng điền từ vào chỗ trống") : t("Dạng nối từ với nghĩa")}
                      </p>}
                </div>
              ))}
            </>
          ) : (
            <><p className={styles.text}>{instructions}</p><small className="muted">{criteria}</small></>
          )}
          {error && <p role="alert" className="alert alert-error">{t(error)}</p>}
        </div>
        <div className={styles.modalFoot}>
          <button type="button" disabled={busy} className="btn ghost sm" onClick={() => preview.current?.close()}>
            {t("Sửa bản nháp")}
          </button>
          <button type="button" disabled={busy || !canPreview} className="btn" onClick={publish}>
            {busy ? t("Đang gửi…") : student_ids ? t("Giao cho nhóm đã chọn") : t("Giao bài cho lớp")}
          </button>
        </div>
      </dialog>
    </section>
  );
}
