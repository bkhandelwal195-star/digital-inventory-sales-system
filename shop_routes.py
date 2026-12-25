from datetime import datetime, date
from flask import Flask, render_template, request, redirect, url_for, session, flash
from languages import LANG
from storage_engine import (
    round2, hash_password, get_days_left, load_all_data, save_all_data
)

app = Flask(__name__)
app.secret_key = "smartshop_hosapete_vtu_key"

@app.route("/lang/<code>")
def switch_lang(code):
    if code in LANG:
        session["lang"] = code
    return redirect(request.referrer or url_for("index"))

@app.route("/")
def index():
    lang_code = session.get("lang", "en")
    t = LANG[lang_code]
    data = load_all_data()

    if "user_id" not in session or session["user_id"] not in data["users"]:
        session.pop("user_id", None)
        return render_template("dashboard.html", logged_in=False, t=t, lang_code=lang_code)

    user_id = session["user_id"]
    user = data["users"][user_id]
    active_tab = request.args.get("tab", "counter")

    products = []
    low_count = 0
    exp_count = 0
    saved_value = 0.0

    for p in user["products"]:
        d_left = get_days_left(p["expiry"])
        is_low = p["stock"] <= p["min_limit"]
        is_exp = d_left <= 30
        item = dict(p)
        item["days_left"] = d_left
        item["is_low"] = is_low
        item["is_exp"] = is_exp
        products.append(item)
        if is_low:
            low_count += 1
        if is_exp:
            exp_count += 1
            saved_value = round2(saved_value + (p["stock"] * p["buy_price"]))

    total_rev = round2(sum(b["total"] for b in user["bills"]))
    total_prof = round2(sum(b["profit"] for b in user["bills"]))
    total_cash = round2(sum(b.get("cash_paid", b["total"]) for b in user["bills"]))
    total_upi = round2(sum(b.get("upi_paid", 0.0) for b in user["bills"]))
    last_bill = user["bills"][-1] if user["bills"] else None

    return render_template(
        "dashboard.html",
        logged_in=True, user_id=user_id, user=user, products=products,
        low_count=low_count, exp_count=exp_count, total_rev=total_rev,
        total_prof=total_prof, total_cash=total_cash, total_upi=total_upi,
        saved_value=saved_value, active_tab=active_tab, last_bill=last_bill,
        t=t, lang_code=lang_code
    )

@app.route("/register", methods=["POST"])
def register():
    data = load_all_data()
    uid = request.form.get("user_id", "").strip().lower()
    shop = request.form.get("shop_name", "").strip()
    contact = request.form.get("contact", "").strip()
    pw = request.form.get("password", "").strip()

    if not uid or not shop or not pw:
        flash("Please fill all required fields.", "error")
        return redirect(url_for("index"))
    if uid in data["users"]:
        flash("User ID already exists. Choose another ID.", "error")
        return redirect(url_for("index"))

    data["users"][uid] = {
        "shop_name": shop, "contact": contact,
        "password": hash_password(pw), "products": [], "bills": []
    }
    save_all_data(data)
    session["user_id"] = uid
    flash(f"Private shop workspace created for {shop}!", "success")
    return redirect(url_for("index"))

@app.route("/login", methods=["POST"])
def login():
    data = load_all_data()
    uid = request.form.get("user_id", "").strip().lower()
    pw = request.form.get("password", "").strip()
    user = data["users"].get(uid)
    if not user or user["password"] != hash_password(pw):
        flash("Invalid User ID or Password.", "error")
        return redirect(url_for("index"))
    session["user_id"] = uid
    return redirect(url_for("index"))

@app.route("/demo")
def demo():
    load_all_data()
    session["user_id"] = "demo_shop"
    return redirect(url_for("index"))

@app.route("/logout")
def logout():
    session.pop("user_id", None)
    return redirect(url_for("index"))

@app.route("/add_product", methods=["POST"])
def add_product():
    if "user_id" not in session:
        return redirect(url_for("index"))
    data = load_all_data()
    user = data["users"][session["user_id"]]

    brand = request.form.get("brand", "General").strip()
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "General").strip()
    sell = round2(request.form.get("sell_price", 0))
    buy_raw = request.form.get("buy_price", "").strip()
    buy = round2(buy_raw) if buy_raw else round2(sell * 0.85)
    stock = round2(request.form.get("stock", 0))
    min_lim = round2(request.form.get("min_limit", 5))
    unit = request.form.get("unit", "pkt").strip()
    expiry = request.form.get("expiry", date.today().isoformat()).strip()

    if not name or sell <= 0 or stock < 0:
        flash("Enter valid Name, Selling Price (>0), and Stock.", "error")
        return redirect(url_for("index", tab="shelves"))

    pid = f"P{101 + len(user['products'])}"
    user["products"].append({
        "id": pid, "brand": brand, "name": name, "category": category,
        "buy_price": buy, "sell_price": sell, "stock": stock,
        "min_limit": min_lim, "unit": unit, "expiry": expiry,
        "sold_qty": 0.0, "offer_active": False
    })
    save_all_data(data)
    flash(f"Added {brand} {name} (Rs. {sell}) to your catalog.", "success")
    return redirect(url_for("index", tab="shelves"))

@app.route("/restock/<pid>", methods=["POST"])
def restock(pid):
    if "user_id" not in session:
        return redirect(url_for("index"))
    data = load_all_data()
    user = data["users"][session["user_id"]]
    qty = round2(request.form.get("add_qty", 10))
    for p in user["products"]:
        if p["id"] == pid and qty > 0:
            p["stock"] = round2(p["stock"] + qty)
            flash(f"Restocked +{qty} {p['unit']} for {p['brand']} {p['name']}.", "success")
            break
    save_all_data(data)
    return redirect(url_for("index", tab="shelves"))

@app.route("/toggle_offer/<pid>")
def toggle_offer(pid):
    if "user_id" not in session:
        return redirect(url_for("index"))
    data = load_all_data()
    user = data["users"][session["user_id"]]
    for p in user["products"]:
        if p["id"] == pid:
            if not p.get("offer_active"):
                safe_price = max(round2(p["buy_price"] + 1.0), round2(p["sell_price"] * 0.85))
                p["orig_price"] = p["sell_price"]
                p["sell_price"] = safe_price
                p["offer_active"] = True
                flash(f"Clearance Offer Active: {p['brand']} {p['name']} now Rs. {safe_price}!", "success")
            else:
                p["sell_price"] = p.get("orig_price", p["sell_price"])
                p["offer_active"] = False
                flash(f"Restored regular price for {p['brand']} {p['name']}.", "success")
            break
    save_all_data(data)
    return redirect(url_for("index", tab="promo"))

@app.route("/bill", methods=["POST"])
def create_bill():
    if "user_id" not in session:
        return redirect(url_for("index"))
    data = load_all_data()
    user = data["users"][session["user_id"]]

    pid = request.form.get("prod_id")
    qty = round2(request.form.get("qty", 1))
    cust = request.form.get("customer", "").strip() or "Walk-in Customer"
    mode = request.form.get("pay_mode", "cash")

    target = next((p for p in user["products"] if p["id"] == pid), None)
    if not target or qty <= 0:
        flash("Select a valid product and quantity.", "error")
        return redirect(url_for("index", tab="billing"))
    if qty > target["stock"]:
        flash(f"Only {target['stock']} {target['unit']} available in stock!", "error")
        return redirect(url_for("index", tab="billing"))

    sub = round2(qty * target["sell_price"])
    prof = round2(qty * (target["sell_price"] - target["buy_price"]))
    target["stock"] = round2(target["stock"] - qty)
    target["sold_qty"] = round2(target.get("sold_qty", 0.0) + qty)

    cash = sub if mode == "cash" else (round2(sub / 2.0) if mode == "split" else 0.0)
    upi = round2(sub - cash)

    new_bill = {
        "bill_no": f"INV-{1001 + len(user['bills'])}",
        "timestamp": datetime.now().strftime("%d-%m-%Y %I:%M:%S %p"),
        "customer": cust,
        "items": [{
            "brand": target["brand"], "name": target["name"],
            "qty": qty, "unit": target["unit"],
            "price": target["sell_price"], "subtotal": sub
        }],
        "total": sub, "profit": prof, "cash_paid": cash, "upi_paid": upi
    }
    user["bills"].append(new_bill)
    save_all_data(data)
    flash(f"Bill {new_bill['bill_no']} created (Rs. {sub}) & live stock deducted!", "success")
    return redirect(url_for("index", tab="billing"))

if __name__ == "__main__":
    app.run(debug=True, port=5000)
