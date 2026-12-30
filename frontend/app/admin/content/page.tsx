"use client";

import { useLanguage } from "@/lib/language";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";

type LessonNode = {
  id: number;
  unit_id?: number;
  code: string;
  title: string;
  skill: string;
  order_no: number;
  duration_min?: number;
  review_status?: string;
  is_unit_test?: boolean;
  question_count?: number;
  audio_url?: string | null;
  transcript?: string | null;
  content?: Record<string, unknown> | string;
};

type UnitNode = {
  id: number;
  grade: number;
  code: string;
  title: string;
  order_no: number;
  lessons: LessonNode[];
};

type QuestionRow = {
  id: number;
  lesson_id: number;
  order_no: number;
  skill: string;
  prompt: string;
  options: string[];
  correct_key: string;
  explanation: string;
};

const SKILLS = ["vocab", "phonetics", "grammar", "reading", "listening", "writing", "speaking", "mixed"] as const;
const SKILL_LABEL: Record<string, string> = {
  vocab: "Từ vựng",
  phonetics: "Phát âm / Ngữ âm",
  grammar: "Ngữ pháp",
  reading: "Đọc hiểu",
  listening: "Nghe",
  writing: "Viết",
  speaking: "Nói",
  mixed: "Kiểm tra tổng hợp",
};

export default function AdminContentPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [units, setUnits] = useState<UnitNode[] | null>(null);
  const [selectedUnitId, setSelectedUnitId] = useState<number | null>(null);
  const [selectedLessonId, setSelectedLessonId] = useState<number | null>(null);
  const [lessonDetail, setLessonDetail] = useState<LessonNode | null>(null);
  const [questions, setQuestions] = useState<QuestionRow[]>([]);

  const [error, setError] = useState("");
  const [flash, setFlash] = useState("");
  const [busy, setBusy] = useState(false);

  // Unit forms
  const [newUnit, setNewUnit] = useState({ grade: 8, code: "", title: "", order_no: 1 });
  const [editUnit, setEditUnit] = useState<{ id: number; grade: number; code: string; title: string; order_no: number } | null>(null);

  // Lesson forms
  const [newLesson, setNewLesson] = useState({
    code: "", title: "", skill: "vocab", order_no: 1, audio_url: "", transcript: "", contentText: "{}",
  });
  const [editLesson, setEditLesson] = useState({
    title: "", skill: "vocab", order_no: 1, duration_min: 10, review_status: "approved",
    audio_url: "", transcript: "", contentText: "{}",
  });

  // Question forms
  const [newQ, setNewQ] = useState({
    skill: "vocab", prompt: "", a: "", b: "", c: "", d: "", correct_key: "A", explanation: "",
  });
  const [editingQ, setEditingQ] = useState<{
    id: number; skill: string; prompt: string; a: string; b: string; c: string; d: string;
    correct_key: string; explanation: string;
  } | null>(null);

  const loadUnits = useCallback(() => {
    api<{ items: UnitNode[] } | UnitNode[]>("/api/admin/units")
      .then((d) => {
        const list = Array.isArray(d) ? d : d.items;
        setUnits(list);
        setSelectedUnitId((cur) => (cur && list.some((u) => u.id === cur)) ? cur : (list[0]?.id ?? null));
      })
      .catch((err) => {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Không tải được danh sách nội dung");
      });
  }, [router]);

  const loadLesson = useCallback((lessonId: number) => {
    Promise.all([
      api<LessonNode>(`/api/admin/lessons/${lessonId}`),
      api<{ items: QuestionRow[] } | QuestionRow[]>(`/api/admin/lessons/${lessonId}/questions`),
    ])
      .then(([l, qRes]) => {
        setLessonDetail(l);
        const contentStr = typeof l.content === "string"
          ? l.content
          : JSON.stringify(l.content ?? {}, null, 2);
        setEditLesson({
          title: l.title,
          skill: l.skill,
          order_no: l.order_no,
          duration_min: l.duration_min ?? 10,
          review_status: l.review_status ?? "approved",
          audio_url: l.audio_url ?? "",
          transcript: l.transcript ?? "",
          contentText: contentStr,
        });
        setQuestions(Array.isArray(qRes) ? qRes : qRes.items);
        setEditingQ(null);
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : "Không tải được chi tiết bài học");
      });
  }, []);

  useEffect(() => { loadUnits(); }, [loadUnits]);

  useEffect(() => {
    if (selectedLessonId) loadLesson(selectedLessonId);
    else {
      setLessonDetail(null);
      setQuestions([]);
    }
  }, [selectedLessonId, loadLesson]);

  const currentUnit = units?.find((u) => u.id === selectedUnitId) ?? null;

  function parseJsonOrThrow(raw: string): Record<string, unknown> {
    const trimmed = raw.trim();
    if (!trimmed) return {};
    return JSON.parse(trimmed) as Record<string, unknown>;
  }

  async function createUnit(e: React.FormEvent) {
    e.preventDefault();
    setError(""); setFlash(""); setBusy(true);
    try {
      await api("/api/admin/units", { method: "POST", body: JSON.stringify(newUnit) });
      setNewUnit({ grade: 8, code: "", title: "", order_no: (units?.length ?? 0) + 1 });
      setFlash("Đã tạo Unit mới.");
      loadUnits();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Tạo Unit thất bại");
    } finally {
      setBusy(false);
    }
  }

  async function saveUnit(e: React.FormEvent) {
    e.preventDefault();
    if (!editUnit) return;
    setError(""); setFlash(""); setBusy(true);
    try {
      await api(`/api/admin/units/${editUnit.id}`, {
        method: "PUT",
        body: JSON.stringify({
          grade: editUnit.grade,
          code: editUnit.code,
          title: editUnit.title,
          order_no: editUnit.order_no,
        }),
      });
      setEditUnit(null);
      setFlash("Đã cập nhật Unit.");
      loadUnits();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Cập nhật Unit thất bại");
    } finally {
      setBusy(false);
    }
  }

  async function deleteUnit(unitId: number) {
    if (!window.confirm(t("Xoá Unit này? Nếu còn bài học đang được giao/làm bài, hệ thống sẽ từ chối (409)."))) return;
    setError(""); setFlash(""); setBusy(true);
    try {
      await api(`/api/admin/units/${unitId}`, { method: "DELETE" });
      if (selectedUnitId === unitId) setSelectedUnitId(null);
      setSelectedLessonId(null);
      setFlash("Đã xoá Unit.");
      loadUnits();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xoá Unit thất bại");
    } finally {
      setBusy(false);
    }
  }

  async function createLesson(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedUnitId) return;
    let contentObj: Record<string, unknown>;
    try {
      contentObj = parseJsonOrThrow(newLesson.contentText);
    } catch {
      setError("JSON nội dung bài học không hợp lệ.");
      return;
    }
    setError(""); setFlash(""); setBusy(true);
    try {
      const created = await api<{ lesson?: { id?: number } }>("/api/admin/lessons", {
        method: "POST",
        body: JSON.stringify({
          unit_id: selectedUnitId,
          code: newLesson.code,
          title: newLesson.title,
          skill: newLesson.skill,
          order_no: newLesson.order_no,
          audio_url: newLesson.audio_url || null,
          transcript: newLesson.transcript || null,
          content: contentObj,
        }),
      });
      setNewLesson({ code: "", title: "", skill: "vocab", order_no: 1, audio_url: "", transcript: "", contentText: "{}" });
      setFlash("Đã thêm bài học mới.");
      loadUnits();
      if (created.lesson?.id) setSelectedLessonId(created.lesson.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Tạo bài học thất bại");
    } finally {
      setBusy(false);
    }
  }

  async function saveLesson(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedLessonId) return;
    let contentObj: Record<string, unknown>;
    try {
      contentObj = parseJsonOrThrow(editLesson.contentText);
    } catch {
      setError("JSON nội dung bài học không hợp lệ.");
      return;
    }
    setError(""); setFlash(""); setBusy(true);
    try {
      await api(`/api/admin/lessons/${selectedLessonId}`, {
        method: "PUT",
        body: JSON.stringify({
          title: editLesson.title,
          skill: editLesson.skill,
          order_no: editLesson.order_no,
          duration_min: editLesson.duration_min,
          review_status: editLesson.review_status,
          audio_url: editLesson.audio_url || null,
          transcript: editLesson.transcript || null,
          content: contentObj,
        }),
      });
      setFlash("Đã cập nhật bài học.");
      loadUnits();
      loadLesson(selectedLessonId);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Cập nhật bài học thất bại");
    } finally {
      setBusy(false);
    }
  }

  async function deleteLesson(lessonId: number) {
    if (!window.confirm(t("Xoá bài học này?"))) return;
    setError(""); setFlash(""); setBusy(true);
    try {
      await api(`/api/admin/lessons/${lessonId}`, { method: "DELETE" });
      if (selectedLessonId === lessonId) setSelectedLessonId(null);
      setFlash("Đã xoá bài học.");
      loadUnits();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xoá bài học thất bại");
    } finally {
      setBusy(false);
    }
  }

  async function createQuestion(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedLessonId) return;
    setError(""); setFlash(""); setBusy(true);
    try {
      await api(`/api/admin/lessons/${selectedLessonId}/questions`, {
        method: "POST",
        body: JSON.stringify({
          skill: newQ.skill,
          prompt: newQ.prompt,
          options: [newQ.a, newQ.b, newQ.c, newQ.d],
          correct_key: newQ.correct_key,
          explanation: newQ.explanation,
        }),
      });
      setNewQ({ skill: newQ.skill, prompt: "", a: "", b: "", c: "", d: "", correct_key: "A", explanation: "" });
      setFlash("Đã thêm câu hỏi.");
      loadLesson(selectedLessonId);
      loadUnits();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Thêm câu hỏi thất bại");
    } finally {
      setBusy(false);
    }
  }

  async function saveQuestion(e: React.FormEvent) {
    e.preventDefault();
    if (!editingQ || !selectedLessonId) return;
    setError(""); setFlash(""); setBusy(true);
    try {
      await api(`/api/admin/questions/${editingQ.id}`, {
        method: "PUT",
        body: JSON.stringify({
          skill: editingQ.skill,
          prompt: editingQ.prompt,
          options: [editingQ.a, editingQ.b, editingQ.c, editingQ.d],
          correct_key: editingQ.correct_key,
          explanation: editingQ.explanation,
        }),
      });
      setEditingQ(null);
      setFlash("Đã cập nhật câu hỏi.");
      loadLesson(selectedLessonId);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Cập nhật câu hỏi thất bại");
    } finally {
      setBusy(false);
    }
  }

  async function deleteQuestion(questionId: number) {
    if (!selectedLessonId) return;
    if (!window.confirm(t("Xoá câu hỏi này?"))) return;
    setError(""); setFlash(""); setBusy(true);
    try {
      await api(`/api/admin/questions/${questionId}`, { method: "DELETE" });
      setFlash("Đã xoá câu hỏi.");
      loadLesson(selectedLessonId);
      loadUnits();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xoá câu hỏi thất bại");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h1>{t("Quản trị nội dung")}</h1>
      <p className="muted">{t("Quản lý Unit, Bài học và Câu hỏi. Các mục đã có dữ liệu làm bài sẽ được bảo vệ (409 Conflict).")}</p>
      {flash && <div className="alert alert-ok">{t(flash)}</div>}
      {error && <div className="alert alert-error">{t(error)}</div>}

      <div className="video-admin-body">
        <aside className="video-list" aria-label={t("Danh sách Unit và Bài học")}>
          <div style={{ padding: ".75rem", borderBottom: "1px solid var(--line-2)" }}>
            <strong>Units ({units?.length ?? 0})</strong>
          </div>
          <ul className="video-items">
            {units?.map((u) => (
              <li key={u.id} style={{ marginBottom: ".4rem" }}>
                <div className="row-between" style={{ padding: ".25rem .4rem" }}>
                  <button
                    type="button"
                    className={`video-item${u.id === selectedUnitId ? " active" : ""}`}
                    onClick={() => {
                      setSelectedUnitId(u.id);
                      if (u.lessons[0]) setSelectedLessonId(u.lessons[0].id);
                      else setSelectedLessonId(null);
                    }}
                  >
                    <span className="video-item-text">
                      <b>[{u.code}] {u.title}</b>
                      <em>{t("Khối") + " "}{u.grade} · {u.lessons.length}{" " + t("bài")}</em>
                    </span>
                  </button>
                </div>
                {u.id === selectedUnitId && (
                  <ul style={{ listStyle: "none", paddingLeft: ".9rem", margin: ".2rem 0 .4rem" }}>
                    {u.lessons.map((l) => (
                      <li key={l.id}>
                        <button
                          type="button"
                          className={`video-item${l.id === selectedLessonId ? " active" : ""}`}
                          onClick={() => setSelectedLessonId(l.id)}
                        >
                          <span className="video-item-text">
                            <span>{l.code}: {l.title}</span>
                            <em>{t(SKILL_LABEL[l.skill] ?? l.skill)} · {l.question_count ?? 0}{" " + t("câu")}</em>
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        </aside>

        <main className="video-detail">
          {currentUnit && (
            <div className="card">
              <div className="row-between">
                <h2>{t("Unit đang chọn: [")}{currentUnit.code}] {currentUnit.title}</h2>
                <span style={{ display: "flex", gap: ".5rem" }}>
                  <button
                    type="button"
                    className="link"
                    onClick={() => setEditUnit({
                      id: currentUnit.id,
                      grade: currentUnit.grade,
                      code: currentUnit.code,
                      title: currentUnit.title,
                      order_no: currentUnit.order_no,
                    })}
                  >{t("Sửa Unit")}</button>
                  <button type="button" className="link" onClick={() => deleteUnit(currentUnit.id)} disabled={busy}>{t("Xoá Unit")}</button>
                </span>
              </div>
              {editUnit && editUnit.id === currentUnit.id && (
                <form className="form" onSubmit={saveUnit} style={{ marginTop: ".6rem" }}>
                  <label>{t("Khối")}<select value={editUnit.grade} onChange={(e) => setEditUnit({ ...editUnit, grade: Number(e.target.value) })}>
                      <option value={8}>8</option>
                      <option value={10}>10</option>
                    </select>
                  </label>
                  <label>{t("Mã Unit") + " "}<input value={editUnit.code} onChange={(e) => setEditUnit({ ...editUnit, code: e.target.value })} required /></label>
                  <label>{t("Tên Unit") + " "}<input value={editUnit.title} onChange={(e) => setEditUnit({ ...editUnit, title: e.target.value })} required /></label>
                  <label>{t("Thứ tự") + " "}<input type="number" value={editUnit.order_no} onChange={(e) => setEditUnit({ ...editUnit, order_no: Number(e.target.value) })} /></label>
                  <button type="submit" disabled={busy}>{t("Lưu Unit")}</button>{" "}
                  <button type="button" className="link" onClick={() => setEditUnit(null)}>{t("Huỷ")}</button>
                </form>
              )}
            </div>
          )}

          {lessonDetail ? (
            <>
              <div className="card form">
                <div className="row-between">
                  <h2>{t("Bài học:") + " "}{lessonDetail.code}: {lessonDetail.title}</h2>
                  <button type="button" className="link" onClick={() => deleteLesson(lessonDetail.id)} disabled={busy}>{t("Xoá bài học")}</button>
                </div>
                <form onSubmit={saveLesson}>
                  <label>{t("Tiêu đề")}<input value={editLesson.title} onChange={(e) => setEditLesson({ ...editLesson, title: e.target.value })} required />
                  </label>
                  <label>{t("Kỹ năng")}<select value={editLesson.skill} onChange={(e) => setEditLesson({ ...editLesson, skill: e.target.value })}>
                      {SKILLS.map((s) => <option key={s} value={s}>{t(SKILL_LABEL[s] ?? s)}</option>)}
                    </select>
                  </label>
                  <label>{t("Thứ tự")}<input type="number" value={editLesson.order_no} onChange={(e) => setEditLesson({ ...editLesson, order_no: Number(e.target.value) })} />
                  </label>
                  <label>{t("Thời lượng dự kiến (phút)")}<input type="number" min={1} max={180} value={editLesson.duration_min} onChange={(e) => setEditLesson({ ...editLesson, duration_min: Number(e.target.value) })} />
                  </label>
                  <label>{t("Trạng thái duyệt học liệu")}<select value={editLesson.review_status} onChange={(e) => setEditLesson({ ...editLesson, review_status: e.target.value })}>
                      <option value="approved">{t("Đã duyệt (cho phép giao bài)")}</option>
                      <option value="draft">{t("Bản nháp (ẩn khỏi màn Giao bài)")}</option>
                    </select>
                  </label>
                  <label>Audio URL
                    <input value={editLesson.audio_url} onChange={(e) => setEditLesson({ ...editLesson, audio_url: e.target.value })}
                           placeholder="/static/audio/g8-u1-track01.mp3" />
                  </label>
                  <label>Transcript
                    <textarea rows={3} value={editLesson.transcript} onChange={(e) => setEditLesson({ ...editLesson, transcript: e.target.value })} />
                  </label>
                  <label>{t("Nội dung (JSON)")}<textarea rows={6} value={editLesson.contentText} onChange={(e) => setEditLesson({ ...editLesson, contentText: e.target.value })} />
                  </label>
                  <button type="submit" disabled={busy}>{t("Lưu thay đổi bài học")}</button>
                </form>
              </div>

              <div className="card">
                <h2>{t("Câu hỏi của bài (")}{questions.length})</h2>
                {questions.length === 0 ? (
                  <p className="muted">{t("Chưa có câu hỏi nào.")}</p>
                ) : (
                  <ul className="lesson-list">
                    {questions.map((q) => (
                      <li key={q.id} style={{ display: "block", padding: ".75rem 0" }}>
                        {editingQ?.id === q.id ? (
                          <form className="form" onSubmit={saveQuestion}>
                            <label>{t("Kỹ năng")}<select value={editingQ.skill} onChange={(e) => setEditingQ({ ...editingQ, skill: e.target.value })}>
                                {SKILLS.map((s) => <option key={s} value={s}>{t(SKILL_LABEL[s] ?? s)}</option>)}
                              </select>
                            </label>
                            <label>{t("Câu hỏi") + " "}<textarea rows={2} value={editingQ.prompt} onChange={(e) => setEditingQ({ ...editingQ, prompt: e.target.value })} required /></label>
                            <label>A <input value={editingQ.a} onChange={(e) => setEditingQ({ ...editingQ, a: e.target.value })} required /></label>
                            <label>B <input value={editingQ.b} onChange={(e) => setEditingQ({ ...editingQ, b: e.target.value })} required /></label>
                            <label>C <input value={editingQ.c} onChange={(e) => setEditingQ({ ...editingQ, c: e.target.value })} required /></label>
                            <label>D <input value={editingQ.d} onChange={(e) => setEditingQ({ ...editingQ, d: e.target.value })} required /></label>
                            <label>{t("Đáp án đúng")}<select value={editingQ.correct_key} onChange={(e) => setEditingQ({ ...editingQ, correct_key: e.target.value })}>
                                {["A", "B", "C", "D"].map((k) => <option key={k} value={k}>{k}</option>)}
                              </select>
                            </label>
                            <label>{t("Giải thích") + " "}<input value={editingQ.explanation} onChange={(e) => setEditingQ({ ...editingQ, explanation: e.target.value })} /></label>
                            <button type="submit" disabled={busy}>{t("Lưu câu hỏi")}</button>{" "}
                            <button type="button" className="link" onClick={() => setEditingQ(null)}>{t("Huỷ")}</button>
                          </form>
                        ) : (
                          <>
                            <div className="row-between">
                              <div>
                                <b>#{q.order_no}</b> <span className="skill">{t(SKILL_LABEL[q.skill] ?? q.skill)}</span>{" "}
                                {q.prompt}
                              </div>
                              <span style={{ display: "flex", gap: ".5rem" }}>
                                <button
                                  type="button"
                                  className="link"
                                  onClick={() => setEditingQ({
                                    id: q.id,
                                    skill: q.skill,
                                    prompt: q.prompt,
                                    a: q.options[0] ?? "",
                                    b: q.options[1] ?? "",
                                    c: q.options[2] ?? "",
                                    d: q.options[3] ?? "",
                                    correct_key: q.correct_key,
                                    explanation: q.explanation ?? "",
                                  })}
                                >{t("Sửa")}</button>
                                <button type="button" className="link" onClick={() => deleteQuestion(q.id)} disabled={busy}>{t("Xoá")}</button>
                              </span>
                            </div>
                            <p className="muted" style={{ margin: ".25rem 0 0" }}>
                              {q.options.map((o, i) => `${"ABCD"[i]}. ${o}`).join(" · ")}{" " + t("· Đáp án:") + " "}<b className="done">{q.correct_key}</b>
                            </p>
                          </>
                        )}
                      </li>
                    ))}
                  </ul>
                )}

                <form className="form" onSubmit={createQuestion} style={{ marginTop: "1rem", borderTop: "1px dashed var(--line)", paddingTop: "1rem" }}>
                  <h3>{t("Thêm câu hỏi mới")}</h3>
                  <label>{t("Kỹ năng")}<select value={newQ.skill} onChange={(e) => setNewQ({ ...newQ, skill: e.target.value })}>
                      {SKILLS.map((s) => <option key={s} value={s}>{t(SKILL_LABEL[s] ?? s)}</option>)}
                    </select>
                  </label>
                  <label>{t("Nội dung câu hỏi") + " "}<textarea rows={2} value={newQ.prompt} onChange={(e) => setNewQ({ ...newQ, prompt: e.target.value })} required /></label>
                  <label>{t("Lựa chọn A") + " "}<input value={newQ.a} onChange={(e) => setNewQ({ ...newQ, a: e.target.value })} required /></label>
                  <label>{t("Lựa chọn B") + " "}<input value={newQ.b} onChange={(e) => setNewQ({ ...newQ, b: e.target.value })} required /></label>
                  <label>{t("Lựa chọn C") + " "}<input value={newQ.c} onChange={(e) => setNewQ({ ...newQ, c: e.target.value })} required /></label>
                  <label>{t("Lựa chọn D") + " "}<input value={newQ.d} onChange={(e) => setNewQ({ ...newQ, d: e.target.value })} required /></label>
                  <label>{t("Đáp án đúng")}<select value={newQ.correct_key} onChange={(e) => setNewQ({ ...newQ, correct_key: e.target.value })}>
                      {["A", "B", "C", "D"].map((k) => <option key={k} value={k}>{k}</option>)}
                    </select>
                  </label>
                  <label>{t("Giải thích") + " "}<input value={newQ.explanation} onChange={(e) => setNewQ({ ...newQ, explanation: e.target.value })} /></label>
                  <button type="submit" disabled={busy}>{t("Thêm câu hỏi")}</button>
                </form>
              </div>
            </>
          ) : (
            <div className="card"><p className="muted">{t("Chọn một bài học bên trái để chỉnh sửa nội dung và câu hỏi.")}</p></div>
          )}

          {currentUnit && (
            <details className="card">
              <summary><b>{t("+ Thêm bài học mới vào [")}{currentUnit.code}]</b></summary>
              <form className="form" onSubmit={createLesson} style={{ marginTop: ".6rem" }}>
                <label>{t("Mã bài") + " "}<input value={newLesson.code} onChange={(e) => setNewLesson({ ...newLesson, code: e.target.value })} required placeholder="VD: U1-L7" /></label>
                <label>{t("Tiêu đề") + " "}<input value={newLesson.title} onChange={(e) => setNewLesson({ ...newLesson, title: e.target.value })} required /></label>
                <label>{t("Kỹ năng")}<select value={newLesson.skill} onChange={(e) => setNewLesson({ ...newLesson, skill: e.target.value })}>
                    {SKILLS.map((s) => <option key={s} value={s}>{t(SKILL_LABEL[s] ?? s)}</option>)}
                  </select>
                </label>
                <label>{t("Thứ tự") + " "}<input type="number" value={newLesson.order_no} onChange={(e) => setNewLesson({ ...newLesson, order_no: Number(e.target.value) })} /></label>
                <label>Audio URL <input value={newLesson.audio_url} onChange={(e) => setNewLesson({ ...newLesson, audio_url: e.target.value })} /></label>
                <label>Transcript <textarea rows={2} value={newLesson.transcript} onChange={(e) => setNewLesson({ ...newLesson, transcript: e.target.value })} /></label>
                <label>{t("Nội dung (JSON)") + " "}<textarea rows={4} value={newLesson.contentText} onChange={(e) => setNewLesson({ ...newLesson, contentText: e.target.value })} /></label>
                <button type="submit" disabled={busy}>{t("Tạo bài học")}</button>
              </form>
            </details>
          )}

          <details className="card">
            <summary><b>{t("+ Tạo Unit mới")}</b></summary>
            <form className="form" onSubmit={createUnit} style={{ marginTop: ".6rem" }}>
              <label>{t("Khối")}<select value={newUnit.grade} onChange={(e) => setNewUnit({ ...newUnit, grade: Number(e.target.value) })}>
                  <option value={8}>8</option>
                  <option value={10}>10</option>
                </select>
              </label>
              <label>{t("Mã Unit") + " "}<input value={newUnit.code} onChange={(e) => setNewUnit({ ...newUnit, code: e.target.value })} required placeholder="VD: U3" /></label>
              <label>{t("Tên Unit") + " "}<input value={newUnit.title} onChange={(e) => setNewUnit({ ...newUnit, title: e.target.value })} required /></label>
              <label>{t("Thứ tự") + " "}<input type="number" value={newUnit.order_no} onChange={(e) => setNewUnit({ ...newUnit, order_no: Number(e.target.value) })} /></label>
              <button type="submit" disabled={busy}>{t("Tạo Unit")}</button>
            </form>
          </details>
        </main>
      </div>
    </>
  );
}
