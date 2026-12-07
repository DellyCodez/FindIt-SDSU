"""Fake reports with pictures, used by both the starter board and the full demo."""

from datetime import timedelta

from .campus import campus_date

DEMO_ACCOUNTS = (
    ("Demo Student", "student@example.test", False),
    ("Second Student", "student2@example.test", False),
    ("Demo Finder", "finder@example.test", False),
    ("Demo Staff", "staff@example.test", True),
    ("Third Student", "student3@example.test", False),
)


# Each filename corresponds to an original generated illustration.
CATALOG = (
    ("navy-backpack", "Found", "Navy canvas backpack", "Bags", "Backpack", "Engineering", "Blue", "Canvas backpack with two zip compartments and a short carry handle."),
    ("sage-bottle", "Lost", "Sage green flip-top bottle", "Drinkware", "Water Bottle", "Aztec Recreation Center", "Green", "Tall insulated bottle with a square latch on the lid."),
    ("white-earbud-case", "Lost", "White wireless earbud case", "Electronics", "Earbuds", "Malcolm A. Love Library", "White", "Glossy charging case with a small indicator light on the front."),
    ("black-headphones", "Found", "Black over-ear headphones", "Electronics", "Other", "Conrad Prebys Aztec Student Union", "Black", "Padded adjustable headband and oval ear cups."),
    ("tan-pouch", "Found", "Tan canvas pencil pouch", "Accessories", "Other", "Arts and Letters", "Brown", "Slim fabric pouch with a brass-colored zip pull."),
    ("red-key-loop", "Found", "Silver keys with red loop", "Keys", "Keys", "West Commons", "Silver", "Two metal keys on a short red fabric wrist loop."),
    ("tortoiseshell-glasses", "Lost", "Tortoiseshell prescription glasses", "Accessories", "Other", "Malcolm A. Love Library", "Brown", "Rounded brown frames with clear lenses."),
    ("charcoal-hoodie", "Found", "Charcoal pullover hoodie", "Clothing", "Clothing", "Aztec Recreation Center", "Gray", "Dark pullover with drawstrings and a front pocket."),
    ("purple-umbrella", "Lost", "Compact purple umbrella", "Accessories", "Other", "Conrad Prebys Aztec Student Union", "Purple", "Folding umbrella with a black handle and wrist strap."),
    ("maroon-cap", "Found", "Maroon baseball cap", "Clothing", "Clothing", "Viejas Arena", "Red", "Faded cotton cap with a curved brim and an adjustable back."),
    ("teal-mug", "Lost", "Teal handled travel mug", "Drinkware", "Other", "Engineering", "Blue", "Travel mug with a side handle and a clear lid."),
    ("silver-charger", "Found", "Silver USB-C charger and cable", "Electronics", "Other", "Malcolm A. Love Library", "Silver", "Compact wall adapter with a short light gray charging cable."),
    ("olive-tote", "Lost", "Olive canvas tote", "Bags", "Other", "SDSU Bookstore", "Green", "Plain olive tote with two long handles and a front seam."),
    ("green-notebook", "Found", "Green spiral field notebook", "Other", "Notebook", "Campus Green", "Green", "Pocket notebook with a worn dark green front cover."),
    ("blue-bike-lock", "Found", "Blue combination bike lock", "Accessories", "Other", "Residence Halls", "Blue", "Coiled cable lock with a black combination dial."),
    ("orange-bottle", "Found", "Orange sports water bottle", "Drinkware", "Water Bottle", "Aztec Recreation Center", "Orange", "Orange squeeze bottle with a black sports cap."),
    ("brown-pouch", "Lost", "Brown leather-style zip pouch", "Accessories", "Other", "West Commons", "Brown", "Small rounded coin pouch with a gold-colored zipper."),
    ("red-beanie", "Found", "Burgundy knit beanie", "Clothing", "Clothing", "Arts and Letters", "Red", "Ribbed knit hat with a folded cuff."),
    ("silver-battery", "Lost", "Silver portable battery", "Electronics", "Other", "Engineering", "Silver", "Flat rectangular power bank with rounded corners."),
    ("cream-calculator", "Found", "Cream pocket calculator", "Electronics", "Other", "Malcolm A. Love Library", "Cream", "Small calculator with black numeric keys."),
    ("red-lunch-bag", "Found", "Red insulated lunch bag", "Bags", "Other", "Conrad Prebys Aztec Student Union", "Red", "Fabric lunch bag with a short handle and black edging."),
    ("black-sunglasses", "Lost", "Black sunglasses and case", "Accessories", "Other", "Viejas Arena", "Black", "Black frames with dark lenses in a textured zip case."),
)

# These paired records feed the ordinary reporting and comparison screens.
# The annotations describe the fictional scenario, independently of any score.
COMPARISON_CASES = (
    ("Two lost AirPods, one found pair", "Worth checking", "Both lost reports match on brand, model, color and place. Staff ask questions only the owner could answer, such as what is stuck on the case, and approve the claimant whose blind answers match.",
     "AirPods Pro left in Love Library", "White AirPods Pro at Library desk"),
    ("Two identical black bottles", "Worth checking", "Same brand, color and gym. The finder noted what is inside the bottle and a dent, so only its owner can answer correctly.",
     "Black Sierra bottle", "Black Sierra bottle at the ARC front desk"),
    ("Red trail bottle", "Strong clues", "Same crescent sticker, cap, and campus location.",
     "Red trail bottle", "Red trail bottle with black lid"),
    ("Black wireless earbuds", "Strong clues", "Same case, color, and Student Union location.",
     "Black earbuds in compact case", "Black wireless earbuds"),
    ("Olive canvas backpack", "Strong clues", "Both reports describe olive canvas and a front zipper. The lost report also shows a notebook.",
     "Olive backpack with calculus notebook", "Olive canvas backpack"),
    ("Silver MacBook", "Strong clues", "Both reports describe a silver 13-inch laptop in a gray sleeve at Love Library.",
     "13-inch silver MacBook in gray sleeve", "Silver laptop in gray sleeve"),
    ("Toyota keys", "Worth checking", "The fob and red strap agree. The finder gives a different location and an approximate date.",
     "Toyota keys on red SDSU lanyard", "Toyota keys with red strap"),
    ("Black hoodie", "Worth checking", "Both describe a black hoodie near campus benches. Only the owner mentions a chest logo.",
     "Black hoodie with white chest logo", "Dark hoodie from campus bench"),
    ("Black vs. navy backpack", "Conflicting clues", "Similar shape and front pocket, but the stated colors disagree.",
     "Black backpack with front pocket", "Navy canvas backpack with front zip"),
    ("Red vs. pink bottle", "Conflicting clues", "Both have loop lids. The pink bottle has no crescent sticker.",
     "Red trail bottle", "Pink trail bottle with black lid"),
    ("Toyota vs. Honda keys", "Conflicting clues", "Both have red straps. The fobs are for different makes.",
     "Toyota keys on red SDSU lanyard", "Honda keys with red strap"),
    ("Two leather wallets", "Conflicting clues", "Both are bifolds. Their color and locations differ.",
     "Tan leather wallet at Love Library", "Black leather wallet at Student Union"),
)

# (image, kind, title, description, category, type, site, days ago, public attributes).
COMPARISON_REPORTS = (
    ("buds-lost","Lost","Black earbuds in compact case","Matte black wireless earbuds in a compact charging case, left near the Student Union seating.","Electronics","Earbuds","Conrad Prebys Aztec Student Union",1,{"color":"Black"}),
    ("olive-lost","Lost","Olive backpack with calculus notebook","Olive canvas backpack with a front zipper pocket. A spiral calculus notebook was inside.","Bags","Backpack","Engineering",2,{"color":"Green"}),
    ("olive-found","Found","Olive canvas backpack","Olive canvas backpack with a front zipper pocket, found outside the Engineering Building.","Bags","Backpack","Engineering",1,{"color":"Green"}),
    ("laptop-lost","Lost","13-inch silver MacBook in gray sleeve","Closed silver 13-inch MacBook inside a gray fabric zip sleeve. Last seen at a Love Library study desk.","Electronics","Laptop","Malcolm A. Love Library",3,{"brand":"Apple","model":"MacBook 13-inch","color":"Silver"}),
    ("laptop-found","Found","Silver laptop in gray sleeve","A silver 13-inch laptop inside a gray fabric zip sleeve was left at a Library study desk.","Electronics","Laptop","Malcolm A. Love Library",2,{"brand":"Apple","model":"13-inch","color":"Silver"}),
    ("toyota-lost","Lost","Toyota keys on red SDSU lanyard","Black Toyota fob and two keys on a red fabric SDSU lanyard. Last seen by the parking structure.","Keys","Keys","Parking Structures",5,{"brand":"Toyota","color":"Black"}),
    ("toyota-found","Found","Toyota keys with red strap","A Toyota fob and two keys on a red woven strap, found along the Student Union walkway toward the parking structure.","Keys","Keys","Conrad Prebys Aztec Student Union",3,{"brand":"Toyota","color":"Black","precision":"Approximate"}),
    ("hoodie-lost","Lost","Black hoodie with white chest logo","Black medium hoodie with a small white stitched chest logo. Left near the Library benches.","Clothing","Clothing","Malcolm A. Love Library",6,{"color":"Black"}),
    ("hoodie-found","Found","Dark hoodie from campus bench","Dark pullover hoodie left on a campus bench by the lawn.","Clothing","Clothing","Campus Green",5,{"precision":"Approximate"}),
    ("black-backpack","Lost","Black backpack with front pocket","Black canvas backpack with a rectangular front zipper pocket, left near Engineering.","Bags","Backpack","Engineering",2,{"color":"Black"}),
    ("pink-trail","Found","Pink trail bottle with black lid","Pastel pink trail bottle with a black loop lid. There is no sticker on the body.","Drinkware","Water Bottle","Malcolm A. Love Library",1,{"color":"Pink"}),
    ("honda-keys","Found","Honda keys with red strap","A black Honda key and a red woven strap near the campus parking structure.","Keys","Keys","Parking Structures",2,{"brand":"Honda","color":"Black"}),
    ("wallet-tan","Lost","Tan leather wallet at Love Library","Tan bifold with stitched edging, last seen in the library. No identifying details are public.","Accessories","Wallet","Malcolm A. Love Library",8,{"color":"Brown"}),
    ("wallet-black","Found","Black leather wallet at Student Union","Black leather bifold found near the upper level seating area. No contents are shown.","Accessories","Wallet","Conrad Prebys Aztec Student Union",7,{"color":"Black"}),
    ("yellow-bottle","Found","Mustard bottle with flip top","Mustard sports bottle with a black flip-top lid near the recreation center.","Drinkware","Water Bottle","Aztec Recreation Center",9,{"color":"Yellow"}),
)


def catalog_reports():
    today = campus_date()
    for index, row in enumerate(CATALOG):
        image, kind, title, category, item_type, location, color, description = row
        days_ago = 2 + index // 3 + max(0, index - 11) * 5
        yield dict(kind=kind, title=title, description=description, category=category,
                   item_type=item_type, location=location, color=color, image=f"demo/{image}",
                   report_date=(today - timedelta(days=days_ago)).isoformat())
