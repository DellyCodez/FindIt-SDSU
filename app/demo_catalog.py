"""Illustrated fictional reports shared by the starter board and full demo."""

from datetime import timedelta

from .campus import campus_date


# Each filename corresponds to an original generated illustration.
CATALOG = (
    ("navy-backpack", "Found", "Navy canvas backpack", "Bags", "Backpack", "Engineering Building", "Blue", "Canvas backpack with two zip compartments and a short carry handle."),
    ("sage-bottle", "Lost", "Sage green flip-top bottle", "Drinkware", "Water Bottle", "Aztec Recreation Center", "Green", "Tall insulated bottle with a square latch on the lid."),
    ("white-earbud-case", "Lost", "White wireless earbud case", "Electronics", "Earbuds", "Library", "White", "Glossy charging case with a small indicator light on the front."),
    ("black-headphones", "Found", "Black over-ear headphones", "Electronics", "Other", "Student Union", "Black", "Padded adjustable headband and oval ear cups."),
    ("tan-pouch", "Found", "Tan canvas pencil pouch", "Accessories", "Other", "Arts and Letters", "Brown", "Slim fabric pouch with a brass-colored zip pull."),
    ("red-key-loop", "Found", "Silver keys with red loop", "Keys", "Keys", "West Commons", "Silver", "Two metal keys on a short red fabric wrist loop."),
    ("tortoiseshell-glasses", "Lost", "Tortoiseshell prescription glasses", "Accessories", "Other", "Library", "Brown", "Rounded brown frames with clear lenses."),
    ("charcoal-hoodie", "Found", "Charcoal pullover hoodie", "Clothing", "Clothing", "Aztec Recreation Center", "Gray", "Dark pullover with drawstrings and a front pocket."),
    ("purple-umbrella", "Lost", "Compact purple umbrella", "Accessories", "Other", "Student Union", "Purple", "Folding umbrella with a black handle and wrist strap."),
    ("maroon-cap", "Found", "Maroon baseball cap", "Clothing", "Clothing", "Viejas Arena", "Red", "Faded cotton cap with a curved brim and an adjustable back."),
    ("teal-mug", "Lost", "Teal handled travel mug", "Drinkware", "Other", "Engineering Building", "Blue", "Travel mug with a side handle and a clear lid."),
    ("silver-charger", "Found", "Silver USB-C charger and cable", "Electronics", "Other", "Library", "Silver", "Compact wall adapter with a short light gray charging cable."),
    ("olive-tote", "Lost", "Olive canvas tote", "Bags", "Other", "Aztec Shops", "Green", "Plain olive tote with two long handles and a front seam."),
    ("green-notebook", "Found", "Green spiral field notebook", "Other", "Notebook", "Campus Green", "Green", "Pocket notebook with a worn dark green front cover."),
    ("blue-bike-lock", "Found", "Blue combination bike lock", "Accessories", "Other", "Residence Halls", "Blue", "Coiled cable lock with a black combination dial."),
    ("orange-bottle", "Found", "Orange sports water bottle", "Drinkware", "Water Bottle", "Aztec Recreation Center", "Orange", "Orange squeeze bottle with a black sports cap."),
    ("brown-pouch", "Lost", "Brown leather-style zip pouch", "Accessories", "Other", "West Commons", "Brown", "Small rounded coin pouch with a gold-colored zipper."),
    ("red-beanie", "Found", "Burgundy knit beanie", "Clothing", "Clothing", "Arts and Letters", "Red", "Ribbed knit hat with a folded cuff."),
    ("silver-battery", "Lost", "Silver portable battery", "Electronics", "Other", "Engineering Building", "Silver", "Flat rectangular power bank with rounded corners."),
    ("cream-calculator", "Found", "Cream pocket calculator", "Electronics", "Other", "Library", "Cream", "Small calculator with black numeric keys."),
    ("red-lunch-bag", "Found", "Red insulated lunch bag", "Bags", "Other", "Student Union", "Red", "Fabric lunch bag with a short handle and black edging."),
    ("black-sunglasses", "Lost", "Black sunglasses and case", "Accessories", "Other", "Viejas Arena", "Black", "Black frames with dark lenses in a textured zip case."),
)


def catalog_reports():
    today = campus_date()
    for index, row in enumerate(CATALOG):
        image, kind, title, category, item_type, location, color, description = row
        days_ago = 2 + index // 3 + max(0, index - 11) * 5
        yield dict(kind=kind, title=title, description=description, category=category,
                   item_type=item_type, location=location, color=color, image=f"demo/{image}",
                   report_date=(today - timedelta(days=days_ago)).isoformat())
