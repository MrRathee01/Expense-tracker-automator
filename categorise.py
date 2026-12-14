from typing import Any

from rapidfuzz import fuzz


CATEGORIES = [
    "Travel",
    "Meals",
    "Software",
    "Office Supplies",
    "Utilities",
    "Marketing",
    "Training",
    "Other",
]

VENDOR_CATEGORY = {
    "uber": "Travel",
    "oyo": "Travel",
    "indigo": "Travel",
    "irctc": "Travel",
    "zomato": "Meals",
    "swiggy": "Meals",
    "cafe coffee day": "Meals",
    "subway": "Meals",
    "microsoft": "Software",
    "adobe": "Software",
    "aws": "Software",
    "slack": "Software",
    "staples": "Office Supplies",
    "amazon business": "Office Supplies",
    "office depot": "Office Supplies",
    "stationery hub": "Office Supplies",
    "bses": "Utilities",
    "airtel": "Utilities",
    "jio": "Utilities",
    "tata power": "Utilities",
    "meta ads": "Marketing",
    "google ads": "Marketing",
    "linkedin": "Marketing",
    "printcraft": "Marketing",
    "coursera": "Training",
    "udemy": "Training",
    "linkedin learning": "Training",
    "skillsoft": "Training",
}

KEYWORD_CATEGORY = {
    "Travel": ["cab", "hotel", "flight", "rail", "taxi", "travel"],
    "Meals": ["lunch", "dinner", "snacks", "food", "meal"],
    "Software": ["subscription", "cloud", "software", "licence", "license", "hosting"],
    "Office Supplies": ["printer", "stationery", "chair", "notebook", "cartridge"],
    "Utilities": ["internet", "electricity", "mobile", "bill", "telephone"],
    "Marketing": ["campaign", "advertising", "ads", "promotion", "branding"],
    "Training": ["course", "workshop", "learning", "certification", "training"],
}


def classify(row: dict[str, Any]) -> dict[str, Any]:
    vendor = str(row.get("vendor") or "").strip().lower()
    description = str(row.get("description") or "").strip().lower()

    vendor_category = VENDOR_CATEGORY.get(vendor)
    if vendor_category:
        return {
            "category": vendor_category,
            "confidence": 0.99,
            "reason": "known vendor rule",
            "model": "vendor-rule-v1",
        }

    best_category = "Other"
    best_score = 0.0
    for category, keywords in KEYWORD_CATEGORY.items():
        score = max(fuzz.partial_ratio(description, keyword) for keyword in keywords) / 100
        if score > best_score:
            best_category = category
            best_score = score

    if best_score >= 0.80:
        return {
            "category": best_category,
            "confidence": round(best_score, 2),
            "reason": f"description match: {best_category.lower()}",
            "model": "keyword-rule-v1",
        }

    return {
        "category": "Other",
        "confidence": 0.55,
        "reason": "no clear vendor or description match",
        "model": "keyword-rule-v1",
    }
