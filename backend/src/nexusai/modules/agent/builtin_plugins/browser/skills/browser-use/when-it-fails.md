# When a browser step fails

- "Ref not found" or the wrong element: the page changed. Snapshot again and use the new ref.
- Nothing happened after a click: wait with browser_wait_for for the words you expect, then snapshot. Still nothing: take a screenshot to see whether something covers it; try browser_press_key Enter on it, or another way to the same place.
- A sign-in page appears: stop and ask the person to sign in in the Browser window. Never type a password.
- A captcha or "are you a robot": the person has to do it. Ask, then carry on.
- The page is blank or "can't be reached": check the address; try once more; then say it's down.
- A download or file the job needs isn't there: say so, don't make one up.
- The same step fails twice: try another way once, then stop and say where it stopped and what the page said.
