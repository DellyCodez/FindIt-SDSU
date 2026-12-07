"""Official SDSU lost-and-found contacts. Being listed here doesn't mean an office uses FindIt."""

from datetime import datetime
from zoneinfo import ZoneInfo


CAMPUS_ZONE = ZoneInfo("America/Los_Angeles")


def campus_date():
    return datetime.now(CAMPUS_ZONE).date()


POLICE = "https://police.sdsu.edu/divisions-operations/property-evidence-unit"
LIBRARY = "https://libinfo.sdsu.edu/faq/354069"
CARD = "https://sdsucard.sdsu.edu/lost"
KEYS = "https://police.sdsu.edu/divisions-operations/access-control-key-issue"
# Official interactive SDSU campus map (linked from sdsu.edu). report.html mirrors
# CAMPUS_MAP_URL in a local Jinja `set` because templates have no Python context entry.
CAMPUS_MAP_URL = "https://map.concept3d.com/?id=801"
MAP = CAMPUS_MAP_URL
UNION = "https://as.sdsu.edu/union/infocenter/"

OFFICES = (
    dict(key="union", name="Aztec Student Union Information Center", place="Conrad Prebys Aztec Student Union",
         phone="619-594-6551", source=UNION, site=UNION,
         guidance="The main campus lost and found is on the first floor near the College Avenue pedestrian footbridge. Check here for personal items such as bags, books and sunglasses."),
    dict(key="library", name="Love Library Circulation Desk", place="Just below the Library Dome entrance",
         phone="619-594-6793", source=LIBRARY, site="https://library.sdsu.edu/",
         guidance="Start here for items lost in the library. The library sends items to the Student Union desk weekly."),
    dict(key="arc", name="Aztec Recreation Center", place="Aztec Recreation Center",
         phone="619-594-1728", source=POLICE, site="https://arc.sdsu.edu/",
         guidance="Call about items lost in the recreation center. Contact University Police for property that could be used for identity theft."),
    dict(key="shops", name="Aztec Shops Lost & Found", place="East and West Commons, campus markets, Starbucks and Bookstore",
         phone="619-594-7611", source=POLICE, site="https://www.aztecshops.com/",
         guidance="Call if you left an item at an Aztec Shops location."),
    dict(key="card", name="SDSU Card Office", place="Student Services West, room 2536",
         phone="619-594-6800", email="SDSUCard@sdsu.edu", source=CARD, site=CARD,
         guidance="For standalone Red IDs. Students should report a missing card in GET before visiting the office."),
    dict(key="police", name="University Police Property & Evidence", place="University Police Department",
         phone="619-594-1577", source=POLICE, site=POLICE,
         guidance="Call about wallets containing cards or IDs, passports, cash, checks and other sensitive property. Returns require an appointment."),
    dict(key="arena", name="Viejas Arena", place="Viejas Arena at Aztec Bowl",
         phone="619-594-0234", source="https://as.sdsu.edu/viejas_arena/guide?sub=1", site="https://as.sdsu.edu/viejas_arena/",
         guidance="For items lost during Arena events, ask at the VIP/Pass Gate during the event or call the management office afterwards."),
    dict(key="housing", name="Residence hall front desks", place="Your residence hall",
         phone="", source=POLICE, site="https://housing.sdsu.edu/",
         guidance="Ask your hall's front desk if an item was lost or turned in there. For residence keys or access cards, contact your own hall."),
    dict(key="keys", name="Campus Key Issue", place="University Police Access Control / Key Issue",
         phone="619-594-1992", source=KEYS, site=KEYS,
         guidance="Report lost academic-building keys to Key Issue. Personal key rings go to the Student Union Information Center."),
)

OFFICES_BY_NAME = {office["name"]: office for office in OFFICES}
OFFICE_NAMES = tuple(OFFICES_BY_NAME)
OFFICES_BY_KEY = {office["key"]: office for office in OFFICES}
DIRECTORY_KEYS = ("union", "police", "card", "library")
DIRECTORY = tuple(OFFICES_BY_KEY[key] for key in DIRECTORY_KEYS)
MAP_QUERIES = {
    "union": "Conrad Prebys Aztec Student Union, San Diego State University",
    "library": "Love Library, San Diego State University",
    "card": "Student Services West, San Diego State University",
    "police": "San Diego State University Police Department",
}
LOCATION_TO_OFFICE = {
    "Malcolm A. Love Library": "library", "Conrad Prebys Aztec Student Union": "union",
    "Aztec Recreation Center": "arc", "Viejas Arena": "arena", "Residence Halls": "housing",
    "SDSU Bookstore": "shops", "West Commons": "shops",
}


def recommended_office(location):
    return OFFICES_BY_KEY[LOCATION_TO_OFFICE.get(location, "union")] if location and location != "Other" else None
