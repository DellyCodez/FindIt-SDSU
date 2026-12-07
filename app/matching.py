"""Possible-match suggestions. Only uses public report fields, and never decides who owns something."""

from datetime import date
import re

from .item_attributes import COLORS, resolved_type


COLOR_WORDS = {color.lower() for color in COLORS if color != "Other"}
GENERIC_WORDS = {
    "about", "after", "around", "campus", "case", "cover", "found",
    "from", "have", "item", "just", "large", "little", "lost", "near",
    "small", "some", "that", "their", "there", "this", "with", "the",
    "phone", "smartphone", "iphone", "earbud", "airpod", "laptop", "backpack",
    "bottle", "water", "key", "keys", "wallet", "notebook", "jacket", "bag",
    "and", "for", "was", "under", "inside", "outside", "wireless", "pro", "max",
    "fictional", "demo",
}
GENERIC_WORDS |= COLOR_WORDS


def words(value):
    terms = set()
    for word in re.findall(r"[a-z0-9]+", value.lower()):
        if word.endswith("ies") and len(word) > 5:
            word = word[:-3] + "y"
        elif word.endswith("s") and not word.endswith("ss") and len(word) > 4:
            word = word[:-1]
        if len(word) >= 3 and len(word) <= 24 and word not in GENERIC_WORDS and not (word.isdigit() and len(word) > 6):
            terms.add(word)
    return terms


def primary_color(item):
    if item.get("color") and item["color"] != "Other":
        return item["color"].lower()
    for field in ("title", "description"):
        for word in re.findall(r"[a-z]+", item[field].lower()):
            if word in COLOR_WORDS:
                return "gray" if word == "grey" else word
    return None


def recognizable_brand(item):
    if item.get("brand"):
        return item["brand"].strip().casefold()
    hints = " ".join(item.get(field) or "" for field in ("title", "description", "model"))
    if re.search(r"\b(?:airpods?|iphone|ipad|macbook)\b", hints, re.I):
        return "apple"
    if re.search(r"\bapple\b", hints, re.I) and resolved_type(item) in ("Earbuds", "Smartphone", "Laptop"):
        return "apple"
    return None


def same_attribute(first, second, key):
    left, right = first.get(key), second.get(key)
    if key == "model":
        return same_model(left, right)
    return bool(left and right and left.casefold().strip() == right.casefold().strip())


def same_model(first, second):
    """Allow an omitted device family, but never equate conflicting families."""
    left = set(re.findall(r"[a-z0-9]+", (first or "").lower()))
    right = set(re.findall(r"[a-z0-9]+", (second or "").lower()))
    if not left or not right:
        return False
    families = {"iphone", "ipad", "macbook", "galaxy", "pixel", "phone", "laptop", "tablet"}
    left_family, right_family = left & families, right & families
    if left_family and right_family and left_family != right_family:
        return False
    return bool(left - families) and left - families == right - families


def days_apart(when, other):
    return abs((when - date.fromisoformat(other["report_date"])).days)


def possible_matches(store, item, limit=3, *, minimum=0, candidate_query=None, connection=None):
    """Rank plausible opposite-type reports; a score is similarity, not ownership proof.

    Public pages show their closest few reports even when none are strong, so the
    default has no score cut-off. Notification and staff queues pass a higher
    `minimum` to avoid sending alerts about weak look-alikes.
    """
    if item.get("recovery_status", item["status"]) != "Open":
        return []
    when = date.fromisoformat(item["report_date"])
    ordinal = when.toordinal()
    first_offset, last_offset = (-2, 45) if item["kind"] == "Lost" else (-45, 2)
    first = date.fromordinal(max(1, ordinal + first_offset)).isoformat()
    last = date.fromordinal(min(date.max.toordinal(), ordinal + last_offset)).isoformat()
    item_type = resolved_type(item)
    source_title = words(item["title"])
    source_words = words(item["title"] + " " + item["description"] + " " +
                         (item.get("distinguishing_features") or ""))
    source_color = primary_color(item)
    source_brand = recognizable_brand(item)
    results = []
    candidates = (candidate_query(item, first, last, connection=connection) if candidate_query
                  else store.match_candidates(item, first, last))
    for other in candidates:
        other_type = resolved_type(other)
        if item_type and other_type and item_type != other_type:
            continue
        other_brand = recognizable_brand(other)
        if source_brand and other_brand and source_brand != other_brand:
            continue
        if item.get("model") and other.get("model") and not same_attribute(item, other, "model"):
            continue
        other_color = primary_color(other)
        if source_color and other_color and source_color != other_color:
            continue
        title_shared = source_title & words(other["title"])
        shared = source_words & words(other["title"] + " " + other["description"] + " " +
                                      (other.get("distinguishing_features") or ""))
        brand_match = bool(source_brand and source_brand == other_brand)
        model_match = same_attribute(item, other, "model")
        same_known_type = bool(item_type and item_type == other_type and item_type == "Earbuds")
        if not shared and not (brand_match and model_match) and not (
                same_known_type and (brand_match or model_match) and days_apart(when, other) <= 2):
            continue
        if (not item_type or not other_type or item["category"] == "Other") and len(shared) < 2 and not model_match:
            continue
        days = days_apart(when, other)
        date_points = 12 if days <= 2 else 8 if days <= 7 else 4 if days <= 14 else 0
        if "Approximate" in (item.get("precision"), other.get("precision")):
            date_points = min(date_points, 8)
        # Brand and model are the strongest signals. Item type and category come second,
        # then the building, the area and how close the dates are. Free text only breaks ties.
        detail_points = min(6, 2 * len(title_shared) + len(shared - title_shared))
        score = 10 + (18 if item_type and item_type == other_type else 0)
        score += (26 if brand_match else 0) + (18 if model_match else 0)
        same_location = item["location_id"] == other["location_id"] and item.get("location") != "Other"
        same_area = bool(item.get("area")) and item.get("area") == other.get("area")
        score += (12 if same_location else 0) + (4 if same_area else 0) + date_points
        score += detail_points + (4 if source_color and source_color == other_color else 0)
        score = min(100, score)
        if score < minimum:
            continue
        reasons = ["Same category"]
        if item_type and item_type == other_type:
            reasons.append("Same item type: " + item_type)
        if same_location:
            reasons.append("Same location")
        if same_area:
            reasons.append("Same area: " + item["area"])
        if days <= 14:
            found_date = other["report_date"] if item["kind"] == "Lost" else item["report_date"]
            lost_date = item["report_date"] if item["kind"] == "Lost" else other["report_date"]
            if item.get("precision") == "Approximate" or other.get("precision") == "Approximate":
                reasons.append("Approximate dates are close")
            elif days == 0:
                reasons.append("Reported on the same day")
            else:
                direction = "after" if found_date > lost_date else "before"
                reasons.append(f"Found {days} day{'s' if days != 1 else ''} {direction} the reported loss")
        if brand_match:
            reasons.append("Matching brand: " + (item.get("brand") or other.get("brand") or source_brand.title()))
        if model_match:
            reasons.append("Matching model: " + item["model"])
        if source_color and source_color == other_color:
            reasons.append("Matching color: " + source_color.title())
        if shared:
            prominent = sorted(title_shared) + sorted(shared - title_shared)
            reasons.append("Shared details: " + ", ".join(prominent[:3]))
        results.append({"item": other, "score": score, "reasons": reasons})
    return sorted(results, key=lambda match: (-match["score"], -match["item"]["id"]))[:limit]


def all_opposite_matches(store, item, *, limit=None, connection=None):
    """Display-only list of every visible, open report of the opposite kind.

    This is deliberately separate from possible_matches(): notifications (minimum
    55), staff queues and database/evaluate.py keep their existing hard gates and
    base-10 scoring. Here a hard-gate mismatch earns no points and no reason
    instead of removing the report, so even a score-0 row is shown for a manual
    check. Title/description words are the tie-breaker inside the score, and the
    final order stays deterministic (-score, -id).
    """
    if item.get("recovery_status", item["status"]) != "Open":
        return []
    when = date.fromisoformat(item["report_date"])
    item_type = resolved_type(item)
    source_title = words(item["title"])
    source_words = words(item["title"] + " " + item["description"] + " " +
                         (item.get("distinguishing_features") or ""))
    source_color = primary_color(item)
    source_brand = recognizable_brand(item)
    results = []
    candidates = store.all_opposite_candidates(item, connection=connection)
    for other in candidates:
        other_type = resolved_type(other)
        other_brand = recognizable_brand(other)
        other_color = primary_color(other)
        model_match = same_attribute(item, other, "model")
        days = days_apart(when, other)
        title_shared = source_title & words(other["title"])
        shared = source_words & words(other["title"] + " " + other["description"] + " " +
                                      (other.get("distinguishing_features") or ""))
        brand_match = bool(source_brand and source_brand == other_brand)
        same_location = item["location_id"] == other["location_id"] and item.get("location") != "Other"
        same_area = bool(item.get("area")) and item.get("area") == other.get("area")
        date_points = 12 if days <= 2 else 8 if days <= 7 else 4 if days <= 14 else 0
        if "Approximate" in (item.get("precision"), other.get("precision")):
            date_points = min(date_points, 8)
        # Free text only breaks ties, exactly as in possible_matches().
        detail_points = min(6, 2 * len(title_shared) + len(shared - title_shared))
        # No base 10 here: a report with nothing in common must still show score 0.
        score = 18 if item_type and item_type == other_type else 0
        score += (26 if brand_match else 0) + (18 if model_match else 0)
        score += (12 if same_location else 0) + (4 if same_area else 0) + date_points
        score += detail_points + (4 if source_color and source_color == other_color else 0)
        score = min(100, score)
        reasons = []
        if item["category"] == other.get("category"):
            reasons.append("Same category")
        if item_type and item_type == other_type:
            reasons.append("Same item type: " + item_type)
        if same_location:
            reasons.append("Same location")
        if same_area:
            reasons.append("Same area: " + item["area"])
        if days <= 14:
            found_date = other["report_date"] if item["kind"] == "Lost" else item["report_date"]
            lost_date = item["report_date"] if item["kind"] == "Lost" else other["report_date"]
            if item.get("precision") == "Approximate" or other.get("precision") == "Approximate":
                reasons.append("Approximate dates are close")
            elif days == 0:
                reasons.append("Reported on the same day")
            else:
                direction = "after" if found_date > lost_date else "before"
                reasons.append(f"Found {days} day{'s' if days != 1 else ''} {direction} the reported loss")
        if brand_match:
            reasons.append("Matching brand: " + (item.get("brand") or other.get("brand") or source_brand.title()))
        if model_match:
            reasons.append("Matching model: " + item["model"])
        if source_color and source_color == other_color:
            reasons.append("Matching color: " + source_color.title())
        if shared:
            prominent = sorted(title_shared) + sorted(shared - title_shared)
            reasons.append("Shared details: " + ", ".join(prominent[:3]))
        if not reasons:
            reasons = ["No shared details yet — check manually"]
        results.append({"item": other, "score": score, "reasons": reasons})
    results.sort(key=lambda match: (-match["score"], -match["item"]["id"]))
    return results[:limit] if limit is not None else results


CLUE_FILLER = {"serial", "number", "end", "ends", "lid", "back", "front", "side", "left", "right", "has", "one", "two"}


ANSWER_FILLER = CLUE_FILLER | {"not", "nothing", "none", "any", "also", "maybe", "think", "very",
                               "really", "its", "time", "left", "where", "what", "when", "had"}


def answer_overlap(expected, given):
    """Words a claimant's blind answer shares with the hidden answer. Staff still read both."""
    if not expected or not given:
        return []
    shared = (words(expected) & words(given)) - ANSWER_FILLER
    spoken = []
    for raw in re.findall(r"[a-z0-9]+", given.lower()):
        if words(raw) & shared and raw not in spoken:
            spoken.append(raw)
    return spoken


def shared_clues(note, *evidence):
    """Words in the finder's private note that a claimant also gave, such as a serial ending."""
    if not note:
        return []
    return sorted((words(note) & words(" ".join(text or "" for text in evidence))) - CLUE_FILLER)
