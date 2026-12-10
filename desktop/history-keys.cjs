// Back and Forward keys for the window: ⌘[ ⌘] on a Mac, Ctrl+[ Ctrl+] elsewhere. The window has no
// browser keys of its own (and no menu on Windows), so these are caught before the page.
function historyKey(input, platform) {
  if (input.type !== 'keyDown' || input.alt || input.shift) return null;
  const held = platform === 'darwin' ? input.meta && !input.control : input.control && !input.meta;
  if (!held) return null;
  return input.key === '[' ? 'back' : input.key === ']' ? 'forward' : null;
}

module.exports = { historyKey };
