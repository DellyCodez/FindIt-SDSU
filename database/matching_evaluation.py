"""Compare the matching approaches on one labeled, fictional dataset.

    python -m database.matching_evaluation            # print the tables
    python -m database.matching_evaluation --json docs/matching-evaluation.json

Every lost report below is labeled with the found report that really is the same object
("truth", or None when nothing on the board is), and with found reports that look
identical but belong to someone else ("twins"). Public details cannot tell twins apart,
so showing a twin is not a mistake; ranking it first is still counted separately.

Approaches compared on exactly the same reports and candidate queries:
  alexander     phase-2-polish possible_matches (hard gates, fixed 55 cut-off)
  andy_alerts   test/database-tests possible_matches with its alert cut-off (55)
  andy_listing  test/database-tests item page: every open opposite report, top 3 shown
  final         this branch, item pages (SHOW_AT) and alerts (ALERT_AT)
The two older scorers are copied below from their branches so the comparison does not
depend on Git. They are only used here.
"""

import argparse
from contextlib import closing
from datetime import date, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from app.init_db import initialize_database
from app.item_attributes import resolved_type
from app.matching import (ALERT_AT, SHOW_AT, days_apart, possible_matches, primary_color,
                          recognizable_brand, same_attribute, search_window, words)
from app.storage import SQLiteStore, connect

ANCHOR = date(2026, 11, 2)
SHOWN = 3  # item pages show three suggestions at a time

# key, kind, title, description, category, type, brand, model, color, building, area, day, approximate
REPORTS = (
    # Two physically separate, identical pairs of AirPods turned in at the same library.
    ("L1", "Lost", "White AirPods Pro", "White AirPods Pro case with a small Padres sticker on the back.",
     "Electronics", "Earbuds", "Apple", "AirPods Pro", "White", "Malcolm A. Love Library", "Study area", 0, False),
    ("L2", "Lost", "AirPods Pro left at the library", "White AirPods Pro in the case, one ear tip is torn.",
     "Electronics", "Earbuds", "Apple", "AirPods Pro", "White", "Malcolm A. Love Library", None, 0, False),
    ("F1", "Found", "White AirPods Pro case", "White AirPods Pro in their case, found on a study table.",
     "Electronics", "Earbuds", "Apple", "AirPods Pro", "White", "Malcolm A. Love Library", "Study area", 1, False),
    ("F2", "Found", "White AirPods Pro case", "White AirPods Pro in their case, turned in at the circulation desk.",
     "Electronics", "Earbuds", "Apple", "AirPods Pro", "White", "Malcolm A. Love Library", "Lobby or entrance", 1, False),
    # Phones: the right model, a conflicting model and a conflicting brand.
    ("L3", "Lost", "iPhone 14 Pro", "Black iPhone 14 Pro in a clear case with a cracked corner.",
     "Electronics", "Smartphone", "Apple", "iPhone 14 Pro", "Black", "Conrad Prebys Aztec Student Union", None, 0, False),
    ("F3", "Found", "Black iPhone in clear case", "Phone in a clear case, the corner of the case is cracked.",
     "Electronics", "Smartphone", "Apple", "iPhone 14 Pro", "Black", "Conrad Prebys Aztec Student Union", None, 0, False),
    ("F4", "Found", "iPhone 13", "Black iPhone 13 with a clear case.",
     "Electronics", "Smartphone", "Apple", "iPhone 13", "Black", "Conrad Prebys Aztec Student Union", None, 1, False),
    ("F5", "Found", "Samsung Galaxy phone", "Black Galaxy phone in a clear case with a cracked corner.",
     "Electronics", "Smartphone", "Samsung", "Galaxy S23", "Black", "Conrad Prebys Aztec Student Union", None, 0, False),
    # Laptops: same brand and model versus same color and building but another brand.
    ("L4", "Lost", "Silver MacBook Air", "13-inch MacBook Air with a NASA sticker on the lid.",
     "Electronics", "Laptop", "Apple", "MacBook Air 13-inch", "Silver", "Engineering", None, 2, False),
    ("F6", "Found", "Silver MacBook Air", "Silver laptop with a NASA sticker, left in a classroom.",
     "Electronics", "Laptop", "Apple", "MacBook Air 13-inch", "Silver", "Engineering", "Classroom", 3, False),
    ("F7", "Found", "Silver Dell laptop", "Silver Dell XPS laptop left in a classroom.",
     "Electronics", "Laptop", "Dell", "XPS 13", "Silver", "Engineering", "Classroom", 3, False),
    # A branded lost bottle found by someone who did not know the brand.
    ("L5", "Lost", "Red Hydro Flask bottle", "Matte red Hydro Flask with a black loop lid and a crescent sticker.",
     "Drinkware", "Water Bottle", "Hydro Flask", None, "Red", "Aztec Recreation Center", None, 0, False),
    ("F8", "Found", "Red water bottle", "Matte red bottle with a black loop lid and a crescent sticker.",
     "Drinkware", "Water Bottle", None, None, "Red", "Aztec Recreation Center", None, 1, False),
    ("F9", "Found", "Blue water bottle", "Blue bottle with a black loop lid.",
     "Drinkware", "Water Bottle", None, None, "Blue", "Aztec Recreation Center", None, 1, False),
    ("F10", "Found", "Red thermos", "Red thermos with a silver cup lid.",
     "Drinkware", "Water Bottle", None, None, "Red", "Aztec Recreation Center", None, 30, False),
    # Unbranded keys described in words.
    ("L6", "Lost", "Keys on SDSU lanyard", "Three brass keys and a bottle opener on a red SDSU lanyard.",
     "Keys", "Keys", None, None, None, "Parking Structures", None, 1, False),
    ("F11", "Found", "Keys with red lanyard", "Brass keys with a bottle opener on a red lanyard.",
     "Keys", "Keys", None, None, None, "Parking Structures", None, 2, False),
    ("F12", "Found", "Single car key", "One Honda car key, no ring.",
     "Keys", "Keys", "Honda", None, "Black", "Parking Structures", None, 2, False),
    # Same-looking backpacks with different brands.
    ("L7", "Lost", "Black JanSport backpack", "Black JanSport backpack with a chemistry binder and calculator inside.",
     "Bags", "Backpack", "JanSport", None, "Black", "Conrad Prebys Aztec Student Union", None, 1, False),
    ("F13", "Found", "Black backpack", "Black JanSport backpack with a binder inside.",
     "Bags", "Backpack", "JanSport", None, "Black", "Conrad Prebys Aztec Student Union", None, 1, False),
    ("F14", "Found", "Black Herschel backpack", "Black Herschel backpack with a laptop sleeve.",
     "Bags", "Backpack", "Herschel", None, "Black", "Conrad Prebys Aztec Student Union", None, 1, False),
    # Clothing with an approximate date.
    ("L8", "Lost", "Gray SDSU hoodie", "Gray hoodie with a red SDSU logo, size medium.",
     "Clothing", "Clothing", None, None, "Gray", "Campus Green", None, 3, True),
    ("F15", "Found", "Gray hoodie", "Gray pullover hoodie with a red SDSU logo.",
     "Clothing", "Clothing", None, None, "Gray", "Campus Green", None, 4, False),
    ("F16", "Found", "Black hoodie", "Black hoodie with a white logo on the front.",
     "Clothing", "Clothing", None, None, "Black", "Campus Green", None, 4, False),
    # Wallet and notebook: ordinary belongings with no brand at all.
    ("L9", "Lost", "Brown leather wallet", "Brown bifold wallet with stitched edges.",
     "Accessories", "Wallet", None, None, "Brown", "Malcolm A. Love Library", None, 5, False),
    ("F17", "Found", "Brown wallet", "Brown leather bifold with stitched edges.",
     "Accessories", "Wallet", None, None, "Brown", "Malcolm A. Love Library", None, 6, False),
    ("L10", "Lost", "Green notebook", "Spiral notebook with a folded inside cover.",
     "Other", "Notebook", None, None, "Green", "Arts and Letters", None, 2, False),
    ("F18", "Found", "Green spiral notebook", "Green spiral notebook, the inside cover is folded.",
     "Other", "Notebook", None, None, "Green", "Arts and Letters", None, 3, False),
    # Lost reports with nothing on the board: the right answer is to suggest nothing.
    ("L11", "Lost", "Purple umbrella", "Compact purple umbrella with a wooden handle.",
     "Accessories", "Other", None, None, "Purple", "Hepner Hall", None, 1, False),
    ("F19", "Found", "Black umbrella", "Large black umbrella with a curved handle.",
     "Accessories", "Other", None, None, "Black", "Hepner Hall", None, 1, False),
    ("L12", "Lost", "TI-84 calculator", "Black TI-84 Plus CE graphing calculator with initials on the back.",
     "Electronics", "Other", "Texas Instruments", "TI-84 Plus CE", "Black", "Geology Mathematics Computer Science", None, 2, False),
    ("F20", "Found", "Black earbuds", "Black earbuds in a small case.",
     "Electronics", "Earbuds", None, None, "Black", "Geology Mathematics Computer Science", None, 2, False),
    # A tumbler found three weeks before it was lost cannot be it.
    ("L13", "Lost", "Blue Yeti tumbler", "Blue Yeti tumbler with a dent near the base.",
     "Drinkware", "Water Bottle", "Yeti", None, "Blue", "Storm Hall", None, 21, False),
    ("F21", "Found", "Blue Yeti tumbler", "Blue Yeti tumbler with a dent near the base.",
     "Drinkware", "Water Bottle", "Yeti", None, "Blue", "Storm Hall", None, 0, False),
    ("F22", "Found", "Blue tumbler", "Dented blue Yeti tumbler, dent near the base.",
     "Drinkware", "Water Bottle", "Yeti", None, "Blue", "Storm Hall", None, 23, False),
    # Picked up in one building and handed in at another.
    ("L14", "Lost", "Olive canvas tote", "Olive tote with long handles and a front seam.",
     "Bags", "Other", None, None, "Green", "West Commons", None, 1, False),
    ("F23", "Found", "Olive tote bag", "Olive canvas tote with long handles.",
     "Bags", "Other", None, None, "Green", "SDSU Bookstore", None, 2, False),
    # Very little written about plain earbuds.
    ("L15", "Lost", "Black earbuds", "Black wireless earbuds in case.",
     "Electronics", "Earbuds", None, None, "Black", "Conrad Prebys Aztec Student Union", None, 0, False),
    ("F24", "Found", "Black earbuds case", "Black earbuds in a charging case.",
     "Electronics", "Earbuds", None, None, "Black", "Conrad Prebys Aztec Student Union", None, 0, False),
    ("F25", "Found", "Black headphones", "Black over-ear headphones with padded cups.",
     "Electronics", "Other", None, None, "Black", "Conrad Prebys Aztec Student Union", None, 0, False),
)

# lost report -> (the same object or None, identical-looking objects that are someone else's)
LABELS = {
    "L1": ("F1", {"F2"}), "L2": ("F2", {"F1"}), "L3": ("F3", set()), "L4": ("F6", set()),
    "L5": ("F8", set()), "L6": ("F11", set()), "L7": ("F13", set()), "L8": ("F15", set()),
    "L9": ("F17", set()), "L10": ("F18", set()), "L11": (None, set()), "L12": (None, set()),
    "L13": ("F22", set()), "L14": ("F23", set()), "L15": ("F24", set()),
}


def build(store):
    ids = {}
    for key, kind, title, description, category, item_type, brand, model, color, building, area, day, approx in REPORTS:
        item = store.create_item(dict(
            kind=kind, title=title, description=description, category=category, item_type=item_type,
            brand=brand, model=model, color=color, location=building, area=area,
            report_date=(ANCHOR + timedelta(days=day)).isoformat(),
            precision="Approximate" if approx else "Exact"))
        ids[key] = item["id"]
    return ids


# --- older scorers, copied from their branches ----------------------------------------

def _gated(item, other, item_type, source_brand, source_color):
    """The hard gates both phase-2-polish and test/database-tests used."""
    other_type = resolved_type(other)
    if item_type and other_type and item_type != other_type:
        return None
    other_brand = recognizable_brand(other)
    if source_brand and other_brand and source_brand != other_brand:
        return None
    if item.get("model") and other.get("model") and not same_attribute(item, other, "model"):
        return None
    other_color = primary_color(other)
    if source_color and other_color and source_color != other_color:
        return None
    return other_type, other_brand, other_color


def legacy_scores(item, candidates, variant):
    when = date.fromisoformat(item["report_date"])
    item_type, source_color, source_brand = resolved_type(item), primary_color(item), recognizable_brand(item)
    source_title = words(item["title"])
    source_words = words(item["title"] + " " + item["description"] + " " + (item.get("distinguishing_features") or ""))
    scored = []
    for other in candidates:
        title_shared = source_title & words(other["title"])
        shared = source_words & words(other["title"] + " " + other["description"] + " " +
                                      (other.get("distinguishing_features") or ""))
        days = days_apart(when, other)
        approximate = "Approximate" in (item.get("precision"), other.get("precision"))
        same_location = item["location_id"] == other["location_id"] and item.get("location") != "Other"
        same_area = bool(item.get("area")) and item.get("area") == other.get("area")
        model_match = same_attribute(item, other, "model")
        if variant == "andy_listing":   # no gates, no base points, nothing excluded
            other_type, other_brand, other_color = resolved_type(other), recognizable_brand(other), primary_color(other)
        else:
            gate = _gated(item, other, item_type, source_brand, source_color)
            if gate is None:
                continue
            other_type, other_brand, other_color = gate
        brand_match = bool(source_brand and source_brand == other_brand)
        same_type = bool(item_type and item_type == other_type)
        if variant != "andy_listing":
            if not shared and not (brand_match and model_match) and not (
                    same_type and item_type == "Earbuds" and (brand_match or model_match) and days <= 2):
                continue
            if (not item_type or not other_type or item["category"] == "Other") and len(shared) < 2 and not model_match:
                continue
        color_match = bool(source_color and source_color == other_color)
        if variant == "alexander":
            date_points = 10 if days <= 2 else 8 if days <= 7 else 5 if days <= 14 else 2
            date_points = min(date_points, 5) if approximate else date_points
            score = (20 + (22 if same_type else 0) + (12 if same_location else 0) + date_points
                     + min(20, 10 * len(title_shared) + 4 * len(shared - title_shared))
                     + (6 if brand_match else 0) + (10 if model_match else 0) + (5 if color_match else 0))
            if score < 55:
                continue
        else:
            date_points = 12 if days <= 2 else 8 if days <= 7 else 4 if days <= 14 else 0
            date_points = min(date_points, 8) if approximate else date_points
            score = ((0 if variant == "andy_listing" else 10) + (18 if same_type else 0) + (26 if brand_match else 0)
                     + (18 if model_match else 0) + (12 if same_location else 0) + (4 if same_area else 0)
                     + date_points + min(6, 2 * len(title_shared) + len(shared - title_shared))
                     + (4 if color_match else 0))
            if variant == "andy_alerts" and score < 55:
                continue
        scored.append((min(100, score), other["id"]))
    return [item_id for score, item_id in sorted(scored, key=lambda pair: (-pair[0], -pair[1]))]


def legacy_candidates(store, item):
    """phase-2-polish and test/database-tests shared this candidate query."""
    first, last = search_window(item)
    kind = "Found" if item["kind"] == "Lost" else "Lost"
    sql = store.ITEM_SELECT + """ WHERE i.kind = ? AND i.status = 'Open' AND i.visibility = 'Visible'
        AND i.category_id = ? AND i.report_date BETWEEN ? AND ? AND i.id != ? AND rs.recovery_status = 'Open'"""
    values = [kind, item["category_id"], first, last, item["id"]]
    if item.get("item_type") and item["item_type"] != "Other":
        sql += " AND (i.item_type = ? OR i.item_type IS NULL OR i.item_type = 'Other')"
        values.append(item["item_type"])
    with closing(connect(store.path)) as db:
        return [dict(row) for row in db.execute(sql + " ORDER BY i.report_date DESC, i.id DESC LIMIT 300", values)]


def every_opposite(store, item):
    """test/database-tests all_opposite_candidates: every open opposite report, newest 300."""
    kind = "Found" if item["kind"] == "Lost" else "Lost"
    with closing(connect(store.path)) as db:
        return [dict(row) for row in db.execute(store.ITEM_SELECT + """ WHERE i.kind = ? AND i.status = 'Open'
            AND i.visibility = 'Visible' AND rs.recovery_status = 'Open' AND i.id != ?
            ORDER BY i.id DESC LIMIT 300""", (kind, item["id"]))]


def ranked(store, item, approach):
    if approach == "andy_listing":
        return legacy_scores(item, every_opposite(store, item), approach)
    if approach in ("alexander", "andy_alerts"):
        return legacy_scores(item, legacy_candidates(store, item), approach)
    minimum = {"final": SHOW_AT, "final_alerts": ALERT_AT}.get(approach)
    if minimum is None:  # "final@<n>": the final scorer at another cut-off, for the threshold sweep
        minimum = int(approach.split("@")[1])
    return [match["item"]["id"] for match in possible_matches(store, item, limit=50, minimum=minimum)]


def evaluate(store, ids, approach):
    by_id = {value: key for key, value in ids.items()}
    shown_total = right = twins_shown = wrong = 0
    top1_exact = top1_acceptable = found_in_shown = with_truth = 0
    noise_on_empty, misses = 0, []
    for lost, (truth, twins) in LABELS.items():
        shown = [by_id[item_id] for item_id in ranked(store, store.get_item(ids[lost]), approach)][:SHOWN]
        shown_total += len(shown)
        for key in shown:
            if key == truth:
                right += 1
            elif key in twins:
                twins_shown += 1
            else:
                wrong += 1
        if truth is None:
            noise_on_empty += len(shown)
            continue
        with_truth += 1
        found_in_shown += truth in shown
        top1_exact += bool(shown) and shown[0] == truth
        top1_acceptable += bool(shown) and (shown[0] == truth or shown[0] in twins)
        if truth not in shown:
            misses.append(lost)
    return {
        "lost_reports": len(LABELS), "with_a_true_match": with_truth,
        "recall_at_3": round(found_in_shown / with_truth, 3),
        "top1_exact": round(top1_exact / with_truth, 3),
        "top1_true_or_identical_twin": round(top1_acceptable / with_truth, 3),
        "suggestions_shown": shown_total,
        "precision": round((right + twins_shown) / shown_total, 3) if shown_total else None,
        "wrong_suggestions": wrong,
        "suggestions_for_lost_reports_with_no_match": noise_on_empty,
        "missed": misses,
    }


def run():
    with TemporaryDirectory(prefix="findit-matching-") as directory:
        path = initialize_database(Path(directory) / "matching.sqlite3", seed_demo=False)
        store = SQLiteStore(path)
        ids = build(store)
        results = {approach: evaluate(store, ids, approach)
                   for approach in ("alexander", "andy_alerts", "andy_listing", "final", "final_alerts")}
        sweep = {cut: evaluate(store, ids, f"final@{cut}") for cut in range(25, 80, 5)}
    return {"dataset": {"reports": len(REPORTS), "lost_reports": len(LABELS),
                        "with_a_true_match": sum(truth is not None for truth, _ in LABELS.values()),
                        "shown_per_page": SHOWN, "show_at": SHOW_AT, "alert_at": ALERT_AT},
            "results": results, "threshold_sweep": sweep}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", type=Path, help="Also write the results to this JSON file")
    args = parser.parse_args()
    report = run()
    columns = ("recall_at_3", "top1_exact", "top1_true_or_identical_twin", "precision", "wrong_suggestions",
               "suggestions_for_lost_reports_with_no_match", "missed")
    print(f"{report['dataset']['lost_reports']} lost reports, {report['dataset']['with_a_true_match']} with a true match, "
          f"{report['dataset']['reports']} reports in all")
    print("approach".ljust(14) + "".join(name[:14].rjust(16) for name in columns))
    for approach, values in report["results"].items():
        print(approach.ljust(14) + "".join(str(values[name]).rjust(16) for name in columns))
    print("\nfinal scorer at other cut-offs")
    for cut, values in report["threshold_sweep"].items():
        print(f"  >= {cut:<3}" + "".join(str(values[name]).rjust(16) for name in columns[:-1]))
    if args.json:
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
