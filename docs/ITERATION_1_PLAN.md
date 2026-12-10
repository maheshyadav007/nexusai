# Iteration 1: sections 2–8

Scope: Shell, Mail sync, Mail list, Reading, Writing, Folders and rules, Search. 75 features from `CORE_FEATURES.md`. Messages (Matrix) and search over messages wait for iteration 2.

Done when: every row in sections 2–8 is ✅, each backed by a test that runs on every change.

## Where we start

- **Missing (14):** SH-1, SH-6, ML-4, ML-5, ML-6, ML-8, ML-9, ML-12, MR-8, MW-9, MW-10, FO-7, SR-2, SR-7
- **Partly there (6):** ML-10, MR-6, MR-10, MW-3, FO-2, SR-1
- **Seen working (14):** SH-3, SH-5, SH-10, ML-1, ML-7, MR-1, MR-2, MR-9, MR-11, MW-4, MW-6, SR-4 and others, still to be proven by a test
- **Not checked (~40):** the rest

## Steps

### 1. Test data (no UI change)
- One made-up mailbox on the fake company server, with known answers: threads of 1–20 messages, quoted replies, HTML with remote images, every attachment type (PDF, DOCX, XLSX, PPTX, image, HTML, text), noisy senders for rules, names that differ from addresses.
- An answer sheet: what each search should find first, which rule files what, and so on.

### 2. Check what exists (no UI change)
- Playwright test cases for every row of 2–8, run on the test instance with the fake server and fake model.
- Result: every "not checked" row becomes ✅ or ❌. Bugs found go on the fix list.
- You get one page: each row, pass or fail, with a screenshot.

### 3. Mockups, one batch for your approval
1. **Sidebar and layout:** plain names, headings, at most 3 columns, chat covering the reader (SH-1, SH-6, FO-7)
2. **Mail list:** select, bulk bar, hover actions, one useful AI chip, filters (ML-4, 5, 6, 10, 12)
3. **Reading header:** icon actions, next/previous (MR-8, MR-10)
4. **Composer:** email look, drag-and-drop, Posty improve/shorten (MW-3, 9, 10)
5. **Search results:** names, highlighted words, recent searches (SR-2, SR-7)

### 4. Build, in this order, after approval
1. **Shell:** sidebar, layout, same page states, offline banner, keyboard (SH-1, 6, 7, 8, 9)
2. **Mail list:** selection, bulk, hover, undo, shortcuts, chip, filters (ML-4–12)
3. **Reading:** DOCX/HTML reader, next/previous, header icons (MR-6, 8, 10)
4. **Writing:** composer look, drag-and-drop, Posty in place (MW-3, 9, 10)
5. **Folders and rules:** move by drag and bulk, plain names, plus whatever step 2 found (FO-2, 7)
6. **Search:** names, highlights, recent searches (SR-2, 7)
7. **Sync:** whatever step 2 found (MA-1–6)
8. Each part ends with its tests passing and a screenshot page for you.

### 5. Close the iteration
- One pass on the real Gmail account (with your OK; nothing deleted on Google's server).
- ML-2 (100K emails smooth) with `make speed`, only if you ask.
- Changelog and guide updated, merged into main.

## Your part
- Approve the 5 mockups (step 3).
- Review the screenshot pages (end of steps 2 and 4).
- Say yes to the real-account pass at the end.
