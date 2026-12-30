const assert = require("node:assert/strict");
const { after, before, test } = require("node:test");
const { chromium } = require("playwright");

const webOrigin = process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:3000";
const apiOrigin = process.env.PLAYWRIGHT_API_URL ?? "http://localhost:8010";
const demoPassword = "matkhau123";
let browser;

before(async () => {
  browser = process.env.PLAYWRIGHT_CDP_URL
    ? await chromium.connectOverCDP(process.env.PLAYWRIGHT_CDP_URL)
    : await chromium.launch({ executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH });
});

after(async () => {
  await browser?.close();
});

async function visit(testContext, path, options) {
  const context = await browser.newContext({ baseURL: webOrigin, ...options });
  testContext.after(() => context.close());
  await context.route(/^https?:\/\//, (route) => {
    const host = new URL(route.request().url()).hostname;
    return ["localhost", "127.0.0.1", "[::1]"].includes(host) ? route.continue() : route.abort();
  });
  const page = await context.newPage();
  await page.goto(path);
  return page;
}

async function logIn(page, email, password = demoPassword) {
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel(/^(Password|Mật khẩu)$/).fill(password);
  await page.getByRole("button", { name: /^(Sign in|Đăng nhập)$/ }).click();
  await page.waitForURL("**/dashboard");
}

async function assertNoHorizontalOverflow(page, label) {
  const diff = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  assert.ok(diff <= 2, `${label}: horizontal overflow ${diff}px`);
}

test("V4 student Unit overview, ProgressRing, 4 interactive question types on 360px mobile, and retry wrong answers", { timeout: 90_000 }, async (t) => {
  const page = await visit(t, "/login", { viewport: { width: 360, height: 800 }, isMobile: true, hasTouch: true });
  await logIn(page, "an.nm@truong.edu.vn");

  await page.goto("/units");
  await page.getByRole("progressbar").first().waitFor();
  await assertNoHorizontalOverflow(page, "Units 360px");
  await page.getByRole("link", { name: "Mở tổng quan Unit" }).first().click();
  await page.waitForURL("**/units/*");
  await page.getByText("Hoạt động trong Unit").waitFor();
  await page.getByText("Bài tập giáo viên giao trong Unit này").waitFor();
  await assertNoHorizontalOverflow(page, "Unit overview 360px");

  await page.locator(".word-review > summary").click();
  await page.getByRole("searchbox").fill("prefer");
  await page.locator(".word-review .ipa").first().waitFor();
  await assertNoHorizontalOverflow(page, "Vocabulary 360px");
  await page.getByRole("button", { name: "Ẩn nghĩa" }).click();
  assert.ok(await page.locator(".word-review dd details").count());

  const units = await (await page.context().request.get(`${apiOrigin}/api/units`)).json();
  const u1l8 = units.units.flatMap((u) => u.lessons).find((l) => l.code === "U1-L8");
  assert.ok(u1l8, "Expected U1-L8 Unit Test");

  await page.goto(`/practice/${u1l8.id}`);
  await page.getByText("Đã chọn 0/12").waitFor();
  await assertNoHorizontalOverflow(page, "Interactive Unit Test 360px");

  const fieldsets = await page.locator("fieldset.q").all();
  assert.equal(fieldsets.length, 12);
  let textIdx = 0;
  for (const fs of fieldsets) {
    const radios = await fs.getByRole("radio").all();
    const textInput = fs.locator("input[type='text']");
    const selects = await fs.locator("select").all();
    if (radios.length > 0) {
      await radios[0].check();
    } else if (await textInput.count() > 0) {
      await textInput.fill(textIdx === 0 ? "wrong_answer_v4" : "folding");
      textIdx += 1;
    } else if (selects.length > 0) {
      for (const sel of selects) {
        const opts = await sel.locator("option").all();
        const val = await opts[1].getAttribute("value");
        await sel.selectOption(val);
      }
    }
  }

  await page.getByRole("button", { name: "Nộp bài", exact: true }).click();
  await page.getByRole("heading", { name: "Kết quả luyện tập" }).waitFor();
  await assertNoHorizontalOverflow(page, "Interactive result 360px");

  const retryBtn = page.getByRole("button", { name: /^Luyện lại \d+ câu sai$/ });
  await retryBtn.waitFor();
  await retryBtn.click();
  await page.getByRole("heading", { name: /^Luyện lại câu sai/ }).waitFor();
});

test("V4 teacher library filters, 3-step family verification without parent login, and monthly preview", { timeout: 90_000 }, async (t) => {
  const teacherPage = await visit(t, "/login", { viewport: { width: 1280, height: 800 } });
  await logIn(teacherPage, "gv.an@truong.edu.vn");

  const classes = await (await teacherPage.context().request.get(`${apiOrigin}/api/teacher/classes`)).json();
  const cls8 = classes.items.find((c) => c.join_code === "8A1X21");
  assert.ok(cls8);

  await teacherPage.goto(`/teacher/classes?class_id=${cls8.id}`);
  await teacherPage.getByRole("heading", { name: "Giao bài", exact: true }).waitFor();
  await teacherPage.getByLabel("Lọc theo kỹ năng").selectOption("unit_test");
  const optTexts = await teacherPage.getByLabel("Bài học (đã duyệt)").locator("option").allTextContents();
  assert.ok(optTexts.some((txt) => txt.includes("U1-L8")), `Expected U1-L8 in filtered options: ${optTexts}`);
  assert.ok(!optTexts.some((txt) => txt.includes("10-U1")), "Grade 10 must not leak into Grade 8 class");

  await teacherPage.getByRole("button", { name: "Liên hệ gia đình", exact: true }).click();
  await teacherPage.getByRole("heading", { name: /^Liên hệ gia đình & báo cáo tháng/ }).waitFor();
  await teacherPage.getByRole("button", { name: "Xem trước báo cáo tháng", exact: true }).click();
  await teacherPage.getByRole("heading", { name: /^Xem trước kỳ tháng/ }).waitFor();
  await teacherPage.getByText(/EnglishHub · Tổng kết học tập tháng/).first().waitFor();

  const anRow = teacherPage.locator("div").filter({ hasText: "Nguyễn Minh Anh" }).filter({ has: teacherPage.getByRole("button", { name: /Thêm email|Sửa email/ }) }).last();
  await anRow.getByRole("button", { name: /Thêm email|Sửa email/ }).click();
  const uniqueParentEmail = `v4.parent.${Date.now()}@gmail.com`;
  await teacherPage.getByLabel("Email phụ huynh", { exact: true }).fill(uniqueParentEmail);
  await teacherPage.getByRole("button", { name: "Lưu & gửi học sinh xác nhận" }).click();
  await teacherPage.getByText(/Đã lưu email phụ huynh/).waitFor();

  const studentPage = await visit(t, "/login", { viewport: { width: 360, height: 800 }, isMobile: true, hasTouch: true });
  await logIn(studentPage, "an.nm@truong.edu.vn");
  await studentPage.goto("/settings/parent-link");
  await assertNoHorizontalOverflow(studentPage, "Student family email 360px");
  await studentPage.getByRole("button", { name: "Xác nhận đúng email gia đình em" }).click();
  const confirmLink = studentPage.locator("a[href*='/family/confirm?token=']");
  await confirmLink.waitFor();
  const href = await confirmLink.getAttribute("href");
  assert.ok(href);

  const anonPage = await visit(t, new URL(href).pathname + new URL(href).search, { viewport: { width: 360, height: 800 }, isMobile: true, hasTouch: true });
  await anonPage.getByRole("heading", { name: "Xác nhận nhận báo cáo học tập tháng" }).waitFor();
  await assertNoHorizontalOverflow(anonPage, "Public family confirm 360px");
  await anonPage.getByRole("button", { name: "Đồng ý nhận báo cáo tháng" }).click();
  await anonPage.getByText(/Đã xác nhận thành công/).waitFor();

  const adminPage = await visit(t, "/login", { viewport: { width: 1280, height: 800 } });
  await logIn(adminPage, "admin@truong.edu.vn");
  await adminPage.goto("/admin/family-reports");
  await adminPage.getByRole("heading", { name: "Báo cáo tháng phụ huynh & Sức khỏe học liệu" }).waitFor();
  await adminPage.getByRole("button", { name: "Tạo bản xem trước" }).click();
  await adminPage.getByText(/Kỳ \d{4}-\d{2}: tạo mới/).waitFor();
});

test("V5/V6 stops lesson playback on navigation, credits prior self-practice >= 8/10, and keeps PR #15 lock", { timeout: 90_000 }, async (t) => {
  const page = await visit(t, "/login", { viewport: { width: 360, height: 800 }, isMobile: true, hasTouch: true });
  await logIn(page, "an.nm@truong.edu.vn");
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });

  const units = await (await page.context().request.get(`${apiOrigin}/api/units`)).json();
  const lesson = units.units[0].lessons.find((l) => l.has_audio);
  await page.goto("/lesson/" + lesson.id);
  const audio = page.locator("main audio").first();
  await audio.waitFor();
  await page.locator("h1").click();
  await audio.evaluate(async (el) => { window.lessonAudio = el; el.muted = true; await el.play(); });
  assert.equal(await audio.evaluate((el) => el.paused), false);
  await assertNoHorizontalOverflow(page, "Lesson 360px");
  await page.locator('main a[href="/units"]').first().click();
  await page.waitForURL("**/units");
  await page.waitForFunction(() => window.lessonAudio?.paused, null, { timeout: 3000 });
  await page.goBack();
  await audio.waitFor();
  assert.equal(await audio.evaluate((el) => el.paused), true);

  const teacherPage = await visit(t, "/login", { viewport: { width: 1280, height: 800 } });
  await logIn(teacherPage, "gv.an@truong.edu.vn");
  const teacherErrors = [];
  teacherPage.on("pageerror", (e) => teacherErrors.push(e.message));
  teacherPage.on("console", (m) => { if (m.type() === "error") teacherErrors.push(m.text()); });

  const classes = await (await teacherPage.context().request.get(`${apiOrigin}/api/teacher/classes`)).json();
  const cls8 = classes.items.find((c) => c.join_code === "8A1X21");
  const u1l3 = units.units[0].lessons.find((l) => l.code === "U1-L3");
  const preview = await (await teacherPage.context().request.get(`${apiOrigin}/api/teacher/classes/${cls8.id}/lessons/${u1l3.id}/question-options`)).json();
  const perfectAnswers = Object.fromEntries(preview.items.map((q) => [String(q.id), q.correct_key]));
  const selfSub = await page.context().request.post(`${apiOrigin}/api/practice/${u1l3.id}/submit`, {
    headers: { "X-Requested-With": "fetch" },
    data: { answers: perfectAnswers },
  });
  assert.ok(selfSub.ok(), await selfSub.text());
  assert.equal((await selfSub.json()).score, 10);

  await teacherPage.goto(`/teacher/classes?class_id=${cls8.id}`);
  await teacherPage.getByRole("heading", { name: "Giao bài", exact: true }).waitFor();
  const assignTitle = `Công nhận tự luyện ${Date.now()}`;
  await teacherPage.getByLabel("Tên bài giao").fill(assignTitle);
  const lessonSelect = teacherPage.locator("label").filter({ hasText: /^Bài học/ }).locator("select");
  await lessonSelect.selectOption(String(u1l3.id));
  await teacherPage.getByText(/Hiện có [1-9]\d*\/\d+ học sinh đã đạt từ 8\/10 ở tự luyện/).waitFor();
  await teacherPage.getByRole("button", { name: "Xem trước", exact: true }).click();
  const dialog = teacherPage.locator("dialog[open]");
  await dialog.waitFor();
  await dialog.getByText(/Công nhận tự luyện từ 8\/10/).waitFor();
  await dialog.getByText(/Xem lại bài khi hết lượt/).waitFor();
  await dialog.getByRole("button", { name: "Giao bài cho lớp", exact: true }).click();
  await teacherPage.getByRole("status").filter({ hasText: /Đã công nhận \d+ bài tự luyện/ }).waitFor();

  await page.goto("/assignments");
  const creditedRow = page.getByRole("row").filter({ hasText: assignTitle });
  await creditedRow.getByText("Lượt đầu từ tự luyện").waitFor();
  await creditedRow.getByText("10/10").waitFor();
  await assertNoHorizontalOverflow(page, "Assignments credited 360px");

  // PR #15: credited attempt 1/3 still locks review until final attempt
  await creditedRow.getByRole("link", { name: "Xem kết quả", exact: true }).click();
  await page.getByText("Em có thể xem lại bài đã nộp sau khi dùng hết lượt làm bài.", { exact: true }).waitFor();
  assert.equal(await page.locator(".review").count(), 0);

  assert.deepEqual(errors, []);
  assert.deepEqual(teacherErrors, []);
});

test("V6 teacher authors standalone reading quiz via TXT import and student completes PR #15 lock/unlock flow", { timeout: 90_000 }, async (t) => {
  const teacherPage = await visit(t, "/login", { viewport: { width: 1280, height: 900 } });
  await logIn(teacherPage, "gv.an@truong.edu.vn");
  const teacherErrors = [];
  teacherPage.on("pageerror", (e) => teacherErrors.push(e.message));
  teacherPage.on("console", (m) => { if (m.type() === "error") teacherErrors.push(m.text()); });

  const classes = await (await teacherPage.context().request.get(`${apiOrigin}/api/teacher/classes`)).json();
  const cls8 = classes.items.find((c) => c.join_code === "8A1X21");
  await teacherPage.goto(`/teacher/classes?class_id=${cls8.id}`);
  await teacherPage.getByRole("heading", { name: "Giao bài", exact: true }).waitFor();

  const title = `Bài đọc tự soạn V6 ${Date.now()}`;
  await teacherPage.getByLabel("Tên bài giao").fill(title);
  await teacherPage.locator("label").filter({ hasText: /^Loại/ }).locator("select").selectOption("reading");
  await teacherPage.getByLabel("Tự soạn bài tập").check();

  // Import 2 questions via TXT file (PR #12)
  const txtContent = [
    "CÂU HỎI",
    "1. What does Lan enjoy doing after school?",
    "A. Reading comics",
    "B. Swimming",
    "C. Cycling",
    "D. Painting",
    "",
    "2. Where does Lan read books?",
    "A. At the park",
    "B. In the school library",
    "C. At the cinema",
    "D. On the bus",
    "",
    "ĐÁP ÁN",
    "1. A - The passage says Lan reads comics after school.",
    "2. B - She goes to the school library.",
  ].join("\n");
  await teacherPage.locator('input[type="file"][accept=".txt,text/plain"]').setInputFiles({
    name: "reading-v6.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(txtContent, "utf-8"),
  });
  await teacherPage.getByText("Đã nhập 2 câu hỏi.", { exact: true }).waitFor();

  // Attach reading passage (PR #14) & set 2 attempts
  await teacherPage.getByLabel("Đoạn đọc").fill(
    "Lan enjoys reading comics after school. Every afternoon she visits the school library with her classmates.",
  );
  await teacherPage.locator("details summary").filter({ hasText: /Quy định làm bài/ }).click();
  await teacherPage.getByLabel("Số lần làm tối đa").fill("2");

  // Preview and publish
  await teacherPage.getByRole("button", { name: "Xem trước", exact: true }).click();
  const dialog = teacherPage.locator("dialog[open]");
  await dialog.waitFor();
  await dialog.getByText(/Đọc · 2 câu/).first().waitFor();
  await dialog.getByText(/Xem lại bài khi hết lượt/).waitFor();
  await dialog.getByRole("button", { name: "Giao bài cho lớp", exact: true }).click();
  await teacherPage.getByRole("status").filter({ hasText: /Đã giao bài/ }).waitFor();

  // Student opens standalone /assignments/{id}/practice on 360px mobile
  const studentPage = await visit(t, "/login", { viewport: { width: 360, height: 800 }, isMobile: true, hasTouch: true });
  await logIn(studentPage, "an.nm@truong.edu.vn");
  const studentErrors = [];
  studentPage.on("pageerror", (e) => studentErrors.push(e.message));
  studentPage.on("console", (m) => { if (m.type() === "error") studentErrors.push(m.text()); });
  await studentPage.goto("/assignments");
  const row = studentPage.getByRole("row").filter({ hasText: title });
  await row.locator("small").getByText(/^Đọc ·/).waitFor();
  await row.getByRole("link", { name: "Làm bài →", exact: true }).click();
  await studentPage.waitForURL("**/assignments/*/practice");
  await studentPage.getByRole("region", { name: "Bài đọc" }).getByText(/Lan enjoys reading comics/).waitFor();
  await assertNoHorizontalOverflow(studentPage, "Standalone reading practice 360px");

  // Attempt 1 (choice A on both): PR #15 keeps review LOCKED
  for (const fs of await studentPage.locator("fieldset.q").all()) {
    await fs.getByRole("radio").nth(0).check();
  }
  await studentPage.getByRole("button", { name: "Nộp bài", exact: true }).click();
  await studentPage.getByRole("heading", { name: "Kết quả luyện tập" }).waitFor();
  await studentPage.getByText("Em có thể xem lại bài đã nộp sau khi dùng hết lượt làm bài.", { exact: true }).waitFor();
  assert.equal(await studentPage.locator(".review").count(), 0);

  // Attempt 2 (final attempt: A then B -> 10/10): PR #15 UNLOCKS full review!
  await studentPage.getByRole("button", { name: "Làm lại (còn 1 lượt)", exact: true }).click();
  const fieldsets2 = await studentPage.locator("fieldset.q").all();
  await fieldsets2[0].getByRole("radio").nth(0).check();
  await fieldsets2[1].getByRole("radio").nth(1).check();
  await studentPage.getByRole("button", { name: "Nộp bài", exact: true }).click();
  await studentPage.getByRole("heading", { name: "Xem lại từng câu" }).waitFor();
  assert.equal(await studentPage.locator(".review").count(), 2);
  await studentPage.getByText(/The passage says Lan reads comics after school/).waitFor();

  assert.deepEqual(teacherErrors, []);
  assert.deepEqual(studentErrors, []);
});
