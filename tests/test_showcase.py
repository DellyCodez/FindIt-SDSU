"""Coverage for the read-only "Inside the database" tour (/database)."""

from hashlib import sha256
import re

import pytest

from app import create_app
from app.init_db import initialize_database
from app.showcase import build_tour
from app.storage import SQLiteStore


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def seeded(tmp_path):
    return initialize_database(tmp_path / "tour.sqlite3")


def test_tour_reads_the_live_schema(seeded):
    tour = build_tour(seeded)
    schema = tour["schema"]
    names = {table["name"] for table in schema["tables"]}
    assert {"items", "claims", "accounts", "locations", "categories", "claim_events"} <= names
    assert not any(name.startswith("sqlite_") or name.startswith("report_search_") for name in names)
    assert schema["relationship_count"] == len(tour["diagram"]["edges"])
    assert len(tour["diagram"]["tables"]) == len(schema["tables"])
    assert schema["views"] and schema["fts"] and schema["guard_count"] > 0


def test_every_query_runs_and_reports_a_plan(seeded):
    for query in build_tour(seeded)["queries"]:
        assert query["error"] is None, query["slug"]
        assert query["plan"], query["slug"]


def test_integrity_rules_are_refused_and_rows_left_alone(seeded):
    tour = build_tour(seeded)
    attempted = [rule for rule in tour["rules"] if not rule["skipped"]]
    assert attempted, "the demo seed should give every rule a target row"
    for rule in attempted:
        assert rule["blocked"] and rule["unchanged"], rule["slug"]
    transaction = tour["transaction"]
    assert transaction["during"] == transaction["before"] + 1
    assert transaction["after"] == transaction["before"]
    assert "invalid claim transition" in transaction["error"]


def test_parents_sit_left_of_the_tables_that_reference_them(seeded):
    diagram = build_tour(seeded)["diagram"]
    x = {table["name"]: table["x"] for table in diagram["tables"]}
    for edge in diagram["edges"]:
        assert x[edge["to"]] < x[edge["from"]], edge


def test_page_renders_without_touching_the_database_file(seeded):
    before = digest(seeded)
    client = create_app(SQLiteStore(seeded)).test_client()
    response = client.get("/database")
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Inside the database" in page and "Refused" in page and "Accepted" not in page
    assert '<svg class="er-svg"' in page
    assert digest(seeded) == before


def test_page_is_compatible_with_the_strict_csp(seeded):
    response = create_app(SQLiteStore(seeded)).test_client().get("/database")
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    page = response.get_data(as_text=True)
    inline = [tag for tag in re.findall(r"<script\b[^>]*>", page) if "src=" not in tag]
    assert inline == [], "inline scripts are blocked by the CSP; ship them as static files"
    assert "cdn." not in page


def test_page_never_shows_private_contact_details(seeded):
    page = create_app(SQLiteStore(seeded)).test_client().get("/database").get_data(as_text=True)
    assert not re.search(r"[\w.+-]+@[\w-]+\.(test|edu|com)", page)


def test_empty_database_still_renders(tmp_path):
    path = initialize_database(tmp_path / "empty.sqlite3", seed_demo=False)
    response = create_app(SQLiteStore(path)).test_client().get("/database")
    assert response.status_code == 200


def test_practice_rows_exist_only_in_the_copy(seeded):
    before = digest(seeded)
    tour = build_tour(seeded)
    assert tour["staged"] is True
    page = create_app(SQLiteStore(seeded)).test_client().get("/database").get_data(as_text=True)
    assert "practice claims that exist only in that copy" in page
    assert "practice@tour.invalid" not in page
    assert digest(seeded) == before


def test_every_rule_and_app_action_names_a_real_schema_object(seeded):
    tour = build_tour(seeded)
    for row in tour["app_sql"]:
        assert all(present for _, present in row["objects"]), row["action"]
    objects = {rule["object"] for rule in tour["rules"]}
    assert {"one_reserved_claim", "disputed_item_blocks_release", "items_time_format_update"} <= objects
    # Tables added for ownership review are grouped, not dumped under "Other".
    assert "Other" not in [title for title, _ in tour["schema"]["groups"]]
    assert "status" not in {column["name"] for table in tour["schema"]["tables"] if table["name"] == "claims"
                            for column in table["columns"]}


def test_index_demo_shows_a_search_with_the_index_and_a_scan_without(seeded):
    demo = build_tour(seeded)["indexing"]
    assert any("USING" in step and "INDEX" in step for step in demo["indexed"])
    assert any(step.startswith("SCAN") for step in demo["scan"])
