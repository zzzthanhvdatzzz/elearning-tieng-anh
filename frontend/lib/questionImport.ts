const QUESTION_HEADER = /^(?:câu hỏi|questions)\s*:?$/iu;
const ANSWER_HEADER = /^(?:đáp án\b.*|answer key(?: and explanations)?)\s*:?$/iu;
const SOURCE_HEADER = /^(?:nguồn(?:\s+.*)?|sources?(?:\s+.*)?)\s*:?$/iu;
const NUMBERED = /^(\d+)[.)]\s*(.*)$/u;
const OPTION = /^([A-D])[.)]\s*(.*)$/iu;
const ANSWER = /^([A-D])(?:\s*[-–—:]\s*(.*))?$/iu;
const LETTERS = ["A", "B", "C", "D"] as const;
type ParsedQuestion = { prompt: string; choices: Map<string, string> };
export const MAX_IMPORTED_FILE_BYTES = 256 * 1024;
export const MAX_AUTHORED_QUESTIONS = 20;

export class QuestionImportError extends Error {
  readonly question?: number;

  constructor(message: string, question?: number) {
    super(message);
    this.question = question;
  }
}

export function parseQuestionFile(text: string) {
  const lines = text.normalize("NFC").split(/\r?\n/u).map(line => line.trim());
  const start = lines.findIndex(line => QUESTION_HEADER.test(line));
  const end = start < 0 ? -1 : lines.findIndex((line, index) => index > start && ANSWER_HEADER.test(line));
  if (start < 0 || end < 0) {
    throw new QuestionImportError("Tệp cần có hai mục CÂU HỎI và ĐÁP ÁN.");
  }

  const preamble = lines.slice(0, start).join(" ");
  const skill = /trắc nghiệm nghe hiểu|listening comprehension|kỹ năng\s*:\s*nghe\b/iu.test(preamble)
    ? "listening"
    : /trắc nghiệm đọc hiểu|reading comprehension|kỹ năng\s*:\s*đọc hiểu/iu.test(preamble)
      ? "reading"
      : "grammar";

  const entries = new Map<number, ParsedQuestion>();
  let current: ParsedQuestion | undefined;
  let activeOption: string | undefined;
  for (const line of lines.slice(start + 1, end)) {
    if (!line) continue;
    const number = line.match(NUMBERED);
    if (number) {
      const id = Number(number[1]);
      if (!Number.isSafeInteger(id) || id < 1 || entries.has(id)) {
        throw new QuestionImportError("Số thứ tự câu hỏi bị trùng hoặc không hợp lệ.");
      }
      current = { prompt: number[2], choices: new Map() };
      entries.set(id, current);
      activeOption = undefined;
      continue;
    }
    if (!current) {
      throw new QuestionImportError("Hãy đánh số từng câu hỏi trong mục CÂU HỎI.");
    }
    const option = line.match(OPTION);
    if (option) {
      activeOption = option[1].toUpperCase();
      if (current.choices.has(activeOption)) {
        throw new QuestionImportError("Mỗi câu cần đúng một lựa chọn A, B, C và D.");
      }
      current.choices.set(activeOption, option[2]);
    } else if (activeOption) {
      current.choices.set(activeOption, `${current.choices.get(activeOption)} ${line}`.trim());
    } else {
      current.prompt = `${current.prompt}\n${line}`.trim();
    }
  }

  if (!entries.size || entries.size > MAX_AUTHORED_QUESTIONS) {
    throw new QuestionImportError("Tệp cần có từ 1 đến 20 câu hỏi.");
  }
  const answers = new Map<number, { correct_key: string; explanation: string }>();
  for (const line of lines.slice(end + 1)) {
    if (!line) continue;
    if (SOURCE_HEADER.test(line)) break;
    const identified = line.match(NUMBERED);
    const id = identified ? Number(identified[1]) : 0;
    const solution = identified?.[2].match(ANSWER);
    if (!solution || !entries.has(id) || answers.has(id)) {
      throw new QuestionImportError("Mỗi dòng đáp án cần có số câu và một chữ A, B, C hoặc D.");
    }
    answers.set(id, { correct_key: solution[1].toUpperCase(), explanation: solution[2]?.trim() ?? "" });
  }

  return Array.from(entries, ([id, question]) => {
    const options = LETTERS.map(letter => question.choices.get(letter)?.trim() ?? "");
    if (!question.prompt || options.some(option => !option) || new Set(options).size !== LETTERS.length) {
      throw new QuestionImportError("Câu {1} cần nội dung và bốn lựa chọn khác nhau.", id);
    }
    const answer = answers.get(id);
    if (!answer) throw new QuestionImportError("Câu {1} chưa có đáp án trong tệp.", id);
    if (question.prompt.length > 2000 || options.some(option => option.length > 1000) || answer.explanation.length > 2000) {
      throw new QuestionImportError("Nội dung câu {1} dài hơn giới hạn cho phép.", id);
    }
    return { prompt: question.prompt, options, skill, ...answer };
  });
}
