const assert = require("node:assert/strict");
const { after, before, test } = require("node:test");
const { chromium } = require("playwright");

const webOrigin = process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:18766";
const apiOrigin = process.env.PLAYWRIGHT_API_URL ?? "http://127.0.0.1:18765";
const demoPassword = "matkhau123";
let browser;

before(async () => {
  browser = process.env.PLAYWRIGHT_CDP_URL
    ? await chromium.connectOverCDP(process.env.PLAYWRIGHT_CDP_URL)
    : await chromium.launch();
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

test("P0-1: attachments follow assignment type and Reading publishes without a lesson", { timeout: 60_000 }, async (t) => {
  const teacherCtx = await openContext(t, { viewport: { width: 1280, height: 900 } });
  const teacher = await teacherCtx.newPage();
  await login(teacher, "gv.an@truong.edu.vn");

  await teacher.goto("/teacher/classes");
  const card = teacher.locator("section.card").filter({ hasText: "8A1X21" });
  await card.getByRole("button", { name: "Quản lý →" }).click();
  const title = `Kiểm tra đúng đề ${Date.now()}`;
  const prompt = "What does Lina buy?";
  const kind = teacher.getByLabel(/^Loại/);
  const audio = teacher.getByLabel(/^File nghe/);
  const passage = teacher.getByLabel("Đoạn đọc", { exact: true });
  const preview = teacher.getByRole("button", { name: "Xem trước", exact: true });
  await teacher.getByLabel("Tên bài giao").fill(title);
  assert.equal(await kind.inputValue(), "practice");
  assert.equal(await audio.count(), 0);
  assert.equal(await passage.count(), 0);
  assert.equal(await teacher.getByRole("group", { name: "Học liệu đính kèm" }).count(), 0);
  await teacher.getByRole("button", { name: "Thêm câu hỏi", exact: true }).click();
  await teacher.getByLabel("Nội dung câu hỏi").fill(prompt);
  const options = ["A pear", "An apple", "A peach", "A lemon"];
  for (const [i, letter] of [..."ABCD"].entries()) {
    await teacher.getByLabel(`Phương án ${letter}`).fill(options[i]);
  }
  await teacher.getByLabel("Đáp án đúng").selectOption("B");
  assert.equal(await preview.isEnabled(), true);

  await kind.selectOption("listening");
  await audio.waitFor();
  assert.equal(await passage.count(), 0);
  assert.equal(await preview.isDisabled(), true);

  await kind.selectOption("reading");
  await passage.waitFor();
  assert.equal(await audio.count(), 0);
  assert.equal(await preview.isDisabled(), true);
  await passage.fill("Lina buys an apple.");

  await teacher.getByRole("button", { name: /^Học sinh/ }).click();
  await teacher.getByRole("button", { name: /^Bài đã giao/ }).click();
  await teacher.getByRole("button", { name: "Giao bài", exact: true }).click();
  assert.equal(await teacher.getByLabel("Tên bài giao").inputValue(), title);
  assert.equal(await teacher.getByLabel("Nội dung câu hỏi").inputValue(), prompt);

  await preview.click();
  const dialog = teacher.locator("dialog[open]");
  await dialog.getByText(prompt, { exact: false }).waitFor();
  await dialog.getByText("Đoạn đọc", { exact: true }).click();
  await dialog.getByText("Lina buys an apple.", { exact: true }).waitFor();
  await dialog.getByRole("button", { name: "Giao bài cho lớp", exact: true }).click();
  await teacher.getByRole("status").filter({ hasText: /Đã giao bài.*1 câu/ }).waitFor();

  const studentCtx = await openContext(t);
  const student = await studentCtx.newPage();
  await login(student, "an.nm@truong.edu.vn");
  const list = await (await studentCtx.request.get(`${apiOrigin}/api/assignments`)).json();
  const published = list.items.find((a) => a.title === title);
  assert.ok(published);
  assert.equal(published.kind, "reading");
  assert.equal(published.lesson_id, null);
  assert.equal(published.standalone_practice, true);
  await student.goto("/assignments");
  await student.getByRole("row").filter({ hasText: title }).getByRole("link", { name: "Làm bài →" }).click();
  await student.getByText("Lina buys an apple.", { exact: true }).waitFor();
  assert.equal(await student.getByRole("radio").count(), 4);
  await student.getByRole("radio", { name: /^B\. An apple$/ }).check();
  await student.getByRole("button", { name: "Nộp bài", exact: true }).click();
  await student.locator(".score").filter({ hasText: "10/10" }).waitFor();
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
