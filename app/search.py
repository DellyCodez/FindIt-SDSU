"""Turns things like "in the library yesterday" into filters and builds safe search terms."""
from datetime import timedelta
import re

STOP = {"near", "around", "at", "in", "on", "the", "my", "a", "an", "something", "please"}
ALIASES = {
    "airpods": ("airpods", "earbuds"),
    "airpod": ("airpod", "earbud"),
    "earbuds": ("earbuds", "airpods"),
    "headphones": ("headphones", "headset"),
    "macbook": ("macbook", "mac book"),
    "grey": ("grey", "gray"),
    "gray": ("gray", "grey"),
}
PLACES = {
    "malcolm a. love library": "Malcolm A. Love Library", "love library": "Malcolm A. Love Library",
    "library": "Malcolm A. Love Library", "aztec student union": "Conrad Prebys Aztec Student Union",
    "student union": "Conrad Prebys Aztec Student Union", "arc": "Aztec Recreation Center",
    "aztec recreation center": "Aztec Recreation Center", "viejas arena": "Viejas Arena",
    "engineering": "Engineering", "engineering building": "Engineering",
    "interdisciplinary sciences": "Engineering and Interdisciplinary Sciences Complex",
    "west commons": "West Commons", "bookstore": "SDSU Bookstore",
}


def normalize_filters(filters, today):
    result = dict(filters)
    query = result.get("q", "").strip()
    if not result.get("location"):
        for phrase, name in PLACES.items():
            pattern = rf"\b(?:near|at|in)\s+(?:the\s+)?{phrase}\b"
            query, count = re.subn(pattern, "", query, count=1, flags=re.IGNORECASE)
            if count:
                result["location"] = name
                break
    if not (result.get("from") or result.get("to")):
        match = re.search(r"\b(yesterday|today)\b", query, re.IGNORECASE)
        if match:
            value = today - timedelta(days=match[1].lower() == "yesterday")
            result.update({"from": value.isoformat(), "to": value.isoformat()})
            query = query[:match.start()] + query[match.end():]
    if not result.get("kind"):
        match = re.search(r"\b(lost|found)\b\s*$", query, re.IGNORECASE)
        if match:
            result["kind"] = match[1].title()
            query = query[:match.start()]
    place = PLACES.get(query.strip().casefold())
    if place and not result.get("location"):
        result["location"] = place
        query = ""
    result["q"] = " ".join(query.split())
    return result


def fts_expression(query):
    terms = re.findall(r"[^\W_]+", query.casefold(), re.UNICODE)
    terms = list(dict.fromkeys(term for term in terms if term not in STOP))[:12]
    return " AND ".join(
        "(" + " OR ".join(f'"{alias}"*' for alias in ALIASES.get(term, (term,))) + ")"
        for term in terms
    )
