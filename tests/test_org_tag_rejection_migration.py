import sqlite3

import pytest

from choque.database import Database
from choque.org_tag_rejections_schema import MIGRATION_101
from choque.org_tags_schema import MIGRATION_100


def test_org_upgrade_preserves_completed_history_sequence_and_identity_guards():
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("CREATE TABLE registration_gate_records(id INTEGER PRIMARY KEY)")
    connection.execute("INSERT INTO registration_gate_records VALUES (1)")
    connection.executescript(MIGRATION_100)
    for index in range(1, 17):
        connection.execute(
            "INSERT INTO org_tag_requests(id,registration_id,registration_code,source_guild_id,request_guild_id,"
            "target_guild_id,discord_id,username,role_id,approver_role_id,channel_id,message_id,status,approved_by,approved_at,nonce,created_at,updated_at) "
            "VALUES (?,1,'BGR:77',123,222,333,456,'user',666,777,888,?,'COMPLETED',900,1000,?,1000,1000)",
            (index, 1000 + index, f"{index:024x}"),
        )
    columns = [row[1] for row in connection.execute("PRAGMA table_info(org_tag_requests)")]
    before = connection.execute("SELECT * FROM org_tag_requests ORDER BY id").fetchall()
    connection.execute("UPDATE sqlite_sequence SET seq=90 WHERE name='org_tag_requests'")
    connection.commit()
    connection.execute("BEGIN IMMEDIATE")
    for statement in Database._sql_statements(MIGRATION_101):
        connection.execute(statement)
    connection.commit()
    assert (
        connection.execute(
            f"SELECT {','.join(columns)} FROM org_tag_requests ORDER BY id"
        ).fetchall()
        == before
    )
    assert (
        connection.execute(
            "SELECT seq FROM sqlite_sequence WHERE name='org_tag_requests'"
        ).fetchone()[0]
        == 90
    )
    assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        connection.execute("UPDATE org_tag_requests SET username='forged' WHERE id=1")
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        connection.execute("UPDATE org_tag_requests SET message_id=9999 WHERE id=1")
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "UPDATE org_tag_requests SET status='REJECTED',approved_by=NULL,rejected_by=900,rejected_at=1001,rejection_reason=NULL WHERE id=1"
        )
    connection.close()
