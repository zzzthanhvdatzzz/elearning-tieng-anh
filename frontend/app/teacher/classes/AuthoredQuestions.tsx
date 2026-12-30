import { useEffect, useRef, useState } from "react";
import { useLanguage } from "@/lib/language";
import {
  MAX_AUTHORED_QUESTIONS, MAX_IMPORTED_FILE_BYTES, parseQuestionFile, QuestionImportError,
} from "@/lib/questionImport";
import styles from "./classes.module.css";

const LETTERS = ["A", "B", "C", "D"];
const SKILLS = [
  ["grammar", "Ngữ pháp"],
  ["vocab", "Từ vựng"],
] as const;

export type DraftQuestion = {
  id: string;
  prompt: string;
  options: string[];
  correct_key: string;
  skill: string;
  explanation: string;
};

export function blankQuestion(): DraftQuestion {
  return { id: crypto.randomUUID(), prompt: "", options: ["", "", "", ""], correct_key: "", skill: "grammar", explanation: "" };
}

export default function AuthoredQuestions({ questions, showSkill, onChange }: {
  questions: DraftQuestion[];
  showSkill: boolean;
  onChange: (questions: DraftQuestion[]) => void;
}) {
  const { t } = useLanguage();
  const fileInput = useRef<HTMLInputElement>(null);
  const [importing, setImporting] = useState(false);
  const [importError, setImportError] = useState("");
  const [importedCount, setImportedCount] = useState(0);
  const latest = useRef<{ questions: DraftQuestion[]; onChange: typeof onChange } | null>(null);
  useEffect(() => {
    latest.current = { questions, onChange };
    return () => { latest.current = null; };
  }, [questions, onChange]);

  async function importQuestions(file: File) {
    setImportedCount(0);
    setImportError("");
    if (!/\.txt$/iu.test(file.name) || file.size === 0 || file.size > MAX_IMPORTED_FILE_BYTES) {
      setImportError(t("Hãy chọn tệp TXT có nội dung, dung lượng tối đa 256 KB."));
      return;
    }
    setImporting(true);
    try {
      const parsed = parseQuestionFile(await file.text());
      const current = latest.current;
      if (!current) return;
      const existing = current.questions.filter(q =>
        q.prompt.trim() || q.options.some(option => option.trim()) || q.correct_key || q.explanation.trim(),
      );
      if (existing.length + parsed.length > MAX_AUTHORED_QUESTIONS) {
        setImportError(t("Bản nháp chỉ chứa tối đa 20 câu hỏi."));
        return;
      }
      current.onChange([...existing, ...parsed.map(q => ({ ...q, id: crypto.randomUUID() }))]);
      setImportedCount(parsed.length);
    } catch (error) {
      if (error instanceof QuestionImportError) {
        const details = error.question === undefined ? [] : [error.question];
        setImportError(t(error.message, ...details));
      } else {
        setImportError(t("Không đọc được tệp câu hỏi."));
      }
    } finally {
      setImporting(false);
    }
  }

  function edit(id: string, changes: Partial<DraftQuestion>) {
    onChange(questions.map(question => question.id === id ? { ...question, ...changes } : question));
  }

  return (
    <fieldset className={styles.group} disabled={importing}>
      <legend>{t("Soạn câu hỏi")}</legend>
      <button type="button" className="btn" onClick={() => fileInput.current?.click()}>
        {t("Tải file câu hỏi")}
      </button>
      <input ref={fileInput} type="file" accept=".txt,text/plain" hidden
        aria-label={t("Tệp TXT câu hỏi")} onChange={event => {
          const file = event.currentTarget.files?.[0];
          event.currentTarget.value = "";
          if (file) void importQuestions(file);
        }} />
      <p className="muted">{t("Dùng tệp TXT có mục CÂU HỎI và ĐÁP ÁN. Câu nhập từ tệp sẽ được thêm vào bản nháp.")}</p>
      {importError && <p className="alert alert-error" role="alert">{importError}</p>}
      {importedCount > 0 && <p className="muted" role="status">{t("Đã nhập {1} câu hỏi.", importedCount)}</p>}
      {questions.map((question, index) => (
        <fieldset key={question.id} className={styles.item}>
          <legend>{t("Câu {1}", index + 1)}</legend>
          <label>{t("Nội dung câu hỏi")}
            <textarea rows={2} required maxLength={2000} value={question.prompt}
              onChange={event => edit(question.id, { prompt: event.target.value })} />
          </label>
          <div className={styles.grid}>
            {LETTERS.map((letter, optionIndex) => (
              <label key={letter}>{t("Phương án {1}", letter)}
                <input required maxLength={1000} value={question.options[optionIndex]}
                  onChange={event => edit(question.id, { options: question.options.map(
                    (option, i) => i === optionIndex ? event.target.value : option,
                  ) })} />
              </label>
            ))}
            <label>{t("Đáp án đúng")}
              <select required value={question.correct_key}
                onChange={event => edit(question.id, { correct_key: event.target.value })}>
                <option value="" disabled>{t("Chọn đáp án")}</option>
                {LETTERS.map(letter => <option key={letter}>{letter}</option>)}
              </select>
            </label>
            {showSkill && <label>{t("Kỹ năng")}
              <select value={question.skill} onChange={event => edit(question.id, { skill: event.target.value })}>
                {SKILLS.map(([skill, label]) => <option key={skill} value={skill}>{t(label)}</option>)}
                {question.skill === "reading" && <option value="reading" disabled>{t("Đọc hiểu")}</option>}
                {question.skill === "listening" && <option value="listening" disabled>{t("Nghe")}</option>}
              </select>
            </label>}
          </div>
          <label>{t("Giải thích đáp án (không bắt buộc)")}
            <textarea rows={2} maxLength={2000} value={question.explanation}
              onChange={event => edit(question.id, { explanation: event.target.value })} />
          </label>
          <button className="link" type="button" onClick={() => onChange(
            questions.filter(item => item.id !== question.id),
          )}>{t("Xoá câu {1}", index + 1)}</button>
        </fieldset>
      ))}
      <button type="button" className="btn" disabled={questions.length >= MAX_AUTHORED_QUESTIONS}
        onClick={() => onChange([...questions, blankQuestion()])}>{t("Thêm câu hỏi")}</button>
    </fieldset>
  );
}
