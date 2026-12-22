import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { IMAP_PORT, MAIL_CONTROL, SMTP_PORT } from "../ports";

/** The core checks' made-up mailbox, and what's right about it (the answer sheet). Every check
 *  reads its facts from here, so a test never hard-codes what the data happens to be. */

export const ME = "tester@example.com";
export { MAIL_CONTROL as CONTROL };
const FIXTURES = join(import.meta.dirname, "..", "fixtures", "core");

export const people = {
  priya: { name: "Priya Nair", address: "pn4471@corp.example" },
  arjun: { name: "Arjun Mehta", address: "amehta@corp.example" },
  sara: { name: "Sara Kim", address: "skim@partner.example" },
  ci: { name: "Jenkins", address: "ci-noreply@build.example" },
  news: { name: "Weekly Digest", address: "digest@news.example" },
} as const;
const from = (who: keyof typeof people) => `${people[who].name} <${people[who].address}>`;

const day = (daysAgo: number, hour = 10) => {
  const date = new Date(Date.now() - daysAgo * 86_400_000);
  date.setHours(hour, 0, 0, 0);
  return date.toUTCString().replace("GMT", "+0000");
};
const file = (name: string, type: string) => [name, type, readFileSync(join(FIXTURES, name)).toString("base64")];

/** What the data holds, for the checks. */
export const answers = {
  /** A five-message conversation with Priya; its last message carries one file of each kind. */
  vendor: { subject: "Vendor review deck", messages: 5, phrase: "Quarterly vendor review" },
  attachments: [
    { name: "review.pdf", phrase: "Quarterly vendor review PDF" },
    { name: "review.docx", phrase: "Quarterly vendor review DOCX" },
    { name: "review.xlsx", phrase: "Quarterly vendor review XLSX" },
    { name: "review.pptx", phrase: "Quarterly vendor review PPTX" },
    { name: "review.html", phrase: "Quarterly vendor review HTML" },
    { name: "review.txt", phrase: "Quarterly vendor review TXT" },
    { name: "chart.png", phrase: null },
  ],
  /** Twenty messages, for collapsing older ones. */
  long: { subject: "Release train schedule", messages: 20 },
  /** HTML mail with a remote image that must not load until allowed. */
  html: { subject: "Launch photos", remote: "http://127.0.0.1:9/launch.png", link: "https://example.com/album" },
  /** Noisy automated senders, for rules. */
  ci: { subjectPrefix: "[Jenkins] Build", count: 12 },
  news: { subjectPrefix: "Weekly Digest #", count: 5 },
  /** Search: a word only in one subject, and a word only inside one attachment. */
  search: { subjectWord: "zephyr", subject: "Zephyr budget sign-off", attachmentWord: "kumquat", attachmentSubject: "Pantry order" },
  /** Plain mail from Arjun to fill the list. */
  filler: { count: 30, subjectPrefix: "Status note" },
};

/** Everything, in delivery order (oldest first). */
function mails(): Record<string, unknown>[] {
  const out: Record<string, unknown>[] = [];
  const vendorIds = Array.from({ length: answers.vendor.messages }, (_, n) => `<vendor-${n}@corp.example>`);
  vendorIds.forEach((id, n) => {
    const mine = n % 2 === 1;
    out.push({
      subject: n === 0 ? answers.vendor.subject : `Re: ${answers.vendor.subject}`,
      sender: mine ? `Tester <${ME}>` : from("priya"),
      to: mine ? people.priya.address : ME,
      body: `Message ${n + 1} about the ${answers.vendor.phrase}.\n\n${n ? `On an earlier day, someone wrote:\n> Message ${n} about the ${answers.vendor.phrase}.` : ""}`,
      message_id: id,
      in_reply_to: n ? vendorIds[n - 1] : undefined,
      references: n ? vendorIds.slice(0, n).join(" ") : undefined,
      date: day(10 - n),
      attachments: n === answers.vendor.messages - 1 ? answers.attachments.map((a) => file(a.name, a.name.endsWith(".png") ? "image/png" : a.name.endsWith(".pdf") ? "application/pdf" : a.name.endsWith(".html") ? "text/html" : a.name.endsWith(".txt") ? "text/plain" : "application/octet-stream")) : undefined,
    });
  });
  const longIds = Array.from({ length: answers.long.messages }, (_, n) => `<long-${n}@corp.example>`);
  longIds.forEach((id, n) => out.push({
    subject: n === 0 ? answers.long.subject : `Re: ${answers.long.subject}`,
    sender: n % 2 ? from("arjun") : from("priya"),
    to: ME,
    cc: n % 2 ? people.priya.address : people.arjun.address,
    body: `Train update ${n + 1}.`,
    message_id: id,
    in_reply_to: n ? longIds[n - 1] : undefined,
    references: n ? longIds.slice(0, n).join(" ") : undefined,
    date: day(30 - n, 9),
  }));
  out.push({
    subject: answers.html.subject,
    sender: from("sara"),
    body: "Photos from the launch.",
    html: `<p>Photos from the launch.</p><img src="${answers.html.remote}" alt="launch"><p><a href="${answers.html.link}">Full album</a></p>`,
    date: day(2),
  });
  for (let n = 1; n <= answers.ci.count; n++) {
    out.push({ subject: `${answers.ci.subjectPrefix} #${100 + n} passed`, sender: from("ci"), body: "All checks passed.", headers: { "Auto-Submitted": "auto-generated" }, date: day(12 - n, 3) });
  }
  for (let n = 1; n <= answers.news.count; n++) {
    out.push({ subject: `${answers.news.subjectPrefix}${n}`, sender: from("news"), body: "This week's reading.", headers: { "List-Unsubscribe": "<mailto:unsub@news.example>", "List-Id": "digest.news.example" }, date: day(35 - n * 7, 7) });
  }
  out.push({ subject: answers.search.subject, sender: from("arjun"), body: "Can you sign off the zephyr budget by Friday?", date: day(4) });
  out.push({ subject: answers.search.attachmentSubject, sender: from("sara"), body: "List attached.", attachments: [["pantry.txt", "text/plain", Buffer.from("Rice, lentils and one kumquat.").toString("base64")]], date: day(5) });
  for (let n = 1; n <= answers.filler.count; n++) {
    out.push({ subject: `${answers.filler.subjectPrefix} ${n}`, sender: from("arjun"), body: `Note number ${n}.`, date: day(60 - n, 11) });
  }
  return out;
}

export const total = () => mails().length;
/** Conversations: vendor, long, html, each CI build, each digest, two search mails, the filler. */
export const threadCount = 3 + answers.ci.count + answers.news.count + 2 + answers.filler.count;

const post = async (request: APIRequestContext, path: string, data: unknown = {}) => {
  const response = await request.post(path, { data });
  expect(response.ok(), await response.text()).toBe(true);
  const text = await response.text();
  return text ? JSON.parse(text) : {};
};
export { post };

/** A Home of the given name with the mailbox connected and fully synced. Delivers the mail once
 *  per run of the fake server (it remembers nothing between runs). */
export async function openCoreHome(request: APIRequestContext, name = "Core") {
  const chosen = await request.post("/api/home/choose", { data: { path: `${process.env.E2E_HOME}/${name}` } });
  if (!chosen.ok()) expect((await chosen.json()).code).toBe("home.already_open");
  await post(request, "/api/commands/onboarding.finish");
  const status = await post(request, "/api/queries/mail.status");
  if (status.state !== "live") {
    for (const mail of mails()) await post(request, MAIL_CONTROL, mail);
    await post(request, "/api/commands/mail.accounts.save", { name: "core", profile: { label: "Work", imap: { host: "127.0.0.1", port: IMAP_PORT, secure: false }, smtp: { host: "127.0.0.1", port: SMTP_PORT, secure: false }, auth: { user: ME } }, password: "test-password" });
  }
  await expect.poll(async () => (await post(request, "/api/queries/mail.status")).state, { timeout: 60_000 }).toBe("live");
  await expect.poll(async () => (await post(request, "/api/queries/threads.list", { folder: "all", limit: 500 })).threads.length, { timeout: 60_000 }).toBeGreaterThanOrEqual(threadCount);
}

/** The id of the conversation with this exact subject (first message's subject). */
export async function threadId(request: APIRequestContext, subject: string): Promise<number> {
  let id = 0;
  await expect.poll(async () => {
    const rows = (await post(request, "/api/queries/threads.list", { folder: "all", limit: 500 })).threads as { subject: string; id: number }[];
    id = rows.find((row) => row.subject === subject || row.subject === `Re: ${subject}`)?.id ?? 0;
    return id;
  }).toBeGreaterThan(0);
  return id;
}

/** A screenshot for the review page, named by feature ID. */
export const shot = (page: Page, id: string) => page.screenshot({ path: `test-results/core/shots/${id}.png` });

/** A feature only a person can judge (how it looks): the test passes once the screen is there,
 *  and the report marks it for review with its screenshot. */
export async function review(page: Page, id: string, note: string) {
  test.info().annotations.push({ type: "review", description: note });
  await shot(page, id);
}

/** Waits until the page has finished loading and taking input (a key pressed earlier is lost). */
export async function settle(page: Page) {
  await page.waitForFunction(() => document.readyState === "complete");
  await page.waitForTimeout(800);
}

/** The list only draws rows on screen, so an older one is found through the folder's filter box. */
/** The folder filter waits behind its icon in the list header. */
export async function openFilter(page: Page) {
  const box = page.getByRole("searchbox", { name: "Filter this folder" });
  if (!(await box.isVisible())) await page.getByRole("button", { name: "Filter this folder" }).click();
}

export async function findRow(page: Page, subject: string) {
  await openFilter(page);
  await page.getByRole("searchbox", { name: "Filter this folder" }).fill(subject);
  const row = page.getByTestId("thread-row").filter({ hasText: new RegExp(`${subject.replace(/[[\]#]/g, "\\$&")}(?!\\d)`) });
  await expect(row).toHaveCount(1);
  return row;
}
