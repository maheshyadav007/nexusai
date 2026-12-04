const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const quick = require('../quick-ask.cjs');

const area = { x: 0, y: 25, width: 1440, height: 875 };
// The real key hook listens system-wide; tests count starts and stops instead.
const tapsHeard = { started: 0, stopped: 0, fire: null };
const fakeTaps = ({ fire }) => { tapsHeard.started += 1; tapsHeard.fire = fire; return () => { tapsHeard.stopped += 1; }; };
const tempFile = () => path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'nexusai-quick-')), 'quick-ask.json');

test('shortcuts need a modifier other than Shift and exactly one key', () => {
  for (const good of ['Control+Alt+Space', 'Command+Shift+K', 'Super+Alt+P', 'Alt+F2', 'Control+Shift+/']) assert.ok(quick.validShortcut(good), good);
  for (const bad of ['Space', 'Shift+A', 'Control+Control+A', 'Control+Alt', 'Control+A+B', 'Hyper+A', '', null, 'Control+' + 'A'.repeat(70)]) assert.ok(!quick.validShortcut(bad), String(bad));
});

test('settings fall back to the defaults when missing or damaged', () => {
  const file = tempFile();
  assert.deepEqual(quick.readSettings(file), quick.DEFAULTS);
  fs.writeFileSync(file, '{ not json');
  assert.deepEqual(quick.readSettings(file), quick.DEFAULTS);
  fs.writeFileSync(file, JSON.stringify({ shortcut: 'Shift+A', enabled: 'yes', selection: false }));
  assert.deepEqual(quick.readSettings(file), { ...quick.DEFAULTS, selection: false });
  quick.writeSettings(file, { ...quick.DEFAULTS, shortcut: 'Alt+Q' });
  assert.equal(quick.readSettings(file).shortcut, 'Alt+Q');
});

test('the box sits at the bottom centre of the usable area and grows upward', () => {
  const start = quick.placement(area);
  assert.deepEqual(start, { x: 328, y: 25 + 875 - 96, width: 784, height: 96 });
  const taller = quick.grow(start, 400, area);
  assert.equal(taller.y + taller.height, start.y + start.height);
  assert.equal(taller.height, 400);
  assert.equal(quick.grow(start, 5000, area).height, 640);
  assert.equal(quick.grow(start, 10, area).height, 96);
  const small = { x: 0, y: 0, width: 500, height: 300 };
  assert.ok(quick.placement(small).width <= 500);
  assert.ok(quick.grow(quick.placement(small), 900, small).y >= 0);
});

function fakeClipboard(initial) {
  const board = { text: initial.text ?? '', html: initial.html ?? '', rtf: '', image: { isEmpty: () => true } };
  return {
    board,
    readText: () => board.text, readHTML: () => board.html, readRTF: () => board.rtf, readImage: () => board.image,
    writeText: (text) => { board.text = text; board.html = ''; },
    write: (data) => { board.text = data.text ?? ''; board.html = data.html ?? ''; },
    clear: () => { board.text = ''; board.html = ''; },
  };
}
const wait = () => Promise.resolve();
// Long enough for a press with no page to say it's drawn: it shows after READY_WAIT.
const press = async (run) => { run(); await new Promise((resolve) => setTimeout(resolve, 400)); };

test('the selection is read and the clipboard is given back as it was', async () => {
  const clipboard = fakeClipboard({ text: 'what the person copied', html: '<b>what the person copied</b>' });
  const copy = async () => { clipboard.board.text = '  The PLM release moves to Friday.  '; return true; };
  assert.equal(await quick.captureSelection({ clipboard, copy, wait }), 'The PLM release moves to Friday.');
  assert.equal(clipboard.board.text, 'what the person copied');
  assert.equal(clipboard.board.html, '<b>what the person copied</b>');
});

test('nothing selected gives an empty selection, even when the clipboard already held text', async () => {
  const clipboard = fakeClipboard({ text: 'old text' });
  assert.equal(await quick.captureSelection({ clipboard, copy: async () => true, wait, timeout: 40 }), '');
  assert.equal(clipboard.board.text, 'old text');
  // Copy keys that couldn't be pressed, such as without Accessibility on a Mac.
  assert.equal(await quick.captureSelection({ clipboard, copy: async () => false, wait }), '');
  assert.equal(clipboard.board.text, 'old text');
});

test('a failed copy still gives the clipboard back, and an empty one stays empty', async () => {
  const clipboard = fakeClipboard({});
  await assert.rejects(quick.captureSelection({ clipboard, copy: async () => { throw new Error('boom'); }, wait }));
  assert.equal(clipboard.board.text, '');
});

test('nothing is written to the clipboard when the copy changes nothing, so clipboard history stays clean', async () => {
  const clipboard = fakeClipboard({ text: 'old text' });
  let writes = 0;
  clipboard.writeText = () => { writes++; }; clipboard.write = () => { writes++; }; clipboard.clear = () => { writes++; };
  assert.equal(await quick.captureSelection({ clipboard, copy: async () => true, wait, timeout: 40 }), '');
  assert.equal(writes, 0);
});

test('a long selection is cut to a size a message can carry', async () => {
  const clipboard = fakeClipboard({});
  const copy = async () => { clipboard.board.text = 'x'.repeat(20000); return true; };
  assert.equal((await quick.captureSelection({ clipboard, copy, wait })).length, 8000);
});

function fakes({ taken = [] } = {}) {
  const held = new Map();
  const shown = [];
  class Win {
    constructor(options) { this.bounds = { x: options.x, y: options.y, width: options.width, height: options.height }; this.visible = false; this.focused = false; this.events = {};
      this.webContents = { sent: [], handlers: {}, send: (channel, data) => this.webContents.sent.push([channel, data]), setWindowOpenHandler(handler) { this.handlers.open = handler; }, on(name, handler) { this.handlers[name] = handler; }, isDevToolsOpened: () => false }; }
    setAlwaysOnTop() {} setVisibleOnAllWorkspaces() {} loadURL(url) { this.url = url; return Promise.resolve(); }
    on(name, handler) { this.events[name] = handler; } isDestroyed() { return false; } isVisible() { return this.visible; } isFocused() { return this.focused; }
    show() { this.visible = true; shown.push(this); } focus() { this.focused = true; } hide() { this.visible = false; this.focused = false; }
    setBounds(bounds) { this.bounds = bounds; } getBounds() { return this.bounds; }
  }
  return {
    held, shown,
    BrowserWindow: Win,
    globalShortcut: { register: (key, run) => { if (taken.includes(key)) return false; held.set(key, run); return true; }, unregister: (key) => held.delete(key) },
    screen: { getPrimaryDisplay: () => ({ workArea: area }), getCursorScreenPoint: () => ({ x: 10, y: 10 }), getDisplayNearestPoint: () => ({ workArea: area }), getDisplayMatching: () => ({ workArea: area }) },
  };
}

test('the shortcut opens the box with the selection, and pressing it again puts it away', async () => {
  const electron = fakes();
  const clipboard = fakeClipboard({ text: 'kept' });
  const copy = async () => { clipboard.board.text = 'selected words'; return true; };
  const box = quick.createQuickAsk({ listenTaps: fakeTaps, ...electron, clipboard, platform: 'win32', file: tempFile(), preload: 'preload.cjs', origin: () => 'http://127.0.0.1:4001', main: () => null, copy });
  assert.ok(box.register());
  // Loaded with the shortcut, so the first press doesn't wait for the page.
  assert.ok(!electron.shown.length);
  await press(electron.held.get('Control+Alt+Space'));
  const win = electron.shown[0];
  assert.equal(win.url, 'http://127.0.0.1:4001/quick');
  assert.deepEqual(win.webContents.sent.at(-1), ['nexus:quick-open', { selection: 'selected words', shortcut: 'Control+Alt+Space' }]);
  assert.equal(clipboard.board.text, 'kept');
  assert.ok(win.visible && win.focused);
  // A page that wasn't listening yet takes the press once it is.
  assert.deepEqual(box.take(), { selection: 'selected words', shortcut: 'Control+Alt+Space' });
  assert.equal(box.take(), null);
  assert.ok(box.isWindow(win.webContents));
  box.resize(300);
  assert.equal(win.bounds.height, 300);
  await press(electron.held.get('Control+Alt+Space'));
  assert.ok(!win.visible);
});

test('a press shows the box only once the page has drawn it, in a window of its height', async () => {
  const electron = fakes();
  const box = quick.createQuickAsk({ listenTaps: fakeTaps, ...electron, clipboard: fakeClipboard({}), platform: 'darwin', file: tempFile(), preload: '', origin: () => '', main: () => null, copy: async () => false });
  box.register();
  const opening = box.open({ fromApp: true });
  await new Promise((resolve) => setTimeout(resolve, 20));
  // Asked for, not shown: the page is still drawing the new box.
  assert.ok(!electron.shown.length);
  box.ready(180);
  await opening;
  const win = electron.shown[0];
  assert.ok(win.visible);
  assert.equal(win.bounds.height, 180);
  assert.equal(win.bounds.y + win.bounds.height, 25 + 875);
});

test('a page that never says it has drawn the box still gets it shown', async () => {
  const electron = fakes();
  const box = quick.createQuickAsk({ listenTaps: fakeTaps, ...electron, clipboard: fakeClipboard({}), platform: 'darwin', file: tempFile(), preload: '', origin: () => '', main: () => null, copy: async () => false });
  box.register();
  await box.open({ fromApp: true });
  assert.ok(electron.shown[0].visible);
});

test('a shortcut another app holds is refused and the old one keeps working', () => {
  const electron = fakes({ taken: ['Alt+Space'] });
  const file = tempFile();
  const box = quick.createQuickAsk({ listenTaps: fakeTaps, ...electron, clipboard: fakeClipboard({}), platform: 'win32', file, preload: '', origin: () => '', main: () => null, copy: async () => false });
  box.register();
  assert.equal(box.update({ shortcut: 'Alt+Space' }).error, 'taken');
  assert.ok(electron.held.has('Control+Alt+Space'));
  assert.equal(box.update({ shortcut: 'Space' }).error, 'invalid');
  const saved = box.update({ shortcut: 'Control+Shift+K' });
  assert.equal(saved.error, undefined);
  assert.ok(saved.registered);
  assert.ok(electron.held.has('Control+Shift+K') && !electron.held.has('Control+Alt+Space'));
  assert.equal(quick.readSettings(file).shortcut, 'Control+Shift+K');
  assert.ok(!box.update({ enabled: false }).registered);
  assert.equal(electron.held.size, 0);
});

test('without Accessibility on a Mac the box opens without reading the selection', async () => {
  const electron = fakes();
  let pressed = false;
  const box = quick.createQuickAsk({ listenTaps: fakeTaps, ...electron, clipboard: fakeClipboard({}), systemPreferences: { isTrustedAccessibilityClient: () => false }, platform: 'darwin',
    file: tempFile(), preload: '', origin: () => '', main: () => null, copy: async () => { pressed = true; return true; } });
  box.register();
  await box.open();
  assert.ok(!pressed);
  assert.equal(box.status().selectionAllowed, false);
  assert.equal(electron.shown[0].webContents.sent.at(-1)[1].selection, '');
});

test("Try it from Settings opens the box without pressing copy in NexusAI's own window", async () => {
  const electron = fakes();
  let pressed = false;
  const box = quick.createQuickAsk({ listenTaps: fakeTaps, ...electron, clipboard: fakeClipboard({}), platform: 'win32', file: tempFile(), preload: '', origin: () => '', main: () => null, copy: async () => { pressed = true; return true; } });
  box.register();
  await box.open({ fromApp: true });
  assert.ok(!pressed);
  assert.ok(electron.shown[0].visible);
});

test('the tray notice is shown once', () => {
  const box = quick.createQuickAsk({ listenTaps: fakeTaps, ...fakes(), clipboard: fakeClipboard({}), platform: 'win32', file: tempFile(), preload: '', origin: () => '', main: () => null, copy: async () => false });
  const notices = [];
  box.noticeHidden((shortcut) => notices.push(shortcut));
  box.noticeHidden((shortcut) => notices.push(shortcut));
  assert.deepEqual(notices, ['Control+Alt+Space']);
});

test('only app pages open in the main window', () => {
  const loaded = [];
  const app = { loadURL: (url) => { loaded.push(url); return Promise.resolve(); }, show() {}, focus() {} };
  const box = quick.createQuickAsk({ listenTaps: fakeTaps, ...fakes(), clipboard: fakeClipboard({}), platform: 'win32', file: tempFile(), preload: '', origin: () => 'http://127.0.0.1:4001', main: () => app, copy: async () => false });
  box.openInApp('//evil.example');
  box.openInApp('https://evil.example');
  box.openInApp('/agent/sessions/12?view=full');
  assert.deepEqual(loaded, ['http://127.0.0.1:4001/agent/sessions/12?view=full']);
});

test('a double tap opens the box too, and turning it off stops listening', () => {
  const electron = fakes();
  const before = tapsHeard.started;
  const box = quick.createQuickAsk({ listenTaps: fakeTaps, ...electron, clipboard: fakeClipboard({}), platform: 'win32', file: tempFile(), preload: '', origin: () => '', main: () => null, copy: async () => false });
  box.register();
  assert.equal(tapsHeard.started, before + 1);
  assert.equal(box.status().doubleTapActive, true);
  const stoppedBefore = tapsHeard.stopped;
  box.update({ doubleTap: false });
  assert.equal(tapsHeard.stopped, stoppedBefore + 1);
  assert.equal(box.status().doubleTapActive, false);
  assert.equal(box.status().registered, true);
  box.dispose();
});

test('a double tap with NexusAI in front opens its chat; anywhere else, the quick-ask box', async () => {
  // 2026-12-02: the same double tap, routed by where the person is.
  const electron = fakes();
  const app = { visible: true, focused: true, minimized: false, sent: [], pageFocused: false,
    isDestroyed: () => false, isVisible() { return this.visible; }, isMinimized() { return this.minimized; }, isFocused() { return this.focused; },
    show() {}, focus() {},
    webContents: { send(...args) { app.sent.push(args); }, focus() { app.pageFocused = true; } } };
  const box = quick.createQuickAsk({ listenTaps: fakeTaps, ...electron, clipboard: fakeClipboard({}), platform: 'win32', file: tempFile(), preload: '',
    origin: () => 'http://127.0.0.1:4001', main: () => app, copy: async () => false });
  box.register();
  box.tapped();
  assert.deepEqual(app.sent, [['nexus:open-chat']]);
  // Its page is given the keyboard before the chat opens (TODO 44).
  assert.ok(app.pageFocused);
  assert.equal(electron.shown.length, 0);
  app.minimized = true;
  box.tapped();
  await new Promise((resolve) => setTimeout(resolve, 400));
  assert.equal(app.sent.length, 1);
  assert.equal(electron.shown.length, 1);
  box.dispose();
});

// 2026-12-02, TODO 44: on Windows a window a key hook asks for shows, but the keyboard stays with
// the other app. The page is focused too, and a window still not in front is minimized and restored.
function windowLike({ takesFocusAt = 'focus' } = {}) {
  const steps = [];
  const win = { focused: false, onTop: false, steps,
    show() { steps.push('show'); }, focus() { steps.push('focus'); if (takesFocusAt === 'focus' || (takesFocusAt === 'restore' && steps.includes('restore'))) win.focused = true; },
    minimize() { steps.push('minimize'); }, restore() { steps.push('restore'); },
    setAlwaysOnTop(value) { steps.push(`onTop ${value}`); win.onTop = value; }, isFocused() { return win.focused; },
    webContents: { focus() { steps.push('page'); } } };
  return win;
}

test('a window is put in front with its page focused, and Windows gets the restore when needed', () => {
  const easy = windowLike();
  assert.equal(quick.bringToFront(easy, 'win32'), 'focused');
  assert.deepEqual(easy.steps, ['show', 'focus', 'page']);

  const refused = windowLike({ takesFocusAt: 'restore' });
  assert.equal(quick.bringToFront(refused, 'win32'), 'restored');
  assert.deepEqual(refused.steps, ['show', 'focus', 'page', 'onTop true', 'minimize', 'restore', 'focus', 'page', 'onTop false']);
  assert.equal(refused.onTop, false);

  // The quick-ask box stays on top, as it always is.
  const box = windowLike({ takesFocusAt: 'restore' });
  quick.bringToFront(box, 'win32', { stayOnTop: true });
  assert.equal(box.onTop, true);

  // Nothing of the kind on a Mac, where the window takes focus as asked.
  const mac = windowLike({ takesFocusAt: 'never' });
  assert.equal(quick.bringToFront(mac, 'darwin'), 'focused');
  assert.ok(!mac.steps.includes('minimize'));

  const stuck = windowLike({ takesFocusAt: 'never' });
  assert.equal(quick.bringToFront(stuck, 'win32'), 'not in front');
});

test('a link clicked in the box opens in the app or the browser, never inside the box', async () => {
  const electron = fakes();
  const opened = [];
  const app = { loaded: null, loadURL(url) { this.loaded = url; return Promise.resolve(); }, show() {}, focus() {} };
  const box = quick.createQuickAsk({ listenTaps: fakeTaps, ...electron, clipboard: fakeClipboard({}), platform: 'win32', file: tempFile(), preload: '', origin: () => 'http://127.0.0.1:4001', main: () => app, openExternal: (url) => opened.push(url), copy: async () => false });
  box.register();
  await press(electron.held.get('Control+Alt+Space'));
  const contents = electron.shown[0].webContents;
  let stayed = false;
  contents.handlers['will-navigate']({ preventDefault: () => { stayed = true; } }, 'http://127.0.0.1:4001/documents/view?path=%2Fa.html');
  assert.ok(stayed);
  assert.equal(app.loaded, 'http://127.0.0.1:4001/documents/view?path=%2Fa.html');
  assert.deepEqual(contents.handlers.open({ url: 'https://example.com/page' }), { action: 'deny' });
  assert.deepEqual(opened, ['https://example.com/page']);
  contents.handlers['will-navigate']({ preventDefault() {} }, 'file:///etc/hosts');
  assert.deepEqual(opened, ['https://example.com/page']);
});
