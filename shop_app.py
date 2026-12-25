from datetime import datetime, date
import urllib.parse
import streamlit as st
from languages import LANG
from storage_engine import (
    round2, hash_password, get_days_left, load_all_data, save_all_data
)

st.set_page_config(page_title="SmartShop Manager", layout="wide")

if "lang" not in st.session_state:
    st.session_state["lang"] = "en"
if "user_id" not in st.session_state:
    st.session_state["user_id"] = None

c1, c2 = st.columns([4, 2])
with c2:
    lang_choice = st.selectbox(
        "Language / ಭಾಷೆ / भाषा",
        ["en", "kn", "hi"],
        format_func=lambda x: {"en": "English", "kn": "ಕನ್ನಡ", "hi": "हिन्दी"}[x]
    )
    st.session_state["lang"] = lang_choice

t = LANG[st.session_state["lang"]]
with c1:
    st.title(t["title"])
    st.caption(t["subtitle"])

data = load_all_data()

if not st.session_state["user_id"] or st.session_state["user_id"] not in data["users"]:
    st.info("Welcome to your Digital Shop Storefront — Visual Price Catalog, Live Stock Sync, 30-Day Expiry Guard & AI Promo Studio.")
    g1, g2, g3, g4 = st.columns(4)
    g1.success("1. Visual Price Catalog\n\nInstant Brand + Price lookup for helpers.")
    g2.success("2. POS Billing Desk\n\nLoose kg/pkt billing & Cash/UPI split.")
    g3.warning("3. Expiry Return Guard\n\nFlags items <=30 days for distributor return.")
    g4.info("4. AI Promo Studio\n\nProfit-safe offers & WhatsApp ads.")

    if st.button("Enter 1-Click Demo Shop (Chandralekha General Store)", type="primary"):
        st.session_state["user_id"] = "demo_shop"
        st.rerun()

    col_login, col_reg = st.columns(2)
    with col_login:
        st.subheader("Shop Owner Login")
        with st.form("login_form"):
            uid = st.text_input("Unique User ID", placeholder="demo_shop").strip().lower()
            pw = st.text_input("Password", type="password", placeholder="demo123").strip()
            if st.form_submit_button("Open My Private Shop"):
                user = data["users"].get(uid)
                if user and user["password"] == hash_password(pw):
                    st.session_state["user_id"] = uid
                    st.rerun()
                else:
                    st.error("Invalid User ID or Password.")

    with col_reg:
        st.subheader("Create Private Shop Account")
        with st.form("reg_form"):
            s_name = st.text_input("Shop Name", placeholder="Vijayanagara Kirani Store").strip()
            contact = st.text_input("Phone or Gmail", placeholder="9876543210").strip()
            new_uid = st.text_input("Choose Unique User ID", placeholder="vijay_store").strip().lower()
            new_pw = st.text_input("Create Password", type="password").strip()
            if st.form_submit_button("Register Private Workspace"):
                if not s_name or not new_uid or not new_pw:
                    st.error("Please fill all required fields.")
                elif new_uid in data["users"]:
                    st.error("User ID already exists. Choose another ID.")
                else:
                    data["users"][new_uid] = {
                        "shop_name": s_name, "contact": contact,
                        "password": hash_password(new_pw), "products": [], "bills": []
                    }
                    save_all_data(data)
                    st.session_state["user_id"] = new_uid
                    st.rerun()
    st.stop()
user_id = st.session_state["user_id"]
user = data["users"][user_id]

h1, h2 = st.columns([5, 1])
h1.subheader(f"{user['shop_name']} (ID: {user_id})")
if h2.button(t["logout"]):
    st.session_state["user_id"] = None
    st.rerun()

low_count = 0
exp_count = 0
saved_value = 0.0
for p in user["products"]:
    d_left = get_days_left(p["expiry"])
    if p["stock"] <= p["min_limit"]:
        low_count += 1
    if d_left <= 30:
        exp_count += 1
        saved_value = round2(saved_value + (p["stock"] * p["buy_price"]))

total_rev = round2(sum(b["total"] for b in user["bills"]))
total_prof = round2(sum(b["profit"] for b in user["bills"]))
total_cash = round2(sum(b.get("cash_paid", b["total"]) for b in user["bills"]))
total_upi = round2(sum(b.get("upi_paid", 0.0) for b in user["bills"]))

tab1, tab2, tab3, tab4 = st.tabs([t["tab_counter"], t["tab_billing"], t["tab_shelves"], t["tab_promo"]])

with tab1:
    m1, m2, m3, m4 = st.columns(4)
    m1.metric(t["rev"], f"Rs. {total_rev}", f"Cash: {total_cash} | UPI: {total_upi}")
    m2.metric(t["prof"], f"Rs. {total_prof}")
    m3.metric(t["saved"], f"Rs. {saved_value}", f"{exp_count} expiry alerts")
    m4.metric(t["low"], f"{low_count} Items")

    st.divider()
    st.subheader("Visual Price Catalog (Zero-Call Counter Lookup)")
    search_q = st.text_input("Search by Brand or Product Name", placeholder="e.g., Surf Excel, Oil, Dal").strip().lower()
    filtered = [p for p in user["products"] if search_q in f"{p['brand']} {p['name']} {p['category']}".lower()]

    cols = st.columns(3)
    for idx, p in enumerate(filtered):
        d_left = get_days_left(p["expiry"])
        with cols[idx % 3]:
            with st.container(border=True):
                st.markdown(f"**{p['brand']}** — {p['name']}")
                st.markdown(f"### Rs. {p['sell_price']} / {p['unit']}")
                st.write(f"Shelf Stock: **{p['stock']} {p['unit']}**")
                if p["stock"] <= p["min_limit"]:
                    st.error("LOW STOCK — Refill Needed")
                elif d_left <= 30:
                    st.warning(f"EXPIRING IN {d_left} DAYS — Return to Distributor")
                else:
                    st.success(f"Fresh ({d_left} days left)")

with tab2:
    b_col1, b_col2 = st.columns(2)
    with b_col1:
        st.subheader("POS Billing Counter")
        if not user["products"]:
            st.warning("Add products in Stockroom & Shelves first.")
        else:
            with st.form("bill_form"):
                prod_map = {f"{p['brand']} - {p['name']} (Rs. {p['sell_price']} | Stock: {p['stock']} {p['unit']})": p for p in user["products"]}
                choice = st.selectbox("Select Product", list(prod_map.keys()))
                qty = st.number_input("Quantity (Supports loose 0.25, 0.5, 1)", min_value=0.25, value=1.0, step=0.25)
                cust = st.text_input("Customer Name (Optional)", placeholder="Walk-in Customer").strip() or "Walk-in Customer"
                mode = st.selectbox("Payment Mode", ["Full Cash", "Full UPI", "50% Cash + 50% UPI Split"])
                if st.form_submit_button("Generate Bill & Deduct Live Stock", type="primary"):
                    target = prod_map[choice]
                    if qty > target["stock"]:
                        st.error(f"Only {target['stock']} {target['unit']} available in stock!")
                    else:
                        sub = round2(qty * target["sell_price"])
                        prof = round2(qty * (target["sell_price"] - target["buy_price"]))
                        target["stock"] = round2(target["stock"] - qty)
                        target["sold_qty"] = round2(target.get("sold_qty", 0.0) + qty)
                        cash = sub if mode == "Full Cash" else (round2(sub / 2.0) if "Split" in mode else 0.0)
                        upi = round2(sub - cash)
                        user["bills"].append({
                            "bill_no": f"INV-{1001 + len(user['bills'])}",
                            "timestamp": datetime.now().strftime("%d-%m-%Y %I:%M:%S %p"),
                            "customer": cust,
                            "items": [{"brand": target["brand"], "name": target["name"], "qty": qty, "unit": target["unit"], "price": target["sell_price"], "subtotal": sub}],
                            "total": sub, "profit": prof, "cash_paid": cash, "upi_paid": upi
                        })
                        save_all_data(data)
                        st.success(f"Bill generated (Rs. {sub}) & live stock updated!")
                        st.rerun()

    with b_col2:
        st.subheader("White Thermal Receipt")
        if user["bills"]:
            last = user["bills"][-1]
            it = last["items"][0]
            receipt_txt = (
                f"{user['shop_name']}\nHosapete, Karnataka\n"
                f"------------------------------\n"
                f"Bill No : {last['bill_no']}\n"
                f"Time    : {last['timestamp']}\n"
                f"Customer: {last['customer']}\n"
                f"------------------------------\n"
                f"{it['brand']} {it['name']}\n"
                f"{it['qty']} {it['unit']} x Rs.{it['price']} = Rs.{it['subtotal']}\n"
                f"------------------------------\n"
                f"TOTAL   : Rs. {last['total']}\n"
                f"Cash: Rs.{last['cash_paid']} | UPI: Rs.{last['upi_paid']}\n"
                f"Thank You! Visit Again"
            )
            st.code(receipt_txt, language="text")
            wa_msg = urllib.parse.quote(f"Receipt {last['bill_no']} from {user['shop_name']}: Total Rs.{last['total']}")
            st.link_button("Share Receipt on WhatsApp", f"https://wa.me{wa_msg}")

with tab3:
    st.subheader("Add New Product to Shelves")
    with st.form("add_prod_form"):
        f1, f2, f3 = st.columns(3)
        brand = f1.text_input("Brand Name", placeholder="e.g., Tide").strip()
        name = f2.text_input("Product & Size", placeholder="e.g., Jasmine Powder 500g").strip()
        cat = f3.text_input("Category", value="General").strip()
        f4, f5, f6 = st.columns(3)
        sell = f4.number_input("Selling Price (Rs.)", min_value=1.0, value=50.0, step=1.0)
        buy = f5.number_input("Buying Price (Optional)", min_value=0.0, value=0.0, step=1.0)
        stock = f6.number_input("Shelf Stock", min_value=0.0, value=10.0, step=0.5)
        f7, f8 = st.columns(2)
        unit = f7.selectbox("Unit", ["pkt", "kg", "L", "pcs"])
        exp = f8.date_input("Expiry Date", value=date.today())
        if st.form_submit_button("Save to Private Catalog", type="primary"):
            if not brand or not name:
                st.error("Brand and Product Name are required.")
            else:
                actual_buy = round2(buy) if buy > 0 else round2(sell * 0.85)
                user["products"].append({
                    "id": f"P{101 + len(user['products'])}", "brand": brand, "name": name,
                    "category": cat, "buy_price": actual_buy, "sell_price": round2(sell),
                    "stock": round2(stock), "min_limit": 5.0, "unit": unit,
                    "expiry": exp.isoformat(), "sold_qty": 0.0, "offer_active": False
                })
                save_all_data(data)
                st.success(f"Added {brand} {name} to catalog!")
                st.rerun()

    st.divider()
    st.subheader("1-Click Shelf Restock")
    for p in user["products"]:
        r1, r2, r3 = st.columns([4, 1, 1])
        r1.write(f"**{p['brand']} — {p['name']}** | Stock: `{p['stock']} {p['unit']}` | Exp: `{p['expiry']}`")
        add_q = r2.number_input("Qty", min_value=1.0, value=10.0, step=1.0, key=f"q_{p['id']}", label_visibility="collapsed")
        if r3.button("+ Restock", key=f"btn_{p['id']}"):
            p["stock"] = round2(p["stock"] + add_q)
            save_all_data(data)
            st.rerun()

with tab4:
    st.subheader("AI Sales Manager — Profit-Safe Clearance & WhatsApp Group Ads")
    st.caption("Automatically spots items <=30 days from expiry and sets a clearance offer safely above buying cost.")
    pcols = st.columns(3)
    for idx, p in enumerate(user["products"]):
        d_left = get_days_left(p["expiry"])
        with pcols[idx % 3]:
            with st.container(border=True):
                if d_left <= 30:
                    st.warning(f"Priority Clearance ({d_left} days left)")
                else:
                    st.info("Active Catalog Item")
                st.markdown(f"**{p['brand']} {p['name']}**")
                st.write(f"Current Price: **Rs. {p['sell_price']}** | Sold: {p['sold_qty']} {p['unit']}")
                btn_txt = "Remove Offer" if p.get("offer_active") else "Activate Profit-Safe Offer"
                if st.button(btn_txt, key=f"off_{p['id']}"):
                    if not p.get("offer_active"):
                        safe_p = max(round2(p["buy_price"] + 1.0), round2(p["sell_price"] * 0.85))
                        p["orig_price"] = p["sell_price"]
                        p["sell_price"] = safe_p
                        p["offer_active"] = True
                    else:
                        p["sell_price"] = p.get("orig_price", p["sell_price"])
                        p["offer_active"] = False
                    save_all_data(data)
                    st.rerun()
                ad_msg = urllib.parse.quote(f"Special Offer at {user['shop_name']}! {p['brand']} {p['name']} now at Rs.{p['sell_price']} only!")
                st.link_button("Post Ad to WhatsApp Group", f"https://wa.me{ad_msg}")
