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
    today = campus_date()
    examples = [
        ("Lost", "Red water bottle", "Matte red Hydro Flask bottle with a black loop lid.", "Drinkware", "Malcolm A. Love Library", 0, "bottle"),
        ("Found", "Red Hydro Flask water bottle", "Matte red bottle with black loop lid found near the 2nd floor study tables.", "Drinkware", "Malcolm A. Love Library", 0, "bottle"),
        ("Lost", "Black wireless earbuds", "Black Apple AirPods Pro in a matching charging case.", "Electronics", "Conrad Prebys Aztec Student Union", 1, "earbuds"),
        ("Found", "Black wireless earbuds", "Black earbuds in a matching charging case.", "Electronics", "Conrad Prebys Aztec Student Union", 1, "earbuds"),
        ("Lost", "Olive green backpack", "Canvas Fjallraven backpack with a small keychain on the zipper.", "Bags", "Engineering", 2, "backpack"),
        ("Found", "Olive green canvas backpack", "Green backpack with brass zipper and small keychain.", "Bags", "Engineering", 2, "backpack"),
        ("Found", "Silver key ring", "Three keys on a plain silver ring.", "Keys", "West Commons", 3, None),
        ("Lost", "Silver keyring with 3 keys", "Plain silver ring with three house/dorm keys.", "Keys", "West Commons", 3, None),
        ("Lost", "Cream knit cardigan", "Lightweight cardigan with dark buttons.", "Clothing", "Arts and Letters", 4, None),
        ("Found", "Blue notebook", "Pocket notebook with a blue fabric cover.", "Other", "Campus Green", 5, None),
        ("Found", "Blue Yeti tumbler", "Stainless steel blue tumbler left on a bench.", "Drinkware", "Storm Hall", 1, None),
        ("Lost", "Graphing calculator TI-84", "Black Texas Instruments TI-84 Plus CE in a slide case.", "Electronics", "Geology Mathematics Computer Science", 2, None),
        ("Found", "TI-84 Plus CE calculator", "Black graphing calculator found in GMCS lecture hall.", "Electronics", "Geology Mathematics Computer Science", 2, None),
        ("Lost", "Black leather wallet", "Slim bifold wallet with SDSU RedID card.", "Accessories", "Aztec Recreation Center", 1, None),
        ("Found", "Denim jacket", "Medium blue denim jacket left in a study room.", "Clothing", "Hepner Hall", 3, None),
        ("Found", "Silver laptop charger", "USB-C 65W charger with white braided cable.", "Electronics", "Malcolm A. Love Library", 0, None),
    ]
    return [
        dict(kind=kind, title=title, description=description,
             category=category, location=location,
             report_date=(today - timedelta(days=days)).isoformat(), image=image)
        for kind, title, description, category, location, days, image in examples
    ]
