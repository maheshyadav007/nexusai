from nexusai.modules.agent import policy


def test_every_tool_has_a_permission_section_and_sending_stands_alone() -> None:
    names = {name for name, _ in policy.SECTIONS}
    sections = {entry.name: policy.section_of(entry) for entry in policy.TOOL_ENTRIES}
    assert set(sections.values()) <= names
    # Sending mail, and sending into a messenger's room (2026-12-06).
    sending = {tool: section for tool, section in sections.items() if section.startswith("Sending")}
    assert sending == {"send_mail": "Sending mail", "messages_reply": "Sending messages"}
    assert sections["search_mail"] == sections["read_document"] == "Reading"
    assert sections["create_routine"] == sections["install"] == "Routines and integrations"
    assert sections["run_command"] == sections["write_file"] == "Your computer"
