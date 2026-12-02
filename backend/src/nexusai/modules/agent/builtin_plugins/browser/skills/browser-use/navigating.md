# Moving around a site

- Go to an address with browser_navigate; back with browser_navigate_back.
- Links and buttons: browser_click on the ref from the latest snapshot. A menu that opens on hover: browser_hover on it, then snapshot to see its items.
- Many results over pages: find "Next" or the page numbers in the snapshot and click them; snapshot each page.
- A long page: browser_find with the words you're after shows where they are; only scroll when the page loads more as you go (browser_press_key End, then snapshot, until nothing new appears).
- New tabs: browser_tabs lists them and selects one. Close extra tabs you opened when you're done.
- A pop-up dialog (alert, confirm): browser_handle_dialog to accept or dismiss it, as the job needs.
- After each move, check the page is the one you meant: its title and main heading in the snapshot.
