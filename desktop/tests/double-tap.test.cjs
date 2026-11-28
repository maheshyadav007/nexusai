const { test } = require('node:test');
const assert = require('node:assert/strict');
const { doubleTap, listen } = require('../double-tap.cjs');

const CTRL = 29;
const C = 46;

function clock() {
  let t = 1000;
  return { now: () => t, wait: (ms) => { t += ms; } };
}

function play(steps) {
  const time = clock();
  let fired = 0;
  const taps = doubleTap({ keys: [CTRL], fire: () => { fired += 1; }, now: time.now });
  for (const [kind, code, ms = 0] of steps) {
    time.wait(ms);
    taps[kind](code);
  }
  return fired;
}

test('two quick taps of Ctrl open it', () => {
  assert.equal(play([['keydown', CTRL], ['keyup', CTRL, 80], ['keydown', CTRL, 120], ['keyup', CTRL, 80]]), 1);
});

test('typing and shortcuts never set it off', () => {
  // Ctrl+C twice: another key while Ctrl was held.
  assert.equal(play([['keydown', CTRL], ['keydown', C, 30], ['keyup', C, 30], ['keyup', CTRL, 30], ['keydown', CTRL, 100], ['keydown', C, 30], ['keyup', C, 30], ['keyup', CTRL, 30]]), 0);
  // A key between the taps.
  assert.equal(play([['keydown', CTRL], ['keyup', CTRL, 80], ['keydown', C, 50], ['keyup', C, 30], ['keydown', CTRL, 50], ['keyup', CTRL, 80]]), 0);
  // Ctrl held, not tapped.
  assert.equal(play([['keydown', CTRL], ['keyup', CTRL, 600], ['keydown', CTRL, 100], ['keyup', CTRL, 80]]), 0);
  // Two taps too far apart.
  assert.equal(play([['keydown', CTRL], ['keyup', CTRL, 80], ['keydown', CTRL, 900], ['keyup', CTRL, 80]]), 0);
});

test('a third tap starts over, so three taps open it once', () => {
  assert.equal(play([['keydown', CTRL], ['keyup', CTRL, 60], ['keydown', CTRL, 100], ['keyup', CTRL, 60], ['keydown', CTRL, 100], ['keyup', CTRL, 60]]), 1);
});

test("without Accessibility on a Mac, or without the hook, it doesn't run and the chord stays", () => {
  const mac = listen({ platform: 'darwin', systemPreferences: { isTrustedAccessibilityClient: () => false }, fire: () => {} });
  assert.equal(mac, null);
  const missing = listen({ platform: 'win32', fire: () => {}, load: () => { throw new Error('no module'); } });
  assert.equal(missing, null);
});
