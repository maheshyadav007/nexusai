// Opening NexusAI when the computer starts. On unless the person turned it off, so mail is caught
// up before they look; it then opens minimized, on the taskbar.
const ARG = '--at-startup';

function create({ app, fs, file, launcher, platform, log = () => {} }) {
  // Only an installed app can be opened by the computer; a development run never registers itself.
  const supported = app.isPackaged && (platform === 'win32' || platform === 'darwin');
  const read = () => {
    try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return {}; }
  };
  const write = (saved) => {
    try { fs.writeFileSync(file, JSON.stringify(saved)); } catch (error) { log(`Couldn't save the startup choice: ${error.message}`); }
  };
  // The launcher, never a version folder, which goes away after an update.
  const apply = (enabled) => app.setLoginItemSettings(platform === 'win32' ? { openAtLogin: enabled, path: launcher, args: [ARG] } : { openAtLogin: enabled });
  const enabled = () => read().enabled !== false;
  const status = () => ({ supported, enabled: supported && enabled() });
  return {
    status,
    // Each start says it again, so a moved install or an update keeps pointing at the right file.
    ensure() {
      if (!supported) return;
      const saved = read();
      if (saved.enabled === undefined) write({ enabled: true });
      apply(saved.enabled !== false);
    },
    set(value) {
      if (!supported) return status();
      write({ enabled: Boolean(value) });
      apply(Boolean(value));
      return status();
    },
  };
}

// Whether the computer opened it, rather than the person.
function openedAtStartup(argv, app, platform) {
  if (argv.includes(ARG)) return true;
  return platform === 'darwin' && Boolean(app.getLoginItemSettings().wasOpenedAtLogin);
}

module.exports = { ARG, create, openedAtStartup };
