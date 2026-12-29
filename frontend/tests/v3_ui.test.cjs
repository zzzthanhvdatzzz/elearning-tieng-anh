const assert = require("node:assert/strict");
const { after, before, test } = require("node:test");
const { chromium } = require("playwright");

const webOrigin = process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:18766";
const apiOrigin = process.env.PLAYWRIGHT_API_URL ?? "http://127.0.0.1:18765";
const demoPassword = "matkhau123";
let browser;

before(async () => {
  browser = await chromium.launch();
});

after(async () => {
  await browser?.close();
});

async function openContext(t, options = {}) {
  const context = await browser.newContext({ baseURL: webOrigin, ...options });
  t.after(() => context.close());
  await context.route(/^https?:\/\//, (route) => {
    const host = new URL(route.request().url()).hostname;
    return ["localhost", "127.0.0.1", "[::1]"].includes(host) ? route.continue() : route.abort();
  });
  return context;
}

async function login(page, email) {
  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Mật khẩu").fill(demoPassword);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.waitForURL("**/dashboard");
}

test("P0-1: composing U1-L2 1 question survives switching tabs/reloading roster and publishes exact 1 question", { timeout: 60_000 }, async (t) => {
  const teacherCtx = await openContext(t, { viewport: { width: 1280, height: 900 } });
  const teacher = await teacherCtx.newPage();
  await login(teacher, "gv.an@truong.edu.vn");

  await teacher.goto("/teacher/classes");
  const card = teacher.locator("section.card").filter({ hasText: "8A1X21" });
  await card.getByRole("button", { name: "Quản lý →" }).click();
  await teacher.getByRole("heading", { name: "Giao bài", exact: true }).waitFor();

  const title = `Kiểm tra đúng đề ${Date.now()}`;
  await teacher.getByLabel("Tên bài giao").fill(title);
  const lessonSelect = teacher.locator("label").filter({ hasText: /^Bài học/ }).locator("select");
  const u1l2Value = await lessonSelect.locator("option").filter({ hasText: "U1-L2" }).first().getAttribute("value");
  assert.ok(u1l2Value, "U1-L2 lesson option must exist");
  await lessonSelect.selectOption(u1l2Value);

  await teacher.getByLabel("Chọn từng câu thay vì toàn bộ bài học").check();
  const firstQuestionBox = teacher.locator("fieldset details input[type='checkbox']").first();
  await firstQuestionBox.waitFor();
  await firstQuestionBox.check();

  // Switch to Roster & Published tabs, reload page, and return to Compose — draft must remain intact (U1-L2, 1 question, same title)
  await teacher.getByRole("button", { name: /^Học sinh/ }).click();
  await teacher.getByRole("button", { name: /^Bài đã giao/ }).click();
  await teacher.getByRole("button", { name: "Giao bài", exact: true }).click();
  assert.equal(await teacher.getByLabel("Tên bài giao").inputValue(), title);
  assert.equal(await lessonSelect.inputValue(), u1l2Value);
  await teacher.getByText(/U1-L2 · 1 câu/).first().waitFor();

  // Open preview dialog and publish
  await teacher.getByRole("button", { name: "Xem trước", exact: true }).click();
  const dialog = teacher.locator("dialog[open]");
  await dialog.waitFor();
  await dialog.getByText(/U1-L2 · 1 câu/).first().waitFor();
  await dialog.getByRole("button", { name: "Giao bài cho lớp", exact: true }).click();
  await teacher.getByRole("status").filter({ hasText: /Đã giao bài.*U1-L2.*1 câu/ }).waitFor();

  // Verify student actually receives U1-L2 with exactly 1 question!
  const studentCtx = await openContext(t);
  const student = await studentCtx.newPage();
  await login(student, "an.nm@truong.edu.vn");
  const list = await (await studentCtx.request.get(`${apiOrigin}/api/assignments`)).json();
  const published = list.items.find((a) => a.title === title);
  assert.ok(published, "Student must receive published assignment");
  assert.equal(String(published.lesson_id), u1l2Value);
  const exam = await (await studentCtx.request.get(`${apiOrigin}/api/practice/${published.lesson_id}?assignment_id=${published.id}`)).json();
  assert.equal(exam.questions.length, 1);
});

test("P0-2: typing continuously over 11 seconds still autosaves writing draft and survives reload", { timeout: 60_000 }, async (t) => {
  const studentCtx = await openContext(t);
  const student = await studentCtx.newPage();
  await login(student, "an.nm@truong.edu.vn");

  const units = await (await studentCtx.request.get(`${apiOrigin}/api/units`)).json();
  const l1 = units.units[0].lessons[0].id;
  await student.goto(`/writing/${l1}`);
  const box = student.locator("textarea");
  await box.waitFor();
  await box.fill("");

  // Type continuously for >11 seconds (60 chars × 195ms = 11.7s) without a 10s pause!
  const sample = "Continuous typing test without any pause to verify autosave!";
  await box.pressSequentially(sample, { delay: 195 });
  await student.getByText(/Đã lưu nháp lúc/).waitFor({ timeout: 5000 });

  await student.reload();
  await student.locator("textarea").waitFor();
  const restored = await student.locator("textarea").inputValue();
  assert.ok(restored.length >= 40, `Expected autosaved draft after reload, got length ${restored.length}: ${restored}`);
});

test("P0-3: teacher writing grading starts empty and refuses submitting default 8/10", { timeout: 60_000 }, async (t) => {
  const teacherCtx = await openContext(t);
  const teacher = await teacherCtx.newPage();
  await login(teacher, "gv.an@truong.edu.vn");

  await teacher.goto("/teacher/writing");
  const gradeBtn = teacher.getByRole("button", { name: "Chấm →" }).first();
  await gradeBtn.waitFor();
  await gradeBtn.click();

  const inputs = teacher.locator("form input[type='number']");
  await inputs.first().waitFor();
  assert.equal(await inputs.count(), 4);
  for (let i = 0; i < 4; i++) {
    assert.equal(await inputs.nth(i).inputValue(), "", `Criterion ${i} must start empty, not 2`);
  }
  const submitBtn = teacher.getByRole("button", { name: "Trả bài cho học sinh", exact: true });
  assert.equal(await submitBtn.isDisabled(), true, "Submit must be disabled until all 4 criteria are entered");

  // Entering all 4 criteria including 0 must enable submit (0 is a valid score, blank is not)
  await inputs.nth(0).fill("0");
  await inputs.nth(1).fill("1.5");
  await inputs.nth(2).fill("2");
  await inputs.nth(3).fill("2");
  assert.equal(await submitBtn.isDisabled(), false, "Submit must enable once all 4 valid scores (including 0) are entered");
});
