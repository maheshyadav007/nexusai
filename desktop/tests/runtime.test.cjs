const { test } = require('node:test');
const assert = require('node:assert/strict');
const { PYTHON_FLAGS, serviceEnv } = require('../runtime.cjs');

test('bundled services ignore the Python, Node and NexusAI set up on the computer', () => {
  const computer = { PATH: 'C:\\Windows', PYTHONHOME: 'C:\\Python313', NODE_OPTIONS: '--require x', node_path: 'C:\\n', NEXUSAI_HOME: 'C:\\dev', SSL_CERT_FILE: 'C:\\ca.pem' };
  assert.deepEqual(serviceEnv(computer, true), { PATH: 'C:\\Windows', PYTHONHOME: 'C:\\Python313', SSL_CERT_FILE: 'C:\\ca.pem' });
  assert.equal(serviceEnv(computer, false).NEXUSAI_HOME, 'C:\\dev');
  // PYTHON* stays for the person's own commands; our Python ignores it because of -I.
  assert.ok(PYTHON_FLAGS.includes('-I'));
});

test('a local service that stops by itself is started again only once in ten minutes', () => {
  const { mayRestart } = require('../runtime.cjs');
  const minute = 60 * 1000;
  assert.equal(mayRestart([], 0), true);
  // A crash used to close the app; one that keeps crashing still does, with the error shown.
  assert.equal(mayRestart([0], 5 * minute), false);
  assert.equal(mayRestart([0], 11 * minute), true);
});
