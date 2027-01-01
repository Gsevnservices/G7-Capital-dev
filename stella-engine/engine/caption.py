"""CAPTIONS: ready-made sentences filled with the shop's own details. No AI writing.

Only facts we were given are used: product name, price, offer, shop, city, handle.
"""
import re
import zlib

LINES = {
    "crockery": {
        "english": ["{name}, now at {shop}.", "Set your table with {name} from {shop}."],
        "hinglish": ["{name} ab {shop} par available hai.", "Apni table ko dein naya look, {name} ke saath."]},
    "fashion": {
        "english": ["{name}, now at {shop}.", "Your next outfit: {name} from {shop}."],
        "hinglish": ["{name} ab {shop} par available hai.", "Aapka agla outfit: {name}, sirf aapke liye."]},
    "supermart": {
        "english": ["{name}, on the shelf at {shop}.", "Add {name} to today's shopping list."],
        "hinglish": ["{name} ab {shop} par mil raha hai.", "Aaj ki shopping list mein {name} add karein."]},
    "food": {
        "english": ["{name}, now at {shop}.", "Something sweet today? Try {name} from {shop}."],
        "hinglish": ["{name} ab {shop} par available hai.", "Aaj kuch meetha ho jaye? {name} try karein."]},
}
WORDS = {
    "english": {"price": "Price: {price}", "offer": "Offer: {offer}", "visit": "Visit us in {city}", "dm": "or message {handle}",
                "item": "Our new arrival"},
    "hinglish": {"price": "Price: {price}", "offer": "Offer: {offer}", "visit": "{city} mein humari shop par aaiye", "dm": "ya {handle} par message karein",
                 "item": "Humara new arrival"},
}
CATEGORY_TAGS = {
    "crockery": ["crockery", "homedecor", "tableware", "kitchenware", "homestyling"],
    "fashion": ["ethnicwear", "indianfashion", "newarrivals", "ootdindia", "kurti"],
    "supermart": ["supermart", "kirana", "grocery", "dailyneeds", "groceryshopping"],
    "food": ["bakery", "freshlybaked", "dessertlovers", "sweettooth", "foodiesofindia"],
}
# PLACEHOLDER list. Used only when the shop file names a festival; there is no calendar yet.
FESTIVAL_TAGS = {
    "diwali": ["diwali", "diwaligifts"], "eid": ["eid", "eidmubarak"], "holi": ["holi"],
    "christmas": ["christmas", "christmasgifts"], "rakhi": ["rakshabandhan", "rakhigifts"],
    "wedding": ["weddingseason", "shaadi"],
}


def _tag(s):
    """'New Delhi' -> 'newdelhi' (Hindi letters are kept)."""
    return re.sub(r"[^\w\u0900-\u097F]", "", s.lower())


def make_caption(shop, product):
    lang, cat = shop["language"], shop["category"]
    words = WORDS[lang]
    facts = {"name": product["name"] or words["item"], "price": product["price"], "offer": product["offer"], "mrp": product.get("mrp", ""),
             "shop": shop["name"], "city": shop["city"], "handle": shop["handle"]}
    # The product name picks the sentence, so one product always gets the same caption.
    choices = LINES[cat][lang]
    lines = [choices[zlib.crc32(facts["name"].encode()) % len(choices)].format(**facts), ""]
    if facts["price"]:                           # the price is always what the customer pays; MRP only if we were given one
        lines.append(words["price"].format(**facts) + (f" (MRP {facts['mrp']})" if facts["mrp"] else ""))
    lines += [words["offer"].format(**facts)] if facts["offer"] else []
    visit = words["visit"].format(**facts) + (" " + words["dm"].format(**facts) if shop["handle"] else "") + "."
    lines += [visit, ""]

    city = _tag(shop["city"])
    tags = CATEGORY_TAGS[cat] + [city, city + {"food": "food", "fashion": "fashion"}.get(cat, "shopping")]
    tags += FESTIVAL_TAGS.get(shop.get("festival", ""), []) + [_tag(shop["name"])]
    lines.append(" ".join("#" + t for t in dict.fromkeys(tags) if t))
    return "\n".join(lines) + "\n"


def make_set_caption(shop, title, products):
    """Caption for a Collection reel or carousel: the title, then each product with its price."""
    words = WORDS[shop["language"]]
    lines = [title, ""]
    lines += [f"• {p['name'] or words['item']}" + (f": {p['price']}" if p["price"] else "") + (f" (MRP {p['mrp']})" if p["price"] and p.get("mrp") else "") for p in products]
    one = make_caption(shop, {**products[0], "price": "", "mrp": ""}).split("\n")       # its offer, address and hashtags
    return "\n".join(lines + [""] + one[2:])
