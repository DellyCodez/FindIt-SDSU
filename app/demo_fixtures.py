"""A few fake reports so a brand-new database isn't empty."""

from datetime import timedelta

from .campus import campus_date


CATEGORIES = ("Electronics", "Bags", "Drinkware", "Keys", "Clothing", "Accessories", "Other")
# Full campus directory names, most-used places first. Codes such as LL, ASU or GMCS are
# intentionally not shown, so a report reads "Malcolm A. Love Library", not "LL".
# Source: https://directory.sdsu.edu/ (main campus buildings only).
LOCATIONS = (
    "Malcolm A. Love Library", "Conrad Prebys Aztec Student Union", "Aztec Recreation Center",
    "Viejas Arena", "West Commons", "SDSU Bookstore", "Campus Green", "Parking Structures",
    "Residence Halls", "Student Services West", "Student Services East", "Administration",
    "Adams Humanities", "Arts and Letters", "Chemical Sciences Laboratory", "College Square",
    "Communication", "Dramatic Arts", "Education", "Engineering",
    "Engineering and Interdisciplinary Sciences Complex", "Exercise and Nutritional Science",
    "Extended Studies Center", "Facilities Services", "Fowler Athletics Center", "Gateway Center",
    "Geology Mathematics Computer Science", "Hardy Memorial Tower", "Hepner Hall",
    "International Student Center", "Manchester Hall", "Music", "Nasatir Hall", "North Education",
    "Ellen Ochoa Pavilion", "Physical Sciences", "Professional Studies and Fine Arts",
    "South Campus Plaza North", "South Campus Plaza South", "Speech, Language, and Hearing Sciences",
    "Storm Hall", "Storm Hall West", "Aztec Aquaplex", "Other",
)


def demo_items():
    """A handful of sample reports for a quick local install. tools/demo_overhaul.py builds the full demo."""
    today = campus_date()
    examples = [
        ("Lost", "Red water bottle", "Matte red bottle with a black loop lid.", "Drinkware", "Malcolm A. Love Library", 0, "bottle"),
        ("Found", "Black wireless earbuds", "Black earbuds in a matching charging case.", "Electronics", "Conrad Prebys Aztec Student Union", 1, "earbuds"),
        ("Lost", "Olive green backpack", "Canvas backpack with a small keychain on the zipper.", "Bags", "Engineering", 2, "backpack"),
        ("Found", "Silver key ring", "Three keys on a plain silver ring.", "Keys", "West Commons", 3, None),
        ("Lost", "Cream knit cardigan", "Lightweight cardigan with dark buttons.", "Clothing", "Arts and Letters", 4, None),
        ("Found", "Blue notebook", "Pocket notebook with a blue fabric cover.", "Other", "Campus Green", 5, None),
    ]
    return [
        dict(kind=kind, title=title, description=description,
             category=category, location=location,
             report_date=(today - timedelta(days=days)).isoformat(), image=image)
        for kind, title, description, category, location, days, image in examples
    ]
