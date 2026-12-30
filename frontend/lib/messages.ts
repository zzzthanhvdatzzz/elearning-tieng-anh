import english from "./messages.en.json" with { type: "json" };

export type Language = "vi" | "en";
export type MessageValue = string | number | boolean | null | undefined;

export const skillLabels: Readonly<Record<string, string>> = {
  grammar: "Ngữ pháp",
  listening: "Nghe",
  mixed: "Kiểm tra tổng hợp",
  phonetics: "Phát âm / Ngữ âm",
  reading: "Đọc hiểu",
  speaking: "Nói",
  vocab: "Từ vựng",
  writing: "Viết",
};

const messages: Readonly<Record<string, string>> = english;

export function normalizeLanguage(value: unknown): Language {
  return value === "en" ? "en" : "vi";
}

function interpolate(template: string, values: MessageValue[]): string {
  return template.replace(/\{(\d+)\}/g, (placeholder, index: string) => {
    const position = Number(index) - 1;
    return position in values ? String(values[position]) : placeholder;
  });
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

const storedMessagePatterns = Object.entries(messages)
  .filter(([source]) => /\{\d+\}/.test(source))
  .map(([source, target]) => {
    const capturePositions: number[] = [];
    const pattern = source.split(/(\{\d+\})/).map((part, index) => {
      if (index % 2 === 0) return escapeRegExp(part);
      capturePositions.push(Number(part.slice(1, -1)) - 1);
      return "([\\s\\S]*?)";
    }).join("");
    return { source: new RegExp(`^${pattern}$`), target, capturePositions };
  });

export function translate(language: Language, message: string, ...values: MessageValue[]): string {
  if (language === "vi") return interpolate(message, values);
  if (Object.hasOwn(messages, message)) return interpolate(messages[message], values);

  // The API and older records supply some system messages as complete strings.
  for (const pattern of storedMessagePatterns) {
    const match = pattern.source.exec(message);
    if (match) {
      const captured: string[] = [];
      pattern.capturePositions.forEach((position, index) => { captured[position] = match[index + 1]; });
      return interpolate(pattern.target, captured);
    }
  }

  return interpolate(message, values);
}

const englishMonth = new Intl.DateTimeFormat("en-GB", { month: "short", timeZone: "UTC" });

// Keep the server's displayed time when it supplies a formatted timestamp without a time zone.
export function localizeTimestamp(language: Language, timestamp: string): string {
  if (language === "vi") return timestamp;
  const parts = /^(\d{2})\/(\d{2})(?:\/(\d{4}))? (\d{2}:\d{2})$/.exec(timestamp);
  if (!parts) return timestamp;

  const [, day, month, year, time] = parts;
  const date = new Date(Date.UTC(Number(year ?? 2000), Number(month) - 1, Number(day)));
  const dateLabel = [Number(day), englishMonth.format(date), year].filter(Boolean).join(" ");
  return `${dateLabel}, ${time}`;
}

function translateWeeklyReportLine(line: string): string {
  const focusSkillPrefix = "- Kỹ năng cần chú ý: ";
  if (line.startsWith(focusSkillPrefix)) {
    const skill = translate("en", line.slice(focusSkillPrefix.length));
    return translate("en", "- Kỹ năng cần chú ý: {1}", skill);
  }

  const skillScore = /^  · (.+): (.+)\/10 \((\d+) bài\)$/.exec(line);
  if (skillScore) {
    const [, skill, score, count] = skillScore;
    return translate("en", "  · {1}: {2}/10 ({3} bài)", translate("en", skill), score, count);
  }

  return translate("en", line);
}

export function localizeNotification(language: Language, title: string, body: string) {
  // Weekly reports are stored as Vietnamese text, with one field per line.
  if (language === "en" && title.startsWith("[Học tiếng Anh] Báo cáo tuần ")) {
    return {
      title: translate(language, title),
      body: body.split("\n").map(translateWeeklyReportLine).join("\n"),
    };
  }

  const badge = /^Nhận huy hiệu mới: (.+)$/.exec(title);
  if (badge) {
    const name = translate(language, badge[1]);
    return {
      title: translate(language, "Nhận huy hiệu mới: {1}", name),
      body: translate(language, "Chúc mừng bạn đã đạt huy hiệu '{1}'.", name),
    };
  }

  return { title: translate(language, title), body: translate(language, body) };
}
