# Computer use: research and recommendation

Asked 2026-12-01 (review item 10): research the best way to let the agents use the computer's apps, and what frontier products do. Nothing is built yet.

## What frontier products do

- **Two ways to see the screen.** Screenshots with click-by-coordinates always work, since every app has pixels, but need a strong vision model and are slow (one screenshot per step). The **accessibility tree** (Windows UI Automation, macOS Accessibility) names each button and field, so the agent acts on "the Send button" instead of a pixel. It's text, cheaper, doesn't take over the pointer, and doesn't need a vision model. Most serious tools now use the tree first and fall back to screenshots.
- **Claude**: desktop computer use works from screenshots and coordinates; its browser use reads the page structure (the accessibility tree, forms, tabs) as well as screenshots.
- **OpenAI**: Operator ran on a screenshot model (CUA) in a cloud browser. Its browser control was folded into ChatGPT agent, which one source says was itself removed in August 2026 (unconfirmed).
- **Microsoft UFO / UFO2**: a research "desktop AgentOS" for Windows that reads the UI Automation tree and plans with a vision model.
- **Open source on Windows**: *Windows-Use* (MIT, Python) and *Windows-MCP* (an MCP server, v0.8.2, June 2026) read the UI Automation tree and work with any LLM; vision is optional and off by default. *turbo-desktop-mcp* (new, Nov 2026) sends compact tree snapshots and falls back to on-screen text recognition when an app has no tree.
- **How good it is**: still unreliable. A 2026 study of desktop agents found the best at about 50% of tasks. Small open models score far lower than frontier ones on OSWorld (the standard benchmark); vendor numbers vary and aren't directly comparable.

## What fits NexusAI

The target is good results from a low-capability model (`CLAUDE.md`). Screenshot agents need a strong vision model and many steps, which is the opposite. The accessibility tree is text, so the same harness that works for mail (small prompts, clear tool errors, paging) works here.

**Recommendation, in three small steps:**

1. **Try it as a connector first, no new code.** NexusAI already installs MCP servers. Add Windows-MCP on the corp Windows machine, set its tools to Ask, and try two real tasks (for example: open Obsidian and find a note; copy a table from Excel into a draft). This shows whether the weak model can drive the tree at all before anything is built.
2. **If it works, make it ours.** A built-in "Your apps" tool group in `policy.py` (read the window, click, type, switch app), each action through the one tool door (`_guarded`), Ask by default, YOLO honoured. Per-app allow list (Obsidian yes, banking no). Never types into password fields. A visible "Posty is using your computer" bar with Stop, and a screenshot saved per step for the chat's history.
3. **Screenshots only as a fallback**, for apps with no tree, and only when the chosen model can see images.

**Not recommended now:** a vision-first agent like Operator, or a hosted virtual machine. Both need a frontier vision model and send screens off the machine, which breaks local-first.

## The first tasks (the person, 2026-12-01)

**Logging in, completing courses, filling forms**, on the work machine. All three happen in web pages (company portals, the learning site), so this changes step 1: **a browser NexusAI drives comes first**, desktop control later. A browser page has the same kind of named-element tree (buttons, fields, links), so the weak-model argument above holds, and it works the same on Windows and Mac.

- **The browser:** a separate browser profile of NexusAI's own (Playwright with the installed Chrome or Edge), kept between runs so a sign-in lasts. The agent reads the page as its accessibility tree, acts on named elements, and saves a screenshot per step for the chat.
- **Logging in:** the agent never types or sees a password. The person signs in once in that browser (company SSO and the phone prompt are theirs); the session is reused after that. When a site asks again, the run waits with "Sign in, then Continue" in the chat and the island. Later, the system's password manager can fill it without the model seeing it.
- **Courses:** the agent can open a course, move through slides and videos, keep track of what's left across courses, take notes and summarise each module, and remind about deadlines. It stops at **quizzes, assessments and attestations** ("I confirm I completed this training"): those certify that the person did it, so the person answers them. Having an agent answer them would misstate what the person did and likely break the company's training policy.
- **Forms:** web forms on portals: the agent fills each field from memory, profile, mail and documents with a source per value (the rules in `FORM_FILLING_PLAN.md`), shows the filled form, and only the person's yes submits. File forms (.xlsx, .docx, PDF) stay on that plan.

**So the steps become:** (1) the browser tool with a kept sign-in, reading and clicking by name, every action through `_guarded` (YOLO honoured; submit and sign-in always shown); (2) forms on top of it; (3) course progress; (4) desktop apps through Windows-MCP, as above, if still wanted.

## Open questions for the person

- Which portal and course site first, so the first test is on the real thing?
- Is a third-party MCP server acceptable on the corp machine for the desktop step, or does it need a security review first?

## Sources

- [Computer use tools compared (Claude, OpenAI, Gemini)](https://hidekazu-konishi.com/entry/computer_use_tools_compared.html)
- [Best computer use MCP servers in 2026](https://pinggy.io/blog/best_computer_use_mcp_servers/)
- [Assessing computer-use agents for blind users (arXiv 2609.00524)](https://arxiv.org/html/2609.00524v1)
- [OpenAI Operator (Wikipedia)](https://en.wikipedia.org/wiki/OpenAI_Operator)
- [GUI agents and computer use: state of the art 2025–2026](https://zylos.ai/research/2026-01-09-gui-ai-agents-computer-use)
- [UFO2: the desktop AgentOS (arXiv 2504.14603)](https://arxiv.org/pdf/2504.14603)
- [Windows-Use on GitHub](https://github.com/Jeomon/Windows-Use)
- [Windows-MCP](https://dev.co/ai/mcp/windows-mcp)
- [turbo-desktop-mcp](https://agihunt.info/en/p/1a21709b09d9553fea8643f04cf)
- [Best computer use APIs in 2026](https://www.simular.ai/alternatives/computer-use-apis)
- [OSWorld-Human (MLSys 2026)](https://proceedings.mlsys.org/paper_files/paper/2026/file/5edb57c05c81d04beb716ef1d542fe9e-Paper-Conference.pdf)
- [EvoCUA (arXiv 2601.15876)](https://arxiv.org/pdf/2601.15876)
