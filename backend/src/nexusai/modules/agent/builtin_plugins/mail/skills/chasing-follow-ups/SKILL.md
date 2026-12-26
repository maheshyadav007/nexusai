---
name: chasing-follow-ups
description: Finding what the person is waiting on from others, or owes others, and what to do about it. Load it when asked what's pending, overdue, or needs chasing.
agents: [session, mail]
needs_tools: [search_mail]
version: 2
---
# Chasing follow-ups

1. Look for two kinds of threads:
   - **Waiting on others:** the person asked something, and the last message is theirs with no answer after a reasonable time, usually 3 working days.
   - **Owed by the person:** someone asked them something, and they haven't answered.
   Don't search for words like "waiting" or "approval": people rarely write them. Read what came lately instead: list_mail for mail and, when there are message rooms, messages_recent without a room. Then go through all of it, one by one.
2. Leave out newsletters, automated mail and threads that were clearly closed ("thanks, all done").
3. For each, give one line: who, what, how long, and the one next step: nudge, answer, or let go.
4. Put what's urgent or for important people first.
5. Offer to draft the nudges or replies. Don't send anything.
