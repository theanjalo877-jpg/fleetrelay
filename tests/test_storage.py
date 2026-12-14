from sqlalchemy import select
from dispatch_store import dispatch, init_db, logs, units
import storage


def test_restore_and_handover(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "__file__", str(tmp_path / "storage.py"))
    monkeypatch.setattr(storage, "database_url", lambda: "postgres://demo@127.0.0.1:1/db")
    db = init_db()
    assert db.dialect.name == "sqlite"
    desk = {"key": "a"*64}
    snapshot = {"response": {"selected": "B07", "events": [{"text": "28 passengers transferred"}], "run": "alpha"},
                "school": {"events": [], "run": "beta"}}
    update = dict(desk, update={"revision": 0, "snapshot": snapshot})
    assert dispatch(db, update)["revision"] == 1
    assert dispatch(db, update)["status"] == 409
    db.dispose()
    db = init_db()
    assert dispatch(db, desk)["snapshot"] == snapshot
    assert dispatch(db, {"key": "b"*64})["snapshot"] is None
    with db.connect() as conn:
        assert len(conn.execute(select(units)).all()) == 22
        assert conn.scalar(select(logs.c.details))["vehicle"] == "B07"
