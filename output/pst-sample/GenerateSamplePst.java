import com.aspose.email.*;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.*;

/** Synthetic mailbox fixture. Requires Aspose.Email for Java (evaluation mode works). */
public class GenerateSamplePst {
    static int sequence = 0;
    static void add(FolderInfo folder, String subject, String[] categories,
                    boolean read, int followUp, boolean outbound, boolean draft, boolean attachment) {
        int id = ++sequence;
        String sender = outbound ? "alex@example.com" : "sam@example.net";
        String recipient = outbound ? "sam@example.net" : "alex@example.com";
        MapiMessage message = new MapiMessage(sender, recipient, subject,
            "Hi,\r\n\r\nThis is synthetic test message " + id + ".\r\n" +
            "Topic: " + subject + ".\r\nNo real personal data is included.\r\n\r\nRegards,\r\n" +
            (outbound ? "Alex" : "Sam"));
        message.setSenderName(outbound ? "Alex Morgan (Test User)" : "Sam Taylor (Test Contact)");
        Date date = Date.from(Instant.parse("2026-11-01T09:00:00Z").plusSeconds(id * 3600L));
        message.setDeliveryTime(date);
        message.setClientSubmitTime(date);
        message.setCategories(categories);
        long flags = read ? MapiMessageFlags.MSGFLAG_READ : 0;
        if (outbound) flags |= MapiMessageFlags.MSGFLAG_FROMME;
        if (draft) flags |= MapiMessageFlags.MSGFLAG_UNSENT;
        if (attachment) {
            message.getAttachments().add("sample-invoice.txt",
                "Synthetic invoice\nInvoice: TEST-001\nAmount: USD 125.00\n".getBytes(StandardCharsets.UTF_8));
            flags |= MapiMessageFlags.MSGFLAG_HASATTACH;
        }
        message.setMessageFlags(flags);
        String mid = "<sample-" + id + "@example.com>";
        message.setProperty(new MapiProperty(MapiPropertyTag.PR_INTERNET_MESSAGE_ID_W, (mid + "\0").getBytes(StandardCharsets.UTF_16LE)));
        String headers = "From: " + sender + "\r\nTo: " + recipient + "\r\nSubject: " + subject +
            "\r\nDate: " + java.time.format.DateTimeFormatter.RFC_1123_DATE_TIME.format(date.toInstant().atZone(java.time.ZoneOffset.UTC)) +
            "\r\nMessage-ID: " + mid + "\r\nMIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n";
        message.setProperty(new MapiProperty(MapiPropertyTag.PR_TRANSPORT_MESSAGE_HEADERS_W, (headers + "\0").getBytes(StandardCharsets.UTF_16LE)));
        if (followUp > 0) {
            FollowUpManager.setFlag(message, "Follow up", date, new Date(date.getTime() + 86400000L));
            if (followUp == 2) FollowUpManager.markAsCompleted(message);
        }
        folder.addMessage(message);
    }
    public static void main(String[] args) {
        String path = args.length > 0 ? args[0] : "sample-user.pst";
        try (PersonalStorage pst = PersonalStorage.create(path, FileFormatVersion.Unicode)) {
            FolderInfo inbox = pst.createPredefinedFolder("Inbox", StandardIpmFolder.Inbox);
            FolderInfo sent = pst.createPredefinedFolder("Sent Items", StandardIpmFolder.SentItems);
            FolderInfo drafts = pst.createPredefinedFolder("Drafts", StandardIpmFolder.Drafts);
            FolderInfo deleted = pst.getPredefinedFolder(StandardIpmFolder.DeletedItems);
            FolderInfo junk = pst.createPredefinedFolder("Junk Email", StandardIpmFolder.JunkEmail);
            pst.createPredefinedFolder("Outbox", StandardIpmFolder.Outbox);
            pst.createPredefinedFolder("Calendar", StandardIpmFolder.Appointments);
            pst.createPredefinedFolder("Contacts", StandardIpmFolder.Contacts);
            pst.createPredefinedFolder("Tasks", StandardIpmFolder.Tasks);
            pst.createPredefinedFolder("Notes", StandardIpmFolder.Notes);
            FolderInfo projects = pst.getRootFolder().addSubFolder("Projects");
            FolderInfo alpha = projects.addSubFolder("Project Alpha");
            FolderInfo beta = projects.addSubFolder("Project Beta");
            FolderInfo personal = pst.getRootFolder().addSubFolder("Personal");
            FolderInfo travel = personal.addSubFolder("Travel");
            FolderInfo invoices = pst.getRootFolder().addSubFolder("Invoices");
            pst.getRootFolder().addSubFolder("Archive").addSubFolder("2025");
            for (int i = 0; i < 8; i++) add(inbox, "Inbox test " + (i+1),
                i % 2 == 0 ? new String[]{"Work", "Important"} : new String[]{"Personal"},
                i % 3 != 0, i == 0 ? 1 : i == 2 ? 2 : 0, false, false, i == 4);
            for (int i = 0; i < 4; i++) add(sent, "Sent update " + (i+1), new String[]{"Work"}, true, 0, true, false, false);
            add(drafts, "Draft - proposal in progress", new String[]{"Work"}, true, 0, true, true, false);
            add(drafts, "Draft - weekend plans", new String[]{"Personal"}, true, 0, true, true, false);
            add(deleted, "Old newsletter", new String[]{}, true, 0, false, false, false);
            add(junk, "Synthetic promotional message", new String[]{}, false, 0, false, false, false);
            add(alpha, "Project Alpha kickoff", new String[]{"Work", "Project Alpha"}, true, 1, false, false, false);
            add(alpha, "Project Alpha review", new String[]{"Project Alpha"}, false, 0, false, false, false);
            add(beta, "Project Beta schedule", new String[]{"Work"}, true, 2, false, false, false);
            add(personal, "Family dinner", new String[]{"Personal"}, true, 0, false, false, false);
            add(travel, "Trip confirmation", new String[]{"Personal", "Travel"}, false, 1, false, false, false);
            add(invoices, "Invoice TEST-001", new String[]{"Finance", "Important"}, false, 1, false, false, true);
        }
        System.out.println("Created " + path + " with " + sequence + " synthetic messages.");
        try (PersonalStorage pst = PersonalStorage.fromFile(path)) { inspect(pst, pst.getRootFolder(), ""); }
    }
    static void inspect(PersonalStorage pst, FolderInfo folder, String parent) {
        String path = parent + "/" + folder.getDisplayName();
        for (MapiMessage message : folder.enumerateMapiMessages()) {
            System.out.println(path + " | " + message.getSubject() + " | categories=" + Arrays.toString(message.getCategories()));
        }
        for (FolderInfo child : folder.getSubFolders()) inspect(pst, child, path);
    }
}
