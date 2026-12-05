import json

from nexusai.kernel.config import Config
from nexusai.kernel.database import Database
from nexusai.modules.settings.module import settings_module


def test_the_new_look_replaces_only_the_old_defaults(config: Config) -> None:
    """2026-12: saved old default colour and fonts move to the new ones; choices made on purpose stay."""
    db = Database(config.database_path)
    before = [m for m in settings_module.migrations if m.id not in {"settings_004", "settings_005"}]
    db.migrate(before)
    with db.transaction() as tx:
        for key, value in [("accent", "terracotta"), ("font", "soft"), ("theme", "nexus-dark")]:
            tx.execute("INSERT INTO settings (key, value) VALUES (?, ?)", (key, json.dumps(value)))
    db.migrate(settings_module.migrations)
    saved = {
        row["key"]: json.loads(row["value"])
        for row in db.fetch_all("SELECT key, value FROM settings")
    }
    assert saved == {"accent": "rose", "font": "one", "theme": "nexus-dark"}
    db.close()


def test_a_colour_or_font_picked_on_purpose_stays(config: Config) -> None:
    db = Database(config.database_path)
    db.migrate(
        [m for m in settings_module.migrations if m.id not in {"settings_004", "settings_005"}]
    )
    with db.transaction() as tx:
        tx.execute("INSERT INTO settings (key, value) VALUES ('accent', ?)", (json.dumps("cocoa"),))
        tx.execute("INSERT INTO settings (key, value) VALUES ('font', ?)", (json.dumps("bookish"),))
    db.migrate(settings_module.migrations)
    saved = {
        row["key"]: json.loads(row["value"])
        for row in db.fetch_all("SELECT key, value FROM settings")
    }
    assert saved == {"accent": "cocoa", "font": "bookish"}
    db.close()


def test_an_old_colour_no_longer_offered_moves_to_its_nearest(config: Config) -> None:
    """Bug 2026-12-05: cobalt, moss and plum stayed saved after the theme files dropped them, so
    Settings showed no colour chosen. A Home that already took settings_004 gets them moved too."""
    for old, new in [("moss", "sage"), ("plum", "mauve"), ("cobalt", "rose")]:
        db = Database(config.database_path)
        db.migrate([m for m in settings_module.migrations if m.id != "settings_005"])
        with db.transaction() as tx:
            tx.execute("DELETE FROM settings")
            tx.execute("INSERT INTO settings (key, value) VALUES ('accent', ?)", (json.dumps(old),))
        db.migrate(settings_module.migrations)
        assert (
            json.loads(db.fetch_all("SELECT value FROM settings WHERE key = 'accent'")[0]["value"])
            == new
        )
        db.close()
        config.database_path.unlink()
