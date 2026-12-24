// The tests' own app and backend, apart from the person's app on 4000/4100, so both can run at once.
// E2E_PORT_SHIFT=1000 moves every port, so two worktrees can run their checks at the same time (the
// core checks follow it; some main-suite files still name the fake servers' usual ports).
const port = (usual: number) => usual + Number(process.env.E2E_PORT_SHIFT ?? 0);
export const APP = `http://127.0.0.1:${port(4050)}`;
export const BACKEND = `http://127.0.0.1:${port(4150)}`;
export const MODEL = `http://127.0.0.1:${port(8766)}`;
export const MAIL_CONTROL = `http://127.0.0.1:${port(8767)}/`;
export const MATRIX = `http://127.0.0.1:${port(8463)}`;
export const IMAP_PORT = port(8143);
export const SMTP_PORT = port(8025);
