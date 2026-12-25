import os
import json
import hashlib
import base64
from datetime import datetime, date

DATA_FILE = "shop_records.json"
MAX_IMAGE_BYTES = 350_000  # ~350 KB guard so JSON stays fast


def round2(value):
    return round(float(value) + 1e-9, 2)


def hash_password(password):
    return hashlib.sha256(str(password).strip().encode("utf-8")).hexdigest()


def get_days_left(expiry_str):
    try:
        exp_date = date.fromisoformat(str(expiry_str))
        return (exp_date - date.today()).days
    except Exception:
        return 999


def encode_photo_bytes(raw_bytes):
    """Stores a small base64 data URI safely; returns None if empty or too large."""
    if not raw_bytes:
        return None
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        return None
    b64 = base64.b64encode(raw_bytes).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def next_product_id(products):
    """Monotonic ID generator so deleting products never causes duplicate keys."""
    max_num = 100
    for p in products or []:
        pid = str(p.get("id", ""))
        if pid.startswith("P") and pid[1:].isdigit():
            max_num = max(max_num, int(pid[1:]))
    return f"P{max_num + 1}"


def get_demo_products():
    today_num = date.today().toordinal()
    return [
        {
            "id": "P101",
            "brand": "Fortune",
            "name": "Sunflower Oil 1L",
            "category": "Oil & Ghee",
            "buy_price": 118.0,
            "sell_price": 135.0,
            "stock": 18.0,
            "min_limit": 5.0,
            "unit": "pkt",
            "expiry": date.fromordinal(today_num + 95).isoformat(),
            "sold_qty": 14.0,
            "offer_active": False,
            "photo": None,
        },
        {
            "id": "P102",
            "brand": "Surf Excel",
            "name": "Quick Wash Powder 500g",
            "category": "Home Care",
            "buy_price": 58.0,
            "sell_price": 68.0,
            "stock": 4.0,
            "min_limit": 6.0,
            "unit": "pkt",
            "expiry": date.fromordinal(today_num + 140).isoformat(),
            "sold_qty": 22.0,
            "offer_active": False,
            "photo": None,
        },
        {
            "id": "P103",
            "brand": "Britannia",
            "name": "Good Day Family Pack",
            "category": "Snacks",
            "buy_price": 32.0,
            "sell_price": 40.0,
            "stock": 9.0,
            "min_limit": 5.0,
            "unit": "pkt",
            "expiry": date.fromordinal(today_num + 16).isoformat(),
            "sold_qty": 6.0,
            "offer_active": False,
            "photo": None,
        },
        {
            "id": "P104",
            "brand": "Local Loose",
            "name": "Toor Dal Premium",
            "category": "Grains",
            "buy_price": 124.0,
            "sell_price": 145.0,
            "stock": 25.5,
            "min_limit": 8.0,
            "unit": "kg",
            "expiry": date.fromordinal(today_num + 60).isoformat(),
            "sold_qty": 19.5,
            "offer_active": False,
            "photo": None,
        },
        {
            "id": "P105",
            "brand": "Nandini",
            "name": "Fresh Curd Pouch 500ml",
            "category": "Dairy",
            "buy_price": 22.0,
            "sell_price": 26.0,
            "stock": 3.0,
            "min_limit": 5.0,
            "unit": "pkt",
            "expiry": date.fromordinal(today_num + 4).isoformat(),
            "sold_qty": 11.0,
            "offer_active": False,
            "photo": None,
        },
    ]


def save_all_data(data):
    temp_path = DATA_FILE + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(temp_path, DATA_FILE)


def load_all_data():
    if not os.path.exists(DATA_FILE):
        save_all_data({"users": {}})
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {"users": {}}

    if not isinstance(data, dict) or not isinstance(data.get("users"), dict):
        data = {"users": {}}

    if "demo_shop" not in data["users"]:
        data["users"]["demo_shop"] = {
            "shop_name": "Chandralekha General Store (Demo)",
            "contact": "9876543210",
            "password": hash_password("demo123"),
            "products": get_demo_products(),
            "bills": [
                {
                    "bill_no": "INV-1001",
                    "timestamp": datetime.now().strftime("%d-%m-%Y %I:%M %p"),
                    "date_iso": date.today().isoformat(),
                    "customer": "Walk-in Customer",
                    "phone": "",
                    "items": [
                        {
                            "id": "P101",
                            "brand": "Fortune",
                            "name": "Sunflower Oil 1L",
                            "qty": 2.0,
                            "unit": "pkt",
                            "price": 135.0,
                            "buy_price": 118.0,
                            "subtotal": 270.0,
                        }
                    ],
                    "total": 270.0,
                    "profit": 34.0,
                    "cash_paid": 200.0,
                    "upi_paid": 70.0,
                }
            ],
        }
        save_all_data(data)
    return data
