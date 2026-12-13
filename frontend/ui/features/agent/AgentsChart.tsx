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
const WIDTH = 1000;
const BOX_W = 190;
const BOX_H = 64;
const FACE = 32;
const ROW = [70, 220, 400, 580];
const YOU = "person";
type Spot = { x: number; y: number };
type Box = { x: number; y: number; w: number; h: number };

const START: Record<string, string> = { "on-new-mail": "agentsChart.start.newMail", "every-hour": "agentsChart.start.hourly", "every-morning": "agentsChart.start.morning" };

/** Where each box sits: you on top, the lead under you, the agents it hands work to in a row,
 *  and an agent one of them hands work to under that one. Agents outside the team sit faded
 *  beside the lead. */
function layout(cards: readonly AgentCard[]) {
  const lead = cards.find((card) => card.default) ?? cards[0];
  const placed = new Map<string, Spot>([[YOU, { x: WIDTH / 2, y: ROW[0] as number }]]);
  const parent = new Map<string, string>();
  if (!lead) return { lead, placed, parent, faded: new Set<string>(), height: 160 };
  placed.set(lead.id, { x: WIDTH / 2, y: ROW[1] as number });
  parent.set(lead.id, YOU);
  const team = lead.may_assign_to.filter((id) => cards.some((card) => card.id === id));
  team.forEach((id, index) => {
    placed.set(id, { x: ((index + 0.5) * WIDTH) / team.length, y: ROW[2] as number });
    parent.set(id, lead.id);
  });
  for (const id of team) {
    for (const below of cards.find((card) => card.id === id)?.may_assign_to ?? []) {
      const spot = placed.get(id);
      if (spot && !placed.has(below) && cards.some((card) => card.id === below)) {
        placed.set(below, { x: spot.x, y: ROW[3] as number });
        parent.set(below, id);
      }
    }
  }
  const faded = new Set(cards.filter((card) => !placed.has(card.id)).map((card) => card.id));
  [...faded].forEach((id, index) => placed.set(id, { x: WIDTH - BOX_W / 2 - 20 - index * (BOX_W + 20), y: ROW[1] as number }));
  const height = Math.max(...[...placed.values()].map((spot) => spot.y)) + BOX_H + 90;
  return { lead, placed, parent, faded, height };
}

const curve = (from: Spot, to: Spot) => {
  const start = { x: from.x, y: from.y + BOX_H / 2 };
  const end = { x: to.x, y: to.y - BOX_H / 2 };
  const middle = (start.y + end.y) / 2;
  return `M ${start.x} ${start.y} C ${start.x} ${middle}, ${end.x} ${middle}, ${end.x} ${end.y}`;
};
const dotted = (from: Spot, to: Spot) => `M ${from.x} ${from.y} Q ${(from.x + to.x) / 2 - 60} ${(from.y + to.y) / 2}, ${to.x} ${to.y}`;

function Pill({ at, text, tone = "plain" }: { at: Spot; text: string; tone?: "plain" | "danger" }) {
  const width = Math.min(260, 16 + text.length * 8);
  return (
    <g>
      <rect x={at.x - width / 2} y={at.y - 12} width={width} height={24} rx={8} className={tone === "danger" ? "fill-surface-page stroke-status-danger" : "fill-surface-page stroke-line-subtle"} />
      <text x={at.x} y={at.y + 5} textAnchor="middle" className={tone === "danger" ? "fill-status-danger text-md" : "fill-ink-secondary text-md"}>{text}</text>
    </g>
  );
}

/** Back office › Agents (IL-40): the team as a chart. Click an agent for its lines and its page. */
export function AgentsChart() {
  const cards = useAgentCards();
  const map = useAgentMap();
  const [chosen, setChosen] = useState<string | null>(null);
  const all = cards.data?.cards ?? [];
  const { lead, placed, parent, faded, height } = layout(all);
  const fit: Box = { x: 0, y: 0, w: WIDTH, h: height };
  // With an agent's page open over the right half, the whole chart fits in the left half.
  const beside: Box = { x: -20, y: -20, w: WIDTH * 2, h: height * 2 };
  const [view, setView] = useState<Box>(fit);
  const drag = useRef<{ x: number; y: number; view: Box } | null>(null);
  const svg = useRef<SVGSVGElement>(null);
  useEffect(() => setView({ x: 0, y: 0, w: WIDTH, h: height }), [height]);
  useEffect(() => {
    const close = (event: globalThis.KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setChosen(null);
      setView({ x: 0, y: 0, w: WIDTH, h: height });
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [height]);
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
    if (was && was.view === view && chosen) {
      setChosen(null);
      setView(fit);
    }
  };
  const pick = (id: string) => {
    const next = chosen === id ? null : id;
    setChosen(next);
    setView(next ? beside : fit);
  };
  const keys = (id: string) => (event: KeyboardEvent<SVGGElement>) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      pick(id);
    }
  };
  const selected = all.find((card) => card.id === chosen);
  const chosenSpot = chosen ? placed.get(chosen) : undefined;
  const leadSpot = placed.get(lead.id) as Spot;
  const youSpot = placed.get(YOU) as Spot;
  return (
    <div className="relative h-chart overflow-hidden rounded-lg border border-line-subtle bg-surface-sunken">
        <svg ref={svg} role="group" aria-label={t("agentsChart.label")} data-testid="agents-chart" viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`} preserveAspectRatio={chosen ? "xMinYMin meet" : "xMidYMin meet"} className="h-full w-full cursor-grab touch-none select-none" onPointerDown={down} onPointerMove={move} onPointerUp={up}>
          {[...parent].map(([child, above]) => {
            const from = placed.get(above);
            const to = placed.get(child);
            return from && to ? <path key={child} d={curve(from, to)} fill="none" strokeWidth={2} className="stroke-line-strong" /> : null;
          })}
          {[...parent].map(([child, above]) => {
            const open = edges.filter((edge) => (edge.source === above && edge.target === child) || (edge.source === child && edge.target === above));
            const from = placed.get(above);
            const to = placed.get(child);
            if (!open.length || !from || !to) return null;
            const first = open[0] as MapEdge;
            const text = open.length === 1 ? t("agentsChart.task", { objective: first.objective.slice(0, 26) }) : tn("agentsChart.tasks", open.length);
            return <Pill key={`task-${child}`} at={{ x: (from.x + to.x) / 2, y: (from.y + to.y) / 2 + 10 }} text={text} tone={open.some((edge) => edge.trouble) ? "danger" : "plain"} />;
          })}
          {selected && chosenSpot ? (
            <g data-testid="chart-dotted">
              {selected.talks_to_person || selected.id !== lead.id ? <path d={dotted(youSpot, chosenSpot)} fill="none" strokeWidth={2} strokeDasharray="6 5" className="stroke-ink-muted" /> : null}
              {selected.id !== lead.id ? <path d={dotted(chosenSpot, leadSpot)} fill="none" strokeWidth={2} strokeDasharray="6 5" className="stroke-ink-muted" /> : null}
              {selected.id !== lead.id ? <Pill at={{ x: (youSpot.x + chosenSpot.x) / 2 - 40, y: (youSpot.y + chosenSpot.y) / 2 }} text={t("agentsChart.youCan", { handle: selected.handle })} /> : null}
              {selected.id !== lead.id && parent.get(selected.id) === lead.id ? <Pill at={{ x: (leadSpot.x + chosenSpot.x) / 2 - 30, y: (leadSpot.y + chosenSpot.y) / 2 - 20 }} text={t("agentsChart.reportsBack")} /> : null}
            </g>
          ) : null}
          <g>
            <rect x={youSpot.x - BOX_W / 2} y={youSpot.y - BOX_H / 2} width={BOX_W} height={BOX_H} rx={12} strokeWidth={1.5} className="fill-surface-page stroke-line-subtle" />
            <text x={youSpot.x} y={youSpot.y + 7} textAnchor="middle" className="fill-ink-primary font-serif text-xl">{t("agentsChart.you")}</text>
          </g>
          {all.map((card) => {
            const spot = placed.get(card.id);
            if (!spot) return null;
            const state = card.now?.state ?? "idle";
            const start = card.starts?.[0];
            const label = start ? (start.time ?? t(START[start.key] as StringKey)) : null;
            const isChosen = chosen === card.id;
            return (
              <g key={card.id} data-agent={card.id} data-testid="chart-agent" role="button" tabIndex={0} aria-pressed={isChosen} onClick={() => pick(card.id)} onKeyDown={keys(card.id)} className={`focus-ring cursor-pointer outline-none ${faded.has(card.id) ? "opacity-60" : ""}`}>
                <rect x={spot.x - BOX_W / 2} y={spot.y - BOX_H / 2} width={BOX_W} height={BOX_H} rx={12} strokeWidth={1.5} className={`${isChosen ? "fill-surface-raised stroke-ink-primary" : "fill-surface-page stroke-line-subtle"} transition-colors duration-fast hover:stroke-line-strong`} />
                <Mascot seed={card.mascot.seed} shape={card.mascot.style} name={card.name} place={{ x: spot.x - BOX_W / 2 + 14, y: spot.y - FACE / 2, size: FACE }} />
                <text x={spot.x - BOX_W / 2 + 58} y={spot.y - 3} className="fill-ink-primary font-serif text-xl">{card.name.length > 15 ? `${card.name.slice(0, 14)}…` : card.name}</text>
                <text x={spot.x - BOX_W / 2 + 58} y={spot.y + 19} className="fill-ink-muted text-md">{card.id === lead.id ? t("agentsChart.chief") : `@${card.handle}`}</text>
                {state === "working" ? <circle cx={spot.x + BOX_W / 2 - 14} cy={spot.y - BOX_H / 2 + 14} r={5} className="fill-agent-running"><title>{t("agentsChart.running")}</title></circle> : null}
                {label ? <Pill at={{ x: spot.x, y: spot.y - BOX_H / 2 }} text={label} /> : null}
                {state === "blocked" || state === "waiting" ? (
                  <text x={spot.x} y={spot.y + BOX_H / 2 + 20} textAnchor="middle" className={state === "blocked" ? "fill-status-danger text-md" : "fill-ink-secondary text-md"}>{t(state === "blocked" ? "agentsChart.attention" : "agentsChart.waiting")}</text>
                ) : null}
              </g>
            );
          })}
        </svg>
        <div className="absolute bottom-3 left-3 flex items-center gap-3">
          <div className="flex items-center rounded-md border border-line-subtle bg-surface-page">
          <IconButton icon="zoomOut" label={t("agentsChart.zoomOut")} onClick={() => zoom(1.25)} />
          <IconButton icon="zoomIn" label={t("agentsChart.zoomIn")} onClick={() => zoom(0.8)} />
          <IconButton icon="fit" label={t("agentsChart.fit")} onClick={() => setView(chosen ? beside : fit)} />
          </div>
          {chosen ? null : (
            <div className="flex items-center gap-3 rounded-md border border-line-subtle bg-surface-page px-3 py-1 text-sm text-ink-secondary">
              <span>{t("agentsChart.legend.hands")}</span>
              <span>{t("agentsChart.legend.calls")}</span>
            </div>
          )}
      </div>
      {chosen ? (
        <aside aria-label={t("agentsChart.page")} className="absolute inset-y-0 right-0 w-drawer overflow-y-auto border-l border-line-subtle bg-surface-page p-4">
          <AgentPage key={chosen} id={chosen} onClose={() => { setChosen(null); setView(fit); }} />
        </aside>
      ) : null}
    </div>
  );
}
