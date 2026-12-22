import { renderToStaticMarkup } from "react-dom/server";
import { writeFileSync } from "node:fs";
import type { ReactNode } from "react";
import { Icon, type IconName } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { Switch } from "@/ui/primitives/Switch";
import { Segmented } from "@/ui/primitives/Segmented";
import { SettingRow } from "@/ui/primitives/SettingRow";
import { Card } from "@/ui/primitives/Card";
import { SheetOption } from "@/ui/primitives/StepSheet";
import { controlClass } from "@/ui/primitives/Input";
import { TooltipProvider } from "@radix-ui/react-tooltip";

const no = () => {};
const Cap = ({ n, children }: { n: string; children: ReactNode }) => <p className="mb-3 text-md text-ink-secondary"><b className="font-medium text-ink-primary">{n}</b> {children}</p>;
const Frame = ({ width, height, children }: { width: number; height: number; children: ReactNode }) => <div className="sheet relative flex flex-col overflow-hidden rounded-lg" style={{ width, height }}>{children}</div>;
const Bar = ({ title, children }: { title: ReactNode; children: ReactNode }) => <header className="flex min-h-header shrink-0 items-center gap-4 border-b border-line-subtle px-6">{title}<div className="ml-auto flex shrink-0 items-center gap-2">{children}</div></header>;
const Mark = ({ name, icon }: { name: string; icon?: IconName }) => <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-surface-sunken text-md font-medium text-ink-secondary">{icon ? <Icon name={icon} className="h-4 w-4" /> : name[0]}</span>;
const Row = ({ name, sub, on = true, icon }: { name: string; sub: string; on?: boolean; icon?: IconName }) => (
  <li className="flex items-center gap-7 border-t border-line-subtle py-3 first:border-t-0">
    <span className="flex min-w-0 flex-1 items-center gap-3"><Mark name={name} {...(icon ? { icon } : {})} /><span className="flex min-w-0 flex-col"><span className="truncate text-md text-ink-primary">{name}</span><span className="truncate text-sm text-ink-muted">{sub}</span></span></span>
    <Switch label={name} hideLabel checked={on} onChange={no} />
  </li>
);
const Pick = ({ children }: { children: ReactNode }) => <span className={`${controlClass(false)} flex items-center justify-between gap-2 text-left`}><span className="truncate">{children}</span><Icon name="chevronDown" className="h-4 w-4 shrink-0" /></span>;
const On = ({ checked = true }: { checked?: boolean }) => <Switch label="on" hideLabel checked={checked} onChange={no} />;
const Log = ({ icon, what, when }: { icon: IconName; what: string; when: string }) => <li className="flex items-center gap-3 py-2 text-md text-ink-primary"><Icon name={icon} className="h-4 w-4 shrink-0 text-ink-muted" /><span className="min-w-0 flex-1 truncate">{what}</span><span className="shrink-0 text-sm tabular-nums text-ink-muted">{when}</span></li>;

const STEPS = ["Name", "Access", "Connect"];
const Sheet = ({ step, children, footer, whole = false }: { step: number; children: ReactNode; footer: ReactNode; whole?: boolean }) => (
  <div className="w-dialog rounded-lg border border-line-subtle bg-surface-raised p-5 text-ink-primary shadow-overlay">
    <header className="mb-4 flex items-start justify-between"><h2 className="text-lg font-medium">Connect an agent</h2><Icon name="close" className="h-4 w-4 text-ink-muted" /></header>
    <div className="-mt-2 flex flex-col">
      <nav className="flex gap-4">{STEPS.map((name, i) => <span key={name} className={`flex items-center gap-2 pb-2 pt-1 text-md ${i === step ? "border-b border-ink-primary" : i > step ? "opacity-30" : "opacity-60"}`}><span className={`grid h-4 w-4 place-items-center rounded-full text-xs leading-none ${i < step ? "bg-ink-primary text-surface-raised" : "border border-line-strong"}`}>{i + 1}</span>{name}</span>)}</nav>
      <div className={`overflow-hidden px-1 py-3 ${whole ? "" : "h-step-pane"}`}>{children}</div>
      <footer className="flex items-center gap-2 pt-3">{footer}</footer>
    </div>
  </div>
);
const Fold = ({ label, picked, note, open }: { label: string; picked: boolean; note: string; open: boolean }) => <SheetOption label={label} picked={picked} multiple onPick={no} note={note} fold={{ open, toggle: no, label }} />;
const Find = () => <div className="pb-2"><span className={`${controlClass(false)} flex items-center gap-2 text-ink-muted`}><Icon name="search" className="h-4 w-4" />Find a folder</span></div>;
const Foot = ({ said }: { said: string }) => <><span className="text-sm text-ink-muted">{said}</span><span className="ml-auto flex gap-2"><Button variant="quiet">Back</Button><Button variant="primary">Connect</Button></span></>;
const SETUP = ['{', '  "mcpServers": {', '    "nexusai": {', '      "command": "nexusai-mcp",', '      "env": { "NEXUSAI_KEY": "nx_7Qd2…f4Lk" }', '    }', '  }', '}'];

const page = (
  <TooltipProvider>
    <div className="p-6" style={{ width: 1560 }}>
      <div className="flex gap-6">
        <div><Cap n="1">Integrations: agents that use NexusAI, in their own group</Cap>
          <Frame width={700} height={690}>
            <Bar title={<h1 className="font-serif text-xl text-ink-primary">Integrations</h1>}><Button variant="primary"><Icon name="add" className="h-4 w-4" />Add</Button></Bar>
            <div className="flex flex-col gap-6 px-7 pt-6">
              <div className="flex items-center gap-3"><span className={`${controlClass(false)} flex items-center gap-2 text-ink-muted`}><Icon name="search" className="h-4 w-4" />Search</span><Segmented label="Show" hideLabel value="all" options={[{ value: "all", label: "All" }, { value: "c", label: "Connectors" }, { value: "s", label: "Skills" }]} onChange={no} /></div>
              <section><h2 className="text-md font-medium text-ink-primary">Uses NexusAI</h2><ul className="pt-1"><Row name="Release agent" sub="Mail, tasks · Used 14:10" icon="agent" /><Row name="Report builder" sub="Tasks · Used yesterday" on={false} icon="agent" /></ul></section>
              <section><h2 className="text-md font-medium text-ink-primary">Active</h2><h3 className="pt-3 text-sm text-ink-muted">Connectors</h3><ul><Row name="GitHub" sub="Local MCP server & skill" icon="connectors" /><Row name="Browser" sub="Local MCP server & skill" icon="globe" /></ul></section>
            </div>
          </Frame></div>
        <div><Cap n="2">One agent: what it can read, and what it did</Cap>
          <Frame width={700} height={690}>
            <Bar title={<h1 className="font-serif text-xl text-ink-primary">Release agent</h1>}><On /><span className="inline-flex size-control items-center justify-center text-ink-secondary"><Icon name="more" /></span></Bar>
            <div className="flex flex-col gap-5 px-7 pt-6">
              <Card title="Mail" aside={<On />}>
                <div className="divide-y divide-line-subtle pt-4">
                  <SettingRow label="Folders"><Pick>Read by Posty</Pick></SettingRow>
                  <SettingRow label="How far back"><Pick>Everything</Pick></SettingRow>
                  <SettingRow label="Attachments"><On checked={false} /></SettingRow>
                </div>
              </Card>
              <Card title="Tasks" description="Yours and suggested" aside={<On />}>{null}</Card>
              <section><h2 className="text-md font-medium text-ink-primary">Recent</h2><ul className="divide-y divide-line-subtle pt-1">
                <Log icon="allMail" what="Opened “PLM release sign-off”" when="14:10" />
                <Log icon="search" what="Searched “PLM release” · 6 found" when="14:10" />
                <Log icon="tasks" what="Listed open tasks · 12" when="14:09" />
              </ul></section>
            </div>
          </Frame></div>
      </div>
      <div className="mt-6 flex items-start gap-6">
        <div><Cap n="3">Choosing folders: folded at first, like the sidebar</Cap>
          <Sheet step={1} footer={<Foot said="Read by Posty, tasks" />}>
            <Find />
            <Fold label="Read by Posty" picked note="All" open={false} />
            <Fold label="Kept private" picked={false} note="" open={false} />
            <SheetOption label="Sent" picked={false} multiple onPick={no} />
            <SheetOption label="Drafts" picked={false} multiple onPick={no} />
            <SheetOption label="More" picked={false} multiple onPick={no} lead={<span className="w-4 shrink-0" />} fold={{ open: false, toggle: no, label: "More" }} />
            <h3 className="px-2 pb-1 pt-3 text-sm text-ink-muted">Tasks</h3>
            <SheetOption label="Yours and suggested" picked multiple onPick={no} />
          </Sheet></div>
        <div><Cap n="4">Opened, with only some folders ticked</Cap>
          <Sheet step={1} footer={<Foot said="3 folders, tasks" />}>
            <Find />
            <Fold label="Read by Posty" picked={false} note="3 of 24" open />
            <SheetOption label="PLM" picked multiple onPick={no} indent note="All 2" fold={{ open: true, toggle: no, label: "PLM" }} />
            <div className="pl-5"><SheetOption label="Release" picked multiple onPick={no} indent /><SheetOption label="Defects" picked multiple onPick={no} indent /></div>
            <SheetOption label="Swarm" picked={false} multiple onPick={no} indent />
            <SheetOption label="Travel" picked={false} multiple onPick={no} indent />
            <Fold label="Kept private" picked={false} note="" open={false} />
          </Sheet></div>
        <div><Cap n="5">Then paste this into the other agent</Cap>
          <Sheet step={2} footer={<><span className="text-sm text-ink-muted">The key is shown once</span><span className="ml-auto flex gap-2"><Button variant="quiet">Done</Button><Button variant="primary"><Icon name="copy" className="h-4 w-4" />Copy setup</Button></span></>}>
            <pre className="rounded-md bg-surface-sunken p-4 font-mono text-sm text-ink-primary">{SETUP.join("\n")}</pre>
          </Sheet></div>
      </div>
    </div>
  </TooltipProvider>
);
writeFileSync(process.argv[2]!, `<!doctype html><html lang="en" class="__CLS__"><head><meta charset="utf-8">__CSS__<style>.animate-pop-in{animation:none!important}</style></head><body>${renderToStaticMarkup(page)}</body></html>`);
