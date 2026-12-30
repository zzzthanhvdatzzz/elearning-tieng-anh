"use client";

import { pauseOnExit } from "@/components/pauseOnExit";
import { useLanguage } from "@/lib/language";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, API } from "@/lib/api";
import { assignmentDeadline } from "@/lib/assignments";
import { uploadMedia } from "@/lib/upload";

type State = {
  lesson: { id: number; title: string };
  title?: string;
  is_self?: boolean;
  policy?: string;
  deadline?: string | null;
  assignment_id: number | null;
  prompt: string;
  attempts_left: number;
  max_attempts: number;
  last: {
    id: number; status: string; score: number | null; has_audio?: boolean;
    attempt_no?: number; late_days?: number; submitted_at?: string | null;
  } | null;
};

export default function SpeakingView({ lessonId, assignmentId }: { lessonId: string; assignmentId?: string }) {
  const { t, locale } = useLanguage();
  const router = useRouter();
  const [state, setState] = useState<State | null>(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [recording, setRecording] = useState(false);
  const [blob, setBlob] = useState<Blob | null>(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [secure, setSecure] = useState(true);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const capture = useRef(0);

  const query = assignmentId ? `?assignment_id=${encodeURIComponent(assignmentId)}` : "";

  const load = useCallback(() => {
    api<State>(`/api/speaking/${lessonId}${query}`)
      .then(setState)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải đề");
      });
  }, [lessonId, query, router]);

  useEffect(() => {
    load();
    setSecure(typeof navigator !== "undefined" && !!navigator.mediaDevices && !!window.MediaRecorder);
  }, [load]);

  useEffect(() => {
    if (!blob) { setPreviewUrl(""); return; }
    const url = URL.createObjectURL(blob);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [blob]);

  useEffect(() => {
    setRecording(false);
    setStatus("");
    function release() {
      capture.current++;
      const rec = recorderRef.current;
      if (rec && rec.state !== "inactive") rec.stop();
      rec?.stream.getTracks().forEach(track => track.stop());
      recorderRef.current = null;
    }
    window.addEventListener("pagehide", release);
    return () => { window.removeEventListener("pagehide", release); release(); };
  }, [lessonId, query]);

  async function startRec() {
    const id = ++capture.current;
    setBusy(true);
    let stream: MediaStream | undefined;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (id !== capture.current) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      const rec = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      rec.ondataavailable = e => chunks.push(e.data);
      rec.onstop = () => {
        rec.stream.getTracks().forEach(track => track.stop());
        if (id !== capture.current) return;
        setRecording(false);
        setBlob(new Blob(chunks, { type: rec.mimeType || "audio/webm" }));
        setStatus("Đã ghi xong — nghe lại rồi nộp.");
      };
      rec.start();
      recorderRef.current = rec;
      setRecording(true);
      setStatus("Đang ghi…");
    } catch {
      stream?.getTracks().forEach(track => track.stop());
      if (id === capture.current) { setSecure(false); setStatus(""); }
    } finally {
      setBusy(false);
    }
  }

  function stopRec() {
    const rec = recorderRef.current;
    if (rec?.state === "recording") rec.stop();
  }

  async function send(b: Blob) {
    const filename = b instanceof File ? b.name : "bai-noi.webm";
    setStatus("Đang nộp…");
    setBusy(true);
    setError("");
    try {
      const reqId = crypto.randomUUID();
      const params = new URLSearchParams();
      if (assignmentId) params.set("assignment_id", assignmentId);
      params.set("request_id", reqId);
      await uploadMedia(`/api/speaking/${lessonId}/upload?${params.toString()}`, b, filename);
      setStatus("Đã nộp. Đang chờ giáo viên chấm.");
      setBlob(null);
      setPreviewUrl("");
      load();
    } catch (e) {
      setStatus(e instanceof Error ? e.message : "Nộp thất bại");
    } finally {
      setBusy(false);
    }
  }

  async function deleteAudio() {
    if (!state?.last) return;
    if (!window.confirm(t("Bạn chắc chắn muốn xoá bản ghi âm này? Hành động này không thể hoàn tác."))) return;
    setBusy(true);
    setError("");
    try {
      await api(`/api/speaking/submissions/${state.last.id}/audio`, { method: "DELETE" });
      setStatus("Đã xoá bản ghi âm. Nếu bài chưa chấm, em được hoàn lại 1 lượt để nộp bản mới.");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xoá bản ghi âm thất bại");
    } finally {
      setBusy(false);
    }
  }

  if (error && !state) return <div className="alert alert-error">{t(error)}</div>;
  if (!state) return <p className="muted">{t("Đang tải…")}</p>;

  return (
    <>
      <p className="muted">
        <Link href={state.is_self ? `/lesson/${lessonId}` : "/assignments"}>
          {state.is_self ? t("← Về bài học") : t("← Về bài được giao")}
        </Link>
      </p>
      <h1>{state.title || `${t("Luyện nói:")} ${state.lesson.title}`}</h1>
      <p className="muted">
        {state.is_self ? t("Chế độ tự luyện (không tính vào điểm bài giao)") : t("Bài được giao")}
        {" · "}
        {t("Còn")} {state.attempts_left}/{state.max_attempts} {t("lượt")}
        {state.deadline ? ` · ${t("Hạn:")} ${assignmentDeadline(state.deadline, locale)}` : ""}
      </p>
      {error && <div className="alert alert-error">{t(error)}</div>}

      <div className="card">
        <h2>{t("Đề bài")}</h2>
        <p style={{ whiteSpace: "pre-wrap" }}>{state.prompt}</p>
      </div>

      <div className="card">
        <h2>{t("Cách 1 — Ghi âm trên trình duyệt")}</h2>
        {!secure && (
          <div className="alert alert-error">{t("Trình duyệt chặn micro vì trang không chạy HTTPS. Dùng cách 2 bên dưới.")}</div>
        )}
        <p>
          <button type="button" className="btn" onClick={startRec} disabled={!secure || recording || busy || state.attempts_left <= 0}>{t("● Bắt đầu ghi")}</button>{" "}
          <button type="button" className="btn" onClick={stopRec} disabled={!recording}>{t("■ Dừng")}</button>
        </p>
        {previewUrl && <audio ref={pauseOnExit} controls src={previewUrl} />}
        {blob && (
          <p>
            <button type="button" className="btn" onClick={() => send(blob)} disabled={busy || state.attempts_left <= 0}>{t("Nộp bản ghi này")}</button>
          </p>
        )}
        <p className="muted">{t(status)}</p>
      </div>

      <div className="card form">
        <h2>{t("Cách 2 — Tải file ghi âm lên")}</h2>
        <p className="muted">{t("Tối đa 10 MB (.webm, .ogg, .mp3, .m4a, .wav)")}</p>
        <input type="file" accept="audio/*" disabled={busy || state.attempts_left <= 0}
               onChange={(e) => { const f = e.target.files?.[0]; if (f) send(f); }} />
      </div>

      {state.last && (
        <div className="card">
          <h2>{t("Bài đã nộp")}</h2>
          <p className="muted">
            {t("Biên nhận:")} #{state.last.id}
            {state.last.attempt_no ? ` · ${t("Lượt")} ${state.last.attempt_no}` : ""}
            {state.last.submitted_at ? ` · ${assignmentDeadline(state.last.submitted_at, locale)}` : ""}
          </p>
          {state.last.has_audio ? (
            <>
              <audio ref={pauseOnExit} controls preload="none" src={`${API}/audio/${state.last.id}`} />
              <p style={{ marginTop: ".6rem" }}>
                <button
                  type="button"
                  className="btn danger sm"
                  onClick={deleteAudio}
                  disabled={busy}
                >{t("Xoá bản ghi âm của tôi")}</button>
              </p>
            </>
          ) : state.last.status === "audio_removed" ? (
            <p className="muted">{t("Bản ghi âm đã được xoá trước khi chấm. Em đã được hoàn lại 1 lượt để nộp bản ghi mới.")}</p>
          ) : state.last.has_audio === false ? (
            <p className="muted">{t("Bản ghi âm đã được xoá theo chính sách lưu trữ.")}</p>
          ) : null}
          <p className="muted">
            {state.last.status === "graded"
              ? t("Điểm: {1}/10", state.last.score)
              : state.last.status === "audio_removed"
                ? t("Chờ em nộp bản ghi thay thế.")
                : t("Đang chờ giáo viên nghe và chấm.")}
          </p>
        </div>
      )}
    </>
  );
}
