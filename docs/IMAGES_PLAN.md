# Models see pictures: Gemini first, then the browser

Status, 2026-12-23: **steps 1 and 3 built, asked for by the person** (item 76 in `TODO.md`), for ChatGPT, Claude and Gemini, tested without a real model. How they differ from the plan below:

- **ChatGPT and Claude too, not Gemini first** (the person, 2026-12-23). ChatGPT gets `input_image`; Claude Code gets one `stream-json` message with image blocks. The internal server doesn't, because the app can't tell whether its model sees.
- **No new permission.** What the person attaches goes. A browser screenshot follows the Browser integration's own switch and tool setting, as decided for every integration's tools the same day. Pictures are never masked or held back, whatever the masking rules (the person, 2026-12-23).
- **The agent decides when to look**, from the browser skill's rules (no name, a chart or map, something missing from the text, a click that changed nothing). The app's own rules in §5 (looking for a canvas, spotting unnamed buttons) are the next step if a real try shows the model doesn't look when it should.
- **A screenshot is kept in memory only**, the newest for each chat, and the browser server's own copy is removed at once.
- Steps 2 (mail and documents) and 4 (scanned PDFs) were built 2026-12-24, in [`READ_FILES_PLAN.md`](READ_FILES_PLAN.md): pages are drawn by the app and sent as pictures, which every model that sees takes, instead of as a PDF.

The plan as written 2026-12-22: Corrected 2026-12-23: Kept private mail is hidden from the AI's automatic work, not secret, so its pictures follow the same permission.

## 1. In short

- A message or a tool result can carry a **picture by reference** (its document key or file). The picture itself is read only at the moment of sending, in `gateway.py`.
- Only a model that can see gets it. Every other model gets the same words as today.
- What the person attaches goes. A picture an agent wants to look at follows a new permission, **Look at pictures**: Off, Ask (default) or Allow.
- In the browser, the page's text comes first. The app, not the model, adds a screenshot when the text is missing something.

## 2. What exists today

| Piece | Where | What it means here |
|---|---|---|
| A message to a model is text and tool calls only | `agent/providers.py:118` `Message` | Needs one more field |
| Gemini's request has text, tool calls and tool results only | `agent/gemini_api.py:471` `_contents` | The only place that needs Google's format |
| Masking, routing and the call record are in one place | `agent/gateway.py:223`, `:354`, `:426`, `:440` | The one door pictures go through too |
| Masking works on patterns in text. As shipped: email addresses, Samsung links and hosts, phone numbers | `agent/guard.py:124` | It can't see into a picture |
| LangChain messages are turned into ours, text only | `agent/model.py:53` `to_messages` | Must pass the reference on |
| Older tool results are cleared, older messages trimmed | `agent/context.py:131`, `:513` | A reference on an old tool result is cleared with it |
| The chat's + menu already uploads any file and attaches it | `ChatControls.tsx:120`, `agent/runtime.py:1839` | An attached picture arrives today as an empty document |
| A picture has no text: "Text in images can't be read yet." | `mail/extract.py:111` | The agent is told this by `read_document` (`agent/tools.py:3879`) |
| A picture's bytes can already be fetched by document key | `documents/module.py:738` `document_file` | Reuse |
| Pictures pasted inside a mail aren't documents, and agents aren't told about them | `documents/module.py:86`, `agent/tools.py:2361` | They need listing, or an agent can't ask for one |
| A connector's answer keeps its text and drops everything else | `connectors/client.py:141` | Drops a screenshot even if the server sends it |
| The browser server is told to leave pictures out | `connectors/local.py:225` | One option to change |
| The browser skill says "You can't see the page" | `browser-use/SKILL.md` | Needs a line for models that see |

**Checked on this computer** with the pinned browser server (0.0.86) and a made-up page, no model involved:

- A button with no name shows in the page text as `button [ref=e3]`: it can be spotted, and it can be clicked.
- A **canvas, and a picture with no description, aren't in the page text at all.** The text gives no hint that something is missing, so neither a model nor a rule reading it can know. The page has to be asked.
- With `boxes: true`, the page text also gives each part's position, so what is seen in a screenshot can be matched to a ref.
- A screenshot is saved to `scratch/browser` **even with pictures left out**, and nothing in NexusAI clears that folder.

The task named `backend/tests/fake_gemini.py`. It doesn't exist on this branch: the fake is `FakeGoogle` in `backend/tests/test_gemini_api.py:89`. Step 1 moves it to its own file so other tests can use it.

## 3. What Google says

NexusAI calls **Code Assist** (`cloudcode-pa.googleapis.com/v1internal`), the service Gemini CLI uses. Google publishes no picture limits for it that I could find. The figures below are for the public Gemini API, whose request format Code Assist wraps.

| | |
|---|---|
| Formats | PNG, JPEG, WEBP, HEIC, HEIF in a message ([images](https://ai.google.dev/gemini-api/docs/generate-content/image-understanding)). In a tool result: PNG, JPEG, WEBP, and PDF ([function calling](https://ai.google.dev/gemini-api/docs/generate-content/function-calling)) |
| Size | 20 MB for the whole request when pictures are sent inside it (same images page) |
| Tokens, Gemini 3 and 4 | At most about 1,120 a picture by default; 280 low, 560 medium, 2,240 ultra high, which Google suggests for computer use ([media resolution](https://ai.google.dev/gemini-api/docs/generate-content/media-resolution)) |
| Tokens, Gemini 2.5 | 258 for a small picture, else 258 a tile, up to about 2,000 |
| Scanned PDF, Gemini 3 and 4 | About 560 tokens a page by default |
| In tool results | Gemini 3 and later take a picture inside the tool's answer (`functionResponse.parts`). Google Cloud's page still calls this [a preview](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/tools/function-calling) |
| Code Assist | Gemini CLI's source puts pictures inside the tool's answer for Gemini 3, and beside it for older models ([code](https://github.com/google-gemini/gemini-cli/blob/main/packages/core/src/utils/generateContentResponseUtilities.ts)) |

**Not confirmed:** that Code Assist has the same size limit and token counts; that this company's licence and project accept pictures; how a picture counts toward its quota. Only a real call can tell (§8).

## 4. The smallest design

**One new field.** `Message.pictures` is a list of references: where the picture is, its name and its type. In LangChain it travels as `additional_kwargs` on a message and as `artifact` on a tool result, so saved chats hold a short reference and never the picture. It's never read out of text: a mail could otherwise name a file and have it sent.

**The gateway does the rest**, after it has picked the model:

1. `provider.sees(model)`: yes for Gemini, no for the others until each is added and tested.
2. If no, the reference is dropped and the words go as today.
3. If yes, it reads the picture, checks it's still allowed (§6), and turns it the right way up, shrinks it to 2,048 pixels on the long side and saves it afresh as PNG or JPEG. That keeps it small, removes hidden data such as where a photo was taken, and makes BMP, GIF and TIFF work. Pillow does this. It's already installed through `python-pptx` and would be pinned as our own.
4. `gemini_api._contents` writes it: `inlineData` before the text in a message; inside `functionResponse` for Gemini 3 and later, beside it for 2.5.

A picture that can't be opened, HEIC included at first, says so in words. The run goes on.

**Where pictures come from**

- **Attached in chat:** `runtime.py` keeps the references with the turn, beside `attached`, so Try again and a restart still have them.
- **In mail and documents:** `read_document` on a picture returns its name and the picture. `read_thread` also lists pictures pasted inside a mail, but not signatures and logos, which the app already tells apart.
- **From the browser:** §5.

Mail judging (the Mail agent on new mail) stays text only. It runs on every mail with nobody watching, so it's the wrong place to start.

**Not covered:** pictures inside Word, PowerPoint or Excel files, Windows apps, and rooms.

## 5. In the browser

Text first, always. **The app decides when a screenshot is needed**, by fixed rules, because a small model won't notice what the text leaves out:

| Rule | How it's known |
|---|---|
| The page has something big that the text can't show | After a snapshot, the app runs one fixed, read-only check in the page: is there a visible canvas, or a picture with no description, covering more than an eighth of the window? |
| A button or link has no name | The page text has a clickable part with a ref and no name |
| A step didn't work | The same action failed twice, or the page text is unchanged after a click |
| The agent asks | `browser_take_screenshot`, which it already has |

When a rule matches, the screenshot is added to the tool's answer with a short reason ("2 buttons have no name, so here is the page"). For unnamed buttons, the page text is taken with positions, so the agent still clicks a **ref**. The same page is never sent twice: the app compares the page text and the window with the last one sent.

Changes: `--image-responses allow`; `connectors/client.py` keeps picture blocks from the built-in browser only; the skill gets a short part shown only to a model that sees. A model that can't see is never sent a screenshot, and the checks don't run for it.

**Clicking by position**, for a map or a drawing where nothing has a ref, needs six more mouse tools (`--caps vision`) and turning Gemini's 0–1000 positions into pixels. Left for later (§9, question 4): seeing a canvas comes first, clicking inside it second.

## 6. Privacy

A picture can show a phone number, an address or an ID card, and masking won't catch it. A screenshot of a signed-in page shows in full what the page text would have masked.

| Option | For | Against |
|---|---|---|
| A. Pictures go like text | Simplest | Unmasked data leaves without the person knowing |
| B. Ask for every picture | Safest | Tiring; a browser job would stop again and again |
| **C. Attached ones go. Others follow a permission: Off, Ask, Allow** | The person's own act is the yes; the rest is one switch, like every other tool | Allow still means unmasked |
| D. Read the text on this computer, black out what the rules match | Closest to masking | Needs local text reading (OCR), which was put off, and it will miss some |

**Recommended: C, with Ask as the default.** It fits what was decided before: YOLO and Allow are followed, with no hard-coded asks. In detail:

- The ask says where the picture is from and that **details in it aren't masked**. "Allow for this chat" covers the rest of that job. Today that choice doesn't hold once a chat has read mail (`agent/policy.py`, `can_remember`), so this permission needs to be named there as one that does.
- A page picture and a mail picture use the same permission.
- **Kept private mail is hidden from the AI's automatic work, not secret** (the person, 2026-12-22). When the person asks, an agent may look at a picture in it under the same permission, as it may read the mail. Work nobody asked for (sorting, the brief, Night shift) skips it, and the gateway checks that again before sending.
- If any masking rule is set to Block, only attached pictures go, because the app can't check a picture for it. None is set to Block as shipped.
- A picture is someone else's words: the chat is marked as having read outside content, as for mail.

## 7. Cost, context and what's kept

**Cost.** About 1,120 tokens a picture, **on every call it's part of**. In a 30-step browser job with a screenshot at each step, keeping them all would send about 520,000 tokens; keeping only the newest sends about 34,000.

**Leaving the context.** Decided at sending, newest first:

- Browser: only the newest screenshot.
- Others: the newest three, matching `keep_recent = 3` for tool results.
- No more than 14 MB of pictures in one request, which stays under 20 MB once encoded.
- An older one becomes a line: "Picture not shown again: invoice.png. Open it with read_document u:3." The agent can bring it back.

**Kept on disk**

| | |
|---|---|
| Attached and mail pictures | Nothing new: they're already in Documents or the mail |
| Screenshots | Deleted when the run ends. On start, leftovers from a crash are deleted too |
| Saved chats | The reference only |
| The call record (`model_calls.layers`) | One line: name, type, size and a fingerprint. Never the picture |
| Logs | Number of pictures and their size. Never names or pictures |

## 8. Steps

All tests use the fake Gemini, so they cost nothing.

| Step | What | Done when |
|---|---|---|
| **1. Attached pictures** | The field, `sees`, reading and shrinking, Gemini's format, the record, leaving the context | The fake Gemini receives a picture attached in chat as `inlineData`, before the text. A photo's location data is gone. Try again sends it again. With four attached one by one, the first is a line of text on the last call. The picture's bytes are in no database table or log. ChatGPT, Claude and the company server get exactly the request they get today |
| **2. Pictures in mail and documents** | `read_document`, `read_thread`'s list, the permission | On Ask, nothing is sent until Yes; on Off, the agent is told so; on Allow and YOLO it goes. It arrives inside the tool's answer for Gemini 3 and beside it for 2.5. A picture from Kept private mail goes under the same permission when the person asked, and never in work that starts by itself. A pasted picture is listed, a signature logo isn't |
| **3. Browser screenshots** | §5 | On made-up local pages: a page with good text sends no screenshot; an unnamed button, a large canvas and a click that does nothing twice each send one, once. Only the newest is in the next request. The files are gone after the run. A model that can't see is sent no screenshot |
| **4. Scanned PDFs** | A PDF with no text goes as a PDF, first 10 pages, through the same field | The fake Gemini receives 10 pages of a 12-page scan, and the agent is told 2 were left out and how to ask for them |

The chat already shows an attached file's name. Showing small pictures in the chat, and the new permission's row and ask, are screen changes: **mockup first**. Each step also adds its row to the core feature list, with its check.

**On the real model, only with the person's OK**, on made-up pictures and the company account:

1. One small picture, one question. Does Code Assist accept it, and how many tokens does it report?
2. One picture inside a tool's answer, and one at the full 2,048 pixels.
3. Three browser tasks that fail on text alone (an unnamed icon, a chart drawn on a canvas, a pop-up in the way), each with and without the screenshot. Step 3 is worth keeping only if these pass with it.

The first two are three calls, best made right after step 1, because a "no" from Code Assist stops the plan.

## 9. Questions for the person

1. **What may be sent?** Recommended: what you attach goes; anything an agent finds asks first, with Allow and Off in Settings (§6, C).
2. **Which model after Gemini?** Recommended: ChatGPT. Then the company server, behind a switch, because the app can't tell whether its model sees. Claude last. How each takes pictures on the route this app uses isn't checked yet.
3. **Scanned PDFs too?** Recommended: yes, as step 4. It's the same field, about 5,600 tokens for 10 pages. Scans are often IDs and contracts, so they ask first as well.
4. **Clicking by position on maps and drawings?** Recommended: not yet. See first how far screenshots with refs get.
