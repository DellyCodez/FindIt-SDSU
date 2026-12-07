"""The demo database tool only ever replaces its own fictional files."""

import pytest

from app.init_db import initialize_database
from app.storage import SQLiteStore
from app.workspace import create_account
from tools.demo_overhaul import is_demo_database, populate, replace_demo_database


def test_replace_rebuilds_a_demo_file_but_refuses_a_real_one(tmp_path, monkeypatch):
    monkeypatch.setenv("FINDIT_DEMO", "1")
    demo = tmp_path / "demo.sqlite3"
    populate(demo, "fictional demo password")
    with pytest.raises(FileExistsError):
        populate(demo, "fictional demo password")       # never overwritten by accident
    assert is_demo_database(demo)
    replace_demo_database(demo)
    assert not demo.exists()
    populate(demo, "fictional demo password")

    real = initialize_database(tmp_path / "findit.sqlite3", seed_demo=False)
    create_account(SQLiteStore(real), "Real Person", "someone@sdsu.edu", "a long enough password")
    assert not is_demo_database(real)
    with pytest.raises(SystemExit):
        replace_demo_database(real)
    assert real.exists()
