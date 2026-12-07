"""Count what the final schema contains, straight from a freshly built database.

    python -m tools.schema_facts            # print the counts
    python -m tools.schema_facts --write    # also save docs/schema-facts.json and docs/er-diagram.svg

The README, docs/database.md, the technical report and the slides quote these numbers,
so regenerate them here instead of counting by hand.
"""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from flask import Flask, render_template_string

from app.init_db import initialize_database
from app.showcase import _readonly, er_diagram, schema_overview
from app.storage import PROJECT_ROOT, SCHEMA_VERSION

FACTS = PROJECT_ROOT / "docs" / "schema-facts.json"
DIAGRAM = PROJECT_ROOT / "docs" / "er-diagram.svg"
SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {{ d.width }} {{ d.height }}" width="{{ d.width }}" height="{{ d.height }}" font-family="Arial, sans-serif">
<title>FindIt SDSU schema version {{ version }}: {{ d.tables|length }} tables, {{ d.edges|length }} foreign keys</title>
<defs><marker id="many" viewBox="0 0 14 14" refX="13" refY="7" markerWidth="14" markerHeight="14" markerUnits="userSpaceOnUse" orient="auto"><path d="M2 7 13 1M2 7 13 13M2 7h11" fill="none" stroke="#6b6460" stroke-width="1.3"/></marker></defs>
<rect width="100%" height="100%" fill="#ffffff"/>
{% for e in d.edges %}<path d="{{ e.d }}" fill="none" stroke="#9a928d" stroke-width="1.2"{% if not e.required %} stroke-dasharray="4 3"{% endif %} marker-end="url(#many)"/>
{% endfor %}{% for t in d.tables %}<g transform="translate({{ '%.1f'|format(t.x) }} {{ '%.1f'|format(t.y) }})">
<rect width="{{ t.w }}" height="{{ t.h }}" rx="8" fill="#ffffff" stroke="#c9c1bc"/><path d="M0 8a8 8 0 0 1 8-8h{{ t.w - 16 }}a8 8 0 0 1 8 8v24H0z" fill="#a6192e"/>
<text x="12" y="21" fill="#ffffff" font-size="13" font-weight="700">{{ t.name }}</text>
{% for c in t.columns %}<text x="12" y="{{ '%.1f'|format(c.y - t.y + 4) }}" font-size="12" fill="#2b2624">{{ c.name }}</text><text x="{{ t.w - 12 }}" y="{{ '%.1f'|format(c.y - t.y + 4) }}" font-size="11" text-anchor="end" fill="#6b6460">{{ 'PK' if c.pk else 'FK' }}{{ ' FK' if c.pk and c.fk }}</text>
{% endfor %}</g>
{% endfor %}</svg>
"""


def collect():
    with TemporaryDirectory(prefix="findit-schema-") as directory:
        path = initialize_database(Path(directory) / "schema.sqlite3", seed_demo=False)
        with closing(_readonly(path)) as db:
            overview = schema_overview(db)
            indexes = [row["name"] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL ORDER BY name")]
            partial = [row["name"] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND sql LIKE '%WHERE%' ORDER BY name")]
        diagram = er_diagram(overview["tables"])
    facts = {
        "schema_version": SCHEMA_VERSION, "sqlite": sqlite3.sqlite_version,
        "tables": len(overview["tables"]), "table_names": sorted(table["name"] for table in overview["tables"]),
        "fts5_tables": overview["fts"], "views": overview["views"],
        "foreign_keys": overview["relationship_count"], "check_constraints": overview["check_count"],
        "indexes": len(indexes), "partial_unique_indexes": partial,
        "triggers": len(overview["triggers"]), "guard_triggers": overview["guard_count"],
        "sync_triggers": len(overview["triggers"]) - overview["guard_count"],
        "migrations": sorted(path.name for path in (PROJECT_ROOT / "database" / "migrations").glob("*.sql")),
    }
    return facts, diagram


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    facts, diagram = collect()
    print(json.dumps(facts, indent=2))
    if args.write:
        FACTS.write_text(json.dumps(facts, indent=2) + "\n", encoding="utf-8")
        with Flask(__name__).app_context():
            DIAGRAM.write_text(render_template_string(SVG, d=diagram, version=facts["schema_version"]), encoding="utf-8")


if __name__ == "__main__":
    main()
