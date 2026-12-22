"use client";

// Mockup only, not part of the app: Integrations with the agents connected to NexusAI
// (docs/NEXUSAI_MCP_PLAN.md, step 2). Made with the app's own primitives and theme. To run it, copy it
// to frontend/app/gallery/mcp/page.tsx (never commit it there) and open /gallery/mcp?view=list, page
// or add, in the development server. The data is made up.
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type ReactNode } from "react";
import { Icon } from "@/ui/icons";
import { AppShell } from "@/ui/shell/AppShell";
import demo from "@/ui/gallery/fixtures/demo.json";
import { Button } from "@/ui/primitives/Button";
import { CodeView } from "@/ui/primitives/CodeView";
import { Field } from "@/ui/primitives/Field";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input } from "@/ui/primitives/Input";
import { Menu } from "@/ui/primitives/Menu";
import { Page, PageHeader, PageToolbar, SearchField } from "@/ui/primitives/Page";
import { Segmented } from "@/ui/primitives/Segmented";
import { Select } from "@/ui/primitives/Select";
import { SettingRow } from "@/ui/primitives/SettingRow";
import { SheetOption, StepSheet } from "@/ui/primitives/StepSheet";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { Switch } from "@/ui/primitives/Switch";

const nothing = () => undefined;

const DAYS = [
  { value: "all", label: "All" },
  { value: "365", label: "1 year" },
  { value: "90", label: "90 days" },
  { value: "30", label: "30 days" },
];

interface Entry { name: string; sub: string; on: boolean; used?: string; dot?: "failed" | "waiting" }

const AGENTS: readonly Entry[] = [
  { name: "Research agent", sub: "Projects, Travel · 90 days", on: true, used: "Used 12 min ago" },
  { name: "Release bot", sub: "Not connected yet", on: true, dot: "waiting" },
  { name: "Ticket helper", sub: "Its folder was removed, so it reads nothing", on: true, dot: "failed", used: "Used yesterday" },
];

const OTHERS: readonly Entry[] = [
  { name: "Browser", sub: "Browse, read and fill in pages · Microsoft", on: true },
  { name: "GitHub", sub: "Issues, pull requests and code · NexusAI", on: true },
];

function Row({ item, agent = false }: { item: Entry; agent?: boolean }) {
  const [on, setOn] = useState(item.on);
  return (
    <li className="group flex items-center gap-7 border-t border-line-subtle py-3 first:border-t-0">
      <span className="flex min-w-0 flex-1 items-center gap-3">
        <span aria-hidden className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-surface-sunken text-md font-medium text-ink-secondary">
          {item.name.slice(0, 1)}
        </span>
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-md text-ink-primary">{item.name}</span>
          <span className="flex items-center gap-2 text-sm text-ink-muted">
            {item.dot ? <StatusDot tone={item.dot} /> : null}
            <span className="truncate">{item.sub}</span>
          </span>
        </span>
        {agent && item.used ? <span className="shrink-0 text-sm text-ink-muted opacity-0 transition-opacity duration-fast group-focus-within:opacity-100 group-hover:opacity-100">{item.used}</span> : null}
      </span>
      <Switch label={`${item.name} on`} hideLabel checked={on} onChange={setOn} />
    </li>
  );
}

function Kind({ title, items, agent }: { title: string; items: readonly Entry[]; agent?: boolean }) {
  return (
    <div className="flex flex-col">
      <h3 className="pt-3 text-sm text-ink-muted">{title}</h3>
      <ul className="flex flex-col">{items.map((item) => <Row key={item.name} item={item} {...(agent ? { agent } : {})} />)}</ul>
    </div>
  );
}

function List() {
  const [filter, setFilter] = useState("all");
  return (
    <Page label="Integrations">
      <PageHeader
        title="Integrations"
        action={
          <Menu
            label="Add"
            trigger={<Button variant="primary"><Icon name="add" className="h-4 w-4" />Add</Button>}
            items={[
              { id: "link", label: "From a link", onSelect: nothing },
              { id: "connector", label: "Connector", onSelect: nothing },
              { id: "skill", label: "Skill", onSelect: nothing },
              { id: "agent", label: "Outside agent", divider: true, onSelect: nothing },
            ]}
          />
        }
      />
      <PageToolbar
        search={<SearchField label="Search" value="" onChange={nothing} />}
        filters={<Segmented label="Show" hideLabel value={filter} options={[{ value: "all", label: "All" }, { value: "connectors", label: "Connectors" }, { value: "skills", label: "Skills" }, { value: "agents", label: "Outside agents" }]} onChange={setFilter} />}
      />
      <section aria-label="Active" className="flex flex-col gap-1">
        <h2 className="text-md font-medium text-ink-primary">Active</h2>
        <Kind title="Connectors" items={OTHERS} />
        <Kind title="Outside agents" items={AGENTS} agent />
      </section>
    </Page>
  );
}

interface Call { time: string; did: string; result: string; refused?: boolean }

const TODAY: readonly Call[] = [
  { time: "14:12", did: "Opened “Launch plan for March”", result: "4 emails" },
  { time: "14:12", did: "Searched “launch from:priya”", result: "6 found" },
  { time: "14:11", did: "Listed Projects", result: "20 of 64" },
  { time: "14:11", did: "Asked for the folder HR", result: "Not shared", refused: true },
];
const YESTERDAY: readonly Call[] = [
  { time: "17:40", did: "Opened “Flights to Seoul”", result: "2 emails" },
  { time: "17:39", did: "Listed Travel", result: "8 of 8" },
];

function Calls({ day, calls }: { day: string; calls: readonly Call[] }) {
  return (
    <div className="flex flex-col">
      <h3 className="pt-3 text-sm text-ink-muted">{day}</h3>
      <ul className="flex flex-col">
        {calls.map((call) => (
          <li key={call.time + call.did} className="group flex items-center gap-4 border-t border-line-subtle py-2 text-md first:border-t-0">
            <span className="min-w-0 flex-1 truncate text-ink-primary">{call.did}</span>
            <span className="text-sm tabular-nums text-ink-muted opacity-0 transition-opacity duration-fast group-hover:opacity-100">{call.time}</span>
            <span className={`text-sm tabular-nums ${call.refused ? "text-status-warning" : "text-ink-muted"}`}>{call.result}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function AgentPage() {
  const [on, setOn] = useState(true);
  const [days, setDays] = useState("90");
  const [files, setFiles] = useState(false);
  return (
    <div className="mx-auto flex w-full max-w-content flex-col gap-6 p-6">
      <a href="?view=list" className="focus-ring inline-flex items-center gap-1 self-start rounded-sm text-sm text-ink-secondary hover:text-ink-primary">
        <Icon name="chevronLeft" className="h-4 w-4" />
        Integrations
      </a>
      <div className="flex items-center gap-4">
        <span aria-hidden className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-surface-sunken text-xl font-medium text-ink-secondary">R</span>
        <h1 className="min-w-0 flex-1 truncate font-serif text-title text-ink-primary">Research agent</h1>
        <Menu
          label="More"
          trigger={<IconButton icon="more" label="More" />}
          items={[
            { id: "rename", label: "Rename", onSelect: nothing },
            { id: "key", label: "New key", onSelect: nothing },
            { id: "remove", label: "Remove", divider: true, danger: true, onSelect: nothing },
          ]}
        />
        <Switch label="Research agent on" hideLabel checked={on} onChange={setOn} />
      </div>
      <section aria-label="What it reads" className="flex flex-col gap-3">
        <h2 className="text-md font-medium text-ink-primary">What it reads</h2>
        <div className="divide-y divide-line-subtle">
          <SettingRow label="Folders" wide>
            <Button>Projects, Travel<Icon name="chevronDown" className="h-4 w-4" /></Button>
          </SettingRow>
          <SettingRow label="How far back" wide>
            <Segmented label="How far back" hideLabel value={days} options={DAYS} onChange={setDays} />
          </SettingRow>
          <SettingRow label="Attachment names" wide>
            <Switch label="Attachment names" hideLabel checked={files} onChange={setFiles} />
          </SettingRow>
        </div>
      </section>
      <section aria-label="Log" className="flex flex-col">
        <h2 className="text-md font-medium text-ink-primary">Log</h2>
        <Calls day="Today" calls={TODAY} />
        <Calls day="Yesterday" calls={YESTERDAY} />
      </section>
    </div>
  );
}

const FOLDERS: readonly { name: string; count: number; under?: boolean; kept?: boolean }[] = [
  { name: "Projects", count: 64 },
  { name: "Alpha", count: 21, under: true },
  { name: "Newsletters", count: 118 },
  { name: "Travel", count: 8 },
];
const KEPT: readonly { name: string; count: number }[] = [{ name: "HR", count: 12 }, { name: "Payslips", count: 24 }];

const SETUP = `{
  "mcpServers": {
    "nexusai": {
      "command": "nexusai-mcp",
      "env": {
        "NEXUSAI_MCP_KEY": "nxa_made-up-key"
      }
    }
  }
}`;

function Add({ start }: { start: number }) {
  // Opened after the page, as a click would.
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(true), []);
  const [step, setStep] = useState(start);
  const [name, setName] = useState("Research agent");
  const [some, setSome] = useState(true);
  const [picked, setPicked] = useState(["Projects", "Travel"]);
  const [kept, setKept] = useState(false);
  const [days, setDays] = useState("90");
  const [files, setFiles] = useState(false);
  const pick = (folder: string) => setPicked(picked.includes(folder) ? picked.filter((one) => one !== folder) : [...picked, folder]);
  const folder = (item: { name: string; count: number; under?: boolean }) => {
    // A folder brings the ones in it.
    const held = item.under && picked.includes("Projects");
    return <SheetOption key={item.name} multiple label={item.name} note={item.count} indent={Boolean(item.under)} picked={held || picked.includes(item.name)} disabled={Boolean(held)} onPick={() => pick(item.name)} />;
  };
  const steps: { name: string; content: ReactNode; disabled?: boolean }[] = [
    {
      name: "Agent",
      disabled: step === 3,
      content: (
        <Field label="Name">
          {({ id, invalid }) => <Input id={id} invalid={invalid} value={name} onChange={(event) => setName(event.target.value)} />}
        </Field>
      ),
    },
    {
      name: "Folders",
      disabled: step === 3,
      content: (
        <div className="flex flex-col">
          <div role="radiogroup" aria-label="Folders">
            <SheetOption multiple={false} label="Everything Posty reads" note="412" picked={!some} onPick={() => setSome(false)} />
            <SheetOption multiple={false} label="Only some folders" picked={some} onPick={() => setSome(true)} />
          </div>
          {some ? (
            <div className="mt-2 border-t border-line-subtle pt-2">
              {FOLDERS.map(folder)}
              <button type="button" aria-expanded={kept} onClick={() => setKept(!kept)} className="focus-ring mt-2 flex w-full items-center gap-2 rounded-md px-2 py-1 text-left text-sm text-ink-muted hover:text-ink-primary">
                <Icon name={kept ? "chevronDown" : "chevronRight"} className="h-4 w-4" />
                Kept private
              </button>
              {kept ? KEPT.map(folder) : null}
            </div>
          ) : null}
        </div>
      ),
    },
    {
      name: "Limits",
      disabled: step === 3,
      content: (
        <div className="divide-y divide-line-subtle">
          <SettingRow label="How far back">
            <Select label="How far back" value={days} options={DAYS} onChange={setDays} />
          </SettingRow>
          <SettingRow label="Attachment names">
            <Switch label="Attachment names" hideLabel checked={files} onChange={setFiles} />
          </SettingRow>
        </div>
      ),
    },
    {
      name: "Setup",
      disabled: step !== 3,
      content: (
        <div className="flex flex-col gap-3">
          <p className="text-md text-ink-secondary">Paste into the agent’s MCP settings. The key is shown only now.</p>
          <CodeView label="Setup" text={SETUP} expandable={false} />
        </div>
      ),
    },
  ];
  const footer = step === 3 ? (
    <>
      <span className="flex items-center gap-2 text-sm text-ink-muted"><StatusDot tone="waiting" />Not connected yet</span>
      <span className="ml-auto flex gap-2"><Button variant="quiet">Done</Button><Button variant="primary"><Icon name="copy" className="h-4 w-4" />Copy setup</Button></span>
    </>
  ) : (
    <Button variant="primary" className="ml-auto" disabled={!name.trim() || (step > 0 && some && !picked.length)} onClick={() => setStep(step + 1)}>{step === 2 ? "Connect" : "Next"}</Button>
  );
  return <StepSheet title="Connect an agent" open={open} onOpenChange={nothing} steps={steps} step={step} onStep={setStep} footer={footer} />;
}

function View() {
  const query = useSearchParams();
  const view = query.get("view") ?? "list";
  return (
    <AppShell jobs={[]} counts={demo.counts}>
      {view === "page" ? <AgentPage /> : <List />}
      {view === "add" ? <Add start={Number(query.get("step") ?? 0)} /> : null}
    </AppShell>
  );
}

export default function McpMockup() {
  return <Suspense><View /></Suspense>;
}
