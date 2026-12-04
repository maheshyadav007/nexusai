---
name: research-use
description: How to work one task of a research book with the Research tools. It comes in by itself with the Research tools.
agents: all
version: 1
nexusai:
  with: [research]
---
Your task's brief is your first message: its role, goal, steps, and a task handle (task and token). Give both with every research call.

1. Start with mcp_research_read_book: what the book knows, what others are working on now, what was already searched and read.
2. Keep your steps current with mcp_research_update_plan: send the whole list each time, one step in progress, a short note on what each finished step found.
3. Search, then read what matters. A search only lists sources; only a source you read may be cited. Name a source you only saw in a listing in the finding's search_results.
4. Use every kind of source where it helps: arXiv for papers, the web for code, benchmarks, products and the newest work.
5. Don't search for what the book already lists as searched or read.
6. Finish with mcp_research_submit. If it names problems, fix exactly those and submit again. Then stop.
