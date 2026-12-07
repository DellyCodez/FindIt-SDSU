"""Competing writes from separate connections, the way two staff browsers would hit the server.

Each worker gets its own SQLiteStore, so every call opens its own SQLite connection.
A barrier releases the workers together, and the busy timeout makes the loser wait for
the winner's BEGIN IMMEDIATE transaction instead of failing straight away. After each
race the test checks what the database ended up holding, not just the return values.
"""

from contextlib import closing
from datetime import date
import sqlite3
from threading import Barrier, Thread

import pytest

from app import workspace
from app.init_db import initialize_database
from app.storage import SQLiteStore, connect
from app.workspace import change_claim, create_account, mark_disputed

PASSWORD = "Fictional-concurrency-1"
VERIFIED = "Paired or unlocked with their own device"


@pytest.fixture
def world(tmp_path):
    path = initialize_database(tmp_path / "race.sqlite3", seed_demo=False)
    store = SQLiteStore(path)
    people = {name: create_account(store, name.title() + " Example", f"{name}@example.test", PASSWORD,
                                   staff=name.startswith("staff"))
              for name in ("staff", "staff2", "finder", "alex", "blair")}
    found = store.create_item(dict(kind="Found", title="White AirPods Pro case",
                                   description="White AirPods Pro in their case, left on a study table.",
                                   category="Electronics", location="Malcolm A. Love Library", item_type="Earbuds",
                                   report_date=date.today().isoformat()), account_id=people["finder"])
    claims = {name: new_claim(store, found["id"], people, name) for name in ("alex", "blair")}
    return path, people, found["id"], claims


def new_claim(store, item, people, name):
    return store.submit_claim(item, dict(name=name, contact=f"{name}@example.test",
                                         explanation=f"{name} has a fictional sticker on the case."),
                              account_id=people[name])["id"]


def race(path, *jobs):
    """Run each job(store) in its own thread with its own connection, all released at once."""
    gate, results, errors = Barrier(len(jobs)), [None] * len(jobs), []

    def run(index, job):
        store = SQLiteStore(path)
        gate.wait()
        try:
            results[index] = job(store)
        except Exception as error:  # surfaced below so a crash cannot pass silently
            errors.append(error)

    threads = [Thread(target=run, args=(index, job)) for index, job in enumerate(jobs)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert not errors, errors
    return results


def stages(path):
    with closing(connect(path)) as db:
        return dict(db.execute("SELECT id, stage FROM claims WHERE stage <> 'Rejected' ORDER BY id").fetchall())


def test_two_staff_approving_different_claimants_at_once_reserve_the_item_only_once(world):
    path, people, item, claims = world
    for _ in range(5):  # repeat: the race has to come out the same way every time, not by luck
        results = race(path,
                       lambda store: change_claim(store, claims["alex"], "approve", "Pick up at the desk.", people["staff"]),
                       lambda store: change_claim(store, claims["blair"], "approve", "Pick up at the desk.", people["staff2"]))
        assert sorted(results) == [False, True]
        current = stages(path)
        assert sorted(current.values()) == ["Awaiting collection", "Submitted"]
        with closing(connect(path)) as db:
            assert db.execute("SELECT status FROM items WHERE id=?", (item,)).fetchone()[0] == "Open"
            assert db.execute("SELECT count(*) FROM recoveries").fetchone()[0] == 0
        # Reset for the next round: reject the winner and let them claim again.
        winner = next(claim for claim, stage in current.items() if stage == "Awaiting collection")
        assert change_claim(SQLiteStore(path), winner, "reject", "Fictional reset between rounds.", people["staff"])
        name = "alex" if winner == claims["alex"] else "blair"
        claims[name] = new_claim(SQLiteStore(path), item, people, name)


def test_two_staff_confirming_the_same_handover_record_it_once(world):
    path, people, item, claims = world
    assert change_claim(SQLiteStore(path), claims["alex"], "approve", "Pick up at the desk.", people["staff"])
    results = race(path,
                   lambda store: change_claim(store, claims["alex"], "collect", VERIFIED, people["staff"]),
                   lambda store: change_claim(store, claims["alex"], "collect", VERIFIED, people["staff2"]))
    assert sorted(results) == [False, True]
    with closing(connect(path)) as db:
        assert db.execute("SELECT count(*) FROM recoveries WHERE item_id=?", (item,)).fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM claim_events WHERE claim_id=? AND stage='Collected'",
                          (claims["alex"],)).fetchone()[0] == 1
        assert db.execute("SELECT status FROM items WHERE id=?", (item,)).fetchone()[0] == "Returned"
        assert db.execute("SELECT stage FROM claims WHERE id=?", (claims["blair"],)).fetchone()[0] == "Rejected"
    assert stages(path) == {claims["alex"]: "Collected"}


def test_a_dispute_racing_a_handover_never_leaves_a_disputed_item_released(world):
    path, people, item, claims = world
    assert change_claim(SQLiteStore(path), claims["alex"], "approve", "Pick up at the desk.", people["staff"])
    results = race(path,
                   lambda store: mark_disputed(store, item, people["staff2"], "Blair described the same sticker."),
                   lambda store: change_claim(store, claims["alex"], "collect", VERIFIED, people["staff"]))
    with closing(connect(path)) as db:
        disputed = db.execute("SELECT count(*) FROM ownership_disputes WHERE item_id=? AND resolved_at IS NULL",
                              (item,)).fetchone()[0]
        returned = db.execute("SELECT status FROM items WHERE id=?", (item,)).fetchone()[0] == "Returned"
        recoveries = db.execute("SELECT count(*) FROM recoveries").fetchone()[0]
    # Whichever transaction got the write lock first wins. The other must not half-apply.
    assert not (disputed and returned)
    if results[1]:      # handover first: the item is returned, so the dispute was refused
        assert returned and recoveries == 1 and results[0] is False
    else:               # dispute first: the handover was refused and nothing was recorded
        assert disputed and results[0] is True and recoveries == 0
        assert stages(path)[claims["alex"]] == "Awaiting collection"


def test_the_same_claimant_submitting_twice_at_once_gets_one_claim(world):
    path, people, item, claims = world
    assert change_claim(SQLiteStore(path), claims["alex"], "withdraw", "", people["alex"], claimant=True)
    payload = dict(name="alex", contact="alex@example.test", explanation="Double click on the submit button.")
    results = race(path, *[lambda store: store.submit_claim(item, payload, account_id=people["alex"])] * 2)
    assert len([result for result in results if result and not result.get("error")]) == 1
    with closing(connect(path)) as db:
        assert db.execute("""SELECT count(*) FROM claims WHERE item_id=? AND account_id=?
                             AND stage NOT IN ('Rejected','Withdrawn')""", (item, people["alex"])).fetchone()[0] == 1


def test_a_failure_halfway_through_a_handover_rolls_everything_back(world, monkeypatch):
    path, people, item, claims = world
    store = SQLiteStore(path)
    assert change_claim(store, claims["alex"], "approve", "Pick up at the desk.", people["staff"])
    real_event = workspace.claim_event

    def failing_event(db, claim_id, actor, stage, note=None):
        if stage == "Collected":
            raise RuntimeError("simulated crash after the recovery row was written")
        return real_event(db, claim_id, actor, stage, note)

    monkeypatch.setattr(workspace, "claim_event", failing_event)
    with pytest.raises(RuntimeError):
        change_claim(store, claims["alex"], "collect", VERIFIED, people["staff"])
    with closing(connect(path)) as db:
        assert db.execute("SELECT count(*) FROM recoveries").fetchone()[0] == 0
        assert db.execute("SELECT status FROM items WHERE id=?", (item,)).fetchone()[0] == "Open"
    assert stages(path) == {claims["alex"]: "Awaiting collection", claims["blair"]: "Submitted"}
    monkeypatch.setattr(workspace, "claim_event", real_event)
    assert change_claim(store, claims["alex"], "collect", VERIFIED, people["staff"])


def test_raw_connections_serialize_writers_and_the_database_rejects_a_second_reservation(world):
    """No app code involved: two plain sqlite3 connections, like two sqlite3 shells."""
    path, people, item, claims = world
    approve = "UPDATE claims SET stage='Awaiting collection', collection_instructions='Desk pickup' WHERE id=?"
    first, second = connect(path), sqlite3.connect(path, timeout=0.2, isolation_level=None)
    try:
        second.execute("PRAGMA foreign_keys = ON")
        first.execute("BEGIN IMMEDIATE")
        first.execute(approve, (claims["alex"],))
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            second.execute("BEGIN IMMEDIATE")     # a second writer has to wait its turn
        assert second.execute("SELECT stage FROM claims WHERE id=?", (claims["alex"],)).fetchone()[0] == "Submitted"
        first.execute("COMMIT")
        second.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.IntegrityError):
            second.execute(approve, (claims["blair"],))   # one_reserved_claim
        second.execute("ROLLBACK")
    finally:
        first.close()
        second.close()
    assert stages(path) == {claims["alex"]: "Awaiting collection", claims["blair"]: "Submitted"}
