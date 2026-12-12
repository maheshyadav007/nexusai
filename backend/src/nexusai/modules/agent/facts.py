"""The old learned facts. Since the intelligence layer (decision 17) nothing reads or writes
them; only the tables' migration stays, since migrations run forward only."""

from nexusai.kernel.database import Migration

MIGRATION = Migration(
    "agent_scoped_facts_001",
    """
CREATE TABLE learned_facts(
 id TEXT PRIMARY KEY,line TEXT NOT NULL,text TEXT NOT NULL,thread INTEGER,account TEXT,
 status TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 1,seen_at TEXT NOT NULL,expires_at TEXT);
CREATE TABLE learned_fact_versions(
 fact TEXT NOT NULL,revision INTEGER NOT NULL,status TEXT NOT NULL,expires_at TEXT,time TEXT NOT NULL,
 PRIMARY KEY(fact,revision));
""",
)
