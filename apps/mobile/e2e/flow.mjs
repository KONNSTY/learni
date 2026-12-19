// Real API on loopback, with mock providers and disposable development accounts.
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { existsSync } from "node:fs";
import { chromium } from "playwright-core";

const baseUrl = process.env.BASE_URL ?? "http://localhost:8097";
const chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const executablePath = process.env.CHROMIUM ?? (existsSync(chrome) ? chrome : undefined);
const browser = await chromium.launch({ executablePath });
const browserErrors = [];

try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, locale: "de-DE" });
  page.setDefaultTimeout(15_000);
  page.on("pageerror", (error) => browserErrors.push(error.message));
  const testId = (id) => page.getByTestId(id);
  const click = (id) => testId(id).click();
  const button = (name) => page.getByRole("button", { name, exact: true });
  const heading = (name) => page.getByRole("heading", { name, exact: true }).waitFor();

  const email = `smoke-${randomUUID()}@example.test`;
  const password = "synthetic-local-password";

  await page.goto(baseUrl);
  await click("login-toggle-mode");
  await testId("login-email").fill(email);
  await testId("login-password").fill(password);
  await testId("login-confirm").fill(password);
  await click("login-submit");
  await click("ai-ok");
  await click("language-es");
  await click("age-18_plus");
  await click("age-continue");
  await click("consent-accept");
  for (const step of ["level-none", "goal-travel", "daily-10"]) {
    await click(step);
    await click("onboarding-next");
  }
  await button("Zum Sprachstudio").click();
  await heading("Dein Gespräch");

  await button("Lernpfad").click();
  await heading("Dein Lernpfad");
  await page.getByRole("link", { name: /Originaleinheit/ }).first().waitFor();
  await button("Öffnen").first().click();
  await heading("Dein Gespräch");

  await button("Ton an").click();
  await button("Antwort tippen").click();
  await page.getByRole("textbox", { name: "Deine Antwort" }).fill("Hola");
  const turn = page.waitForResponse((response) => response.url().endsWith("/v1/studio/turn") && response.request().method() === "POST");
  await button("Senden").click();
  const response = await turn;
  assert.equal(response.status(), 200);
  const reply = await response.json();
  assert.equal(reply.transcript, "Hola");
  assert.ok(reply.caption?.trim());
  await page.locator(".studio-caption").getByText("Hola", { exact: true }).last().waitFor();

  await button("Lernprofil").click();
  await heading("Dein Lernprofil");
  await page.getByLabel("Hobbys").fill("Radfahren");
  await button("Speichern").click();
  await page.getByText("Gespeichert.", { exact: true }).waitFor();
  await button("Konto und Einstellungen").click();
  await click("profile-sign-out");
  await click("profile-confirm-sign-out");
  await testId("login-email").waitFor();
  await page.reload();
  await testId("login-email").fill(email);
  await testId("login-password").fill(password);
  await click("login-submit");
  await heading("Dein Gespräch");
  await button("Lernprofil").click();
  await heading("Dein Lernprofil");
  await button("Konto und Einstellungen").click();
  await click("delete-account");
  await click("delete-confirm");
  await testId("login-submit").waitFor();

  assert.deepEqual(browserErrors, []);
  console.log("Browser flow passed: account, onboarding, course, tutor turn, profile, logout, sign-in and deletion.");
} finally {
  await browser.close();
}
