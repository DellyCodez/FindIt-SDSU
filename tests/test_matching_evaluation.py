"""The labeled matching comparison (database/matching_evaluation.py) as a regression check."""

from datetime import date

from app.init_db import initialize_database
from app.matching import possible_matches
from app.storage import SQLiteStore, connect
from database.matching_evaluation import run


def test_final_matching_beats_or_equals_both_older_approaches_on_the_labeled_set():
    results = run()["results"]
    final, alexander, andy, listing = (results[name] for name in ("final", "alexander", "andy_alerts", "andy_listing"))
    # Measured values, recorded in docs/database-evaluation.md. A change that lowers them should be a decision.
    assert final["recall_at_3"] == 1.0 and final["top1_exact"] == 1.0
    assert final["wrong_suggestions"] == 0 and final["suggestions_for_lost_reports_with_no_match"] == 0
    for older in (alexander, andy):
        assert final["recall_at_3"] >= older["recall_at_3"]
        assert final["precision"] >= older["precision"]
    # Listing every opposite report finds everything but buries it in unrelated reports.
    assert listing["wrong_suggestions"] > 20


def test_match_reasons_only_use_public_fields(tmp_path):
    store = SQLiteStore(initialize_database(tmp_path / "private.sqlite3", seed_demo=False))
    today = date.today().isoformat()
    common = dict(category="Electronics", item_type="Earbuds", brand="Apple", model="AirPods Pro", color="White",
                  location="Malcolm A. Love Library", report_date=today)
    lost = store.create_item(dict(common, kind="Lost", title="White AirPods Pro", description="White AirPods Pro case.",
                                  private_details="Zebra engraving under the hinge"))
    store.create_item(dict(common, kind="Found", title="White AirPods Pro case", description="White AirPods Pro found.",
                           private_details="Zebra engraving under the hinge"))
    [match] = possible_matches(store, store.get_item(lost["id"]))
    assert "zebra" not in " ".join(match["reasons"]).lower()
    assert "private_details" not in match["item"]


def test_candidates_are_narrowed_by_an_index_not_a_full_scan(tmp_path):
    path = initialize_database(tmp_path / "plan.sqlite3", seed_demo=False)
    store = SQLiteStore(path)
    sql = store.ITEM_SELECT + """ WHERE i.kind = 'Found' AND i.status = 'Open' AND i.visibility = 'Visible'
        AND i.category_id = 1 AND i.report_date BETWEEN '2026-01-01' AND '2026-02-01' AND i.id != 1
        AND rs.recovery_status = 'Open' AND (i.item_type = 'Earbuds' OR i.item_type IS NULL OR i.item_type = 'Other')"""
    with connect(path) as db:
        plan = " ".join(row[3] for row in db.execute("EXPLAIN QUERY PLAN " + sql))
    # Either the match index or the browse index (both lead with kind/status), never a scan.
    assert "SEARCH i USING" in plan and "SCAN i" not in plan
