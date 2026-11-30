import pytest

from nexusai.kernel.config import Config
from nexusai.kernel.database import Database


def test_a_failed_commit_leaves_the_database_writable(config: Config) -> None:
    """A COMMIT that failed kept its transaction open, so every later write was refused."""
    db = Database(config.database_path)
    with db.transaction() as tx:
        tx.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY)")
        tx.execute(
            "CREATE TABLE child (parent INTEGER REFERENCES parent(id) DEFERRABLE INITIALLY DEFERRED)"
        )
    # The constraint is checked at COMMIT, so it's the COMMIT that fails, as a full disk would.
    with pytest.raises(Exception, match="FOREIGN KEY"), db.transaction() as tx:
        tx.execute("INSERT INTO child VALUES (42)")
    with db.transaction() as tx:
        tx.execute("INSERT INTO parent VALUES (1)")
    assert db.fetch_all("SELECT COUNT(*) FROM child")[0][0] == 0
    assert db.fetch_all("SELECT COUNT(*) FROM parent")[0][0] == 1
    db.close()
