"""Private demo workspaces. Keep a history of dispatch changes and aggregate handovers."""
import hashlib
import json
import re
from pathlib import Path

from sqlalchemy import event, JSON, Column, DateTime, Integer, MetaData, String, Table, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError



from storage import connect

schema = MetaData()


@event.listens_for(schema, "after_create")
def protect_new_tables(metadata, connection, tables, **kwargs):
    # Supabase can expose public-schema tables via its Data API. Only the
    # server-side table owner should have access by default.
    if connection.dialect.name == "postgresql":
        for table in tables:
            connection.exec_driver_sql(f'ALTER TABLE "{table.name}" ENABLE ROW LEVEL SECURITY')



units = Table("fr_fleet_units", schema, Column("unit_id", String(32), primary_key=True),
              Column("details", JSON, nullable=False))
events = Table("fr_dispatch_events", schema,
               Column("desk", String(64), primary_key=True), Column("revision", Integer, primary_key=True),
               Column("created_at", DateTime(timezone=True), server_default=func.now()),
               Column("snapshot", JSON, nullable=False))
logs = Table("fr_handover_logs", schema,
             Column("desk", String(64), primary_key=True), Column("revision", Integer, primary_key=True),
             Column("step", Integer, primary_key=True),
             Column("created_at", DateTime(timezone=True), server_default=func.now()),
             Column("details", JSON, nullable=False))


def seed(conn):
    fleet = json.loads((Path(__file__).parent / "data/fleet_units.json").read_text(encoding="utf-8"))
    existing = set(conn.scalars(select(units.c.unit_id)))
    for unit in fleet:
        if unit["id"] not in existing:
            conn.execute(units.insert().values(unit_id=unit["id"], details=unit))


def init_db():
    return connect(schema, "fleet.db", seed)


def sync(engine, desk, update):
    with engine.begin() as conn:
        last = conn.execute(select(events.c.revision, events.c.snapshot).where(events.c.desk == desk)
                            .order_by(events.c.revision.desc()).limit(1)).first()
        revision, previous = last or (0, None)
        if update is None:
            return {"revision": revision, "snapshot": previous}, 200
        if update["revision"] != revision:
            return {"error": "Reload to resume the latest dispatch."}, 409
        snapshot = update["snapshot"]
        revision += 1
        conn.execute(events.insert().values(desk=desk, revision=revision, snapshot=snapshot))
        step = 0
        for section in ("response", "school"):
            current = snapshot[section]
            prior = previous[section] if previous else {}
            before = prior.get("events", []) if current["run"] == prior.get("run") else []
            if current["events"][:len(before)] != before:
                raise ValueError("Timeline changed")
            for entry in current["events"][len(before):]:
                text = entry["text"] if isinstance(entry, dict) else entry
                if re.search(r"handed over|transferred|received at|breakdown reported|handover", text, re.I):
                    step += 1
                    details = dict(run=current["run"], section=section, event=entry,
                                   vehicle=current.get("selected"), custody=current.get("custody", {}))
                    conn.execute(logs.insert().values(desk=desk, revision=revision, step=step, details=details))
        return {"revision": revision}, 200


def dispatch(engine, payload):
    if engine is None:
        return {"status": 503}
    try:
        token = payload["key"]
        if not re.fullmatch("[a-f0-9]{64}", token):
            raise ValueError()
        desk = hashlib.sha256(token.encode()).hexdigest()
        data = payload.get("update")
        if data is not None:
            snapshot = data["snapshot"]
            encoded = json.dumps(snapshot, allow_nan=False)
            if len(encoded) > 131072 or "<" in encoded or not isinstance(data["revision"], int):
                raise ValueError()
            for part in ("response", "school"):
                if not isinstance(snapshot[part]["events"], list):
                    raise ValueError()
        result, status = sync(engine, desk, data)
        return dict(result, status=status)
    except (KeyError, ValueError, TypeError, AttributeError, RecursionError):
        return {"status": 400}
    except IntegrityError:
        return {"status": 409}
    except SQLAlchemyError:
        return {"status": 503}
