'use strict';

// Open Posty by tapping Ctrl twice (Option on a Mac), from anywhere (TODO 4c). Electron's
// globalShortcut needs a main key, so a modifier on its own is heard with a system-wide key hook
// (uiohook-napi), which reports presses as they happen rather than checking the keyboard in a loop.

// Two taps this close together count; a tap is a press shorter than this.
const WITHIN_MS = 350;
const TAP_MS = 250;

/**
 * Hears two quick taps of one key, with nothing else pressed in between, so typing and shortcuts
 * like Ctrl+C never set it off. Fed key events; calls `fire` on the second tap.
 */
function doubleTap({ keys, fire, now = () => Date.now() }) {
  let down = null; // when the key went down, while it's held
  let lastTap = 0;
  let spoiled = false; // another key while it was held
  return {
    keydown(code) {
      if (!keys.includes(code)) {
        lastTap = 0;
        spoiled = down !== null;
        return;
      }
      if (down === null) { down = now(); spoiled = false; }
    },
    keyup(code) {
      if (!keys.includes(code) || down === null) return;
      const held = now() - down;
      down = null;
      if (spoiled || held > TAP_MS) { lastTap = 0; return; }
      const at = now();
      if (lastTap && at - lastTap <= WITHIN_MS) { lastTap = 0; fire(); return; }
      lastTap = at;
    },
  };
}

/**
 * Starts listening, if the key hook loads and, on a Mac, the app may watch the keyboard. Returns
 * how to stop, or null when it can't run; the chord shortcut still works then.
 */
function listen({ platform, systemPreferences, fire, log = () => {}, load = () => require('uiohook-napi') }) {
  if (platform === 'darwin' && !systemPreferences?.isTrustedAccessibilityClient(false)) return null;
  let hook;
  try { hook = load(); } catch (error) { log(`Double tap: the key hook isn't available (${error.message})`); return null; }
  const { uIOhook, UiohookKey } = hook;
  const keys = platform === 'darwin' ? [UiohookKey.Alt, UiohookKey.AltRight] : [UiohookKey.Ctrl, UiohookKey.CtrlRight];
  const taps = doubleTap({ keys, fire });
  const onDown = (event) => taps.keydown(event.keycode);
  const onUp = (event) => taps.keyup(event.keycode);
  try {
    uIOhook.on('keydown', onDown);
    uIOhook.on('keyup', onUp);
    uIOhook.start();
  } catch (error) {
    log(`Double tap: couldn't start (${error.message})`);
    return null;
  }
  return () => {
    uIOhook.off('keydown', onDown);
    uIOhook.off('keyup', onUp);
    try { uIOhook.stop(); } catch { /* already stopped */ }
  };
}

module.exports = { doubleTap, listen, WITHIN_MS, TAP_MS };
