# Filling in forms

1. Snapshot the form. List its fields: label, kind (text, drop-down, check box, date, file), and whether it's required (marked * or "required").
2. Match each field to what you were given. A required field with no value given: ask, don't guess.
3. Fill the text fields in one browser_fill_form call, by their refs.
4. Drop-downs: browser_select_option with the option's visible text. Check boxes and radio buttons: browser_click on their ref. Dates: type them in the format the field shows (its placeholder or the example next to it).
5. Snapshot again and compare every field with what you were asked. Fix any that differ.
6. Error messages appear next to fields after a check or a submit: read them, fix the field, snapshot again.
7. A form over several pages ("Next", "Continue"): one page at a time, checking each before moving on.
8. File uploads: only files the person named, with browser_file_upload.
9. Submit only what you were asked to submit. If something on the form wasn't in what you were given (a declaration, a payment amount), ask first.
10. After submitting, snapshot: note the confirmation text or reference number and report it.
