"""The Alembic history is one straight line: two branches that each added 0011 and 0012 must never meet again as two heads."""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def script() -> ScriptDirectory:
    return ScriptDirectory.from_config(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")))


def test_there_is_exactly_one_head_and_no_revision_is_used_twice():
    directory = script()
    revisions = list(directory.walk_revisions())
    assert len(directory.get_heads()) == 1
    assert len({r.revision for r in revisions}) == len(revisions)


def test_the_level_one_migrations_follow_the_leaderboard_ones():
    revisions = {r.revision: r for r in script().walk_revisions()}
    assert revisions["0013"].doc.startswith("performance leaderboard")
    assert revisions["0014"].down_revision == "0013" and revisions["0014"].doc == "complaint_intake_tables"
    assert revisions["0015"].down_revision == "0014"
    assert revisions["0016"].down_revision == "0015"
    assert script().get_heads() == ["0016"]
