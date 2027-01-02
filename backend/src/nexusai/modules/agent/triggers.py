"""Starts agents. A message, an event and the clock all arrive here as the same kind of start."""

import json
import threading
import time
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog

from nexusai.contracts.agent import SaveTrigger, Trigger, TriggerChoice, TriggerList
from nexusai.contracts.events import AppEvent
from nexusai.kernel.database import Migration
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import (
    attached,
    briefs,
    bulk_learning,
    cards,
    channel,
    gateway,
    mail_agent,
    monitor,
    night_shift,
    providers,
    routines,
    scheduler,
    task_runs,
    team,
    wait_checks,
    wakeups,
)
from nexusai.modules.agent.context import TurnRequest
from nexusai.modules.agent.prompt_data import untrusted
from nexusai.modules.agent.waits import mail_matches
from nexusai.modules.mail import accounts, mentions, sorting

log = structlog.get_logger()
MIGRATION = Migration(
    "agent_triggers_table_001",
    """
CREATE TABLE agent_triggers (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL, agent TEXT NOT NULL, event TEXT NOT NULL, prompt TEXT NOT NULL DEFAULT '',
  session TEXT, enabled INTEGER NOT NULL DEFAULT 1, token_limit INTEGER NOT NULL DEFAULT 0, context_mode TEXT, keep_messages INTEGER, created TEXT);
INSERT INTO agent_triggers (id, title, kind, agent, event, enabled) VALUES
  ('mail-received', 'Mail agent, on new mail', 'mail', 'mail', 'mail.needsTriage',
   COALESCE((SELECT value = '1' FROM agent_defaults WHERE key = 'live_mail_enabled'), 1));
DELETE FROM agent_defaults WHERE key = 'live_mail_enabled';
""",
)
MATCH_MIGRATION = Migration(
    "agent_triggers_match_001",
    # A routine on mail can say which mail: from whom, a subject, words in it.
    """
ALTER TABLE agent_triggers ADD COLUMN match_from TEXT NOT NULL DEFAULT '';
ALTER TABLE agent_triggers ADD COLUMN match_subject TEXT NOT NULL DEFAULT '';
ALTER TABLE agent_triggers ADD COLUMN match_words TEXT NOT NULL DEFAULT '';
""",
)
MATCH_ME_MIGRATION = Migration(
    "agent_triggers_match_me_001",
    # "When an email mentions me": the person's own names, from who they said they are.
    "ALTER TABLE agent_triggers ADD COLUMN match_me INTEGER NOT NULL DEFAULT 0;",
)
EVENT_CHOICES = {
    "mail.received": "Any new mail arrives",
    "mail.urgent": "Important mail arrives",
}
CUSTOM = "custom"
CUSTOM_AGENT = "scheduled"
EVENT_ORIGIN = "event"
# A burst is one run, and it reads only this many of the conversations that set it off.
MOST_THREADS_PER_RUN = 3
# How often open tasks are looked at for leases and due times.
TASK_CHECK_SECONDS = 60
SCHEDULE_TRIGGER = "schedule"
HOURLY_KIND = "mail-hourly"
BRIEF_KIND = scheduler.BRIEF_KIND
# How long the morning brief waits for Night shift, so it can use what was learned.
BRIEF_WAITS = timedelta(minutes=10)
LOOPS_CHECKED = "mail_loops_checked"
FIRST_BRIEF = "mail_first_brief_queued"
CATEGORIES_TIDIED = "mail_categories_tidied"
SCHEDULE_AGENTS = {"daily-prep": "daily-prep", BRIEF_KIND: "daily-prep", "prompt": "scheduled"}
SCHEDULE_ORIGIN = "schedule"
LAST_DIGEST = "last_digest"
LAST_DIGEST_ID = "last_digest_id"


INTERVIEW_STARTED = "interview_started"
INTERVIEW_AGENT = "interview"


def line_up_schedule(ctx: Context, event: str, schedule: int, manual: bool = False) -> None:
    """Puts a due routine in line. It's saved, so it starts after a restart too."""
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "INSERT OR IGNORE INTO trigger_runs (trigger, event, time, status, schedule, manual)"
            " VALUES (?, ?, ?, 'pending', ?, ?)",
            (SCHEDULE_TRIGGER, event, mail_agent._now(), schedule, int(manual)),
        )


# The longest wait between tries, in triage_retry_seconds: a used-up plan can take hours to reset.
MOST_RETRY_WAITS = 15


class Triggers:
    """One thread hands out the waiting work. It never waits on a run: a finished run wakes it."""

    def __init__(self, ctx: Context, runtime: Any) -> None:
        self.ctx = ctx
        self.runtime = runtime
        self.config = ctx.config.agent
        self.wake = threading.Event()
        self.stopping = threading.Event()
        self.lock = threading.RLock()
        self.waiting_for_model: str | None = None
        self.retry_at = 0.0
        # Tries in a row that found no model. Each waits twice as long as the one before.
        self.holds = 0
        self.told = False
        # Set when an hourly run comes due, so mail that's been held can go.
        self.release_mail = False
        # What waits in message rooms is looked at after a restart or a hold, not on every tick:
        # what the person stopped stays stopped.
        self.rooms_waiting = True
        self.thread = threading.Thread(target=self._loop, daemon=True, name="triggers")
        self.night = night_shift.NightShift(
            ctx, model_ready=self._model_ready, hold=self.hold_for_model, settle=self._night_settled
        )
        self.arrivals = wait_checks.Checker(ctx, runtime, self.wake.set)

    def start(self) -> None:
        mail_agent.ensure_session(self.ctx)
        self.runtime.on_turn_end = self.turn_ended
        self.runtime.on_hold = self.hold_for_model
        self._requeue_unfinished()
        self._tidy_categories_once()
        self._catch_up_once()
        self.thread.start()
        self.wake.set()

    def stop(self) -> None:
        self.stopping.set()
        self.wake.set()
        self.thread.join(timeout=10)
        self.night.stop()
        self.arrivals.stop()
        self.runtime.on_turn_end = None
        self.runtime.on_hold = None

    def _catch_up_once(self) -> None:
        """Once past mail is learned: open loops and a first brief.

        Grouped learning always leaves a review row, and this used to stop at any row, so new
        accounts never got these and waited until the next morning for a brief."""
        ctx = self.ctx
        if mail_agent.learning_state(ctx) != "done" or ctx.bus.db.fetch_all(
            "SELECT 1 FROM mail_learning_reviews WHERE state != 'done' LIMIT 1"
        ):
            return
        if not mail_agent._setting(ctx, LOOPS_CHECKED):
            mail_agent._set(ctx, LOOPS_CHECKED, mail_agent._now())
            mail_agent.look_for_open_loops(ctx)
        # Called on every tick, so it's queued once and not again while it waits to run.
        if not mail_agent._setting(ctx, FIRST_BRIEF):
            mail_agent._set(ctx, FIRST_BRIEF, mail_agent._now())
            brief = ctx.bus.db.fetch_all(
                "SELECT id FROM schedules WHERE kind = ? AND enabled = 1 LIMIT 1", (BRIEF_KIND,)
            )
            ran = ctx.bus.db.fetch_all(
                "SELECT 1 FROM trigger_runs r JOIN schedules s ON s.id = r.schedule WHERE s.kind = ? LIMIT 1",
                (BRIEF_KIND,),
            )
            # A new account gets today's brief now, rather than waiting for tomorrow's.
            if brief and not ran:
                self.fire_schedule(f"first-brief-{mail_agent._now()}", brief[0]["id"])

    def _tidy_categories_once(self) -> None:
        ctx = self.ctx
        if mail_agent._setting(ctx, CATEGORIES_TIDIED):
            return
        mail_agent._set(ctx, CATEGORIES_TIDIED, mail_agent._now())
        mail_agent.tidy_categories(ctx)

    def _requeue_unfinished(self) -> None:
        """Runs that were started but whose turn never got going go back in line."""
        # A crash can happen after a turn commits its result but before its queue
        # listener settles the run. Reconcile that outcome instead of executing it again.
        closed = self.ctx.bus.db.fetch_all(
            "SELECT DISTINCT r.turn FROM trigger_runs r JOIN agent_turns t ON t.id=r.turn WHERE r.status='running' AND t.closed=1"
        )
        for row in closed:
            parts = self.ctx.bus.db.fetch_all(
                "SELECT part FROM agent_parts WHERE turn=? ORDER BY id", (row["turn"],)
            )
            error = None
            for saved in parts:
                part = json.loads(saved["part"])
                if part.get("type") in {"error", "abort"}:
                    error = part.get("errorText") or "Run stopped before completion."
            self.turn_ended(row["turn"], error)
        with self.ctx.bus.db.transaction() as tx:
            tx.execute(
                "UPDATE agent_channel SET state='blocked',outcome='Interrupted before a verified outcome. Review before retrying.' WHERE state IN ('running','acknowledged') AND owner_turn NOT IN (SELECT id FROM agent_turns WHERE closed=0)"
            )
            tx.execute(
                "UPDATE trigger_runs SET status = 'pending', turn = NULL, session = NULL WHERE status = 'running'"
                " AND (turn IS NULL OR turn NOT IN (SELECT id FROM agent_turns WHERE closed = 0))"
            )

    # What sets work going

    def fire_schedule(self, event: str, schedule: int, manual: bool = False) -> None:
        line_up_schedule(self.ctx, event, schedule, manual)
        self.wake.set()

    def on_event(self, event: AppEvent) -> None:
        """Whichever triggers people have set up for this event. Each event counts once, and one
        that names which mail starts only for mail that matches."""
        rows = [
            row
            for row in self.ctx.bus.db.fetch_all(
                "SELECT id, match_from, match_subject, match_words, match_me FROM agent_triggers"
                " WHERE kind = ? AND enabled = 1 AND event = ?",
                (CUSTOM, event.type),
            )
            if mail_matches(
                self.ctx.bus.db, row, event.payload, mentions.load(self.ctx.config.home)
            )
        ]
        if not rows:
            return
        with self.ctx.bus.db.transaction() as tx:
            for row in rows:
                tx.execute(
                    "INSERT OR IGNORE INTO trigger_runs (trigger, event, time, status, thread)"
                    " VALUES (?, ?, ?, 'pending', ?)",
                    (row["id"], event.id, mail_agent._now(), event.payload.get("thread_id")),
                )
        self.wake.set()

    def run_mail_now(self) -> str:
        """For the Run now button: does what the hourly run would, without waiting for the hour."""
        chosen = mail_agent.mode(self.ctx)
        if chosen == "hourly" or mail_agent.waiting_count(self.ctx):
            if not mail_agent.waiting_count(self.ctx):
                return "nothing"
            self.release_mail = True
            self.tick()
            return "started"
        return "started" if self._start_digest() else "nothing"

    # Handing out work

    def _loop(self) -> None:
        while not self.stopping.is_set():
            # Open tasks have leases and due times, so they need a look now and then.
            # The monitor and open tasks need a look at least once a minute.
            timeout = (
                self.config.triage_retry_seconds if self.waiting_for_model else TASK_CHECK_SECONDS
            )
            self.wake.wait(self.arrivals.look_within(timeout))
            self.wake.clear()
            if self.stopping.is_set():
                return
            try:
                self.tick()
            except Exception:
                log.exception("triggers_failed")
                self.waiting_for_model = "Background work will retry after a temporary failure."
                self.retry_at = time.monotonic() + self.config.triage_retry_seconds

    def tick(self) -> None:
        with self.lock:
            self.arrivals.start()
            self._start_mail()
            self._start_rooms()
            self._start_pending_digests()
            # Live mail has priority; background categories age by their oldest pending input.
            waiting = []
            for key, start in (
                ("schedule", self._start_schedules),
                ("custom", self._start_custom),
                ("task", self._start_tasks),
            ):
                if key == "task":
                    oldest = self.ctx.bus.db.fetch_all(
                        "SELECT MIN(updated) oldest FROM team_tasks WHERE wake IS NOT NULL"
                    )[0]["oldest"]
                elif key == "schedule":
                    oldest = self.ctx.bus.db.fetch_all(
                        "SELECT MIN(time) oldest FROM trigger_runs WHERE trigger='schedule' AND status='pending'"
                    )[0]["oldest"]
                else:
                    oldest = self.ctx.bus.db.fetch_all(
                        "SELECT MIN(r.time) oldest FROM trigger_runs r JOIN agent_triggers t ON t.id=r.trigger WHERE t.kind='custom' AND r.status='pending'"
                    )[0]["oldest"]
                waiting.append((oldest or "9999", key, start))
            for _, _, start in sorted(waiting, key=lambda item: (item[0], item[1])):
                start()
            self._start_wrap_up()
            self._start_interview()
            self._catch_up_once()

    def consider_learning(self, history_finished: bool = False) -> None:
        """Starts reading past mail once there's enough, or once no more is coming."""
        with self.lock:
            if not mail_agent.enabled(self.ctx) or not mail_agent.learn_count(self.ctx):
                return
            # Only completed download/import events start learning. Individual chunks are not
            # independent arrivals, and must not start per-email work or partial interviews.
            if not history_finished:
                return
            # A new Home sorts its mail first, so the AI never reads what the person keeps from
            # it. The grouping starts now, so the page is ready when they open it.
            if not mail_agent.learning_state(self.ctx) and not sorting.decided(self.ctx):
                sorting.prepare(self.ctx)
                return
            if mail_agent.learning_state(self.ctx) in {"reading", "wrapping"}:
                mail_agent._set(self.ctx, "mail_bulk_pending", "1")
            else:
                mail_agent.queue_learning(self.ctx)

        self.wake.set()

    def _start_wrap_up(self) -> None:
        """Past mail is read, so the notes get tidied and the person is told what was learned."""
        ctx = self.ctx
        held_turn = mail_agent.learning_turn(ctx)
        if (
            mail_agent.learning_state(ctx) == "wrapping"
            and held_turn
            and not ctx.bus.db.fetch_all("SELECT 1 FROM agent_turns WHERE id=?", (held_turn,))
        ):
            mail_agent.set_learning_state(ctx, "reading")
        if mail_agent._setting(ctx, "mail_bulk_pending") == "1" and mail_agent.learning_state(
            ctx
        ) not in {"reading", "wrapping"}:
            mail_agent._set(ctx, "mail_bulk_pending", "0")
            mail_agent.queue_learning(ctx)
        if mail_agent.learning_state(ctx) == "reading" and ctx.bus.db.fetch_all(
            "SELECT 1 FROM mail_learning_batches LIMIT 1"
        ):
            if (
                mail_agent._setting(ctx, "mail_bulk_pending") == "1"
                and not mail_agent.has_learning_waiting(ctx)
                and self.runtime.active_turn(mail_agent.SESSION_ID) is None
            ):
                mail_agent._set(ctx, "mail_bulk_pending", "0")
                bulk_learning.queue(ctx)
            bulk_learning.finish_or_ask(ctx)
            if (
                mail_agent._setting(ctx, "mail_bulk_pending") == "1"
                and mail_agent.learning_state(ctx) != "reading"
            ):
                self.wake.set()
            return
        if mail_agent.learning_state(ctx) != "reading":
            return
        if mail_agent.learning_progress(ctx)[0] < mail_agent.learning_progress(ctx)[1]:
            return
        if self.runtime.active_turn(mail_agent.SESSION_ID) is not None or not self._model_ready():
            return
        # Reading past mail ends here: what it learned is in setup's memory rows (decision 18).
        mail_agent.set_learning_state(ctx, "done")
        self._catch_up_once()

    def _start_interview(self) -> None:
        """Once, after reading past mail, so its questions can be about this person's actual mail."""
        ctx = self.ctx
        review = ctx.bus.db.fetch_all(
            "SELECT * FROM mail_learning_reviews WHERE account=?",
            (accounts.current_account(ctx.config),),
        )
        session = review[0]["interview"] if review else mail_agent._setting(ctx, INTERVIEW_STARTED)
        # One first meeting. One the person started from Getting started counts too: starting
        # another here, after their mail was read, gave them the same meeting twice.
        if not session:
            started = ctx.bus.db.fetch_all(
                "SELECT id FROM agent_sessions WHERE agent = ? ORDER BY created LIMIT 1",
                (INTERVIEW_AGENT,),
            )
            if started:
                mail_agent._set(ctx, INTERVIEW_STARTED, started[0]["id"])
                return
        if review and review[0]["state"] == "failed":
            # Failed learning used to hold the first meeting until someone retried it. The meeting
            # is about the person, so it goes ahead now; group questions follow a successful retry.
            if mail_agent._setting(ctx, INTERVIEW_STARTED):
                return
            review = []
            session = None
        elif review:
            if review[0]["state"] != "asking":
                return
        elif mail_agent.learning_state(ctx) != "done":
            return
        if session:
            state = ctx.bus.db.fetch_all("SELECT status FROM agent_sessions WHERE id=?", (session,))
            if (
                not state
                or state[0]["status"] != "done"
                or ctx.bus.db.fetch_all(
                    "SELECT 1 FROM agent_turns WHERE session=? LIMIT 1", (session,)
                )
            ):
                return
        if not self._model_ready():
            return
        retrying = bool(session)
        session = str(
            session
            or self.runtime.create(
                cards.name(self.ctx.bus.db, INTERVIEW_AGENT), [], INTERVIEW_AGENT
            ).id
        )
        mail_agent._set(ctx, INTERVIEW_STARTED, session)
        request = mail_agent.interview_turn(ctx, session)
        if review:
            unclear = [
                dict(row)
                for row in ctx.bus.db.fetch_all(
                    "SELECT id,sender,subject,note,importance FROM mail_learning_groups WHERE account=? AND uncertain=1 ORDER BY id",
                    (accounts.current_account(ctx.config),),
                )
            ]
            unclear = bulk_learning.alias_interview_groups(ctx, session, unclear)
            request = replace(
                request,
                task=(request.task or "")
                + "\nAsk at most three questions, only about these new uncertainties. Notes are guesses. After their explicit answers, call apply_mail_learning_answers using only the supplied group ids and their chosen importance. Then tell them the rest keep their guesses, which they can confirm from Getting started on Today.\n"
                + untrusted(json.dumps(unclear)),
                context={
                    **(request.context or {}),
                    "account": accounts.current_account(ctx.config),
                    "senders": [group["sender"] for group in unclear],
                },
            )
        # Interview saves always need review, including when no mail notes exist.
        with ctx.bus.db.transaction() as tx:
            tx.execute("UPDATE agent_sessions SET untrusted = 1 WHERE id = ?", (session,))
        try:
            self.runtime.dispatch(request)
        except CommandError:
            return
        if review:
            with ctx.bus.db.transaction() as tx:
                tx.execute(
                    "UPDATE mail_learning_reviews SET interview=? WHERE account=?",
                    (session, accounts.current_account(ctx.config)),
                )
        if retrying:
            return
        with ctx.bus.unit_of_work() as work:
            channel.notify(
                ctx,
                work,
                "Let the agent get to know you",
                "A few questions about your role and priorities.",
                f"/agent/sessions/{session}",
                "interview",
                False,
            )

    def read_more(self, count: int) -> int:
        """When someone wants it to know more, starting with their own conversations."""
        with self.lock:
            if mail_agent.learning_state(self.ctx) in {"reading", "wrapping"}:
                raise CommandError(
                    "mailAgent.busy", "It's already reading. It can do more once that's done.", 409
                )
            found = mail_agent.queue_learning(self.ctx, count)
            if not found:
                mail_agent.set_learning_state(self.ctx, "done")
        self.wake.set()
        return found

    _RUNNING_SUBAGENTS = (
        "SELECT COUNT(*) n FROM agent_sessions WHERE status IN ('queued','running')"
        " AND id IN (SELECT owner_session FROM team_tasks WHERE subagent = 1)"
    )

    def _model_ready(self, subagent: bool = False) -> bool:
        """Whether background work may start now. Subagents have their own pool and count, so
        they never take a chat's or the Mail agent's slot, and those don't take theirs."""
        if subagent:
            running = self.ctx.bus.db.fetch_all(self._RUNNING_SUBAGENTS)[0]["n"]
            most = self.config.max_running_subagents
        else:
            running = (
                self.ctx.bus.db.fetch_all(
                    "SELECT COUNT(*) n FROM agent_sessions WHERE status IN ('queued','running')"
                )[0]["n"]
                - self.ctx.bus.db.fetch_all(self._RUNNING_SUBAGENTS)[0]["n"]
            )
            most = self.config.max_running_sessions
        if running >= most:
            return False
        if self.waiting_for_model and time.monotonic() < self.retry_at:
            return False
        try:
            gateway.resolve_provider(self.ctx)
        except providers.ModelNotConfigured as error:
            self.hold_for_model(str(error), tell=False)
            return False
        if gateway.pacer.seconds_to_wait() > self.config.rate_limit_longest_wait:
            self.hold_for_model("The model server asked to slow down.", tell=False)
            return False
        cap = gateway.daily_cap(self.ctx.bus.db, self.config.daily_token_cap)
        if cap and gateway.used_today(self.ctx.bus.db) >= cap:
            self.hold_for_model("Today's model limit is used up.")
            return False
        return True

    def hold_for_model(self, why: str, tell: bool = True) -> None:
        """Mail keeps working, and what's queued carries on when the model is back.

        The person is told once for each stop, not on each try."""
        if tell and not self.told:
            self.told = True
            with self.ctx.bus.unit_of_work() as work:
                channel.notify(
                    self.ctx,
                    work,
                    "Work is waiting for the model",
                    f"{why} It carries on by itself.",
                    None,
                    "problem",
                    False,
                )
        now = time.monotonic()
        # Several runs stopped by the same limit count as one try.
        if not self.waiting_for_model or now >= self.retry_at:
            longer = min(2**self.holds, MOST_RETRY_WAITS)
            self.retry_at = now + self.config.triage_retry_seconds * longer
            self.holds += 1
        self.waiting_for_model = why
        self.rooms_waiting = True
        log.info("triggers_waiting_for_model")
        self.wake.set()

    def model_changed(self) -> None:
        # Tried again at once; if it's still not usable, the next check holds it again.
        self.waiting_for_model = None
        self.retry_at = 0.0
        self.holds = 0
        self.told = False
        self.wake.set()

    def _start_rooms(self) -> None:
        from nexusai.modules.agent import rooms

        if rooms.queue_again(self.ctx):
            self.rooms_waiting = True
        if not self.rooms_waiting:
            return
        if not rooms.waiting_sessions(self.ctx.bus.db):
            self.rooms_waiting = False
        elif self._model_ready():
            self.rooms_waiting = False
            rooms.carry_on(self.ctx, self.runtime)

    def _start_mail(self) -> None:
        if not mail_agent.enabled(self.ctx):
            return
        chosen = mail_agent.mode(self.ctx)
        digest_waiting = self.ctx.bus.db.fetch_all(
            "SELECT 1 FROM trigger_runs WHERE trigger='mail-digest' AND status='pending' LIMIT 1"
        )
        live_waiting = self.ctx.bus.db.fetch_all(
            "SELECT 1 FROM trigger_runs WHERE trigger=? AND status='pending' AND event NOT LIKE ? LIMIT 1",
            (mail_agent.MAIL_TRIGGER, f"{mail_agent.LEARN_PREFIX}%"),
        )
        if digest_waiting and not live_waiting:
            return
        # Reading past mail doesn't wait for the hour.
        if (
            chosen == "hourly"
            and not self.release_mail
            and not mail_agent.has_learning_waiting(self.ctx)
        ):
            return
        if self.runtime.active_turn(mail_agent.SESSION_ID) is not None:
            return
        if not mail_agent.waiting_count(self.ctx):
            self.release_mail = False
            return
        if not self._model_ready():
            return
        origin = "mail-hourly" if chosen == "hourly" else "mail"
        # next_turn says when it's past mail instead, so its message reads the right way.
        own = self._mail_trigger()
        # Each email is judged on its own, from a clean context: every fact it needs is in its
        # task. The chat still shows every run, since that's read from the turns, not the model.
        keep = own["keep_messages"] if own["keep_messages"] is not None else 0
        settings = {"mode": own["context_mode"], "keep_messages": keep}
        prepared = mail_agent.next_turn(self.ctx, origin, settings)
        if prepared is None:
            self.release_mail = False
            return
        request, runs = prepared
        limit = own["token_limit"] or self.config.triage_token_limit
        if request.target and request.target.get("bulk_batch") is not None:
            # A batch of groups is many emails' worth of reading, not one email.
            limit = max(limit, bulk_learning.token_budget(request.task))
        self._dispatch(request, runs, limit)

    def _mail_trigger(self) -> Any:
        return self.ctx.bus.db.fetch_all(
            "SELECT * FROM agent_triggers WHERE id = ?", (mail_agent.MAIL_TRIGGER,)
        )[0]

    def _start_custom(self) -> None:
        db = self.ctx.bus.db
        for trigger in db.fetch_all("SELECT * FROM agent_triggers WHERE kind = ?", (CUSTOM,)):
            # A proposal's try runs before it's on; nothing else of a trigger that's off does.
            runs = db.fetch_all(
                "SELECT id, thread, trial FROM trigger_runs WHERE trigger = ? AND status = 'pending'"
                " AND (? = 1 OR trial = 1) ORDER BY trial DESC, id",
                (trigger["id"], trigger["enabled"]),
            )
            # A try runs alone, with the one email it was given.
            if runs and runs[0]["trial"]:
                runs = runs[:1]
            if not runs:
                continue
            # Before its chat is opened: held for hours, each look left another empty one.
            if not self._model_ready():
                continue
            session = self._trigger_session(trigger)
            if self.runtime.active_turn(session) is not None:
                continue
            threads = list(dict.fromkeys(r["thread"] for r in runs if r["thread"]))
            account = accounts.current_account(self.ctx.config)
            if threads:
                first = db.fetch_all("SELECT account FROM threads WHERE id=?", (threads[0],))
                if first:
                    account = first[0]["account"]
                    threads = [
                        thread
                        for thread in threads
                        if db.fetch_all(
                            "SELECT 1 FROM threads WHERE id=? AND account=?", (thread, account)
                        )
                    ]
            task = self._threads_text(session, threads[:MOST_THREADS_PER_RUN])
            own = {
                "mode": trigger["context_mode"],
                "keep_messages": trigger["keep_messages"],
                "account": account,
                "threads": threads[:MOST_THREADS_PER_RUN],
            }
            claimed = [
                r["id"]
                for r in runs
                if not r["thread"] or r["thread"] in threads[:MOST_THREADS_PER_RUN]
            ]
            text = trigger["prompt"]
            routine = routines.of_ref(db, "mail", trigger["id"])
            if routine is not None:
                if (why := routines.begin(self.ctx, routine, claimed)) is not None:
                    routines.fail_now(self.ctx, claimed, why)
                    continue
                head = db.fetch_all("SELECT * FROM trigger_runs WHERE id = ?", (claimed[0],))[0]
                text = routines.run_note(db, routine, head)
            request = TurnRequest(session, text, EVENT_ORIGIN, task=task, context=own)
            self._dispatch(request, claimed, trigger["token_limit"])

    # Tasks between agents

    def _has_open_tasks(self) -> bool:
        return bool(
            self.ctx.bus.db.fetch_all(
                "SELECT 1 FROM team_tasks WHERE state IN ('queued','working','input_required') LIMIT 1"
            )
        )

    def _start_tasks(self) -> None:
        self._check_tasks()
        monitor.check(self.ctx, self.runtime)
        for row in self.ctx.bus.db.fetch_all(
            "SELECT * FROM team_tasks WHERE wake IS NOT NULL ORDER BY id"
        ):
            # A subagent's own run takes a subagent slot; a report to its giver doesn't.
            subagent = bool(row["subagent"]) and row["wake"] == team.OWNER
            if not self._model_ready(subagent):
                continue
            if row["wake"] == team.OWNER:
                self._wake_owner(row)
            else:
                self._wake_assigner(row)

    def _set_task(self, task: int, **values: Any) -> None:
        names = ", ".join(f"{name} = ?" for name in values)
        with self.ctx.bus.unit_of_work() as work:
            work.tx.execute(
                f"UPDATE team_tasks SET {names}, updated = ? WHERE id = ?",  # noqa: S608
                (*values.values(), team._iso(team._now()), task),
            )
            work.emit("team.changed", {"task": task}, source="agent", trace_id=self.ctx.trace_id)

    def _pictures_of(self, turn: int | None) -> list[str] | None:
        """The pictures the person gave with that message: they go with the work handed over, not
        just their file names."""
        rows = self.ctx.bus.db.fetch_all("SELECT items FROM agent_turns WHERE id = ?", (turn,))
        refs = [str(item["ref"]) for item in json.loads(rows[0]["items"] or "[]")] if rows else []
        shown = [r for r in refs if attached.pictures_in(self.ctx, [r]) != "[]"]
        return shown or None

    def _wake_owner(self, row: Any) -> None:
        db = self.ctx.bus.db
        session = row["owner_session"]
        if row["state"] not in {"queued", "working", "blocked"}:
            # Reported or closed while the note waited: the giver decides from here.
            self._set_task(row["id"], wake=None)
            return
        root = team.long_root(db, row)
        if root is not None and team.hold_if_over_budget(self.ctx, root):
            return  # Held with its long task; the person was told once.
        if row["state"] == "queued" or not session:
            # A fresh session for each task: only the card, the task and its references. A
            # subagent's, or a long task an agent gave itself, sits under the chat that gave it.
            mine = row["owner"] == row["assigner"]
            title = (
                team.title_of(row) if row["subagent"] else f"Task {row['id']}: {team.title_of(row)}"
            )
            session = str(
                self.runtime.create(
                    title,
                    [],
                    row["owner"],
                    parent_session=row["assigner_session"] if mine else None,
                ).id
            )
            if row["subagent"]:
                # Marked before its first run, so the run goes to the subagents' pool.
                with db.transaction() as tx:
                    tx.execute(
                        "UPDATE team_tasks SET owner_session = ? WHERE id = ?", (session, row["id"])
                    )
                    team.record_session(tx, row["id"], session)
        elif self.runtime.active_turn(session) is not None:
            return  # Delivered when this run ends.
        left = row["budget_tokens"] - team._tokens_used(db, row["owner_session"])
        # A task has no budget of its own unless one was named (0); then only daily limits hold.
        budgeted = bool(row["budget_tokens"]) and not row["long_running"]
        if budgeted and gateway.run_limits_on(self.ctx) and left <= 0:
            self._set_task(row["id"], state="blocked", failure="budget", wake=team.ASSIGNER)
            return
        if budgeted:
            gateway.set_run_limit(db, session, left)
        giver = cards.name(db, row["assigner"]) if row["assigner"] != team.PERSON else "the person"
        newest = 0
        if row["long_running"] and row["owner_session"]:
            # Each wake of a long task is a fresh run from its plan and checkpoint (decision 5).
            told, newest = team.fresh_text(db, row)
            request = TurnRequest(
                session,
                f"Continue task {row['id']}: {row['objective'][:120]}",
                team.TASK_ORIGIN,
                f"Continue task {row['id']} from where it stands.",
                told,
                cause=f"task:{row['id']}",
                parent_turn=row["assigner_turn"],
                fresh=True,
            )
        else:
            if row["long_running"]:
                told, newest = team.fresh_text(db, row)
            else:
                told = team.contract_text(db, row)
            request = TurnRequest(
                session,
                f"Task {row['id']} from {giver}: {row['objective']}",
                team.TASK_ORIGIN,
                told,
                cause=f"task:{row['id']}",
                parent_turn=row["assigner_turn"],
                items=self._pictures_of(row["assigner_turn"]),
            )
        lease = team._iso(team._now() + timedelta(seconds=self.ctx.config.team.lease_seconds))

        def prepare(tx: Any, turn: int, task: Any = row, owner: str = session) -> None:
            tx.execute(
                "UPDATE team_tasks SET state = CASE WHEN state IN ('queued','blocked','waiting_event') THEN 'working' ELSE state END,"
                " held = NULL, owner_session = ?, owner_turn = ?, lease_until = ?,"
                " wake = CASE WHEN wake = 'owner' THEN NULL ELSE wake END,"
                " attempts = attempts + CASE WHEN state = 'queued' THEN 1 ELSE 0 END WHERE id = ?",
                (owner, turn, lease, task["id"]),
            )
            team.record_session(tx, task["id"], owner)
            if newest:
                team.mark_news_seen(tx, task["id"], newest)
            if task["untrusted"]:
                tx.execute("UPDATE agent_sessions SET untrusted = 1 WHERE id = ?", (owner,))

        try:
            self.runtime.dispatch(request, prepare=prepare)
        except CommandError:
            return

    def _reopen_giver(self, row: Any) -> str:
        title = f"Task {row['id']}: {team.title_of(row)}"
        session = str(self.runtime.create(title, [], row["assigner"]).id)
        owner = cards.name(self.ctx.bus.db, row["owner"])
        with self.ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "UPDATE team_tasks SET assigner_session = ? WHERE id = ?", (session, row["id"])
            )
            channel.notify(
                self.ctx,
                work,
                f"{owner} has news on task {row['id']}",
                "The chat that gave it was closed, so it carries on in a new one.",
                f"/agent/sessions/{session}",
                "agent",
                False,
            )
        return session

    def _wake_assigner(self, row: Any) -> None:
        session = row["assigner_session"]
        alive = session and self.ctx.bus.db.fetch_all(
            "SELECT 1 FROM agent_sessions WHERE id = ? AND archived = 0", (session,)
        )
        if row["assigner"] == team.PERSON:
            self._set_task(row["id"], wake=None)
            return
        if not alive:
            # The chat that gave it was closed. The giver picks it up in a new one, and the person
            # is told where, so a question or report is never dropped.
            session = self._reopen_giver(row)
            row = team.get(self.ctx.bus.db, row["id"]) or row
        # The giver may be doing a task itself, in this chat. While it waits for an answer or is
        # held, a run would end before reading this, so it's kept until the giver carries on.
        above = team.get(self.ctx.bus.db, row["parent"]) if row["parent"] else None
        own = above if above is not None and above["owner_session"] == session else None
        if own is not None and own["state"] in {"input_required", "paused", "waiting_budget"}:
            return
        if self.runtime.active_turn(session) is not None:
            return
        db = self.ctx.bus.db
        owner = cards.name(db, row["owner"])
        shown = {
            "reported": f"{owner} reported task {row['id']}",
            "input_required": f"{owner} asked about task {row['id']}",
        }.get(row["state"], f"Task {row['id']} for {owner} is {row['state']}")
        if row["subagent"]:
            shown = shown.replace(f"{owner} reported", "A subagent reported").replace(
                f"{owner} asked", "A subagent asked"
            )
        # The giver is a long task's own chat: it wakes as that task, in a fresh run.
        parent = team.get(db, row["parent"]) if row["parent"] else None
        long_parent = (
            parent
            if parent is not None
            and parent["long_running"]
            and parent["owner_session"] == session
            and parent["state"] not in team.CLOSED
            # A long task that already reported isn't reopened by a report that comes after.
            and parent["state"] != "reported"
            else None
        )
        # A lead's own task goes on in this run, so its answer here is what it reports.
        carries_on = long_parent
        if own is not None and own["state"] in {"working", "blocked"}:
            carries_on = own
        newest = 0
        if long_parent is not None:
            root = team.long_root(db, long_parent)
            if root is not None and team.hold_if_over_budget(self.ctx, root):
                return
            told, newest = team.fresh_text(db, long_parent)
            request = TurnRequest(
                session,
                shown,
                "task-report",
                f"{shown}. Continue task {long_parent['id']}.",
                f"{team.report_text(db, row)}\n\n{told}",
                cause=f"task:{row['id']}",
                parent_turn=row["owner_turn"],
                fresh=True,
            )
        else:
            request = TurnRequest(
                session,
                shown,
                "task-report",
                team.report_text(db, row),
                cause=f"task:{row['id']}",
                parent_turn=row["owner_turn"],
            )
        lease = team._iso(team._now() + timedelta(seconds=self.ctx.config.team.lease_seconds))

        def prepare(
            tx: Any, turn: int, task: Any = row, giver: str = session, own: Any = carries_on
        ) -> None:
            # Only the wake this run answers. A note can ask for the owner in the meantime.
            tx.execute(
                "UPDATE team_tasks SET wake = NULL WHERE id = ? AND wake = ?",
                (task["id"], team.ASSIGNER),
            )
            if own is not None:
                # The giver's own task works again, in this run.
                tx.execute(
                    "UPDATE team_tasks SET state = 'working', held = NULL, failure = NULL,"
                    " wake = CASE WHEN wake = 'assigner' THEN NULL ELSE wake END, owner_turn = ?,"
                    " lease_until = ? WHERE id = ?",
                    (turn, lease, own["id"]),
                )
                if newest:
                    team.mark_news_seen(tx, own["id"], newest)
            # What came back is no more trusted than what it was built from.
            if task["untrusted"]:
                tx.execute("UPDATE agent_sessions SET untrusted = 1 WHERE id = ?", (giver,))

        try:
            self.runtime.dispatch(request, prepare=prepare)
        except CommandError:
            return

    def _check_tasks(self) -> None:
        """Renews leases on live runs, puts lost ones back in line, blocks what's overdue, and
        lets long tasks waiting for today's budget carry on once it's a new day."""
        team.resume_new_day(self.ctx)
        db = self.ctx.bus.db
        settings = self.ctx.config.team
        now = team._now()
        stamp = team._iso(now)
        for row in db.fetch_all("SELECT * FROM team_tasks WHERE state = 'working'"):
            live = row["owner_session"] and self.runtime.active_turn(row["owner_session"])
            if live is not None and live == row["owner_turn"]:
                renewed = team._iso(now + timedelta(seconds=settings.lease_seconds))
                with db.transaction() as tx:
                    tx.execute(
                        "UPDATE team_tasks SET lease_until = ? WHERE id = ?", (renewed, row["id"])
                    )
                continue
            if row["wake"] or not row["lease_until"] or row["lease_until"] > stamp:
                continue
            if row["long_running"] and row["owner_session"]:
                # Its plan and checkpoint are in its own chat: it carries on there.
                self._set_task(row["id"], lease_until=None, wake=team.OWNER)
            elif row["attempts"] < settings.max_attempts:
                self._set_task(row["id"], state="queued", owner_session=None, wake=team.OWNER)
            else:
                self._set_task(
                    row["id"], state="failed", failure="lease_expired", wake=team.ASSIGNER
                )
        for row in db.fetch_all(
            "SELECT * FROM team_tasks WHERE state IN ('queued','working','input_required') AND due < ?",
            (stamp,),
        ):
            running = row["owner_session"] and self.runtime.active_turn(row["owner_session"])
            if running is None or row["state"] != "working":
                self._set_task(row["id"], state="blocked", failure="due", wake=team.ASSIGNER)

    def _trigger_session(self, trigger: Any) -> str:
        """One chat for each trigger, so its runs read as one conversation. A routine's run starts
        a fresh chat each time (SKILLS_AND_ROUTINES_PLAN §4.5): earlier runs are in its note."""
        last = trigger["session"]
        if routines.of_ref(self.ctx.bus.db, "mail", trigger["id"]) is not None:
            last = self._unused(last)
        if last and self.ctx.bus.db.fetch_all(
            "SELECT 1 FROM agent_sessions WHERE id = ? AND archived = 0", (last,)
        ):
            return str(last)
        session = str(self.runtime.create(trigger["title"], [], f"trigger-{trigger['id']}").id)
        with self.ctx.bus.db.transaction() as tx:
            tx.execute(
                "UPDATE agent_triggers SET session = ? WHERE id = ?", (session, trigger["id"])
            )
        return session

    def _unused(self, session: str | None) -> str | None:
        """The chat again if nothing ran in it: a run held for the model took itself back."""
        ran = self.ctx.bus.db.fetch_all(
            "SELECT 1 FROM agent_turns WHERE session = ? LIMIT 1", (session,)
        )
        return None if ran else session

    def _threads_text(self, session: str, threads: list[int]) -> str:
        """The mail that set this off, as data. Reading it makes the session untrusted."""
        blocks = []
        for thread in threads:
            subject, _, text = mail_agent._thread_text(
                self.ctx,
                thread,
                self.config.max_recent_thread_messages,
                self.config.max_thread_chars,
            )
            if text:
                blocks.append(f"Conversation {thread}\nSubject: {subject}\n\n{text}")
        if not blocks:
            return ""
        with self.ctx.bus.db.transaction() as tx:
            tx.execute("UPDATE agent_sessions SET untrusted = 1 WHERE id = ?", (session,))
        joined = "\n\n".join(blocks)
        return "This happened:\n" + untrusted(joined)

    def _dispatch(self, request: TurnRequest, runs: list[int], token_limit: int) -> bool:
        if runs:
            zone = self.ctx.bus.db.fetch_all(
                "SELECT s.timezone FROM schedules s JOIN trigger_runs r ON r.schedule=s.id WHERE r.id=?",
                (runs[0],),
            )
            if zone and zone[0]["timezone"]:
                request = replace(
                    request, context={**(request.context or {}), "timezone": zone[0]["timezone"]}
                )
        gateway.set_run_limit(self.ctx.bus.db, request.session, token_limit)

        def prepare(tx: Any, turn: int) -> None:
            for run in runs:
                claimed = tx.execute(
                    "UPDATE trigger_runs SET status = 'running', session = ?, turn = ? WHERE id = ? AND status = 'pending'",
                    (request.session, turn, run),
                )
                if claimed.rowcount != 1:
                    raise CommandError(
                        "trigger.changed",
                        "This work was cancelled or claimed before it could start.",
                        409,
                    )
            agent = tx.execute(
                "SELECT agent FROM agent_sessions WHERE id=?", (request.session,)
            ).fetchone()
            if agent and agent["agent"] == "daily-prep":
                from nexusai.modules.mail import accounts

                tx.execute(
                    "INSERT INTO brief_inputs(turn,account,snapshot) VALUES(?,?,?)",
                    (turn, accounts.current_account(self.ctx.config), request.task),
                )

        try:
            self.runtime.dispatch(request, prepare=prepare)
        except CommandError:
            return False
        return True

    def _start_schedules(self) -> None:
        db = self.ctx.bus.db
        rows = db.fetch_all(
            "SELECT id, time, schedule, manual FROM trigger_runs WHERE trigger = ? AND status = 'pending' ORDER BY id",
            (SCHEDULE_TRIGGER,),
        )
        for run in rows:
            found = db.fetch_all("SELECT * FROM schedules WHERE id = ?", (run["schedule"],))
            if (
                not found
                or not found[0]["enabled"]
                and found[0]["every"] != "once"
                and not run["manual"]
            ):
                mail_agent.settle(self.ctx, [run["id"]], "skipped")
            elif found[0]["kind"] == scheduler.WAKEUP_KIND:
                wakeups.start(self.ctx, self.runtime, found[0]["id"], self._model_ready)
            elif found[0]["kind"] == HOURLY_KIND:
                self._hourly(run["id"])
            elif found[0]["kind"] == scheduler.NIGHT_KIND:
                self.night.start(run["id"], bool(run["manual"]))
            elif found[0]["kind"] == BRIEF_KIND and (
                self._newer_brief(run, found[0]) or self._night_first(run)
            ):
                continue
            elif found[0]["kind"] == BRIEF_KIND and not self._mail_settled():
                # The brief waits, pending, for the mail to be in and judged, and starts on the
                # wake that follows the last of it. Written earlier it would only say it's partial.
                continue
            elif not self._its_turn(run, found[0]):
                continue
            else:
                self._start_schedule(run["id"], found[0])

    def _its_turn(self, run: Any, schedule: Any) -> bool:
        """A routine runs one at a time, and what queued up behind it (no model, a long run, the
        app closed) is one run, not one for each time it missed."""
        db = self.ctx.bus.db
        if not run["manual"] and db.fetch_all(
            "SELECT 1 FROM trigger_runs WHERE schedule = ? AND id > ? AND status = 'pending'"
            " AND trial = 0 LIMIT 1",
            (schedule["id"], run["id"]),
        ):
            mail_agent.settle(self.ctx, [run["id"]], "skipped", "A newer run took its place.")
            return False
        return not db.fetch_all(
            "SELECT 1 FROM trigger_runs WHERE schedule = ? AND status = 'running' LIMIT 1",
            (schedule["id"],),
        )

    def _newer_brief(self, run: Any, schedule: Any) -> bool:
        """Whether a later morning's brief takes this one's place. Briefs that couldn't start
        (mail still coming in, no model) queued up over several mornings, and all of them were
        written once they could (2026-12-22). One the person asked for is always written."""
        if run["manual"]:
            return False
        if self.ctx.bus.db.fetch_all(
            "SELECT 1 FROM trigger_runs WHERE schedule = ? AND id > ?"
            " AND status IN ('pending', 'running', 'done') LIMIT 1",
            (schedule["id"], run["id"]),
        ):
            mail_agent.settle(self.ctx, [run["id"]], "skipped", "A newer brief took its place.")
            return True
        # Just opened, with today's due and not in line yet: it's about to be.
        due = schedule["next_run"]
        return bool(
            schedule["enabled"] and due and datetime.fromisoformat(due) <= datetime.now(UTC)
        )

    def _night_first(self, run: Any) -> bool:
        """Whether the brief waits for Night shift: ten minutes at most, and not when the person
        asked for it themselves."""
        queued = datetime.fromisoformat(run["time"])
        waited = datetime.now(UTC) - (queued if queued.tzinfo else queued.replace(tzinfo=UTC))
        if run["manual"] or waited >= BRIEF_WAITS:
            return False
        # In line or running, or due and about to be in line, as when the app has just opened.
        return bool(
            self.ctx.bus.db.fetch_all(
                "SELECT 1 FROM schedules s WHERE s.kind = ? AND (s.enabled = 1 AND s.next_run <= ?"
                " OR EXISTS (SELECT 1 FROM trigger_runs r WHERE r.schedule = s.id"
                " AND r.status IN ('pending', 'running'))) LIMIT 1",
                (scheduler.NIGHT_KIND, datetime.now(UTC).isoformat()),
            )
        )

    def _night_settled(self, run: int, status: str, error: str | None) -> None:
        mail_agent.settle(self.ctx, [run], status, error)
        if status != "pending":
            self.wake.set()  # The brief may be waiting for it.

    def _mail_settled(self) -> bool:
        """Whether the mail is all in and judged: the download done, the first read of past mail
        finished, and nothing new waiting for the Mail agent."""
        db = self.ctx.bus.db
        if db.fetch_all(
            "SELECT 1 FROM mail_sync_settings WHERE account = ? AND history_finished IS NULL",
            (accounts.current_account(self.ctx.config),),
        ):
            return False
        if not mail_agent.enabled(self.ctx):
            return True
        if mail_agent.learning_state(self.ctx) in {"reading", "wrapping"}:
            return False
        return not db.fetch_all(
            "SELECT 1 FROM trigger_runs WHERE trigger = 'mail-received' AND status IN ('pending', 'running') LIMIT 1"
        )

    def _hourly(self, run: int) -> None:
        if mail_agent.mode(self.ctx) == "hourly":
            self.release_mail = bool(mail_agent.waiting_count(self.ctx))
            mail_agent.settle(self.ctx, [run], "done" if self.release_mail else "skipped")
            return
        if self.runtime.active_turn(mail_agent.SESSION_ID) is not None or not self._model_ready():
            return
        self._digest_run(run)

    def _digest_key(self) -> str:
        from nexusai.modules.mail import accounts

        return f"{LAST_DIGEST_ID}:{accounts.current_account(self.ctx.config)}"

    def _digest_cursor(self) -> int:
        rows = self.ctx.bus.db.fetch_all(
            "SELECT value FROM agent_defaults WHERE key=?", (self._digest_key(),)
        )
        if rows:
            return int(rows[0]["value"])
        legacy = self.ctx.bus.db.fetch_all(
            "SELECT value FROM agent_defaults WHERE key=?", (LAST_DIGEST,)
        )
        if legacy:
            return int(
                self.ctx.bus.db.fetch_all(
                    "SELECT COALESCE(MAX(id),0) n FROM triage_runs WHERE time<=?",
                    (legacy[0]["value"],),
                )[0]["n"]
            )
        return 0

    def _digest_run(self, run: int) -> bool:
        if mail_agent.mode(self.ctx) != "hourly" and self.ctx.bus.db.fetch_all(
            "SELECT 1 FROM trigger_runs WHERE trigger=? AND status='pending' AND event NOT LIKE ? LIMIT 1",
            (mail_agent.MAIL_TRIGGER, f"{mail_agent.LEARN_PREFIX}%"),
        ):
            return False
        if self.runtime.active_turn(mail_agent.SESSION_ID) is not None or not self._model_ready():
            return False
        prepared = mail_agent.digest_turn(self.ctx, self._digest_cursor())
        if prepared is None:
            mail_agent.settle(self.ctx, [run], "skipped")
            return False
        request, through = prepared
        with self.ctx.bus.db.transaction() as tx:
            tx.execute(
                "UPDATE trigger_runs SET completed_through=? WHERE id=?", (str(through), run)
            )
        return self._dispatch(request, [run], self.config.triage_token_limit)

    def _start_pending_digests(self) -> None:
        rows = self.ctx.bus.db.fetch_all(
            "SELECT id FROM trigger_runs WHERE trigger='mail-digest' AND status='pending' ORDER BY id LIMIT 1"
        )
        if rows:
            self._digest_run(rows[0]["id"])

    def _start_digest(self) -> bool:
        if self.runtime.active_turn(mail_agent.SESSION_ID) is not None:
            return False
        if mail_agent.digest_turn(self.ctx, self._digest_cursor()) is None:
            return False
        pending = self.ctx.bus.db.fetch_all(
            "SELECT id FROM trigger_runs WHERE trigger='mail-digest' AND status='pending' LIMIT 1"
        )
        if pending:
            return self._digest_run(pending[0]["id"])
        with self.ctx.bus.db.transaction() as tx:
            cursor = tx.execute(
                "INSERT INTO trigger_runs(trigger,event,time,status) VALUES('mail-digest',?,?,'pending')",
                (uuid.uuid4().hex, mail_agent._now()),
            )
            run = int(cursor.lastrowid or 0)
        return self._digest_run(run)

    def _start_schedule(self, run: int, schedule: Any) -> None:
        """One chat for each schedule, so its runs read as one conversation."""
        is_brief = schedule["kind"] == BRIEF_KIND
        if not self._model_ready():
            return
        session = self._schedule_session(schedule)
        if self.runtime.active_turn(session) is not None:
            return
        own = {"mode": schedule["context_mode"], "keep_messages": schedule["keep_messages"]}
        # Each morning starts afresh: the brief it last wrote is in its prompt already, and
        # earlier mornings' reading would only crowd out today's.
        if is_brief and own["keep_messages"] is None:
            own["keep_messages"] = 0
        prompt = schedule["prompt"] or (
            "Write my morning brief from what's on my plate."
            if is_brief
            else "Prepare my morning from what's on my plate."
        )
        task = ""
        if is_brief:
            task = mail_agent.brief_task(self.ctx)
            with self.ctx.bus.db.transaction() as tx:
                tx.execute("UPDATE agent_sessions SET untrusted = 1 WHERE id = ?", (session,))
        if not task and schedule["kind"] == "daily-prep":
            task = mail_agent.brief_task(self.ctx)
        account = accounts.current_account(self.ctx.config)
        own["account"] = account
        if is_brief or schedule["kind"] == "daily-prep":
            own["threads"] = [
                row["id"]
                for row in self.ctx.bus.db.fetch_all(
                    "SELECT id FROM threads WHERE account=? AND in_trash=0 AND (status IN ('waiting_on_you','waiting_on_others') OR EXISTS(SELECT 1 FROM tasks WHERE thread=threads.id AND status!='done') OR EXISTS(SELECT 1 FROM reminders WHERE thread=threads.id AND completed IS NULL))",
                    (account,),
                )
            ]
        routine = routines.of_ref(self.ctx.bus.db, "time", schedule["id"])
        if routine is not None:
            if (why := routines.begin(self.ctx, routine, [run])) is not None:
                routines.fail_now(self.ctx, [run], why)
                return
            row = self.ctx.bus.db.fetch_all("SELECT * FROM trigger_runs WHERE id = ?", (run,))[0]
            prompt = routines.run_note(self.ctx.bus.db, routine, row)
        request = TurnRequest(session, prompt, SCHEDULE_ORIGIN, task=task, context=own)
        if not self._dispatch(request, [run], schedule["token_limit"]):
            return
        with self.ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "UPDATE schedules SET last_session = ? WHERE id = ?", (session, schedule["id"])
            )
            work.emit(
                "schedule.ran",
                {"id": schedule["id"], "session": session},
                source="agent",
                trace_id=self.ctx.trace_id,
            )

    def _schedule_session(self, schedule: Any) -> str:
        last = schedule["last_session"]
        if routines.of_ref(self.ctx.bus.db, "time", schedule["id"]) is not None:
            last = self._unused(last)
        if last and self.ctx.bus.db.fetch_all(
            "SELECT 1 FROM agent_sessions WHERE id = ? AND archived = 0", (last,)
        ):
            return str(last)
        # A prompt the person scheduled is an agent of theirs, with a card of its own.
        agent = (
            f"schedule-{schedule['id']}"
            if schedule["kind"] == "prompt"
            else SCHEDULE_AGENTS.get(schedule["kind"], "scheduled")
        )
        session = self.runtime.create(schedule["title"], [], agent).id
        with self.ctx.bus.db.transaction() as tx:
            tx.execute(
                "UPDATE schedules SET last_session = ? WHERE id = ?", (session, schedule["id"])
            )
        return str(session)

    # When a run ends

    def _result(self, turn: int) -> str:
        """An answer that is a report: what it said last, after its last step, without what it
        said on the way. All of it when it ended on a step."""
        last = ""
        for row in self.ctx.bus.db.fetch_all(
            "SELECT part FROM agent_parts WHERE turn = ? ORDER BY id", (turn,)
        ):
            part = json.loads(row["part"])
            if str(part.get("type", "")).startswith("tool-"):
                last = ""
            elif part.get("type") == "text-delta":
                last += part.get("delta", "")
        return last.strip() or self._answer(turn)

    def _answer(self, turn: int) -> str:
        """What a run said in the end, as the person would read it."""
        said = "".join(
            part.get("delta", "")
            for part in (
                json.loads(row["part"])
                for row in self.ctx.bus.db.fetch_all(
                    "SELECT part FROM agent_parts WHERE turn = ? ORDER BY id", (turn,)
                )
            )
            if part.get("type") == "text-delta"
        )
        return said.strip()

    def turn_ended(self, turn: int, error: str | None) -> None:
        db = self.ctx.bus.db
        self.waiting_for_model = None
        self.holds = 0
        failed = db.fetch_all("SELECT failure FROM agent_turns WHERE id = ?", (turn,))
        kind = failed[0]["failure"] if failed else None
        if kind != "model_unavailable":
            self.told = False
        ran = db.fetch_all("SELECT session, origin FROM agent_turns WHERE id = ?", (turn,))
        if ran:
            # A long task's run: a checkpoint if it saved none, and waiting for its subagents
            # rather than counting as ended without a report.
            team.after_run(self.ctx, ran[0]["session"], turn, self._answer(turn), error)
        for row in db.fetch_all(
            "SELECT id, owner, owner_session, state FROM team_tasks"
            " WHERE owner_turn = ? AND state = 'working' AND wake IS NULL",
            (turn,),
        ):
            # An installed plugin's agent was written for Claude Code, where a subagent's answer
            # is its result: its final answer is its report, which its giver then checks. So is
            # an answer to the person in its own chat, or whoever gave the task never hears.
            said = self._result(turn) if not error and kind is None else ""
            owner = cards.card(db, row["owner"])
            installed = owner is not None and owner.kind == "plugin"
            if said and installed:
                team.settle_parts(self.ctx, row)
            if team.news_coming(db, row["id"]):
                continue  # What it handed out starts its next run.
            if said and (installed or ran[0]["origin"] == team.PERSON):
                team.close(
                    self.ctx,
                    session=row["owner_session"],
                    sender=row["owner"],
                    task=row["id"],
                    action="report",
                    outcome=said,
                    evidence=[],
                )
                if (team.get(db, row["id"]) or row)["state"] != "working":
                    continue
            # Finishing a run is not finishing the task. Without a report, its giver decides.
            reason = (
                "budget" if kind == "budget" else "run_failed" if error else "ended_without_report"
            )
            # Only if it's still working with nothing asked of it: a pause, a report or a note to
            # carry on that came since the read above stands.
            with self.ctx.bus.unit_of_work() as work:
                changed = work.tx.execute(
                    "UPDATE team_tasks SET state = 'blocked', failure = ?, wake = ?, updated = ?"
                    " WHERE id = ? AND state = 'working' AND owner_turn = ? AND wake IS NULL",
                    (reason, team.ASSIGNER, team._iso(team._now()), row["id"], turn),
                ).rowcount
                if changed:
                    work.emit(
                        "team.changed",
                        {"task": row["id"]},
                        source="agent",
                        trace_id=self.ctx.trace_id,
                    )
        runs = db.fetch_all(
            "SELECT * FROM trigger_runs WHERE turn = ? AND status = 'running'", (turn,)
        )
        mail = [run for run in runs if run["trigger"] == mail_agent.MAIL_TRIGGER]
        if mail:
            mail_agent.after_turn(self.ctx, turn, mail, error)
        if turn == mail_agent.learning_turn(self.ctx) and (
            mail_agent.learning_state(self.ctx) == "wrapping"
        ):
            mail_agent.set_learning_state(self.ctx, "failed" if error else "done")
            if not error:
                self._catch_up_once()
        if not error:
            from nexusai.modules.agent import ui_stream

            events = [
                json.loads(row["part"])
                for row in db.fetch_all(
                    "SELECT part FROM agent_parts WHERE turn=? ORDER BY id", (turn,)
                )
            ]
            assembled = ui_stream.assemble_messages([{"id": turn, "text": "", "parts": events}])
            parts = assembled[-1]["parts"] if assembled else []
            output = any(p.get("type") == "text" and str(p.get("text", "")).strip() for p in parts)
            outcome_tools = {"write_memory", "tell"}
            output = output or any(
                p.get("type", "").removeprefix("tool-") in outcome_tools
                and p.get("state") == "output-available"
                for p in parts
            )
            origins = db.fetch_all(
                "SELECT t.origin,s.agent FROM agent_turns t JOIN agent_sessions s ON s.id=t.session WHERE t.id=?",
                (turn,),
            )
            scheduled_brief = bool(
                origins
                and origins[0]["agent"] == "daily-prep"
                and origins[0]["origin"] == SCHEDULE_ORIGIN
            )
            needs_output = any(r["completed_through"] for r in runs) or scheduled_brief
            # A morning run's result is the brief on Today, and nothing else counts.
            if scheduled_brief:
                output = briefs.saved_in(self.ctx, turn)
            if needs_output and not output:
                error = "The run ended without producing its expected result."
                sessions = db.fetch_all("SELECT session FROM agent_turns WHERE id=?", (turn,))
                if sessions:
                    self.runtime._set(sessions[0]["session"], status="failed", error=error)
        if not error:
            for run in runs:
                if run["completed_through"]:
                    completed = json.loads(run["completed_through"])
                    if isinstance(completed, dict):
                        scheduler.set_default(self.ctx, completed["key"], str(completed["id"]))
                    else:
                        scheduler.set_default(self.ctx, self._digest_key(), str(completed))
        # A routine's runs are judged on what they reported and did, here or once the work they
        # handed to the team comes back (SKILLS_AND_ROUTINES_PLAN §4.5).
        sessions = db.fetch_all("SELECT session FROM agent_turns WHERE id = ?", (turn,))
        waiting = (
            db.fetch_all(
                "SELECT * FROM trigger_runs WHERE session = ? AND status = ?",
                (sessions[0]["session"], routines.WAITING),
            )
            if sessions
            else []
        )
        for run in [r for r in runs if r["routine"] is not None] + waiting:
            routines.finish(self.ctx, run, error)
        others = [
            run["id"]
            for run in runs
            if run["trigger"] != mail_agent.MAIL_TRIGGER and run["routine"] is None
        ]
        mail_agent.settle(self.ctx, others, "failed" if error else "done", error)
        wakeups.ended(self.ctx, turn)
        task_runs.ended(self.ctx, self.runtime, turn, error)
        if not error and any(run["completed_through"] for run in runs):
            self._start_digest()
        self.wake.set()


def _row_to_trigger(row: Any) -> Trigger:
    return Trigger(
        id=row["id"],
        title=row["title"],
        kind=row["kind"],
        event=row["event"],
        prompt=row["prompt"],
        enabled=bool(row["enabled"]),
        token_limit=row["token_limit"],
        context_mode=row["context_mode"],
        keep_messages=row["keep_messages"],
        session=mail_agent.SESSION_ID if row["kind"] == "mail" else row["session"],
        match_from=row["match_from"],
        match_subject=row["match_subject"],
        match_words=row["match_words"],
        match_me=bool(row["match_me"]),
    )


def list_triggers(ctx: Context) -> TriggerList:
    rows = ctx.bus.db.fetch_all("SELECT * FROM agent_triggers ORDER BY kind = 'mail' DESC, created")
    return TriggerList(
        triggers=[_row_to_trigger(row) for row in rows],
        events=[TriggerChoice(event=event, label=label) for event, label in EVENT_CHOICES.items()],
    )


def save_trigger(ctx: Context, command: SaveTrigger) -> TriggerList:
    values = (command.enabled, command.token_limit, command.context_mode, command.keep_messages)
    matching = (
        command.match_from.strip(),
        command.match_subject.strip(),
        command.match_words.strip(),
        int(command.match_me),
    )
    with ctx.bus.unit_of_work() as work:
        if command.id == mail_agent.MAIL_TRIGGER:
            # What sets it off and what it's told are built in. How it runs is the person's.
            work.tx.execute(
                "UPDATE agent_triggers SET enabled = ?, token_limit = ?, context_mode = ?, keep_messages = ? WHERE id = ?",
                (*values, command.id),
            )
        elif command.id:
            work.tx.execute(
                "UPDATE agent_triggers SET title = ?, event = ?, prompt = ?, enabled = ?, token_limit = ?, context_mode = ?, keep_messages = ?,"
                " match_from = ?, match_subject = ?, match_words = ?, match_me = ? WHERE id = ? AND kind = ?",
                (
                    command.title,
                    command.event,
                    command.prompt,
                    *values,
                    *matching,
                    command.id,
                    CUSTOM,
                ),
            )
        else:
            work.tx.execute(
                "INSERT INTO agent_triggers (id, title, kind, agent, event, prompt, enabled, token_limit, context_mode, keep_messages, created,"
                " match_from, match_subject, match_words, match_me) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    f"{CUSTOM}-{uuid.uuid4().hex[:12]}",
                    command.title,
                    CUSTOM,
                    CUSTOM_AGENT,
                    command.event,
                    command.prompt,
                    *values,
                    mail_agent._now(),
                    *matching,
                ),
            )
        work.emit("triggers.changed", {}, source="agent", trace_id=ctx.trace_id)
    return list_triggers(ctx)


def remove_trigger(ctx: Context, identifier: str) -> TriggerList:
    with ctx.bus.unit_of_work() as work:
        removed = work.tx.execute(
            "DELETE FROM agent_triggers WHERE id = ? AND kind = ?", (identifier, CUSTOM)
        ).rowcount
        if not removed:
            raise CommandError("trigger.not_found", "That trigger can't be removed.", 404)
        work.tx.execute(
            "DELETE FROM trigger_runs WHERE trigger = ? AND status = 'pending'", (identifier,)
        )
        work.emit("triggers.changed", {}, source="agent", trace_id=ctx.trace_id)
    return list_triggers(ctx)
