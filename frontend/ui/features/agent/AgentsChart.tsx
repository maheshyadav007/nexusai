"use client";

import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import type { AgentCard, MapEdge } from "@/ui/client/contracts.generated";
import { useAgentCards, useAgentMap } from "@/ui/client/work";
import { AgentPage } from "@/ui/features/agent/AgentPage";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Mascot } from "@/ui/primitives/Mascot";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t, tn, type StringKey } from "@/ui/strings";

// The drawing's own units. It scales to its box, so these never reach the page as sizes.
const BOX_W = 276;
const BOX_H = 56;
const FACE = 28;
const STEP = 96;
const GAP = 80;
const YOU_W = 56;
// Extra room around a team's lane and before the agents not on the team.
const LANE = 48;
const COLUMN = [20, 20 + YOU_W + GAP, 20 + YOU_W + BOX_W + GAP * 2, 20 + YOU_W + BOX_W * 2 + GAP * 3];
// Never drawn taller than this, so a small team isn't blown up to fill a tall window.
const MIN_H = 700;
// The fitted view leaves this much room around the team, so it opens a step smaller than its box.
const ROOM = 1.25;
const YOU = "person";
const ROUTINES_AGENT = "routines";
type Spot = { x: number; y: number; w: number };
type Box = { x: number; y: number; w: number; h: number };
type Lane = { owner: string; top: number; bottom: number; count: number };

const START: Record<string, string> = { "on-new-mail": "agentsChart.start.newMail", "every-hour": "agentsChart.start.hourly", "every-morning": "agentsChart.start.morning" };

/** Where each box sits, read left to right: you, the lead, the agents it hands work to in a
 *  column, and beside one of them what it made or hands work to: the routines the person made go
 *  beside the Routines agent, which makes them. Agents outside the team follow the team in its
 *  column, faded. Spots are the boxes' left-middle points. */
function layout(cards: readonly AgentCard[], open: (routines: readonly string[]) => boolean) {
  const lead = cards.find((card) => card.default) ?? cards[0];
  const placed = new Map<string, Spot>();
  const parent = new Map<string, string>();
  const lanes: Lane[] = [];
  if (!lead) return { lead, placed, parent, lanes, apart: null as number | null, faded: new Set<string>(), folded: [] as string[], width: 400, height: 160 };
  // Routines (schedules and triggers the person made) belong beside the agent that makes them.
  const maker = cards.find((card) => card.id === ROUTINES_AGENT);
  const routines = maker ? cards.filter((card) => card.kind === "yours").map((card) => card.id) : [];
  // Folded into their maker's box until it's opened, or one of them runs, so the chart stays short.
  const folded = open(routines) ? [] : routines;
  const team = lead.may_assign_to.filter((id) => cards.some((card) => card.id === id) && !routines.includes(id));
  const faded = cards.filter((card) => card.id !== lead.id && !team.includes(card.id));
  let y = 40;
  const rows: number[] = [];
  const below = new Set<string>();
  for (const id of team) {
    const helpers = (id === ROUTINES_AGENT ? routines.filter((other) => !folded.includes(other)) : (cards.find((card) => card.id === id)?.may_assign_to ?? [])).filter((other) => cards.some((card) => card.id === other) && !team.includes(other) && other !== lead.id && !below.has(other));
    // A team sits in its own lane, with room above for its name.
    if (helpers.length && rows.length) y += LANE;
    placed.set(id, { x: COLUMN[2] as number, y, w: BOX_W });
    parent.set(id, lead.id);
    rows.push(y);
    helpers.forEach((other, index) => {
      placed.set(other, { x: COLUMN[3] as number, y: y + index * STEP, w: BOX_W });
      parent.set(other, id);
      below.add(other);
    });
    if (helpers.length) lanes.push({ owner: id, top: y - BOX_H / 2 - 40, bottom: y + (helpers.length - 1) * STEP + BOX_H / 2 + 16, count: helpers.length });
    y += Math.max(1, helpers.length) * STEP + (helpers.length ? LANE : 0);
  }
  const loose = faded.filter((card) => !below.has(card.id) && !folded.includes(card.id));
  // Agents not on the team sit apart, under a line of their own.
  const apart = loose.length ? y + LANE : null;
  if (apart !== null) y = apart;
  loose.forEach((card, index) => placed.set(card.id, { x: COLUMN[2] as number, y: y + index * STEP, w: BOX_W }));
  y += loose.length * STEP;
  const middle = rows.length ? ((rows[0] as number) + (rows[rows.length - 1] as number)) / 2 : 40;
  placed.set(YOU, { x: COLUMN[0] as number, y: middle, w: YOU_W });
  placed.set(lead.id, { x: COLUMN[1] as number, y: middle, w: BOX_W });
  parent.set(lead.id, YOU);
  const right = Math.max(...[...placed.values()].map((spot) => spot.x + spot.w), ...lanes.map(() => (COLUMN[3] as number) + BOX_W + 24));
  return { lead, placed, parent, lanes, apart, faded: new Set(loose.map((card) => card.id)), folded, width: right + 20, height: Math.max(y - STEP + BOX_H, STEP) };
}

/** Links run along one spine per lead, with rounded elbows, so who reports to whom reads at a glance. */
const elbow = (from: Spot, to: Spot) => {
  const start = from.x + from.w;
  if (Math.abs(to.y - from.y) < 1) return `M ${start} ${from.y} H ${to.x}`;
  const spine = start + GAP / 2;
  const turn = Math.min(12, Math.abs(to.y - from.y) / 2) * (to.y > from.y ? 1 : -1);
  return `M ${start} ${from.y} H ${spine} V ${to.y - turn} Q ${spine} ${to.y} ${spine + Math.abs(turn)} ${to.y} H ${to.x}`;
};

/** A small rounded label inside a box, at its right end. */
function Chip({ right, y, text, className }: { right: number; y: number; text: string; className: string }) {
  const width = 20 + text.length * 7.5;
  return (
    <g>
      <rect x={right - width} y={y - 11} width={width} height={22} rx={11} className={className} />
      <text x={right - width / 2} y={y + 5} textAnchor="middle" className="text-sm">{text}</text>
    </g>
  );
}

function Pill({ at, text, tone = "plain" }: { at: { x: number; y: number }; text: string; tone?: "plain" | "danger" }) {
  const width = Math.min(260, 16 + text.length * 8);
  return (
    <g>
      <rect x={at.x - width / 2} y={at.y - 12} width={width} height={24} rx={8} className={tone === "danger" ? "fill-surface-page stroke-status-danger" : "fill-surface-page stroke-line-subtle"} />
      <text x={at.x} y={at.y + 5} textAnchor="middle" className={tone === "danger" ? "fill-status-danger text-md" : "fill-ink-secondary text-md"}>{text}</text>
    </g>
  );
}

// You can call an agent directly: a dotted line from your box, over or under Posty, to its left side.
const dotted = (from: Spot, to: Spot) => {
  const x = from.x + from.w / 2;
  const y = to.y < from.y ? from.y - BOX_H / 2 : from.y + BOX_H / 2;
  return `M ${x} ${y} Q ${x} ${to.y}, ${to.x} ${to.y}`;
};

/** Posty › Agents (IL-40): the team as a chart, read left to right. A link to an agent that's
 *  working flows while it runs. Click an agent for its page beside the chart. */
export function AgentsChart() {
  const cards = useAgentCards();
  const map = useAgentMap();
  const [chosen, setChosen] = useState<string | null>(null);
  const all = cards.data?.cards ?? [];
  const { lead, placed, parent, lanes, apart, faded, folded, width, height } = layout(all, (routines) => routines.some((id) => id === chosen || all.find((card) => card.id === id)?.now?.state === "working") || chosen === ROUTINES_AGENT);
  const tall = Math.max(height, MIN_H) * ROOM;
  const fit: Box = { x: -(width * (ROOM - 1)) / 2, y: -(tall - height) / 2, w: width * ROOM, h: tall };
  const [view, setView] = useState<Box>(fit);
  const drag = useRef<{ x: number; y: number; view: Box } | null>(null);
  const svg = useRef<SVGSVGElement>(null);
  const fitWidth = useRef(width);
  fitWidth.current = width;
  const ready = cards.isSuccess;
  // The wheel (or a trackpad pinch) zooms around the pointer, from a fifth to four times the fit.
  // Added by hand: React's onWheel is passive, so it couldn't stop the page from scrolling.
  useEffect(() => {
    const element = svg.current;
    if (!element) return;
    const wheel = (event: WheelEvent) => {
      event.preventDefault();
      const matrix = element.getScreenCTM();
      if (!matrix) return;
      const at = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
      const by = Math.exp(event.deltaY * (event.ctrlKey ? 0.01 : 0.002));
      setView((now) => {
        const w = Math.min(Math.max(now.w * by, fitWidth.current / 5), fitWidth.current * 4);
        const k = w / now.w;
        const top = now.y - BOX_H / 2;
        return { x: at.x - (at.x - now.x) * k, y: at.y - (at.y - top) * k + BOX_H / 2, w, h: now.h * k };
      });
    };
    element.addEventListener("wheel", wheel, { passive: false });
    return () => element.removeEventListener("wheel", wheel);
  }, [ready]);
  useEffect(() => setView({ x: -(width * (ROOM - 1)) / 2, y: -(tall - height) / 2, w: width * ROOM, h: tall }), [width, height, tall]);
  useEffect(() => {
    const close = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") setChosen(null);
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, []);
  if (cards.isPending) return <Skeleton className="h-6 w-full" />;
  if (cards.isError || !lead) return <ErrorState title={t("agentsChart.error")} onRetry={() => void cards.refetch()} />;
  const edges: readonly MapEdge[] = map.data?.edges ?? [];
  const zoom = (by: number) => setView((now) => ({ x: now.x + (now.w * (1 - by)) / 2, y: now.y + (now.h * (1 - by)) / 2, w: now.w * by, h: now.h * by }));
  const down = (event: PointerEvent<SVGSVGElement>) => {
    if ((event.target as Element).closest("[data-agent]")) return;
    drag.current = { x: event.clientX, y: event.clientY, view };
    event.currentTarget.setPointerCapture(event.pointerId);
  };
  const move = (event: PointerEvent<SVGSVGElement>) => {
    const from = drag.current;
    const box = svg.current?.getBoundingClientRect();
    if (!from || !box) return;
    const scale = from.view.w / box.width;
    setView({ ...from.view, x: from.view.x - (event.clientX - from.x) * scale, y: from.view.y - (event.clientY - from.y) * scale });
  };
  const up = () => {
    const was = drag.current;
    drag.current = null;
    // A click on the empty canvas closes the agent's page; a drag doesn't.
    if (was && was.view === view && chosen) setChosen(null);
  };
  const pick = (id: string) => setChosen((now) => (now === id ? null : id));
  const keys = (id: string) => (event: KeyboardEvent<SVGGElement>) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      pick(id);
    }
  };
  // Every link on the way from you to a working agent flows.
  const live = new Set<string>();
  for (const card of all) {
    if (card.now?.state !== "working") continue;
    for (let at: string | undefined = card.id; at && at !== YOU; at = parent.get(at)) live.add(at);
  }
  const selected = all.find((card) => card.id === chosen);
  const chosenSpot = chosen ? placed.get(chosen) : undefined;
  const youSpot = placed.get(YOU) as Spot;
  const box = (spot: Spot) => ({ x: spot.x, y: spot.y - BOX_H / 2, width: spot.w, height: BOX_H });
  // Open tasks per agent, on the link from whoever gave them.
  const tasksOf = (child: string) => {
    const above = parent.get(child);
    return edges.filter((edge) => (edge.source === above && edge.target === child) || (edge.source === child && edge.target === above));
  };
  const working = all.filter((card) => card.now?.state === "working").length;
  const needsYou = all.filter((card) => card.now?.state === "waiting" || card.now?.state === "blocked").length;
  return (
    <div className="flex min-h-0 flex-1 overflow-hidden bg-surface-sunken">
      <div className={`relative min-w-0 ${chosen ? "basis-1/2 shrink-0" : "flex-1"}`}>
        <svg ref={svg} role="group" aria-label={t("agentsChart.label")} data-testid="agents-chart" viewBox={`${view.x} ${view.y - BOX_H / 2} ${view.w} ${view.h}`} preserveAspectRatio="xMidYMid meet" className="h-full w-full cursor-grab touch-none select-none" onPointerDown={down} onPointerMove={move} onPointerUp={up}>
          <defs>
            <pattern id="chart-dots" width={24} height={24} patternUnits="userSpaceOnUse">
              <circle cx={1} cy={1} r={1.2} className="fill-line-subtle" />
            </pattern>
          </defs>
          <rect x={view.x - view.w} y={view.y - view.h} width={view.w * 3} height={view.h * 3} fill="url(#chart-dots)" />
          {lanes.map((lane) => {
            const owner = all.find((card) => card.id === lane.owner);
            return (
              <g key={`lane-${lane.owner}`} data-testid="chart-lane">
                <rect x={(COLUMN[3] as number) - 24} y={lane.top} width={BOX_W + 48} height={lane.bottom - lane.top} rx={18} strokeWidth={1} className="fill-surface-page stroke-line-subtle opacity-60" />
                <text x={(COLUMN[3] as number) - 4} y={lane.top + 24} className="fill-ink-muted text-sm">{lane.owner === ROUTINES_AGENT ? tn("agentsChart.routines", lane.count) : t("agentsChart.team", { name: owner?.name ?? "", count: lane.count })}</text>
              </g>
            );
          })}
          {apart !== null ? (
            <g>
              <line x1={COLUMN[2]} x2={(COLUMN[2] as number) + BOX_W} y1={apart - BOX_H / 2 - 44} y2={apart - BOX_H / 2 - 44} strokeWidth={1} className="stroke-line-subtle" />
              <text x={COLUMN[2]} y={apart - BOX_H / 2 - 16} className="fill-ink-muted text-sm">{t("agentsChart.notOnTeam")}</text>
            </g>
          ) : null}
          {[...parent].map(([child, above]) => {
            const from = placed.get(above);
            const to = placed.get(child);
            return from && to ? <path key={child} data-testid={live.has(child) ? "chart-live" : undefined} d={elbow(from, to)} fill="none" strokeWidth={live.has(child) ? 2.5 : 1.5} className={live.has(child) ? "edge-running" : "stroke-line-strong"} /> : null;
          })}
          {selected && chosenSpot && selected.id !== lead.id ? (
            <g data-testid="chart-dotted">
              <path d={dotted(youSpot, chosenSpot)} fill="none" strokeWidth={2} strokeDasharray="6 5" className="stroke-ink-muted" />
            </g>
          ) : null}
          <g>
            <circle cx={youSpot.x + YOU_W / 2} cy={youSpot.y} r={YOU_W / 2} strokeWidth={1.5} className="fill-surface-page stroke-line-strong" />
            <text x={youSpot.x + YOU_W / 2} y={youSpot.y + 5} textAnchor="middle" className="fill-ink-primary text-md">{t("agentsChart.you")}</text>
          </g>
          {all.map((card) => {
            const spot = placed.get(card.id);
            if (!spot) return null;
            const state = card.now?.state ?? "idle";
            const start = card.starts?.[0];
            const label = start ? (start.time ?? t(START[start.key] as StringKey)) : null;
            const isChosen = chosen === card.id;
            const status = state === "blocked" || state === "waiting" ? t(state === "blocked" ? "agentsChart.attention" : "agentsChart.waiting") : card.id === lead.id ? t("agentsChart.chief") : null;
            const routinesFolded = card.id === ROUTINES_AGENT && folded.length > 0;
            const chip = routinesFolded || tasksOf(card.id).length > 0;
            const right = spot.x + spot.w - 14;
            return (
              <g key={card.id} data-agent={card.id} data-testid="chart-agent" role="button" tabIndex={0} aria-pressed={isChosen} onClick={() => pick(card.id)} onKeyDown={keys(card.id)} className={`group focus-ring cursor-pointer outline-none ${faded.has(card.id) ? "opacity-50" : ""}`}>
                <title>{[card.name, label, state === "working" ? t("agentsChart.running") : null].filter(Boolean).join(" · ")}</title>
                {/* Boxes rest without an outline; only the chosen one and what's working get one. */}
                <rect {...box(spot)} rx={14} strokeWidth={1.5} className={`${isChosen ? "fill-surface-raised stroke-ink-primary" : state === "working" ? "fill-surface-raised stroke-island-running" : "fill-surface-page stroke-transparent"} transition-colors duration-fast group-hover:stroke-line-strong`} />
                <Mascot seed={card.mascot.seed} shape={card.mascot.style} name={card.name} place={{ x: spot.x + 14, y: spot.y - FACE / 2, size: FACE }} />
                <text x={spot.x + 52} y={status ? spot.y - 2 : spot.y + 7} className="fill-ink-primary font-serif text-xl">{card.name.length > (chip ? 15 : 24) ? `${card.name.slice(0, chip ? 14 : 23)}…` : card.name}</text>
                {/* What needs you takes the second line; a plain agent has one line. */}
                {status ? <text x={spot.x + 52} y={spot.y + 18} className={`text-md ${state === "blocked" ? "fill-status-danger" : state === "waiting" ? "fill-island-waiting" : "fill-ink-muted"}`}>{status}</text> : null}
                {routinesFolded ? <Chip right={right} y={spot.y} text={tn("agentsChart.routines", folded.length)} className="fill-surface-sunken" /> : null}
                {/* The handle shows where you're looking. */}
                {chip ? null : <text x={right} y={spot.y + 5} textAnchor="end" className="fill-ink-muted text-sm opacity-0 transition-opacity duration-fast group-hover:opacity-100 group-focus:opacity-100">@{card.handle}</text>}
                {label ? <g className="opacity-0 transition-opacity duration-fast group-hover:opacity-100 group-focus:opacity-100"><Pill at={{ x: spot.x + spot.w / 2, y: spot.y - BOX_H / 2 }} text={label} /></g> : null}
              </g>
            );
          })}
          {/* Open tasks: a count inside the agent's box; the task shows on hover or focus. Drawn
              last, so the card over the box isn't covered by the next one. */}
          {all.map((card) => {
            const open = tasksOf(card.id);
            const spot = placed.get(card.id);
            if (!open.length || !spot) return null;
            const first = open[0] as MapEdge;
            const trouble = open.some((edge) => edge.trouble);
            const busy = card.now?.state === "working";
            const top = spot.y - BOX_H / 2 - 64;
            return (
              <g key={`task-${card.id}`} data-testid="chart-task" tabIndex={0} className="group focus-ring cursor-default outline-none">
                <title>{open.map((edge) => edge.objective).join("\n")}</title>
                <g className={trouble ? "fill-status-danger" : busy ? "fill-island-running" : "fill-ink-secondary"}>
                  <Chip right={spot.x + spot.w - 14} y={spot.y} text={tn("agentsChart.tasks", open.length)} className={trouble ? "fill-surface-sunken stroke-status-danger" : "fill-surface-sunken"} />
                </g>
                <g className="pointer-events-none opacity-0 transition-opacity duration-fast group-hover:opacity-100 group-focus:opacity-100">
                  <rect x={spot.x} y={top} width={BOX_W + 24} height={54} rx={10} className="fill-surface-inverse" />
                  <text x={spot.x + 14} y={top + 22} className="fill-ink-inverse text-sm">{`${card.name} · ${tn("agentsChart.tasks", open.length)}`}</text>
                  <text x={spot.x + 14} y={top + 42} className="fill-ink-inverse text-md">{first.objective.length > 34 ? `${first.objective.slice(0, 33)}…` : first.objective}</text>
                </g>
              </g>
            );
          })}
        </svg>
        {working || needsYou ? (
          <div className="absolute right-4 top-3 flex items-center gap-4 text-sm text-ink-muted">
            {working ? <span className="flex items-center gap-2"><span className="size-2 rounded-full bg-island-running" />{tn("agentsChart.working", working)}</span> : null}
            {needsYou ? <span className="flex items-center gap-2"><span className="size-2 rounded-full bg-island-waiting" />{tn("agentsChart.needsYou", needsYou)}</span> : null}
          </div>
        ) : null}
        <div className="absolute bottom-3 left-3 flex items-center gap-3">
          <div className="flex flex-col items-center rounded-md border border-line-subtle bg-surface-page">
            <IconButton icon="zoomOut" label={t("agentsChart.zoomOut")} onClick={() => zoom(1.25)} />
            <IconButton icon="zoomIn" label={t("agentsChart.zoomIn")} onClick={() => zoom(0.8)} />
            <IconButton icon="fit" label={t("agentsChart.fit")} onClick={() => setView(fit)} />
          </div>
        </div>
      </div>
      {chosen ? (
        <aside aria-label={t("agentsChart.page")} className="fill-column min-w-0 border-l border-line-subtle bg-surface-page">
          <AgentPage key={chosen} id={chosen} onClose={() => setChosen(null)} />
        </aside>
      ) : null}
    </div>
  );
}
