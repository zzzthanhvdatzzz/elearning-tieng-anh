"use client";

import { useLanguage } from "@/lib/language";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, API } from "@/lib/api";

type State = {
  lesson: { id: number; title: string }; prompt: string;
  attempts_left: number; max_attempts: number;
  last: { id: number; status: string; score: number | null; has_audio?: boolean } | null;
};

export default function SpeakingView({ lessonId }: { lessonId: string }) {
  const { t } = useLanguage();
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
  const chunks = useRef<Blob[]>([]);

  const load = useCallback(() => {
    api<State>(`/api/speaking/${lessonId}`)
      .then(setState)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else setError(err instanceof ApiError ? err.message : "Lỗi tải đề");
      });
  }, [lessonId, router]);

  useEffect(() => {
    load();
    setSecure(typeof navigator !== "undefined" && !!navigator.mediaDevices && !!window.MediaRecorder);
  }, [load]);

  async function startRec() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      chunks.current = [];
      rec.ondataavailable = (e) => chunks.current.push(e.data);
      rec.onstop = () => {
        const b = new Blob(chunks.current, { type: rec.mimeType || "audio/webm" });
        setBlob(b);
        setPreviewUrl(URL.createObjectURL(b));
        stream.getTracks().forEach((t) => t.stop());
      };
      rec.start();
      recorderRef.current = rec;
      setRecording(true);
      setStatus("Đang ghi…");
    } catch {
      setSecure(false);
      setStatus("");
    }
  }

  function stopRec() {
    recorderRef.current?.stop();
    setRecording(false);
    setStatus("Đã ghi xong — nghe lại rồi nộp.");
  }

  async function send(b: Blob) {
    const fd = new FormData();
    fd.append("file", b, "bai-noi.webm");
    setStatus("Đang nộp…");
    setBusy(true);
    try {
      // FormData: KHÔNG đặt Content-Type thủ công để trình duyệt tự thêm boundary.
      const res = await fetch(`${API}/api/speaking/${lessonId}/upload`, {
        method: "POST", body: fd, credentials: "include",
        headers: { "X-Requested-With": "fetch" },
      });
      if (!res.ok) {
        const d = await res.json().catch(() => ({ detail: `Lỗi ${res.status}` }));
        throw new Error(d.detail ?? `Lỗi ${res.status}`);
      }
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
      setStatus("Đã xoá bản ghi âm theo yêu cầu (BR10).");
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
      <p className="muted"><Link href={`/lesson/${lessonId}`}>{t("← Về bài học")}</Link></p>
      <h1>{t("Luyện nói:") + " "}{state.lesson.title}</h1>
      <p className="muted">{t("Còn") + " "}{state.attempts_left}/{state.max_attempts}{" " + t("lượt")}</p>
      {error && <div className="alert alert-error">{t(error)}</div>}

      <div className="card">
        <h2>{t("Đề bài")}</h2>
        <p>{state.prompt}</p>
      </div>

      <div className="card">
        <h2>{t("Cách 1 — Ghi âm trên trình duyệt")}</h2>
        {!secure && (
          <div className="alert alert-error">{t("Trình duyệt chặn micro vì trang không chạy HTTPS. Dùng cách 2 bên dưới.")}</div>
        )}
        <p>
          <button type="button" className="btn" onClick={startRec} disabled={!secure || recording || busy}>{t("● Bắt đầu ghi")}</button>{" "}
          <button type="button" className="btn" onClick={stopRec} disabled={!recording}>{t("■ Dừng")}</button>
        </p>
        {previewUrl && <audio controls src={previewUrl} />}
        {blob && (
          <p>
            <button type="button" className="btn" onClick={() => send(blob)} disabled={busy}>{t("Nộp bản ghi này")}</button>
          </p>
        )}
        <p className="muted">{t(status)}</p>
      </div>

      <div className="card form">
        <h2>{t("Cách 2 — Tải file ghi âm lên")}</h2>
        <p className="muted">{t("Tối đa 10 MB (.webm, .ogg, .mp3, .m4a, .wav)")}</p>
        <input type="file" accept="audio/*" disabled={busy}
               onChange={(e) => { const f = e.target.files?.[0]; if (f) send(f); }} />
      </div>

      {state.last && (
        <div className="card">
          <h2>{t("Bài đã nộp")}</h2>
          {state.last.has_audio ? (
            <>
              <audio controls preload="none" src={`${API}/audio/${state.last.id}`} />
              <p style={{ marginTop: ".6rem" }}>
                <button
                  type="button"
                  className="btn"
                  style={{ background: "var(--red-soft)", color: "var(--red)", border: "1px solid #f5c6c2" }}
                  onClick={deleteAudio}
                  disabled={busy}
                >{t("Xoá bản ghi âm của tôi")}</button>
              </p>
            </>
          ) : state.last.has_audio === false ? (
            <p className="muted">{t("Bản ghi âm đã được xoá theo chính sách lưu trữ (BR10).")}</p>
          ) : null}
          <p className="muted">
            {state.last.status === "graded" ? t("Điểm: {1}/10", state.last.score) : t("Đang chờ giáo viên nghe và chấm.")}
          </p>
        </div>
      )}
    </>
  );
}
