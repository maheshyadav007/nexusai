// Capture the real isolated demo; first start tests/messenger_demo.py and Next on 4062.
import { chromium } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
const base = "http://127.0.0.1:4062";
const data = await fetch("http://127.0.0.1:4162/api/demo/scenarios").then((response) => response.json());
const folder = resolve("../.test-instance/messenger-demo/screenshots");
await mkdir(folder, { recursive: true });
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, reducedMotion: "reduce" });
const errors = [];
page.on("pageerror", (error) => errors.push(error.message));
const shots = [];
try {
  for (const [key, file] of [["developer/release-42", "release-review"], ["manager/zentrix", "posty-working"], ["manager/hiring", "posty-waiting"]]) {
    await page.goto(`${base}/messages?room=${data.rooms[key]}`);
    await page.getByTestId("messages").waitFor();
    await page.getByRole("textbox", { name: "Message the agent" }).waitFor();
    if (key === "manager/zentrix") await page.getByTestId("room-activity").filter({ hasText: "Working" }).waitFor();
    else if (key === "manager/hiring") await page.getByTestId("room-activity").filter({ hasText: "Waiting for you" }).waitFor();
    else await page.getByTestId("room-posty-reply").waitFor();
    await page.waitForTimeout(1800);
    const log = page.getByRole("log", { name: "Conversation" });
    await log.evaluate((element) => { element.scrollTop = element.scrollHeight; });
    await page.screenshot({ path: `${folder}/${file}.png`, animations: "disabled" });
    shots.push(`${folder}/${file}.png`);
    if (key === "developer/release-42") {
      const show = page.getByTestId("room-posty-reply").getByRole("button", { name: "Show details" });
      if (await show.count()) await show.click();
      await log.evaluate((element) => { element.scrollTop = element.scrollHeight; });
      await page.screenshot({ path: `${folder}/release-review-expanded.png`, animations: "disabled" });
      shots.push(`${folder}/release-review-expanded.png`);
    }
  }
  console.log(JSON.stringify({ rooms: Object.keys(data.rooms).length, messages: data.message_count, shots, errors }, null, 2));
  if (errors.length) process.exitCode = 1;
} finally { await browser.close(); }
