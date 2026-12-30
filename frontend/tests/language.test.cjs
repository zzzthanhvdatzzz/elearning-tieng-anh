const assert = require("node:assert/strict");
const { after, before, test } = require("node:test");
const { chromium } = require("playwright");

const webOrigin = process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:3000";
const apiOrigin = process.env.PLAYWRIGHT_API_URL ?? "http://localhost:8010";
const studentEmail = "an.nm@truong.edu.vn";
const demoPassword = "matkhau123";
const languageSelector = "select.language-select";
let browser;

before(async () => {
  browser = process.env.PLAYWRIGHT_CDP_URL
    ? await chromium.connectOverCDP(process.env.PLAYWRIGHT_CDP_URL)
    : await chromium.launch();
});

after(async () => {
  await browser?.close();
});

async function visit(testContext, path, options) {
  const context = await browser.newContext({ baseURL: webOrigin, ...options });
  testContext.after(() => context.close());
  // The harness serves fixtures on loopback; do not contact embedded external media or analytics.
  await context.route(/^https?:\/\//, route => {
    const host = new URL(route.request().url()).hostname;
    return ["localhost", "127.0.0.1", "[::1]"].includes(host) ? route.continue() : route.abort();
  });
  const page = await context.newPage();
  await page.goto(path);
  await page.locator(languageSelector).waitFor();
  return page;
}

async function selectLanguage(page, value) {
  await page.locator(languageSelector).selectOption(value);
  await page.locator(`html[lang="${value}"]`).waitFor();
}

async function logIn(page, password, email = studentEmail) {
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel(/^(Password|Mật khẩu)$/).fill(password);
  await page.getByRole("button", { name: /^(Sign in|Đăng nhập)$/ }).click();
}

async function register(page, { email, fullName, joinCode }) {
  const isStudent = Boolean(joinCode);
  if (!isStudent) {
    await page.getByRole("tab", { name: "Phụ huynh", exact: true }).click();
  }
  await page.getByLabel("Họ và tên", { exact: true }).fill(fullName);
  await page.getByLabel("Email", { exact: true }).fill(email);
  if (isStudent) {
    await page.getByLabel("Mã lớp", { exact: true }).fill(joinCode);
  }
  const submit = page.getByRole("button", {
    name: isStudent ? "Tạo tài khoản học sinh" : "Tạo tài khoản phụ huynh", exact: true,
  });
  const confirmation = page.getByLabel("Nhập lại mật khẩu", { exact: true });
  await page.getByLabel("Mật khẩu (tối thiểu 8 ký tự)", { exact: true }).fill(demoPassword);
  assert.equal(await submit.isDisabled(), true);
  await confirmation.fill(demoPassword + "x");
  await page.getByRole("alert").getByText("Mật khẩu nhập lại không khớp.", { exact: true }).waitFor();
  assert.equal(await submit.isDisabled(), true);
  await confirmation.fill(demoPassword);
  assert.equal(await submit.isEnabled(), true);
  await submit.click();
  await page.waitForURL(isStudent ? "**/placement" : "**/parent");
}

test("language persists across login, navigation, reload and logout in one browser", { timeout: 60_000 }, async (t) => {
  const page = await visit(t, "/login");
  await page.getByRole("heading", { name: "Đăng nhập", exact: true }).waitFor();
  await selectLanguage(page, "en");
  await page.getByRole("heading", { name: "Sign in", exact: true }).waitFor();
  await logIn(page, demoPassword);
  await page.waitForURL("**/dashboard");
  await page.getByRole("link", { name: "Learning path", exact: true }).click();
  await page.waitForURL("**/units");
  await page.reload();
  await page.getByRole("heading", { name: "Learning path", exact: true }).waitFor();
  await page.waitForFunction(() => document.title === "Learn English Online — Group 05");
  assert.equal(await page.locator(languageSelector).inputValue(), "en");
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await page.getByRole("heading", { name: "Sign in", exact: true }).waitFor();

  const newBrowser = await visit(t, "/login");
  assert.equal(await newBrowser.locator(languageSelector).inputValue(), "vi");
  await selectLanguage(page, "vi");
  await page.getByRole("heading", { name: "Đăng nhập", exact: true }).waitFor();
});

test("the login error from the API changes language while it is displayed", { timeout: 60_000 }, async (t) => {
  const page = await visit(t, "/login", { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  await logIn(page, "incorrect-password");
  await page.getByText("Email hoặc mật khẩu không đúng", { exact: true }).waitFor();
  await selectLanguage(page, "en");
  await page.getByText("Incorrect email or password.", { exact: true }).waitFor();
  assert.equal(await page.locator(languageSelector).evaluate((control) => {
    const { left, right } = control.getBoundingClientRect();
    return left >= 0 && right <= window.innerWidth;
  }), true);
});

test("changing language during practice retains the answer and lesson content", { timeout: 60_000 }, async (t) => {
  const page = await visit(t, "/login");
  await logIn(page, demoPassword);
  await page.waitForURL("**/dashboard");
  const request = page.context().request;
  const units = await request.get(`${apiOrigin}/api/units`);
  assert.ok(units.ok());
  const plan = await units.json();
  let practiceId;
  for (const lesson of plan.units.flatMap((unit) => unit.lessons)) {
    const exam = await request.get(`${apiOrigin}/api/practice/${lesson.id}`);
    if (!exam.ok()) continue;
    const data = await exam.json();
    if (data.questions.length && data.attempts_left > 0) {
      practiceId = lesson.id;
      break;
    }
  }

  assert.ok(practiceId, "The demo student needs at least one available practice exercise");
  await page.goto(`/practice/${practiceId}`);
  const answer = page.getByRole("radio").first();
  await answer.check();
  const originalQuestion = await page.locator("legend").first().textContent();
  await selectLanguage(page, "en");
  await page.getByRole("heading", { name: /^Practice:/ }).waitFor();
  assert.ok(await answer.isChecked());
  assert.equal(await page.locator("legend").first().textContent(), originalQuestion);
});

test("saved system notifications and badge names change language together", { timeout: 60_000 }, async (t) => {
  const page = await visit(t, "/login");
  await logIn(page, demoPassword);
  await page.waitForURL("**/dashboard");
  await page.goto("/notifications");
  const list = page.locator(".notice-list");
  await list.getByText("Nhận huy hiệu mới: Hoàn thành kiểm tra đầu vào", { exact: true }).waitFor();
  await selectLanguage(page, "en");
  await list.getByText("New badge: Placement test completed", { exact: true }).waitFor();
});

test("the parent's saved weekly report switches language in the list and notification bell", { timeout: 60_000 }, async (t) => {
  const page = await visit(t, "/login");
  await logIn(page, demoPassword, "phuhuynh.demo@truong.edu.vn");
  await page.waitForURL("**/dashboard");
  await page.goto("/notifications");

  const viTitle = /^\[Học tiếng Anh\] Báo cáo tuần \d{4}-W\d{2} — Nguyễn Minh Anh$/;
  const enTitle = /^\[Learn English\] Weekly report \d{4}-W\d{2} — Nguyễn Minh Anh$/;
  const list = page.locator(".notice-list");
  await list.getByText(viTitle).waitFor();
  await list.getByText(/Thời gian học: \d+ phút/).waitFor();

  await selectLanguage(page, "en");
  await list.getByText(enTitle).waitFor();
  await list.getByText(/Study time: \d+ min/).waitFor();
  await list.getByText("No submissions were graded during the reporting week.").waitFor();

  await page.getByRole("button", { name: /^Notifications \(\d+ unread\)$/ }).click();
  const bell = page.getByRole("dialog");
  await bell.getByText(enTitle).waitFor();
  await bell.getByText(/Study time: \d+ min/).waitFor();

  await selectLanguage(page, "vi");
  await list.getByText(viTitle).waitFor();
  await bell.getByText(viTitle).waitFor();
  await bell.getByText(/Thời gian học: \d+ phút/).waitFor();
});

test("assignment actions follow the attempt count on the selected assignment", { timeout: 60_000 }, async (t) => {
  const teacher = await visit(t, "/login");
  await logIn(teacher, demoPassword, "gv.an@truong.edu.vn");
  await teacher.waitForURL("**/dashboard");
  const request = teacher.context().request;
  const classes = await (await request.get(`${apiOrigin}/api/teacher/classes`)).json();
  const klass = classes.items.find((row) => row.join_code === "8A1X21");
  assert.ok(klass);
  const detail = await (await request.get(`${apiOrigin}/api/teacher/classes/${klass.id}`)).json();
  const lesson = detail.lessons.find((row) => row.code === "U1-L1");
  assert.ok(lesson);
  const token = Date.now();
  const titles = [`Bài giao thứ nhất ${token}`, `Bài giao thứ hai ${token}`];
  const ids = [];
  for (const title of titles) {
    const response = await request.post(`${apiOrigin}/api/teacher/classes/${klass.id}/assignments`, {
      headers: { "X-Requested-With": "fetch" },
      data: { title, lesson_id: lesson.id, kind: "practice", max_attempts: 2 },
    });
    assert.ok(response.ok(), await response.text());
    ids.push((await response.json()).id);
  }

  const student = await visit(t, "/login");
  await logIn(student, demoPassword);
  await student.waitForURL("**/dashboard");
  const row = student.getByRole("row").filter({ hasText: titles[0] });
  const other = student.getByRole("row").filter({ hasText: titles[1] });
  const examPath = `**/practice/${lesson.id}?assignment_id=${ids[0]}`;
  async function submitAttempt(choiceIndex) {
    await student.waitForURL(examPath);
    await student.getByRole("radio").first().waitFor();
    for (const question of await student.locator("fieldset").all()) {
      await question.getByRole("radio").nth(choiceIndex).check();
    }
    await student.getByRole("button", { name: "Nộp bài", exact: true }).click();
    await student.getByRole("heading", { name: "Kết quả luyện tập" }).waitFor();
    if (choiceIndex === 0) {
      await student.getByText("Em có thể xem lại bài đã nộp sau khi dùng hết lượt làm bài.", { exact: true }).waitFor();
      assert.equal(await student.locator(".review").count(), 0);
    } else {
      await student.getByRole("heading", { name: "Xem lại từng câu" }).waitFor();
    }
    await student.getByRole("link", { name: "Bài được giao", exact: true }).click();
    await student.waitForURL("**/assignments");
  }

  await student.goto("/assignments");
  await row.getByRole("cell", { name: "0/2", exact: true }).waitFor();
  await row.getByRole("link", { name: "Làm bài →", exact: true }).click();
  await submitAttempt(0);

  await row.getByRole("link", { name: "Xem kết quả", exact: true }).click();
  await student.waitForURL(`**/assignments/${ids[0]}/result`);
  await student.getByText("Lượt làm gần nhất: 1", { exact: true }).waitFor();
  assert.equal(await student.locator(".review").count(), 0);
  await student.getByText("Em có thể xem lại bài đã nộp sau khi dùng hết lượt làm bài.", { exact: true })
    .filter({ visible: true }).waitFor();
  await student.getByRole("link", { name: "← Về bài được giao", exact: true }).click();

  await row.getByRole("cell", { name: "1/2", exact: true }).waitFor();
  await row.locator("a.btn").filter({ hasText: /^Làm lại$/ }).waitFor();
  await selectLanguage(student, "en");
  await row.getByRole("link", { name: "Try again", exact: true }).waitFor();
  await selectLanguage(student, "vi");
  await row.getByRole("link", { name: "Làm lại", exact: true }).click();
  await submitAttempt(1);

  await row.getByRole("cell", { name: "2/2", exact: true }).waitFor();
  await row.locator(".wrong").filter({ hasText: /^Hết lượt làm bài$/ }).waitFor();
  assert.equal(await row.getByRole("link", { name: "Làm lại", exact: true }).count(), 0);
  await selectLanguage(student, "en");
  await row.getByText("No attempts left", { exact: true }).waitFor();
  await other.getByRole("cell", { name: "0/2", exact: true }).waitFor();
  await other.getByRole("link", { name: "Start →", exact: true }).waitFor();
  assert.equal(await other.getByRole("link", { name: "View result", exact: true }).count(), 0);
  await row.getByRole("link", { name: "View result", exact: true }).click();
  await student.waitForURL(`**/assignments/${ids[0]}/result`);
  await student.getByText("Latest attempt: 2", { exact: true }).waitFor();
  await student.reload();
  await student.getByRole("heading", { name: "Assignment result", exact: true }).waitFor();
  await student.getByText("Latest attempt: 2", { exact: true }).waitFor();
  await student.locator(".review").first().locator(".muted b").first().filter({ hasText: /^B\. / }).waitFor();

  const assignments = await student.context().request.get(`${apiOrigin}/api/assignments`);
  assert.ok(assignments.ok());
  const { items } = await assignments.json();
  assert.equal(items.find((item) => item.id === ids[0]).attempts_used, 2);
  assert.equal(items.find((item) => item.id === ids[1]).attempts_used, 0);
});

test("invitation practice displays Track 4 and its passage before the corresponding English questions", { timeout: 60_000 }, async (t) => {
  const page = await visit(t, "/login");
  await logIn(page, demoPassword);
  await page.waitForURL("**/dashboard");

  const units = await page.context().request.get(`${apiOrigin}/api/units`);
  assert.ok(units.ok());
  const plan = await units.json();
  const lesson = plan.units.flatMap((unit) => unit.lessons).find((item) => item.code === "U1-L4");
  assert.ok(lesson);

  await page.goto(`/practice/${lesson.id}`);
  const listening = page.getByRole("region", { name: "Phần nghe" });
  const reading = page.getByRole("region", { name: "Bài đọc" });
  await listening.getByText("Nghe đoạn âm thanh này để trả lời câu 1, 2.").waitFor();
  await reading.getByText(/Sakura/).waitFor();
  assert.match(await listening.locator("audio[controls]").getAttribute("src"), /g8-u1-track04\.mp3$/);
  await page.getByText(/In dialogue 1 \(Track 4\)/).waitFor();
  await selectLanguage(page, "en");
  await page.getByRole("region", { name: "Reading passage" }).waitFor();
  await page.getByText(/In dialogue 1 \(Track 4\)/).waitFor();
});

test("grade 10 placement and practice show the reading and listening materials", { timeout: 60_000 }, async (t) => {
  const page = await visit(t, "/register");
  const request = page.context().request;
  await register(page, {
    email: `curriculum-${Date.now()}@example.invalid`, fullName: "Curriculum Test Student", joinCode: "10A1X2",
  });

  await page.getByText(/^Duong Lam is an ancient village/).waitFor();
  await page.getByText("What is the main topic of the passage?", { exact: false }).waitFor();
  await page.locator('audio[src$="/placement-listening.mp3"]').waitFor();
  assert.equal(await page.getByRole("radio").count(), 100);

  const units = await request.get(`${apiOrigin}/api/units`);
  assert.ok(units.ok());
  const plan = await units.json();
  const lessons = plan.units.flatMap((unit) => unit.lessons);
  for (const [code, passage, question] of [
    ["10-U1-L4", "Should children help at home?", "According to the discussion, why should children help with housework?"],
    ["10-U2-L6", "Small choices at home", "According to the passage, how can buying organic food help?"],
  ]) {
    const lesson = lessons.find((item) => item.code === code);
    assert.ok(lesson);
    await page.goto(`/practice/${lesson.id}`);
    await page.getByRole("region", { name: "Bài đọc" }).getByText(passage, { exact: false }).waitFor();
    await page.getByText(question, { exact: false }).waitFor();
    assert.equal(await page.getByRole("radio").count(), 40);
    if (code === "10-U1-L4") {
      await page.getByRole("region", { name: "Phần nghe" }).locator('audio[src$="/g10-u1-track09.mp3"]').waitFor();
    }
  }
});

test("student invites a parent, the teacher approves, and the administrator can revoke", {timeout: 60_000}, async t => {
  const student = await visit(t, "/login");
  await logIn(student, demoPassword);
  await student.waitForURL("**/dashboard");
  const email = `parent-ui-${Date.now()}@example.invalid`;
  const parent = await visit(t, "/register");
  await register(parent, { email, fullName: "Synthetic UI" });
  await student.getByRole("link", {name: "Mời phụ huynh", exact: true}).click();
  await student.getByLabel("Email phụ huynh").fill(email);
  await student.getByRole("button", {name: "Tạo mã mời"}).click();
  const code = await student.getByRole("status").locator("code").innerText();
  assert.equal(await student.getByRole("button", {name: /Huỷ mã|Huỷ liên kết/}).count(), 0);
  await parent.goto("/parent");
  await parent.getByLabel("Mã mời của học sinh").fill(code);
  await parent.getByRole("button", {name: "Gửi yêu cầu liên kết"}).click();
  await parent.getByText("(chờ duyệt)", {exact: true}).waitFor();
  assert.equal(await parent.getByRole("button", {name: "Huỷ liên kết", exact: true}).count(), 0);

  const teacher = await visit(t, "/login");
  await logIn(teacher, demoPassword, "gv.an@truong.edu.vn");
  await teacher.waitForURL("**/dashboard");
  await teacher.getByRole("link", {name: "Phụ huynh", exact: true}).click();
  const requestRow = teacher.getByRole("region", {name: "Yêu cầu liên kết phụ huynh"})
    .getByRole("row").filter({hasText: email});
  await requestRow.getByRole("button", {name: "Duyệt", exact: true}).click();
  await teacher.getByRole("region", {name: "Liên kết đã duyệt"})
    .getByRole("row").filter({hasText: email}).getByRole("button", {name: "Huỷ liên kết", exact: true}).waitFor();

  const admin = await visit(t, "/login");
  await logIn(admin, demoPassword, "admin@truong.edu.vn");
  await admin.waitForURL("**/dashboard");
  await admin.getByRole("link", {name: "Phụ huynh", exact: true}).click();
  await admin.getByRole("row").filter({hasText: email}).getByRole("button", {name: "Huỷ liên kết", exact: true}).click();
  await admin.getByText("Đã huỷ quyền liên kết.", {exact: true}).waitFor();
  await parent.reload();
  await parent.getByText("Chưa có liên kết nào.", {exact: true}).waitFor();
});
