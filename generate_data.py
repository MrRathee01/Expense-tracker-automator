import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
from faker import Faker


SEED = 2026
ROW_COUNT = 2000
DATA_DIR = Path(__file__).resolve().parent / "data"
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

VENDORS = {
    "Travel": ["Uber", "OYO", "IndiGo", "IRCTC"],
    "Meals": ["Zomato", "Swiggy", "Cafe Coffee Day", "Subway"],
    "Software": ["Microsoft", "Adobe", "AWS", "Slack"],
    "Office Supplies": ["Staples", "Amazon Business", "Office Depot", "Stationery Hub"],
    "Utilities": ["BSES", "Airtel", "Jio", "Tata Power"],
    "Marketing": ["Meta Ads", "Google Ads", "LinkedIn", "PrintCraft"],
    "Training": ["Coursera", "Udemy", "LinkedIn Learning", "Skillsoft"],
    "Other": ["Local Store", "Event Partner", "Courier Plus", "Misc Vendor"],
}

DESCRIPTIONS = {
    "Travel": ["cab fare", "hotel booking", "flight ticket", "rail booking"],
    "Meals": ["team lunch", "client dinner", "office snacks", "food delivery"],
    "Software": ["annual subscription", "cloud hosting", "software licence", "team plan"],
    "Office Supplies": ["printer cartridges", "stationery", "office chairs", "notebooks"],
    "Utilities": ["monthly internet", "electricity bill", "mobile plan", "cloud telephone"],
    "Marketing": ["social campaign", "search advertising", "print promotion", "event branding"],
    "Training": ["online course", "workshop registration", "learning subscription", "certification fee"],
    "Other": ["general purchase", "courier charge", "event support", "miscellaneous charge"],
}


def money(category: str, rng: random.Random) -> float:
    ranges = {
        "Travel": (350, 15000),
        "Meals": (180, 4200),
        "Software": (900, 25000),
        "Office Supplies": (250, 8000),
        "Utilities": (500, 18000),
        "Marketing": (1500, 50000),
        "Training": (800, 18000),
        "Other": (200, 6000),
    }
    low, high = ranges[category]
    return round(rng.uniform(low, high), 2)


def vary_vendor(vendor: str, rng: random.Random) -> str:
    base = vendor.upper()
    variants = [
        vendor,
        vendor.upper(),
        f"{base} *TRIP",
        f"{vendor.lower()} india",
        f"{vendor}  ",
        vendor.replace(" ", ""),
    ]
    return rng.choice(variants)


def date_text(date: datetime, rng: random.Random) -> str:
    formats = [
        date.strftime("%Y-%m-%d"),
        date.strftime("%d/%m/%Y"),
        date.strftime("%d-%m-%Y"),
        date.strftime("%m/%d/%Y"),
        date.strftime("%d %b %Y"),
    ]
    return rng.choice(formats)


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    random.seed(SEED)
    rng = random.Random(SEED)
    fake = Faker("en_IN")
    Faker.seed(SEED)

    start = datetime(2026, 1, 1)
    departments = ["Sales", "Marketing", "Engineering", "Finance", "Operations", "HR"]
    payment_modes = ["Corporate Card", "UPI", "Bank Transfer", "Petty Cash"]
    rows = []
    ground_truth = []

    for index in range(1, ROW_COUNT + 1):
        category = rng.choice(CATEGORIES)
        txn_date = start + timedelta(days=rng.randint(0, 364))
        vendor = rng.choice(VENDORS[category])
        amount = money(category, rng)
        department = rng.choice(departments)
        employee_id = f"E{rng.randint(1, 90):03d}"

        messy_date = date_text(txn_date, rng) if rng.random() < 0.15 else txn_date.strftime("%Y-%m-%d")
        messy_vendor = vary_vendor(vendor, rng) if rng.random() < 0.15 else vendor

        messy_amount = amount
        if rng.random() < 0.10:
            messy_amount = rng.choice([
                f"INR {amount:,.2f}",
                f"{amount:,.2f}",
                f"Rs. {amount:,.2f}",
            ])

        description = rng.choice(DESCRIPTIONS[category])
        missing = rng.random() < 0.05

        row = {
            "txn_id": f"T{index:04d}",
            "txn_date": "" if missing and rng.random() < 0.25 else messy_date,
            "employee_id": "" if missing and rng.random() < 0.25 else employee_id,
            "department": "" if missing and rng.random() < 0.25 else department,
            "vendor": "" if missing and rng.random() < 0.25 else messy_vendor,
            "description": "" if missing and rng.random() < 0.25 else description,
            "amount": "" if missing and rng.random() < 0.25 else messy_amount,
            "currency": "INR",
            "payment_mode": rng.choice(payment_modes),
            "receipt_no": "" if missing and rng.random() < 0.20 else f"R{index:05d}",
        }
        rows.append(row)
        ground_truth.append({
            "txn_id": row["txn_id"],
            "true_category": category,
            "true_vendor": vendor,
            "true_amount": amount,
            "true_date": txn_date.strftime("%Y-%m-%d"),
            "planted_anomaly": "",
        })

    frame = pd.DataFrame(rows)
    truth = pd.DataFrame(ground_truth)

    # Add planted anomalies after baseline values are generated.
    anomaly_indices = rng.sample(range(ROW_COUNT), k=60)
    for offset, index in enumerate(anomaly_indices):
        category = truth.loc[index, "true_category"]
        if offset % 4 == 0:
            frame.loc[index, "amount"] = truth.loc[index, "true_amount"] * 10
            truth.loc[index, "planted_anomaly"] = "LARGE_AMOUNT"
        elif offset % 4 == 1:
            frame.loc[index, "amount"] = 499.99
            frame.loc[index, "txn_date"] = (start + timedelta(days=rng.randint(0, 364))).strftime("%Y-%m-%d")
            truth.loc[index, "planted_anomaly"] = "DOUBLE_CLAIM"
        elif offset % 4 == 2:
            weekend = start + timedelta(days=(rng.randint(0, 364)))
            while weekend.weekday() < 5:
                weekend += timedelta(days=1)
            frame.loc[index, "txn_date"] = weekend.strftime("%Y-%m-%d")
            truth.loc[index, "planted_anomaly"] = "WEEKEND_CLAIM"
        else:
            frame.loc[index, "amount"] = 4999.99
            frame.loc[index, "receipt_no"] = ""
            truth.loc[index, "planted_anomaly"] = "JUST_BELOW_APPROVAL_LIMIT"

    # Add 3% exact and near-duplicate rows.
    for index in rng.sample(range(ROW_COUNT), k=60):
        duplicate = frame.iloc[index].copy()
        duplicate["txn_id"] = f"DUP{index:04d}"
        if rng.random() < 0.5:
            duplicate["amount"] = str(duplicate["amount"])
        frame = pd.concat([frame, pd.DataFrame([duplicate])], ignore_index=True)

    rng.shuffle(frame.index.to_list())
    frame = frame.sample(frac=1, random_state=SEED).reset_index(drop=True)

    frame.to_excel(DATA_DIR / "messy_expenses.xlsx", index=False)
    truth.to_csv(DATA_DIR / "ground_truth.csv", index=False)
    print(f"Generated {len(frame)} messy rows in {DATA_DIR / 'messy_expenses.xlsx'}")
    print(f"Saved {len(truth)} ground-truth rows in {DATA_DIR / 'ground_truth.csv'}")


if __name__ == "__main__":
    main()
