"""The old memory store: markdown files in Home and memory_proposals. Since the intelligence
layer (decision 17) nothing reads or writes them; a Home that wasn't reset keeps them as they
are. Only the table's migration stays, since migrations run forward only."""

from nexusai.kernel.database import Migration

MIGRATION = Migration(
    "agent_memory_001",
    """
CREATE TABLE memory_proposals (
  id INTEGER PRIMARY KEY AUTOINCREMENT, agent TEXT NOT NULL, text TEXT NOT NULL, source TEXT, time TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending');
""",
)
