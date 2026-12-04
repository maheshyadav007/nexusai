from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import create_app
from nexusai.kernel.config import Config


@pytest.fixture
def client(config: Config) -> Iterator[TestClient]:
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as test:
        yield test


def test_help_lists_the_guide_pages_in_its_order_with_names_filled(client: TestClient) -> None:
    response = client.post("/api/queries/guide.pages", json={})
    assert response.status_code == 200, response.text
    found = response.json()["pages"]
    assert [page["path"] for page in found][:2] == ["pages/basics.md", "pages/mail-folders.md"]
    assert found[0]["title"] == "The basics"
    # The agents' names stand in for placeholders, which the person never sees.
    assert all("{{" not in page["text"] and "{{" not in page["description"] for page in found)
    settings = next(page for page in found if page["path"] == "pages/settings.md")
    assert "Back office" in settings["text"]
