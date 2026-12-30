"use client";

import { useEffect, useState } from "react";
import { useLanguage } from "@/lib/language";

export type Word = { word: string; vi: string; ipa?: string };

function speakableText(word: string): string {
  return word.replace(/\([^)]*\)/g, "").replace(/\s*\/\s*/g, ", ").trim() || word;
}

export default function Vocabulary({ words, review = false }: { words: Word[]; review?: boolean }) {
  const { t } = useLanguage();
  const [query, setQuery] = useState("");
  const [hide, setHide] = useState(false);
  const [canSpeak, setCanSpeak] = useState(false);
  const needle = query.trim().toLowerCase();
  const matches = words.filter(w => (w.word + " " + w.vi).toLowerCase().includes(needle));

  useEffect(() => {
    setCanSpeak(typeof window !== "undefined" && "speechSynthesis" in window);
    return () => {
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  function pronounce(word: string) {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(speakableText(word));
    utter.lang = "en-GB";
    utter.rate = 0.92;
    window.speechSynthesis.speak(utter);
  }

  return (
    <>
      <p className="muted">{t("IPA Anh–Anh · ˈ đứng trước âm tiết nhấn chính, ˌ trước âm nhấn phụ.")}</p>
      {review && <div className="word-tools">
        <input type="search" aria-label={t("Tìm từ hoặc nghĩa")} placeholder={t("Tìm từ hoặc nghĩa")}
          value={query} onChange={e => setQuery(e.target.value)} />
        <button type="button" className="btn ghost" aria-pressed={hide} onClick={() => setHide(!hide)}>
          {hide ? t("Hiện nghĩa") : t("Ẩn nghĩa")}
        </button>
      </div>}
      {!matches.length && <p role="status">{t("Không tìm thấy từ phù hợp.")}</p>}
      <dl className="word-list">
        {matches.map((w, i) => <div key={w.word + i}>
          <dt lang="en">
            <span className="word-term">
              <span>{w.word}</span>
              {canSpeak && (
                <button
                  type="button"
                  className="word-speak"
                  aria-label={t("Nghe phát âm {1}", w.word)}
                  onClick={() => pronounce(w.word)}
                >
                  {t("Nghe")}
                </button>
              )}
            </span>
            {w.ipa && <span className="ipa">/{w.ipa.split(/(ˈ[^.ˈˌ ,)]+)/u).map((part, j) =>
              part.startsWith("ˈ") ? <strong key={j}>{part}</strong> : part)}/</span>}
          </dt>
          <dd lang="vi">{hide ? <details><summary>{t("Xem nghĩa")}</summary>{w.vi}</details> : w.vi}</dd>
        </div>)}
      </dl>
    </>
  );
}
