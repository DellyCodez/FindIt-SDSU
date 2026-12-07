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


# Score thresholds, chosen with database/matching_evaluation.py (see docs/database-evaluation.md).
SHOW_AT = 45   # item pages, the post-report dialog and the compare page
ALERT_AT = 55  # workspace alerts and the staff "Possible matches" queue


def search_window(item):
    """A lost item can only be found after it was lost (two days of slack for typos)."""
    ordinal = date.fromisoformat(item["report_date"]).toordinal()
    first_offset, last_offset = (-2, 45) if item["kind"] == "Lost" else (-45, 2)
    first = date.fromordinal(max(1, ordinal + first_offset)).isoformat()
    last = date.fromordinal(min(date.max.toordinal(), ordinal + last_offset)).isoformat()
    return first, last


def score_pair(item, other, *, when=None, item_type=None, source=None):
    """Score one opposite report, or return None when something clearly contradicts it.

    Missing details never cost points, so a plain notebook is not punished for having no
    brand. Known details that disagree (another type, brand, model or color) rule a report out.
    """
    when = when or date.fromisoformat(item["report_date"])
    item_type = item_type if item_type is not None else resolved_type(item)
    if source is None:
        source = (words(item["title"]),
                  words(item["title"] + " " + item["description"] + " " + (item.get("distinguishing_features") or "")),
                  primary_color(item), recognizable_brand(item))
    source_title, source_words, source_color, source_brand = source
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
    title_shared = source_title & words(other["title"])
    shared = source_words & words(other["title"] + " " + other["description"] + " " +
                                  (other.get("distinguishing_features") or ""))
    brand_match = bool(source_brand and source_brand == other_brand)
    model_match = same_attribute(item, other, "model")
    days = days_apart(when, other)
    same_type = bool(item_type and item_type == other_type)
    same_location = item["location_id"] == other["location_id"] and item.get("location") != "Other"
    color_match = bool(source_color and source_color == other_color)
    # Category, type and date alone describe half the campus, so ask for one real clue:
    # a word both titles share, two shared words in the descriptions, or a brand and model.
    # Earbuds are the exception. People rarely know the model or write much about them, so
    # the same brand, or the same color in the same building, within two days is enough.
    clue = bool(title_shared) or len(shared) >= 2 or (brand_match and model_match)
    earbuds = same_type and item_type == "Earbuds" and days <= 2 and (
        brand_match or model_match or (same_location and color_match))
    if not clue and not earbuds:
        return None
    if (not item_type or not other_type or item["category"] == "Other") and len(shared) < 2 and not model_match:
        return None
    same_area = bool(item.get("area")) and item.get("area") == other.get("area")
    date_points = 12 if days <= 2 else 8 if days <= 7 else 4 if days <= 14 else 0
    if "Approximate" in (item.get("precision"), other.get("precision")):
        date_points = min(date_points, 8)
    detail_points = min(20, 7 * len(title_shared) + 3 * len(shared - title_shared))
    score = (14 + (20 if same_type else 0) + (14 if brand_match else 0) + (14 if model_match else 0)
             + (6 if color_match else 0)
             + (12 if same_location else 0) + (4 if same_area else 0) + date_points + detail_points)
    reasons = ["Same category"]
    if same_type:
        reasons.append("Same item type: " + item_type)
    if same_location:
        reasons.append("Same building" + (f", {item['area'].lower()}" if same_area else ""))
    if days <= 14:
        found_date = other["report_date"] if item["kind"] == "Lost" else item["report_date"]
        lost_date = item["report_date"] if item["kind"] == "Lost" else other["report_date"]
        if "Approximate" in (item.get("precision"), other.get("precision")):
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
    if color_match:
        reasons.append("Matching color: " + source_color.title())
    if shared:
        prominent = sorted(title_shared) + sorted(shared - title_shared)
        reasons.append("Shared details: " + ", ".join(prominent[:3]))
    return {"item": other, "score": min(100, score), "reasons": reasons}


def possible_matches(store, item, limit=3, *, minimum=SHOW_AT, candidate_query=None, connection=None):
    """Rank plausible opposite-type reports. A score is similarity, never proof of ownership.

    The database narrows the candidates first (opposite kind, same category, a sensible
    date window, a compatible type and color, newest 300), so a big board is never scored
    in full. Two identical found items both come back; telling them apart is the job of the
    owner questions and staff review, not of this score.
    """
    if item.get("recovery_status", item["status"]) != "Open":
        return []
    first, last = search_window(item)
    when = date.fromisoformat(item["report_date"])
    item_type = resolved_type(item)
    source = (words(item["title"]),
              words(item["title"] + " " + item["description"] + " " + (item.get("distinguishing_features") or "")),
              primary_color(item), recognizable_brand(item))
    candidates = (candidate_query(item, first, last, connection=connection) if candidate_query
                  else store.match_candidates(item, first, last, connection=connection))
    results = [match for other in candidates
               if (match := score_pair(item, other, when=when, item_type=item_type, source=source))
               and match["score"] >= minimum]
    return sorted(results, key=lambda match: (-match["score"], -match["item"]["id"]))[:limit]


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
