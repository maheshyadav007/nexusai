// CI only: real mouse input through Windows itself. A click sent through the page or Electron skips
// the window's drag areas, so it passes even when a person's click on the same button does nothing.
const { spawn } = require('node:child_process');

const delay = ms => new Promise(resolve => setTimeout(resolve, ms));

/** Presses the left button at `from` and lets go at `to` (the same point for a click), in screen pixels. */
function mouse(from, to = from) {
  const script = `
    Add-Type -Namespace Nexus -Name Mouse -MemberDefinition '
      [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
      [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
      [DllImport("user32.dll")] public static extern void mouse_event(uint flags, int dx, int dy, uint data, UIntPtr extra);'
    [void][Nexus.Mouse]::SetProcessDPIAware()
    if (-not [Nexus.Mouse]::SetCursorPos(${from.x}, ${from.y})) { throw 'This computer has no desktop to move the mouse on.' }
    Start-Sleep -Milliseconds 300
    [Nexus.Mouse]::mouse_event(2, 0, 0, 0, [UIntPtr]::Zero)
    foreach ($step in 1..10) {
      Start-Sleep -Milliseconds 30
      [void][Nexus.Mouse]::SetCursorPos([int](${from.x} + (${to.x - from.x}) * $step / 10), [int](${from.y} + (${to.y - from.y}) * $step / 10))
    }
    [Nexus.Mouse]::mouse_event(4, 0, 0, 0, [UIntPtr]::Zero)`;
  return new Promise((resolve, reject) => {
    const child = spawn('powershell.exe', ['-NoProfile', '-NonInteractive', '-EncodedCommand', Buffer.from(script, 'utf16le').toString('base64')], { windowsHide: true });
    let problem = '';
    child.stderr.on('data', chunk => { problem += chunk; });
    child.once('error', reject);
    child.once('exit', code => code === 0 ? resolve() : reject(new Error(`Real mouse input failed (${code}): ${problem.slice(0, 500)}`)));
  });
}

/** In the installed app: opens a page from the left bar, goes back with the button at the top left,
 *  and moves the window by its top bar, each with the real mouse. */
async function checkBackButton(window, screen, origin) {
  const page = script => window.webContents.executeJavaScript(script);
  const until = async (script, what) => {
    const deadline = Date.now() + 20000;
    while (!await page(script).catch(() => false)) {
      if (Date.now() > deadline) throw new Error(`${what} The page is ${await page('location.pathname')}.`);
      await delay(250);
    }
  };
  const onScreen = (x, y) => {
    const { x: left, y: top } = window.getContentBounds();
    return screen.dipToScreenPoint({ x: Math.round(left + x), y: Math.round(top + y) });
  };
  const click = async (selector) => {
    const at = await page(`(() => { const box = document.querySelector(${JSON.stringify(selector)}).getBoundingClientRect(); return { x: box.x + box.width / 2, y: box.y + box.height / 2 }; })()`);
    await mouse(onScreen(at.x, at.y));
  };
  const back = '.desktop-caption .window-nav button:last-child';
  window.setPosition(0, 0);
  window.setAlwaysOnTop(true);
  try {
    await window.loadURL(`${origin}/today`);
    // A yes or no: an element can't be sent back from the page.
    await until(`Boolean(document.querySelector('nav a[href="/documents"]') && document.querySelector(${JSON.stringify(back)}))`, 'The left bar and Back did not appear.');
    await delay(2000);
    // This one is outside the top bar, so it also shows that real clicks reach the app here.
    await click('nav a[href="/documents"]');
    await until(`location.pathname === '/documents' && !document.querySelector(${JSON.stringify(back)}).disabled`, 'A real click on Documents in the left bar did not open it.');
    await delay(1000);
    await click(back);
    await until(`location.pathname === '/today'`, 'A real click on Back did not go back.');
    const before = window.getPosition();
    await mouse(onScreen(320, 22), onScreen(420, 82));
    await delay(500);
    const after = window.getPosition();
    if (after[0] === before[0] && after[1] === before[1]) throw new Error('Dragging the top bar did not move the window.');
  } finally {
    window.setAlwaysOnTop(false);
  }
}

module.exports = { checkBackButton };
