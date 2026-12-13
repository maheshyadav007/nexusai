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
const BOX_W = 236;
const BOX_H = 56;
const FACE = 28;
const STEP = 78;
const GAP = 40;
const YOU_W = 100;
const COLUMN = [20, 20 + YOU_W + GAP, 20 + YOU_W + BOX_W + GAP * 2, 20 + YOU_W + BOX_W * 2 + GAP * 3];
// Never drawn taller than this, so a small team isn't blown up to fill a tall window.
const MIN_H = 700;
// The fitted view leaves this much room around the team, so it opens a step smaller than its box.
const ROOM = 1.25;
const YOU = "person";
const ROUTINES_AGENT = "routines";
type Spot = { x: number; y: number; w: number };
type Box = { x: number; y: number; w: number; h: number };

const START: Record<string, string> = { "on-new-mail": "agentsChart.start.newMail", "every-hour": "agentsChart.start.hourly", "every-morning": "agentsChart.start.morning" };

/** Where each box sits, read left to right: you, the lead, the agents it hands work to in a
 *  column, and beside one of them what it made or hands work to: the routines the person made go
 *  beside the Routines agent, which makes them. Agents outside the team follow the team in its
 *  column, faded. Spots are the boxes' left-middle points. */
function layout(cards: readonly AgentCard[], open: (routines: readonly string[]) => boolean) {
  const lead = cards.find((card) => card.default) ?? cards[0];
  const placed = new Map<string, Spot>();
  const parent = new Map<string, string>();
  if (!lead) return { lead, placed, parent, faded: new Set<string>(), folded: [] as string[], width: 400, height: 160 };
  // Routines (schedules and triggers the person made) belong beside the agent that makes them.
  const maker = cards.find((card) => card.id === ROUTINES_AGENT);
  const routines = maker ? cards.filter((card) => card.kind === "yours").map((card) => card.id) : [];
  // Folded into their maker's box until it's opened, or one of them runs, so the chart stays short.
  const folded = open(routines) ? [] : routines;
  const team = lead.may_assign_to.filter((id) => cards.some((card) => card.id === id) && !routines.includes(id));
  const faded = cards.filter((card) => card.id !== lead.id && !team.includes(card.id));
  let row = 0;
  const below = new Set<string>();
  for (const id of team) {
    placed.set(id, { x: COLUMN[2] as number, y: 40 + row * STEP, w: BOX_W });
    parent.set(id, lead.id);
    const helpers = (id === ROUTINES_AGENT ? routines.filter((other) => !folded.includes(other)) : (cards.find((card) => card.id === id)?.may_assign_to ?? [])).filter((other) => cards.some((card) => card.id === other) && !team.includes(other) && other !== lead.id && !below.has(other));
    helpers.forEach((other, index) => {
      placed.set(other, { x: COLUMN[3] as number, y: 40 + (row + index) * STEP, w: BOX_W });
      parent.set(other, id);
      below.add(other);
    });
    row += Math.max(1, helpers.length);
  }
  const loose = faded.filter((card) => !below.has(card.id) && !folded.includes(card.id));
  loose.forEach((card, index) => placed.set(card.id, { x: COLUMN[2] as number, y: 40 + (row + index) * STEP, w: BOX_W }));
  row += loose.length;
  const middle = 40 + ((Math.max(row, 1) - 1) * STEP) / 2;
  placed.set(YOU, { x: COLUMN[0] as number, y: middle, w: YOU_W });
  placed.set(lead.id, { x: COLUMN[1] as number, y: middle, w: BOX_W });
  parent.set(lead.id, YOU);
  const right = Math.max(...[...placed.values()].map((spot) => spot.x + spot.w));
  return { lead, placed, parent, faded: new Set(loose.map((card) => card.id)), folded, width: right + 20, height: 40 + Math.max(row, 1) * STEP };
}

const curve = (from: Spot, to: Spot) => {
  const start = { x: from.x + from.w, y: from.y };
  const end = { x: to.x, y: to.y };
  const middle = (start.x + end.x) / 2;
  return `M ${start.x} ${start.y} C ${middle} ${start.y}, ${middle} ${end.y}, ${end.x} ${end.y}`;
};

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
  const { lead, placed, parent, faded, folded, width, height } = layout(all, (routines) => routines.some((id) => id === chosen || all.find((card) => card.id === id)?.now?.state === "working") || chosen === ROUTINES_AGENT);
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
  return (
    <div className="flex min-h-0 flex-1 overflow-hidden bg-surface-sunken">
      <div className={`relative min-w-0 ${chosen ? "basis-1/2 shrink-0" : "flex-1"}`}>
        <svg ref={svg} role="group" aria-label={t("agentsChart.label")} data-testid="agents-chart" viewBox={`${view.x} ${view.y - BOX_H / 2} ${view.w} ${view.h}`} preserveAspectRatio="xMidYMid meet" className="h-full w-full cursor-grab touch-none select-none" onPointerDown={down} onPointerMove={move} onPointerUp={up}>
          {[...parent].map(([child, above]) => {
            const from = placed.get(above);
            const to = placed.get(child);
            return from && to ? <path key={child} data-testid={live.has(child) ? "chart-live" : undefined} d={curve(from, to)} fill="none" strokeWidth={2} className={live.has(child) ? "edge-running" : "stroke-line-strong"} /> : null;
          })}
          {selected && chosenSpot && selected.id !== lead.id ? (
            <g data-testid="chart-dotted">
              <path d={dotted(youSpot, chosenSpot)} fill="none" strokeWidth={2} strokeDasharray="6 5" className="stroke-ink-muted" />
            </g>
          ) : null}
          <g>
            <rect {...box(youSpot)} rx={12} strokeWidth={1.5} className="fill-surface-page stroke-line-subtle" />
            <text x={youSpot.x + youSpot.w / 2} y={youSpot.y + 7} textAnchor="middle" className="fill-ink-primary font-serif text-xl">{t("agentsChart.you")}</text>
          </g>
          {all.map((card) => {
            const spot = placed.get(card.id);
            if (!spot) return null;
            const state = card.now?.state ?? "idle";
            const start = card.starts?.[0];
            const label = start ? (start.time ?? t(START[start.key] as StringKey)) : null;
            const isChosen = chosen === card.id;
            return (
              <g key={card.id} data-agent={card.id} data-testid="chart-agent" role="button" tabIndex={0} aria-pressed={isChosen} onClick={() => pick(card.id)} onKeyDown={keys(card.id)} className={`group focus-ring cursor-pointer outline-none ${faded.has(card.id) ? "opacity-60" : ""}`}>
                <title>{[card.name, label, state === "working" ? t("agentsChart.running") : null].filter(Boolean).join(" · ")}</title>
                <rect {...box(spot)} rx={12} strokeWidth={1.5} className={`${isChosen ? "fill-surface-raised stroke-ink-primary" : state === "working" ? "fill-surface-page stroke-island-running" : "fill-surface-page stroke-line-subtle"} transition-colors duration-fast hover:stroke-line-strong`} />
                <Mascot seed={card.mascot.seed} shape={card.mascot.style} name={card.name} place={{ x: spot.x + 12, y: spot.y - FACE / 2, size: FACE }} />
                <text x={spot.x + 50} y={spot.y - 2} className="fill-ink-primary font-serif text-xl">{card.name.length > 24 ? `${card.name.slice(0, 23)}…` : card.name}</text>
                {/* What needs you takes the second line, so it never sits on top of it. */}
                <text x={spot.x + 50} y={spot.y + 18} className={`text-md ${state === "blocked" ? "fill-status-danger" : state === "waiting" ? "fill-ink-secondary" : "fill-ink-muted"}`}>{state === "blocked" || state === "waiting" ? t(state === "blocked" ? "agentsChart.attention" : "agentsChart.waiting") : card.id === lead.id ? t("agentsChart.chief") : card.id === ROUTINES_AGENT && folded.length ? `@${card.handle} · ${tn("agentsChart.routines", folded.length)}` : `@${card.handle}`}</text>
                {state === "working" ? <circle cx={spot.x + spot.w - 12} cy={spot.y - BOX_H / 2 + 12} r={5} className="fill-island-running" /> : null}
                {label ? <g className="opacity-0 transition-opacity duration-fast group-hover:opacity-100 group-focus:opacity-100"><Pill at={{ x: spot.x + spot.w / 2, y: spot.y - BOX_H / 2 }} text={label} /></g> : null}
              </g>
            );
          })}
          {/* Open tasks: a small count on the agent's corner; the task shows on hover or focus.
              Drawn last, so no box covers it. */}
          {[...parent].map(([child, above]) => {
            const open = edges.filter((edge) => (edge.source === above && edge.target === child) || (edge.source === child && edge.target === above));
            const to = placed.get(child);
            if (!open.length || !to) return null;
            const first = open[0] as MapEdge;
            const trouble = open.some((edge) => edge.trouble);
            const at = { x: to.x + to.w - 16, y: to.y + BOX_H / 2 };
            const text = open.length === 1 ? t("agentsChart.task", { objective: first.objective.slice(0, 40) }) : tn("agentsChart.tasks", open.length);
            return (
              <g key={`task-${child}`} data-testid="chart-task" tabIndex={0} className="group focus-ring cursor-default outline-none">
                <title>{open.map((edge) => edge.objective).join("\n")}</title>
                <circle cx={at.x} cy={at.y} r={11} strokeWidth={1.5} className={trouble ? "fill-surface-page stroke-status-danger" : "fill-surface-page stroke-line-strong"} />
                <text x={at.x} y={at.y + 5} textAnchor="middle" className={trouble ? "fill-status-danger text-md" : "fill-ink-secondary text-md"}>{open.length}</text>
                <g className="pointer-events-none opacity-0 transition-opacity duration-fast group-hover:opacity-100 group-focus:opacity-100">
                  <Pill at={{ x: at.x - 60, y: at.y + 26 }} text={text} tone={trouble ? "danger" : "plain"} />
                </g>
              </g>
            );
          })}
        </svg>
        <div className="absolute bottom-3 left-3 flex items-center gap-3">
          <div className="flex items-center rounded-md border border-line-subtle bg-surface-page">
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
