import { useLanguage } from "@/lib/language";
import styles from "./classes.module.css";

const LETTERS = ["A", "B", "C", "D"];
const SKILLS = [
  ["grammar", "Ngữ pháp"],
  ["vocab", "Từ vựng"],
  ["reading", "Đọc hiểu"],
  ["listening", "Nghe"],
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

export default function AuthoredQuestions({ questions, onChange }: {
  questions: DraftQuestion[];
  onChange: (questions: DraftQuestion[]) => void;
}) {
  const { t } = useLanguage();

  function edit(id: string, changes: Partial<DraftQuestion>) {
    onChange(questions.map(question => question.id === id ? { ...question, ...changes } : question));
  }

  return (
    <fieldset className={styles.group}>
      <legend>{t("Soạn câu hỏi")}</legend>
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
            <label>{t("Kỹ năng")}
              <select value={question.skill} onChange={event => edit(question.id, { skill: event.target.value })}>
                {SKILLS.map(([skill, label]) => <option key={skill} value={skill}>{t(label)}</option>)}
              </select>
            </label>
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
      <button type="button" className="btn" disabled={questions.length >= 20}
        onClick={() => onChange([...questions, blankQuestion()])}>{t("Thêm câu hỏi")}</button>
    </fieldset>
  );
}
