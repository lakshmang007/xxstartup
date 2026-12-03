"""Settings shared by all three agents.

Edit the lists and weights here instead of changing the agent code.
"""

CITY = "Bengaluru"
# Centre of Bengaluru, used to keep Google Places results inside the city.
CITY_CENTER = (12.9716, 77.5946)
CITY_RADIUS_M = 30000

# 40 localities. Agent 1 works through them in this order.
LOCALITIES = [
    "Jayanagar", "Indiranagar", "Koramangala", "HSR Layout", "Whitefield",
    "Malleshwaram", "Basavanagudi", "JP Nagar", "BTM Layout", "Banashankari",
    "Rajajinagar", "Yelahanka", "Hebbal", "Marathahalli", "Electronic City",
    "Bellandur", "Sarjapur Road", "Frazer Town", "RT Nagar", "Vijayanagar",
    "Basaveshwaranagar", "Sadashivanagar", "Shivajinagar", "Commercial Street",
    "MG Road", "Ulsoor", "Domlur", "HAL Old Airport Road", "Kammanahalli",
    "Banaswadi", "KR Puram", "Mahadevapura", "Bannerghatta Road",
    "Kanakapura Road", "Hennur", "Thanisandra", "Yeshwanthpur", "Vasanth Nagar",
    "Chickpet", "Kalyan Nagar",
]

# 10 categories.
#   search      -> phrase Agent 1 sends to Google Places ("<search> in <locality>, Bengaluru")
#   place_types -> Google Places types that mean this category
#   keywords    -> words Agent 2 looks for on the website to confirm the category
CATEGORIES = {
    "Grocery & Supermarket": {
        "search": "grocery store",
        "place_types": ["grocery_store", "supermarket", "convenience_store", "food_store", "market"],
        "keywords": ["grocery", "groceries", "supermarket", "kirana", "provisions", "organic",
                     "vegetables", "fruits", "staples", "dairy"],
    },
    "Fashion & Boutique": {
        "search": "boutique",
        "place_types": ["clothing_store", "shoe_store", "womens_clothing_store"],
        "keywords": ["boutique", "saree", "sarees", "kurti", "lehenga", "ethnic wear", "designer wear",
                     "clothing", "fashion", "tailoring", "blouse"],
    },
    "Restaurant & Cafe": {
        "search": "restaurant",
        "place_types": ["restaurant", "cafe", "bakery", "meal_takeaway", "meal_delivery",
                        "coffee_shop", "fast_food_restaurant", "indian_restaurant"],
        "keywords": ["restaurant", "cafe", "menu", "cuisine", "dine", "bakery", "cakes",
                     "biryani", "takeaway", "catering", "food"],
    },
    "Clinic & Healthcare": {
        "search": "clinic",
        "place_types": ["doctor", "dentist", "dental_clinic", "hospital", "physiotherapist",
                        "medical_lab", "skin_care_clinic", "pharmacy"],
        "keywords": ["clinic", "doctor", "dental", "dentist", "physiotherapy", "treatment",
                     "patients", "consultation", "hospital", "dermatology", "diagnostic"],
    },
    "Salon & Spa": {
        "search": "salon",
        "place_types": ["beauty_salon", "hair_salon", "hair_care", "spa", "nail_salon", "barber_shop"],
        "keywords": ["salon", "spa", "haircut", "facial", "bridal makeup", "manicure", "pedicure",
                     "hair", "beauty", "massage"],
    },
    "Fitness & Yoga": {
        "search": "gym",
        "place_types": ["gym", "fitness_center", "yoga_studio", "sports_club"],
        "keywords": ["gym", "fitness", "yoga", "workout", "personal trainer", "crossfit",
                     "zumba", "membership", "pilates"],
    },
    "Education & Coaching": {
        "search": "coaching centre",
        "place_types": ["school", "preschool", "primary_school", "secondary_school", "university"],
        "keywords": ["coaching", "tuition", "classes", "academy", "courses", "admission",
                     "students", "training institute", "music school", "batch"],
    },
    "Electronics & Hardware": {
        "search": "electronics store",
        "place_types": ["electronics_store", "hardware_store", "home_improvement_store", "cell_phone_store"],
        "keywords": ["electronics", "mobiles", "laptops", "appliances", "hardware", "electricals",
                     "plumbing", "tools", "cctv", "repair"],
    },
    "Home & Furniture": {
        "search": "furniture store",
        "place_types": ["furniture_store", "home_goods_store", "interior_designer"],
        "keywords": ["furniture", "sofa", "interior", "modular kitchen", "wardrobe", "decor",
                     "mattress", "home decor", "furnishing"],
    },
    "Jewellery & Gifts": {
        "search": "jewellery shop",
        "place_types": ["jewelry_store", "gift_shop", "florist"],
        "keywords": ["jewellery", "jewelry", "gold", "silver", "diamond", "gifts", "gift",
                     "hampers", "flowers", "bouquet"],
    },
}

# How much each 1-5 score counts toward the final 0-100 lead score. Must add up to 1.0.
WEIGHTS = {
    "automation_gap": 0.35,   # how much manual work the site shows (more = better lead)
    "real_identity": 0.20,    # real phone, email, address, named person, GSTIN
    "recent_update": 0.15,    # how recently the site changed
    "catalog_info": 0.15,     # catalogue, prices, hours present and current
    "ui_ux": 0.15,            # site loads, HTTPS, works on a phone, no placeholder text
}

# A site needs at least this real_identity score to be shortlisted (you must be able to reach the owner).
MIN_IDENTITY_FOR_SHORTLIST = 3

# Polite fetching. Change USER_AGENT's contact part to your own business email before a big run,
# so site owners can reach you if they wonder what the visits are.
USER_AGENT = "LeadResearchBot/0.1 (public-page check; contact: add-your-email-here)"
DELAY_SECONDS = 2.0        # gap between two requests to the same website
TIMEOUT_SECONDS = 15
MAX_PAGE_BYTES = 2_000_000
CACHE_DAYS = 7             # reuse a downloaded page for this many days
EXTRA_PAGES = 2            # Agent 2 reads the homepage plus up to this many inner pages

# Agent 4 (Claude review of the top sites)
REVIEW_MODEL = "claude-opus-5-5"
REVIEW_EFFORT = "medium"           # low | medium | high: more effort = deeper review, more tokens
REVIEW_TOP_N = 50
REVIEW_MAX_CHARS_PER_PAGE = 12000  # page text sent per page; longer pages are cut and Claude is told so
REVIEW_PRICE_PER_M = (4.00, 20.00) # USD per million input/output tokens, for the cost estimate only
