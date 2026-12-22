import { renderToStaticMarkup } from "react-dom/server";
import { writeFileSync } from "node:fs";
import { Icon, type IconName } from "@/ui/icons";
import { Mascot } from "@/ui/primitives/Mascot";
import { Button } from "@/ui/primitives/Button";
import { MENU_PANEL } from "@/ui/primitives/Menu";

const IB = ({ icon, on = false }: { icon: IconName; on?: boolean }) => <span className={`inline-flex size-control shrink-0 items-center justify-center rounded-md text-ink-secondary ${on ? "bg-hover text-ink-primary" : ""}`}><Icon name={icon} /></span>;
const Posty = () => <Mascot seed="posty" shape="round" name="Posty" size="sm" />;

function Header({ title, open = false }: { title: string | null; open?: boolean }) {
  return (
    <header className="flex h-topbar shrink-0 items-center gap-1 px-2">
      <div className="min-w-0 flex-1">
        <span className={`flex w-fit min-w-0 max-w-full items-center gap-2 rounded-md px-2 py-1 text-md ${open ? "bg-hover" : ""}`}>
          <Posty />
          <span className="shrink-0 font-medium text-ink-primary">Posty</span>
          {title ? <span className="min-w-0 truncate text-ink-muted">{title}</span> : null}
          <Icon name="chevronDown" className="h-3 w-3 shrink-0 text-ink-muted" />
        </span>
      </div>
      <IB icon="newChat" /><IB icon="openFull" /><IB icon="minimize" />
    </header>
  );
}
const Panel = ({ children, tall = true }: { children: React.ReactNode; tall?: boolean }) => <div className="sheet relative flex w-dock flex-col overflow-hidden rounded-lg" style={{ height: tall ? 620 : 300 }}>{children}</div>;
const Cap = ({ n, children }: { n: string; children: React.ReactNode }) => <p className="mb-3 text-md text-ink-secondary"><b className="font-medium text-ink-primary">{n}</b> {children}</p>;

const Chat = () => (
  <div className="flex flex-1 flex-col gap-4 p-4 text-md text-ink-primary">
    <p className="ml-auto rounded-lg bg-surface-sunken px-3 py-2">What’s left for the PLM release?</p>
    <p>Two things: Ravi’s test report, due Friday, and the sign-off from Ana.</p>
  </div>
);
const Row = ({ title, when, hover = false, current = false, pinned = false }: { title: string; when: string; hover?: boolean; current?: boolean; pinned?: boolean }) => (
  <li className={`flex items-center gap-3 rounded-md px-3 py-2 text-md ${hover ? "bg-selected" : current ? "bg-surface-sunken" : ""}`}>
    <span className="flex w-4 shrink-0 justify-center"><Icon name={pinned ? "roomPin" : "chat"} className="h-3 w-3 text-ink-faint" /></span>
    <span className="min-w-0 flex-1 truncate text-ink-primary">{title}</span>
    {hover ? <span className="flex h-4 items-center text-ink-primary"><Icon name="more" /></span> : <span className="shrink-0 text-sm tabular-nums text-ink-muted">{when}</span>}
  </li>
);
const Group = ({ title, children }: { title: string; children: React.ReactNode }) => <div><h3 className="px-3 pb-1 pt-3 text-sm font-medium text-ink-muted">{title}</h3><ul>{children}</ul></div>;
const Item = ({ icon, label, danger = false }: { icon: IconName; label: string; danger?: boolean }) => <div className={`flex items-center gap-3 rounded-sm px-3 py-2 text-md ${danger ? "text-status-danger" : "text-ink-primary"}`}><Icon name={icon} /><span>{label}</span></div>;
const RowMenu = ({ style }: { style: React.CSSProperties }) => <div className={`${MENU_PANEL} absolute`} style={style}><Item icon="roomPin" label="Pin" /><Item icon="edit" label="Rename" /><div className="my-1 h-px bg-line-subtle" /><Item icon="trash" label="Delete" danger /></div>;

const page = (
  <div className="p-6" style={{ width: 1560 }}>
    <div className="flex gap-6">
      <div><Cap n="1">Posty at the top of the chat</Cap><Panel><Header title="PLM release status" /><Chat /></Panel></div>
      <div><Cap n="2">The chat list: Pinned first, ⋯ on hover</Cap>
        <Panel><Header title="PLM release status" open /><Chat />
          <div className="surface-glass absolute w-menu overflow-hidden rounded-md border border-line-subtle shadow-overlay" style={{ top: 48, left: 8 }}>
            <div className="m-2 flex items-center gap-2 rounded-md border border-line-subtle px-3 py-2 text-md text-ink-muted"><Icon name="search" className="h-3 w-3" />Find a chat</div>
            <div className="px-1 pb-2">
              <Group title="Pinned"><Row title="Weekly status report" when="12 Dec" pinned /></Group>
              <Group title="Today"><Row title="PLM release status" when="14:10" current /><Row title="Flights to Seoul" when="11:32" hover /><Row title="Reply to Ana about sign-off" when="09:05" /></Group>
              <Group title="Earlier"><Row title="Clean up old folders" when="19 Dec" /></Group>
              <div className="mt-1 flex items-center justify-center gap-1 px-3 py-2 text-sm text-ink-muted">All sessions<Icon name="chevronRight" className="h-3 w-3" /></div>
            </div>
            <div className="border-t border-line-subtle p-1"><div className="flex items-center gap-3 px-3 py-2 text-md font-medium text-accent-default"><Icon name="newChat" />New chat</div></div>
          </div>
          <RowMenu style={{ top: 306, left: 250 }} />
        </Panel></div>
      <div><Cap n="3">Delete asks once</Cap>
        <Panel><Header title="Flights to Seoul" /><Chat />
          <div className="absolute inset-0 grid place-items-center bg-surface-scrim/40 p-4">
            <div className="w-full rounded-lg bg-surface-raised p-5 text-ink-primary shadow-overlay">
              <h2 className="text-lg font-medium">Delete “Flights to Seoul”?</h2>
              <p className="mt-1 text-md text-ink-muted">Its messages and working files go for good. Tasks, memory and saved documents stay.</p>
              <div className="mt-4 flex justify-end gap-2"><Button variant="quiet">Cancel</Button><Button variant="danger">Delete</Button></div>
            </div>
          </div>
        </Panel></div>
    </div>
  </div>
);
writeFileSync(process.argv[2]!, `<!doctype html><html lang="en" class="__CLS__"><head><meta charset="utf-8">__CSS__<style>.animate-pop-in{animation:none!important}</style></head><body>${renderToStaticMarkup(page)}</body></html>`);
