const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const yaml = require('js-yaml');
const lib = require('../release-lib.cjs');
const example = require('../release.example.json');
const { freePort, persistentFrontendPort, persistentBackendPort, waitReady } = require('../runtime.cjs');
const http = require('node:http');
const { patchInstallSection, patchInstallUtil, withInstallerTemplates } = require('../installer-templates.cjs');

test('configuration rejects stored passwords, unsafe URLs and invalid server paths', () => {
  assert.equal(lib.validateConfig(structuredClone(example)).version, '0.1.0');
  for (const patch of [
    { version: '../escape' }, { updateBaseUrl: 'https://user:password@example.com/files/' },
    { updateBaseUrl: 'file:///tmp/' }, { updateBaseUrl: 'https://example.com/files' },
    { ssh: { ...example.ssh, password: 'secret' } },
    { server: { ...example.server, root: '/srv/../etc' } },
    { server: { ...example.server, port: 99999 } },
    { signing: { enabled: true } },
  ]) assert.throws(() => lib.validateConfig({ ...structuredClone(example), ...patch }));
});

test('unsigned and signed installations use different feeds', () => {
  const config = { ...example, updateBaseUrl: 'https://example.com/windows/x64/' };
  assert.equal(lib.feedUrl(config, false), 'https://example.com/windows/x64/unsigned/');
  assert.equal(lib.feedUrl(config, true), 'https://example.com/windows/x64/');
});

test('metadata points to immutable versioned artifacts and retains builder hashes', () => {
  const raw = yaml.dump({ version: '0.1.2', files: [{ url: 'Setup.exe', sha512: 'builder-hash' }], path: 'Setup.exe' });
  const result = yaml.load(lib.makeChannelMetadata(raw, '0.1.2', [{ name: 'Setup.exe' }]));
  assert.equal(result.files[0].url, '0.1.2/Setup.exe');
  assert.equal(result.files[0].sha512, 'builder-hash');
  assert.equal(result.path, '0.1.2/Setup.exe');
  assert.throws(() => lib.makeChannelMetadata(raw, '0.1.3', [{ name: 'Setup.exe' }]));
  assert.throws(() => lib.makeChannelMetadata(raw, '0.1.2', [{ name: 'Other.exe' }]));
});

test('changed artifacts and traversal filenames cannot be published', async () => {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'nexusai-release-'));
  try {
    const files = [];
    for (const name of ['Setup.exe', 'latest.yml']) {
      await fs.writeFile(path.join(directory, name), 'original');
      files.push({ name, size: 8, sha256: await lib.sha256(path.join(directory, name)) });
    }
    const manifest = { version: '0.1.0', files };
    await lib.verifyArtifacts(directory, manifest);
    await fs.writeFile(path.join(directory, 'Setup.exe'), 'modified');
    await assert.rejects(lib.verifyArtifacts(directory, manifest), /corrupted/);
    await assert.rejects(lib.verifyArtifacts(directory, { ...manifest, files: [{ name: '../outside' }, files[1]] }), /filename/);
  } finally { await fs.rm(directory, { recursive: true, force: true }); }
});

test('readiness waits for a listening service and rejects a dead child', async () => {
  const port = await freePort();
  const server = http.createServer((_, response) => response.end('ready'));
  await new Promise((resolve) => server.listen(port, '127.0.0.1', resolve));
  try {
    await waitReady(`http://127.0.0.1:${port}`, { exitCode: null, signalCode: null }, 2000);
    await assert.rejects(waitReady(`http://127.0.0.1:${port}`, { exitCode: 1, signalCode: null }), /exited/);
  } finally { await new Promise((resolve) => server.close(resolve)); }
});

test('the frontend origin stays the same across launches and a taken port is replaced', async () => {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'nexusai-origin-'));
  const file = path.join(directory, 'frontend-port');
  let server;
  try {
    const first = await persistentFrontendPort(directory);
    assert.ok(first >= 20000 && first < 32000, `${first} is outside the range systems reserve`);
    assert.equal(await persistentFrontendPort(directory), first);
    // The backend's too, which agents set up over HTTP are given. Each has its own file.
    const backend = await persistentBackendPort(directory);
    assert.equal(await persistentBackendPort(directory), backend);
    assert.equal(Number(await fs.readFile(file, 'utf8')), first);
    // Taken or reserved after a restart: a new one is chosen and kept, and the log says why.
    server = http.createServer();
    await new Promise((resolve) => server.listen(first, '127.0.0.1', resolve));
    const said = [];
    const second = await persistentFrontendPort(directory, (line) => said.push(line));
    assert.notEqual(second, first);
    assert.equal(Number(await fs.readFile(file, 'utf8')), second);
    assert.match(said.join('\n'), new RegExp(`${first} can't be used`));
    // A damaged file doesn't stop the app either.
    await fs.writeFile(file, 'garbage');
    const third = await persistentFrontendPort(directory);
    assert.ok(Number.isInteger(third) && third >= 1024);
  } finally {
    if (server) await new Promise((resolve) => server.close(resolve));
    await fs.rm(directory, { recursive: true, force: true });
  }
});

test('the pinned NSIS templates are patched for side-by-side installation and restored afterwards', async () => {
  const templates = path.join(__dirname, '../node_modules/app-builder-lib/templates/nsis');
  const section = require('node:fs').readFileSync(path.join(templates, 'installSection.nsh'), 'utf8');
  const util = require('node:fs').readFileSync(path.join(templates, 'include/installUtil.nsh'), 'utf8');
  const patched = patchInstallSection(section);
  assert.doesNotMatch(patched, /!insertmacro (uninstallOldVersion|handleUninstallResult)/);
  assert.match(patched, /!insertmacro nxPrepareInstall\n/);
  assert.match(patched, /!insertmacro installApplicationFiles\n!insertmacro nxActivateInstall\n/);
  assert.match(patchInstallUtil(util), /!ifdef NX_RUN_PREVIOUS_UNINSTALLER\nFunction uninstallOldVersion/);
  assert.throws(() => patchInstallSection('unknown template'), /changed/);
  assert.throws(() => patchInstallUtil('unknown template'), /changed/);
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'nexusai-nsis-'));
  try {
    await fs.mkdir(path.join(directory, 'include'));
    await fs.writeFile(path.join(directory, 'installSection.nsh'), section);
    await fs.writeFile(path.join(directory, 'include/installUtil.nsh'), util);
    await assert.rejects(withInstallerTemplates(directory, async () => {
      assert.equal(await fs.readFile(path.join(directory, 'installSection.nsh'), 'utf8'), patched);
      throw new Error('compiler failed');
    }), /compiler failed/);
    assert.equal(await fs.readFile(path.join(directory, 'installSection.nsh'), 'utf8'), section);
    assert.equal(await fs.readFile(path.join(directory, 'include/installUtil.nsh'), 'utf8'), util);
  } finally { await fs.rm(directory, { recursive: true, force: true }); }
});

test('unused Python parts are removed but package code and the stdlib stay', async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'nexusai-python-'));
  const files = ['python.exe', 'Lib/os.py', 'Lib/test/test_os.py', 'Lib/tkinter/__init__.py', 'tcl/tk8.6/ttk/treeview.tcl', 'DLLs/_tkinter.pyd', 'DLLs/_ssl.pyd',
    'Lib/site-packages/referencing/tests/test_core.py', 'Lib/site-packages/referencing/core.py', 'Lib/site-packages/tests/top_level_package.py'];
  try {
    for (const file of files) { await fs.mkdir(path.dirname(path.join(root, file)), { recursive: true }); await fs.writeFile(path.join(root, file), ''); }
    assert.equal(await lib.trimPython(root), 5);
    for (const kept of ['python.exe', 'Lib/os.py', 'DLLs/_ssl.pyd', 'Lib/site-packages/referencing/core.py', 'Lib/site-packages/tests/top_level_package.py']) {
      await fs.access(path.join(root, kept));
    }
    await assert.rejects(fs.access(path.join(root, 'Lib/site-packages/referencing/tests')));
  } finally { await fs.rm(root, { recursive: true, force: true }); }
});

test('the launcher ships inside each version folder and the installer keeps the folder choice', () => {
  const config = lib.windowsBuilderConfig({ appId: 'com.nexusai.pilot', productName: 'NexusAI Beta', packageName: 'nexusai-pilot', version: '0.2.0',
    output: '/out', launcher: '/work/nexusai-launcher.exe', signed: false, signing: {}, updateBaseUrl: '', setupName: 'NexusAI-Beta-Setup-0.2.0.exe' });
  assert.deepEqual(config.extraFiles, [{ from: '/work/nexusai-launcher.exe', to: 'nexusai-launcher.exe' }]);
  assert.equal(config.nsis.allowToChangeInstallationDirectory, true);
  assert.equal(config.nsis.deleteAppDataOnUninstall, false);
  assert.ok(config.files.includes('layout.cjs'));
});
