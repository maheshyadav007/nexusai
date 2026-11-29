Synthetic Outlook PST fixture

File: sample-user.pst (Unicode PST)
All messages use synthetic content and example.com/example.net addresses.

Contents verified after reopening:
- 22 messages; 20 have categories; 7 unread; 2 drafts.
- 4 active follow-up flags and 2 completed follow-up flags.
- 2 text attachments.
- Default folders: Inbox, Sent Items, Drafts, Deleted Items, Junk Email,
  Outbox, Calendar, Contacts, Tasks, Notes.
- Custom folders: Projects/Project Alpha, Projects/Project Beta,
  Personal/Travel, Invoices, Archive/2025.
- Categories: Work, Important, Personal, Project Alpha, Travel, Finance.
  Category names are set on messages; category colors are not configured.
- Calendar, Contacts, Tasks, Notes, Outbox and Archive/2025 are empty.

Evaluation limitation: Aspose.Email added '(Aspose.Email Evaluation)' to
message subjects. This fixture is for testing.

Verification:
- Aspose.Email reopened it and checked category names, flags, drafts,
  read/unread state, and attachments.
- The project's pypff reader independently read all 22 messages, bodies,
  transport headers, and attachment counts. Details are in manifest.json.
- Opening in Outlook itself was not tested.

Generation source: GenerateSamplePst.java
Requires Java 17+ and Aspose.Email for Java 26.10 (jdk16 JAR).
Run with a NEW output path:
  java -cp /path/to/aspose-email-26.10-jdk16.jar GenerateSamplePst.java new-sample.pst

SDK: https://docs.aspose.com/email/java/create-new-pst-add-sub-folders-and-messages/
Evaluation terms: https://docs.aspose.com/email/java/licensing/
