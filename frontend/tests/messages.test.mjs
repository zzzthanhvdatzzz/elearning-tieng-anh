import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { localizeNotification, localizeTimestamp, normalizeLanguage, translate } from "../lib/messages.ts";

test("the default is Vietnamese, including when a stored preference is invalid", () => {
  assert.equal(normalizeLanguage(null), "vi");
  assert.equal(normalizeLanguage("fr"), "vi");
  assert.equal(normalizeLanguage("en"), "en");
});

test("messages include translations, substitutions and a fallback for unrecognized strings", () => {
  assert.equal(translate("vi", "Đăng nhập"), "Đăng nhập");
  assert.equal(translate("en", "Đăng nhập"), "Sign in");
  assert.equal(translate("en", "{1} câu · đã chọn {2}/{1} · còn {3} lượt", 4, 2, 1),
    "Answered: 2/4 · Attempts left: 1");
  assert.equal(translate("en", "Còn 4 câu chưa chọn"), "Unanswered questions: 4");
  assert.equal(translate("en", "English Hub"), "English Hub");
});

test("legacy notifications translate their templates and retain the original assignment title", () => {
  assert.deepEqual(
    localizeNotification("en", "Bài mới: Bài tập Unit 2", "Hạn nộp: 12/01/2026 18:00. Số lần làm: 3."),
    { title: "New assignment: Bài tập Unit 2", body: "Due: 12/01/2026 18:00. Attempts allowed: 3." },
  );
  assert.deepEqual(
    localizeNotification("en", "Nhận huy hiệu mới: Hoàn thành bài đầu tiên",
      "Chúc mừng bạn đã đạt huy hiệu 'Hoàn thành bài đầu tiên'."),
    { title: "New badge: First lesson completed", body: "Congratulations on earning the badge 'First lesson completed'." },
  );
});

test("weekly reports translate headings and skill labels while preserving names and results", () => {
  const title = "[Học tiếng Anh] Báo cáo tuần 2026-W52 — Nguyễn Minh Anh";
  const body = [
    "Chào Phụ huynh của Minh Anh,",
    "",
    "Báo cáo tuần này của Nguyễn Minh Anh:",
    "- Thời gian học: 25 phút",
    "- Số bài đã nộp: 3",
    "- Trình độ hiện tại: A2",
    "- Kỹ năng cần chú ý: Nghe",
    "",
    "Điểm theo kỹ năng:",
    "  · Nghe: 4.5/10 (1 bài)",
    "  · Viết: 8.5/10 (2 bài)",
    "",
    "Trân trọng,",
    "Hệ thống học tiếng Anh trực tuyến — Nhóm 05",
  ].join("\n");
  assert.deepEqual(localizeNotification("vi", title, body), { title, body });
  assert.deepEqual(localizeNotification("en", title, body), {
    title: "[Learn English] Weekly report 2026-W52 — Nguyễn Minh Anh",
    body: [
      "Hello Phụ huynh của Minh Anh,",
      "",
      "This week's report for Nguyễn Minh Anh:",
      "- Study time: 25 min",
      "- Submissions: 3",
      "- Current level: A2",
      "- Skill to focus on: Listening",
      "",
      "Scores by skill:",
      "  · Listening: 4.5/10 (1 graded)",
      "  · Writing: 8.5/10 (2 graded)",
      "",
      "Best regards,",
      "Learn English Online — Group 05",
    ].join("\n"),
  });
});

test("weekly reports translate the status of students without grades or a level", () => {
  const title = "[Học tiếng Anh] Báo cáo tuần 2026-W52 — student@example.com";
  const body = [
    "- Trình độ hiện tại: chưa xếp",
    "- Kỹ năng cần chú ý: chưa đủ dữ liệu",
    "Tuần này con chưa có bài nào được chấm.",
  ].join("\n");
  assert.deepEqual(localizeNotification("en", title, body), {
    title: "[Learn English] Weekly report 2026-W52 — student@example.com",
    body: [
      "- Current level: Not assigned",
      "- Skill to focus on: Not enough data",
      "No submissions have been graded this week.",
    ].join("\n"),
  });
});

test("English dates use month names while retaining the server time", () => {
  assert.equal(localizeTimestamp("en", "15/02/2026 09:30"), "15 Feb 2026, 09:30");
  assert.equal(localizeTimestamp("vi", "15/02/2026 09:30"), "15/02/2026 09:30");
});

test("system-generated assignment titles and landing page grammar translate cleanly", () => {
  assert.equal(translate("en", "Bài nói — Communication — Expressing Opinions"), "Speaking — Communication — Expressing Opinions");
  assert.equal(translate("en", "Tự luyện — Family Life"), "Self-practice — Family Life");
  assert.equal(translate("en", "Bài giao"), "Assignment");
  assert.equal(translate("en", "True (Đúng)"), "True");
  assert.equal(
    translate("en", "xác nhận email để nhận báo cáo tháng, không cần đăng nhập."),
    "confirms their email to receive monthly reports without signing in.",
  );
});

test("every Vietnamese t() and LocalizedText key in frontend source exists in messages.en.json", () => {
  const root = path.resolve(import.meta.dirname, "..");
  const msgs = JSON.parse(fs.readFileSync(path.join(root, "lib/messages.en.json"), "utf8"));
  const tPat = /(?:^|[^a-zA-Z0-9_])t\(\s*(["'])((?:\\.|(?!\1).)*)\1/g;
  const locPat = /<LocalizedText\s+message=(["'])((?:\\.|(?!\1).)*)\1/g;
  const vnPat = /[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđÀÁẠẢÃÂẦẤẬẨẪĂẰẮẶẲẴÈÉẸẺẼÊỀẾỆỂỄÌÍỊỈĨÒÓỌỎÕÔỒỐỘỔỖƠỜỚỢỞỠÙÚỤỦŨƯỪỨỰỬỮỲÝỴỶỸĐ]/;

  function walk(dir) {
    const out = [];
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const p = path.join(dir, entry.name);
      if (entry.isDirectory()) out.push(...walk(p));
      else if (/\.(ts|tsx)$/.test(entry.name)) out.push(p);
    }
    return out;
  }

  const missing = [];
  for (const dir of ["app", "components", "lib"]) {
    for (const file of walk(path.join(root, dir))) {
      if (["messages.ts", "language.tsx"].includes(path.basename(file))) continue;
      const lines = fs.readFileSync(file, "utf8").split(/\r?\n/);
      lines.forEach((line, idx) => {
        for (const pat of [tPat, locPat]) {
          pat.lastIndex = 0;
          let m;
          while ((m = pat.exec(line)) !== null) {
            const key = m[2].replace(/\\n/g, "\n").replace(/\\(["'])/g, "$1");
            if (!(key in msgs) && vnPat.test(key)) {
              missing.push(`${path.relative(root, file)}:${idx + 1}: ${key}`);
            }
          }
        }
      });
    }
  }
  assert.deepEqual(missing, []);
});
