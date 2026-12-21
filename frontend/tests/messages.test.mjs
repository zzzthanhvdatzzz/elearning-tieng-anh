import assert from "node:assert/strict";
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

test("English dates use month names while retaining the server time", () => {
  assert.equal(localizeTimestamp("en", "15/02/2026 09:30"), "15 Feb 2026, 09:30");
  assert.equal(localizeTimestamp("vi", "15/02/2026 09:30"), "15/02/2026 09:30");
});
