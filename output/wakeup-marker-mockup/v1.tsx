import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { writeFileSync } from "node:fs";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Icon, type IconName } from "@/ui/icons";
import { Composer } from "@/ui/features/assistant/Composer";
import { Markdown } from "@/ui/features/assistant/Markdown";
import { Button } from "@/ui/primitives/Button";
import { IconButton } from "@/ui/primitives/IconButton";
import { Mascot } from "@/ui/primitives/Mascot";

/** One marker, one place. Filled while there's something to press; plain once it ran. */
function Marker({ when, state, purpose, action }: { when: string; state?: ReactNode; purpose: string; action?: ReactNode }) {
  return (
    <div role="note" className={`flex items-center gap-3 px-3 ${action ? "rounded-lg bg-surface-sunken py-2 pr-2" : ""}`}>
      <Icon name="time" className="h-4 w-4 shrink-0 text-ink-muted" />
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="text-sm tabular-nums text-ink-muted">Posty · {when}{state ? <> · {state}</> : null}</span>
        <span className={`text-md ${action ? "text-ink-primary" : "text-ink-secondary"}`}>{purpose}</span>
      </span>
      {action}
    </div>
  );
}

// The chat's own message looks (ChatView's UserMessage isn't exported).
const Me = ({ children }: { children: string }) => <div className="flex flex-col items-end"><div className="max-w-full whitespace-pre-wrap break-words rounded-sm bg-accent-fill px-3 py-2 text-md text-accent-fillOn">{children}</div></div>;
const Posty = ({ children }: { children: string }) => <Markdown text={children} />;

function Header({ title }: { title: string }) {
  return (
    <header className="flex h-topbar shrink-0 items-center gap-1 px-2">
      <span className="flex min-w-0 flex-1 items-center gap-2 px-2 text-md">
        <Mascot seed="posty" shape="round" name="Posty" size="sm" />
        <span className="shrink-0 font-medium text-ink-primary">Posty</span>
        <span className="min-w-0 truncate text-ink-muted">{title}</span>
        <Icon name="chevronDown" className="h-3 w-3 shrink-0 text-ink-muted" />
      </span>
      {(["newChat", "openFull", "minimize"] as const).map((icon: IconName) => <IconButton key={icon} icon={icon} label={icon} tooltip={false} />)}
    </header>
  );
}

const Box = ({ above }: { above?: ReactNode }) => (
  <div className="flex flex-col gap-2 p-3">
    {above}
    <Composer value="" onChange={() => {}} onSubmit={() => {}} placeholder="Ask Posty" label="Message" leading={<span className="flex h-6 w-6 items-center justify-center text-ink-secondary"><Icon name="add" /></span>} />
  </div>
);

const Frame = ({ n, name, children, title, above }: { n: number; name: string; children: ReactNode; title?: string; above?: ReactNode }) => (
  <section className="flex w-dock flex-col">
    <p className="mb-3 text-md text-ink-secondary"><b className="font-medium text-ink-primary">{n}</b> {name}</p>
    <div className="sheet flex flex-1 flex-col overflow-hidden rounded-lg">
      {title ? <Header title={title} /> : null}
      <div className="flex flex-1 flex-col gap-3 p-4">{children}</div>
      {title ? <Box above={above} /> : null}
    </div>
  </section>
);

/** Only when a waiting marker is out of view: the look of messages waiting to be sent. */
const Waiting = () => (
  <section className="flex flex-col gap-1 rounded-lg bg-surface-sunken p-2">
    <header className="flex items-center gap-2 px-1 text-sm text-ink-muted">
      <Icon name="time" className="h-3 w-3" />3 waiting<Icon name="chevronDown" className="ml-auto h-3 w-3" />
    </header>
    <ol className="flex flex-col">
      {[["14:30", "Notes for the supplier review"], ["Thu 09:00", "Check if the pilot build passed"], ["Fri 16:00", "See if anyone answered about the venue"]].map(([when, what]) => (
        <li key={what} className="flex items-center gap-3 rounded-md pl-1">
          <span className="w-guide shrink-0 text-sm tabular-nums text-ink-muted">{when}</span>
          <span className="min-w-0 flex-1 text-md text-ink-secondary">{what}</span>
          <IconButton icon="close" label={`Cancel ${what}`} tooltip={false} />
        </li>
      ))}
    </ol>
  </section>
);

const Cancel = <Button variant="quiet">Cancel</Button>;

const page = (
  <div className="flex flex-col gap-6 p-6" style={{ width: 544 }}>
    <Frame n={1} name="Waiting" title="Supplier review">
      <Me>At 2:30, prepare my notes for the supplier review.</Me>
      <Posty>Will do. I’ll use the last two reports and Friday’s mail.</Posty>
      <Marker when="14:30" purpose="Notes for the supplier review" action={Cancel} />
      <Me>And did the pilot build pass?</Me>
      <Posty>Not yet. It’s still running, so I’ll look again.</Posty>
      <Marker when="Thu 09:00" purpose="Check if the pilot build passed" action={Cancel} />
    </Frame>
    <Frame n={2} name="Scrolled past: one line above the box, open here" title="Supplier review" above={<Waiting />}>
      <Me>Which supplier had the late deliveries?</Me>
      <Posty>{"Two did, both in November:\n\n- **Northwind**, 6 days late\n- **Alder Parts**, 2 days late"}</Posty>
      <Me>Put that at the top of the notes.</Me>
      <Posty>It’ll be the first point.</Posty>
    </Frame>
    <Frame n={3} name="Ran on time">
      <Marker when="14:30" purpose="Notes for the supplier review" />
      <Posty>{"Your notes are ready. Three things to raise:\n\n1. Late deliveries in November\n2. The new price list, from January\n3. Who signs off samples"}</Posty>
    </Frame>
    <Frame n={4} name="Ran late">
      <Marker when="14:30" state={<span className="font-medium text-ink-secondary">ran late, 16:05</span>} purpose="Notes for the supplier review" />
      <Posty>{"Your notes are ready. The review is at 16:30, so start with these:\n\n1. Late deliveries in November\n2. The new price list, from January"}</Posty>
    </Frame>
    <Frame n={5} name="Missed, by more than a day">
      <Posty>I’ll look again on Saturday.</Posty>
      <Marker when="Sat 19 Dec, 09:00" state={<span className="font-medium text-status-warning">Missed</span>} purpose="Check if the pilot build passed" action={<Button>Run now</Button>} />
    </Frame>
    <Frame n={6} name="Cancelled">
      <Posty>Will do. I’ll use the last two reports and Friday’s mail.</Posty>
      <Marker when="14:30" state="Cancelled" purpose="Notes for the supplier review" action={<Button variant="quiet">Undo</Button>} />
    </Frame>
  </div>
);
writeFileSync(process.argv[2]!, renderToStaticMarkup(<QueryClientProvider client={new QueryClient()}>{page}</QueryClientProvider>));
