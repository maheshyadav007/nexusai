"""What a room is called, from the database, for anything that came from one."""

from nexusai.kernel.database import Database


def room_name(db: Database, room: int | None) -> str | None:
    """None when there's no room or it's gone, so nothing points to one that isn't there."""
    rows = db.fetch_all("SELECT name FROM chat_rooms WHERE id = ?", (room,)) if room else []
    return str(rows[0]["name"]) if rows else None
