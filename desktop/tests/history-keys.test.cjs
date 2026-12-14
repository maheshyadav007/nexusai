const { test } = require('node:test');
const assert = require('node:assert/strict');
const { historyKey } = require('../history-keys.cjs');

const key = (k, mods = {}) => ({ type: 'keyDown', key: k, meta: false, control: false, alt: false, shift: false, ...mods });

test('⌘[ and ⌘] on a Mac, Ctrl on Windows', () => {
  assert.equal(historyKey(key('[', { meta: true }), 'darwin'), 'back');
  assert.equal(historyKey(key(']', { meta: true }), 'darwin'), 'forward');
  assert.equal(historyKey(key('[', { control: true }), 'win32'), 'back');
  assert.equal(historyKey(key(']', { control: true }), 'win32'), 'forward');
});

test('anything else is left to the page', () => {
  assert.equal(historyKey(key('[', { control: true }), 'darwin'), null);
  assert.equal(historyKey(key('[', { meta: true }), 'win32'), null);
  assert.equal(historyKey(key('[', { meta: true, shift: true }), 'darwin'), null);
  assert.equal(historyKey(key('k', { meta: true }), 'darwin'), null);
  assert.equal(historyKey({ ...key('[', { meta: true }), type: 'keyUp' }, 'darwin'), null);
});

test('Back never returns to the startup screen: history is cleared once the app has loaded', () => {
  const main = require('node:fs').readFileSync(require('node:path').join(__dirname, '..', 'main.cjs'), 'utf8');
  const loaded = main.indexOf('await window.loadURL(origin);');
  const cleared = main.indexOf('window.webContents.navigationHistory.clear();', loaded);
  assert.ok(loaded > 0 && cleared > loaded && cleared - loaded < 200);
});
