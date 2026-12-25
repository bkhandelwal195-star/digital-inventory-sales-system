import json
import re
import urllib.parse
from datetime import date, datetime, timedelta
import streamlit as st
from languages import LANG
from storage_engine import (
    encode_photo_bytes,
    get_days_left,
    hash_password,
    load_all_data,
    next_product_id,
    round2,
    save_all_data,
)

st.set_page_config(page_title="SmartShop Manager", page_icon="🏪", layout="wide")

st.session_state.setdefault("lang", "en")
st.session_state.setdefault("user_id", None)
st.session_state.setdefault("cart", [])
st.session_state.setdefault("helper_lock", False)
st.session_state.setdefault("pending_cmd", None)


def safe_float(val, default=0.0):
    try:
        num = float(val)
        return num if num == num else default
    except Exception:
        return default


def safe_date(val, fallback=None):
    if fallback is None:
        fallback = date.today() + timedelta(days=90)
    try:
        return date.fromisoformat(str(val))
    except Exception:
        return fallback


def parse_rush_command(text, products):
    cleaned = (text or "").strip()
    if not cleaned or not products:
        return None
    lower = cleaned.lower()
    action = "sell" if re.search(r"\b(sell|bill|deduct|out)\b", lower) else "add"

    qty_match = re.search(r"(\d+(?:\.\d+)?)\s*(pcs|pc|pkt|pkts|kg|l|ltr|gm|g)?", lower)
    qty = safe_float(qty_match.group(1), 1.0) if qty_match else 1.0
    unit_hint = (qty_match.group(2) if qty_match and qty_match.group(2) else "").lower()
    if unit_hint in ("pc", "pcs"):
        unit = "pcs"
    elif unit_hint in ("pkt", "pkts"):
        unit = "pkt"
    elif unit_hint in ("kg", "gm", "g"):
        unit = "kg"
    elif unit_hint in ("l", "ltr"):
        unit = "L"
    else:
        unit = None

    qty_str = str(int(qty)) if qty.is_integer() else str(qty)
    stop_words = {"add", "sell", "to", "of", "pcs", "pkt", "kg", "l", "bill", qty_str}
    tokens = [tok for tok in re.findall(r"[a-z0-9]+", lower) if tok not in stop_words]

    best_prod = None
    best_score = 0
    for p in products:
        full_name = f"{p.get('brand', '')} {p.get('name', '')}".lower()
        score = sum(1 for tok in tokens if tok in full_name)
        if score > best_score:
            best_score = score
            best_prod = p

    if not best_prod:
        return None

    return {
        "action": action,
        "qty": round2(max(0.25, qty)),
        "unit": unit or p_unit_safe(best_prod),
        "matched_id": best_prod.get("id"),
        "raw": cleaned,
    }


def p_unit_safe(prod):
    u = str(prod.get("unit", "pkt")).strip()
    return u if u in ("pcs", "pkt", "kg", "L") else "pkt"


def filter_bills_by_range(bills, period):
    today = date.today()
    if period == "All Time":
        return bills
    cutoff = today if period == "Today" else (today - timedelta(days=7))
    out = []
    for b in bills:
        d_str = b.get("date_iso")
        if d_str:
            try:
                if date.fromisoformat(str(d_str)) >= cutoff:
                    out.append(b)
                continue
            except Exception:
                pass
        if period != "Today":
            out.append(b)
    return out


def render_photo_badge(photo_data, label="Item"):
    if isinstance(photo_data, str) and photo_data.startswith("data:image/"):
        try:
            st.image(photo_data, width=96, caption=label)
            return
        except Exception:
            pass
    st.caption(f"📦 {label}")


h_left, h_right = st.columns([4, 2])
with h_right:
    lang_keys = ["en", "kn", "hi"]
    cur_lang = st.session_state["lang"] if st.session_state["lang"] in LANG else "en"
    lang_choice = st.selectbox(
        "Language / ಭಾಷೆ / भाषा",
        lang_keys,
        index=lang_keys.index(cur_lang),
        format_func=lambda x: {"en": "English", "kn": "ಕನ್ನಡ", "hi": "हिन्दी"}[x],
    )
    st.session_state["lang"] = lang_choice

t = LANG.get(st.session_state["lang"], LANG["en"])
with h_left:
    st.title(f"🏪 {t.get('title', 'SmartShop Manager')}")
    st.caption(t.get("subtitle", "Inventory & POS"))

try:
    data = load_all_data()
except Exception:
    data = {"users": {}}

if not isinstance(data, dict) or not isinstance(data.get("users"), dict):
    data = {"users": {}}

with st.sidebar:
    st.header("💾 Data Safety")
    backup_json = json.dumps(data, indent=2, ensure_ascii=False)
    st.download_button(
        "⬇️ Backup Shop JSON",
        data=backup_json,
        file_name="shop_records_backup.json",
        mime="application/json",
        use_container_width=True,
    )
    restore_file = st.file_uploader("Restore Backup (.json)", type=["json"])
    if restore_file is not None and st.button("Apply Restore", use_container_width=True):
        try:
            restored = json.loads(restore_file.getvalue().decode("utf-8"))
            if isinstance(restored, dict) and isinstance(restored.get("users"), dict):
                save_all_data(restored)
                st.session_state["cart"] = []
                st.session_state["pending_cmd"] = None
                st.success("Backup restored!")
                st.rerun()
            else:
                st.error("Invalid backup file structure.")
        except Exception as e:
            st.error(f"Could not restore backup: {e}")

if not st.session_state["user_id"] or st.session_state["user_id"] not in data["users"]:
    st.info("Enter your shop workspace — isolated multi-shop accounts, visual catalog, POS billing, and safe promos.")
    g1, g2, g3, g4 = st.columns(4)
    g1.success("**1. Visual Catalog**\n\nPhoto + Brand + Price lookup.")
    g2.success("**2. Multi-Item POS**\n\nCart, Cash/UPI split, expiry guard.")
    g3.warning("**3. Expiry Guard**\n\nFlags ≤30 days & expired stock.")
    g4.info("**4. Promo Studio**\n\nProfit-safe ads & copyable text.")

    if st.button("🚀 Enter 1-Click Demo Shop (Chandralekha General Store)", type="primary", use_container_width=True):
        st.session_state["user_id"] = "demo_shop"
        st.session_state["cart"] = []
        st.session_state["pending_cmd"] = None
        st.rerun()

    st.divider()
    col_l, col_r = st.columns(2)
    with col_l:
        st.subheader("🔐 Shop Owner Login")
        with st.form("login_form"):
            uid = st.text_input("Unique User ID", placeholder="demo_shop").strip().lower()
            pw = st.text_input("Password", type="password", placeholder="demo123").strip()
            if st.form_submit_button("Open My Private Shop", use_container_width=True):
                user = data["users"].get(uid)
                if user and user.get("password") == hash_password(pw):
                    st.session_state["user_id"] = uid
                    st.session_state["cart"] = []
                    st.session_state["pending_cmd"] = None
                    st.rerun()
                else:
                    st.error("Invalid User ID or Password.")
    with col_r:
        st.subheader("📝 Create Private Shop Account")
        with st.form("reg_form"):
            s_name = st.text_input("Shop Name", placeholder="Vijayanagara Kirani Store").strip()
            contact = st.text_input("Phone or Gmail", placeholder="9876543210").strip()
            new_uid = st.text_input("Choose Unique User ID", placeholder="vijay_store").strip().lower()
            new_pw = st.text_input("Create Password", type="password").strip()
            if st.form_submit_button("Register Private Workspace", use_container_width=True):
                if not s_name or not new_uid or not new_pw:
                    st.error("Please fill all required fields.")
                elif new_uid in data["users"]:
                    st.error("User ID already exists.")
                else:
                    data["users"][new_uid] = {
                        "shop_name": s_name,
                        "contact": contact,
                        "password": hash_password(new_pw),
                        "products": [],
                        "bills": [],
                    }
                    save_all_data(data)
                    st.session_state["user_id"] = new_uid
                    st.session_state["cart"] = []
                    st.session_state["pending_cmd"] = None
                    st.rerun()
    st.stop()

user_id = st.session_state["user_id"]
user = data["users"][user_id]
products = user.setdefault("products", [])
bills = user.setdefault("bills", [])

# Ensure unique product IDs on load
seen_ids = set()
for p in products:
    pid = str(p.get("id", "")).strip()
    if not pid or pid in seen_ids:
        pid = next_product_id(products)
        p["id"] = pid
    seen_ids.add(pid)
    p["stock"] = round2(max(0.0, safe_float(p.get("stock", 0.0))))
    p["buy_price"] = round2(max(0.0, safe_float(p.get("buy_price", 0.0))))
    p["sell_price"] = round2(max(1.0, safe_float(p.get("sell_price", 1.0))))
    p["min_limit"] = round2(max(0.0, safe_float(p.get("min_limit", 5.0))))
    p["unit"] = p_unit_safe(p)

top_a, top_b, top_c = st.columns([4, 1.2, 1])
top_a.subheader(f"🏷️ {user.get('shop_name', user_id)} (`{user_id}`)")
st.session_state["helper_lock"] = top_b.toggle("Helper Mode (Hide Cost)", value=bool(st.session_state["helper_lock"]))
if top_c.button(t.get("logout", "Logout"), use_container_width=True):
    st.session_state["user_id"] = None
    st.session_state["cart"] = []
    st.session_state["pending_cmd"] = None
    st.rerun()

tab1, tab2, tab3, tab4 = st.tabs([
    t.get("tab_counter", "Counter"),
    t.get("tab_billing", "Billing"),
    t.get("tab_shelves", "Stockroom"),
    t.get("tab_promo", "Promo Studio"),
])

# TAB 1: Catalog & Summary
with tab1:
    period = st.radio("Summary Period", ["Today", "Last 7 Days", "All Time"], index=2, horizontal=True)
    scoped_bills = filter_bills_by_range(bills, period)

    low_count = sum(1 for p in products if p["stock"] <= p["min_limit"])
    exp_count = sum(1 for p in products if get_days_left(p.get("expiry", "")) <= 30)
    stock_cost = round2(sum(p["stock"] * p["buy_price"] for p in products))

    rev = round2(sum(safe_float(b.get("total", 0.0)) for b in scoped_bills))
    prof = round2(sum(safe_float(b.get("profit", 0.0)) for b in scoped_bills))
    cash_sum = round2(sum(safe_float(b.get("cash_paid", b.get("total", 0.0))) for b in scoped_bills))
    upi_sum = round2(sum(safe_float(b.get("upi_paid", 0.0)) for b in scoped_bills))

    m1, m2, m3, m4 = st.columns(4)
    m1.metric(t.get("rev", "Revenue"), f"Rs. {rev}", f"Cash: {cash_sum} | UPI: {upi_sum}")
    m2.metric(t.get("prof", "Profit"), "Hidden (Helper Mode)" if st.session_state["helper_lock"] else f"Rs. {prof}")
    m3.metric(t.get("saved", "Stock Value"), "Hidden" if st.session_state["helper_lock"] else f"Rs. {stock_cost}", f"{exp_count} expiry alerts")
    m4.metric(t.get("low", "Low Stock"), f"{low_count} Items")

    st.divider()
    search_q = st.text_input("Search Visual Price Catalog", placeholder="Brand, product, or category...").strip().lower()
    filtered = [
        p for p in products
        if search_q in f"{p.get('brand','')} {p.get('name','')} {p.get('category','')}".lower()
    ]

    if not filtered:
        st.info("No matching items in catalog.")
    else:
        cols = st.columns(3)
        for idx, p in enumerate(filtered):
            d_left = get_days_left(p.get("expiry", ""))
            with cols[idx % 3]:
                with st.container(border=True):
                    render_photo_badge(p.get("photo"), f"{p.get('brand','')} {p.get('name','')}")
                    st.markdown(f"**{p.get('brand','')}** — {p.get('name','')}")
                    st.markdown(f"### Rs. {p['sell_price']} / {p['unit']}")
                    st.write(f"Stock: **{p['stock']} {p['unit']}**")
                    if d_left < 0:
                        st.error(f"EXPIRED {abs(d_left)}d ago — Do Not Sell")
                    elif p["stock"] <= p["min_limit"]:
                        st.error("LOW STOCK — Refill Needed")
                    elif d_left <= 30:
                        st.warning(f"Expiring in {d_left}d — Return Guard")
                    else:
                        st.success(f"Fresh ({d_left}d left)")

# TAB 2: Multi-Item POS Billing
with tab2:
    b_left, b_right = st.columns([1.2, 1])

    with b_left:
        st.subheader("🧾 Multi-Item POS Cart")
        if bills and st.button("🔁 Repeat Last Bill Items into Cart"):
            last_items = bills[-1].get("items", [])
            prod_ids = {p["id"] for p in products}
            st.session_state["cart"] = [
                {
                    "id": it.get("id", ""),
                    "brand": it.get("brand", "Item"),
                    "name": it.get("name", ""),
                    "qty": round2(max(0.25, safe_float(it.get("qty", 1.0)))),
                    "unit": p_unit_safe(it),
                    "price": round2(max(1.0, safe_float(it.get("price", 1.0)))),
                    "buy_price": round2(max(0.0, safe_float(it.get("buy_price", 0.0)))),
                }
                for it in last_items
                if it.get("id") in prod_ids
            ]
            st.rerun()

        if not products:
            st.warning("Add products in Stockroom & Shelves first.")
        else:
            prod_map = {
                f"[{p['id']}] {p.get('brand','')} - {p.get('name','')} (Rs.{p['sell_price']} | {p['stock']} {p['unit']})": p
                for p in products
            }
            chosen_label = st.selectbox("Select Product", list(prod_map.keys()))
            chosen = prod_map[chosen_label]
            step_val = 0.25 if chosen["unit"] in ("kg", "L") else 1.0
            qty = st.number_input("Quantity", min_value=step_val, value=step_val, step=step_val)
            d_left = get_days_left(chosen.get("expiry", ""))

            if d_left < 0:
                st.error("This product is EXPIRED. Remove/return it before billing.")
            elif st.button("➕ Add to Bill Cart", use_container_width=True):
                if chosen["stock"] <= 0:
                    st.error("Out of stock.")
                elif qty > chosen["stock"]:
                    st.error(f"Only {chosen['stock']} {chosen['unit']} available.")
                else:
                    st.session_state["cart"].append({
                        "id": chosen["id"],
                        "brand": chosen.get("brand", ""),
                        "name": chosen.get("name", ""),
                        "qty": round2(qty),
                        "unit": chosen["unit"],
                        "price": chosen["sell_price"],
                        "buy_price": chosen["buy_price"],
                    })
                    st.rerun()

        cart = st.session_state["cart"]
        cart_total = round2(sum(safe_float(item["qty"]) * safe_float(item["price"]) for item in cart))
        if cart:
            for i, item in enumerate(cart):
                c_a, c_b = st.columns([5, 1])
                sub_i = round2(item["qty"] * item["price"])
                c_a.write(f"• {item['brand']} {item['name']} — {item['qty']} {item['unit']} × Rs.{item['price']} = **Rs.{sub_i}**")
                if c_b.button("✕", key=f"rm_{i}"):
                    cart.pop(i)
                    st.rerun()

            st.markdown(f"**Cart Total: Rs. {cart_total}**")
            cust_name = st.text_input("Customer Name", placeholder="Walk-in Customer").strip() or "Walk-in Customer"
            cust_phone = st.text_input("Customer WhatsApp (10 digits, optional)", placeholder="Leave blank if not needed").strip()
            cash_paid = st.number_input(
                "Cash Paid (Rs.)",
                min_value=0.0,
                max_value=float(cart_total),
                value=float(cart_total),
                step=5.0,
            )
            upi_paid = round2(max(0.0, cart_total - cash_paid))
            st.caption(f"Auto-calculated UPI: Rs. {upi_paid}")

            if st.button("✅ Complete Bill & Deduct Stock", type="primary", use_container_width=True):
                prod_by_id = {p["id"]: p for p in products}
                needed = {}
                for it in cart:
                    needed[it["id"]] = round2(needed.get(it["id"], 0.0) + it["qty"])

                stock_ok = True
                for pid, req_q in needed.items():
                    p = prod_by_id.get(pid)
                    if not p or req_q > p["stock"]:
                        st.error(f"Insufficient stock for {p.get('name', pid) if p else pid}.")
                        stock_ok = False
                        break

                if stock_ok:
                    bill_items = []
                    total_profit = 0.0
                    for it in cart:
                        p = prod_by_id[it["id"]]
                        sub = round2(it["qty"] * p["sell_price"])
                        prof = round2(it["qty"] * (p["sell_price"] - p["buy_price"]))
                        p["stock"] = round2(max(0.0, p["stock"] - it["qty"]))
                        p["sold_qty"] = round2(safe_float(p.get("sold_qty", 0.0)) + it["qty"])
                        total_profit = round2(total_profit + prof)
                        bill_items.append({
                            "id": p["id"],
                            "brand": p.get("brand", ""),
                            "name": p.get("name", ""),
                            "qty": it["qty"],
                            "unit": p["unit"],
                            "price": p["sell_price"],
                            "buy_price": p["buy_price"],
                            "subtotal": sub,
                        })

                    bills.append({
                        "bill_no": f"INV-{1001 + len(bills)}",
                        "timestamp": datetime.now().strftime("%d-%m-%Y %I:%M %p"),
                        "date_iso": date.today().isoformat(),
                        "customer": cust_name,
                        "phone": re.sub(r"\D", "", cust_phone),
                        "items": bill_items,
                        "total": cart_total,
                        "profit": total_profit,
                        "cash_paid": round2(cash_paid),
                        "upi_paid": upi_paid,
                    })
                    save_all_data(data)
                    st.session_state["cart"] = []
                    st.success("Bill saved & stock updated!")
                    st.rerun()

    with b_right:
        st.subheader("🖨️ Customer Receipt")
        if bills:
            last = bills[-1]
            lines = [
                user.get("shop_name", "Shop"),
                "Hosapete, Karnataka",
                "------------------------------",
                f"Bill No : {last.get('bill_no', 'INV')}",
                f"Time    : {last.get('timestamp', '')}",
                f"Customer: {last.get('customer', 'Walk-in Customer')}",
                "------------------------------",
            ]
            for it in last.get("items", []):
                lines.append(f"{it.get('brand','')} {it.get('name','')} ({it.get('qty',0)} {it.get('unit','')}) = Rs.{it.get('subtotal',0)}")
            lines.extend([
                "------------------------------",
                f"TOTAL   : Rs. {last.get('total', 0)}",
                f"Cash: Rs.{last.get('cash_paid', 0)} | UPI: Rs.{last.get('upi_paid', 0)}",
                "Thank You! Visit Again",
            ])
            receipt_txt = "\n".join(lines)
            st.code(receipt_txt, language="text")
            st.download_button(
                "⬇️ Download Receipt (.txt)",
                data=receipt_txt,
                file_name=f"{last.get('bill_no', 'receipt')}.txt",
                mime="text/plain",
                use_container_width=True,
            )

            digits = re.sub(r"\D", "", str(last.get("phone", "")))
            if len(digits) == 10:
                wa_url = f"https://wa.me/91{digits}?text={urllib.parse.quote(receipt_txt)}"
                st.caption(f"Customer WhatsApp link for +91 {digits} (copy if embedded preview blocks tabs):")
                st.code(wa_url, language="text")

            if st.button("↩️ Void Last Bill & Restore Stock", use_container_width=True):
                prod_by_id = {p["id"]: p for p in products}
                for it in last.get("items", []):
                    p = prod_by_id.get(it.get("id"))
                    if p:
                        q_val = safe_float(it.get("qty", 0.0))
                        p["stock"] = round2(p["stock"] + q_val)
                        p["sold_qty"] = round2(max(0.0, safe_float(p.get("sold_qty", 0.0)) - q_val))
                bills.pop()
                save_all_data(data)
                st.rerun()
        else:
            st.info("No bills generated yet.")

# TAB 3: Stockroom, Rush Command & Snap-to-Add
with tab3:
    st.subheader("⚡ Rush-Hour Command (Voice Typing / Text)")
    cmd_text = st.text_input("Example: add 100 pcs to Rin soap bar 100gm", placeholder="Use Gboard mic or Win+H voice typing...")
    if st.button("Parse Command"):
        parsed = parse_rush_command(cmd_text, products)
        if parsed:
            st.session_state["pending_cmd"] = parsed
        else:
            st.warning("Could not match an existing product. Use the Add Product form below.")

    pending = st.session_state.get("pending_cmd")
    if pending:
        mp = next((p for p in products if p["id"] == pending.get("matched_id")), None)
        if mp:
            st.info(f"Preview: **{pending['action'].upper()}** `{pending['qty']} {pending['unit']}` → **{mp['brand']} {mp['name']}**")
            c_ok, c_no = st.columns(2)
            if c_ok.button("✅ Confirm Command", type="primary"):
                if pending["action"] == "add":
                    mp["stock"] = round2(mp["stock"] + pending["qty"])
                    save_all_data(data)
                    st.session_state["pending_cmd"] = None
                    st.rerun()
                else:
                    if pending["qty"] > mp["stock"]:
                        st.error("Not enough stock to deduct.")
                    else:
                        mp["stock"] = round2(mp["stock"] - pending["qty"])
                        mp["sold_qty"] = round2(safe_float(mp.get("sold_qty", 0.0)) + pending["qty"])
                        save_all_data(data)
                        st.session_state["pending_cmd"] = None
                        st.rerun()
            if c_no.button("Cancel"):
                st.session_state["pending_cmd"] = None
                st.rerun()
        else:
            st.session_state["pending_cmd"] = None

    st.divider()
    st.subheader("📸 Snap / Upload Product Photo & Save (With Manual Correction)")
    p_cam, p_up = st.columns(2)
    cam_img = p_cam.camera_input("Take Photo")
    up_img = p_up.file_uploader("Or Choose from Gallery", type=["jpg", "jpeg", "png"])
    chosen_bytes = cam_img.getvalue() if cam_img else (up_img.getvalue() if up_img else None)
    photo_uri = encode_photo_bytes(chosen_bytes) if chosen_bytes else None
    if chosen_bytes and not photo_uri:
        st.warning("Image is larger than 350 KB — saved without photo to keep app fast.")

    with st.form("add_prod_form"):
        f1, f2, f3 = st.columns(3)
        brand = f1.text_input("Brand Name", placeholder="e.g., Rin").strip()
        name = f2.text_input("Product & Size", placeholder="e.g., Soap Bar 100gm").strip()
        cat = f3.text_input("Category", value="General").strip()

        f4, f5, f6 = st.columns(3)
        sell = f4.number_input("Selling Price (Rs.)", min_value=1.0, value=20.0, step=1.0)
        buy = f5.number_input("Buying Price (Rs.)", min_value=0.0, value=0.0, step=1.0)
        stock = f6.number_input("Opening Stock", min_value=0.0, value=10.0, step=1.0)

        f7, f8 = st.columns(2)
        unit = f7.selectbox("Unit", ["pcs", "pkt", "kg", "L"])
        exp = f8.date_input("Expiry Date", value=date.today() + timedelta(days=90))

        if st.form_submit_button("💾 Save Product", type="primary"):
            if not brand or not name:
                st.error("Brand and Product Name are required.")
            else:
                actual_buy = round2(buy) if buy > 0 else round2(sell * 0.85)
                products.append({
                    "id": next_product_id(products),
                    "brand": brand,
                    "name": name,
                    "category": cat or "General",
                    "buy_price": actual_buy,
                    "sell_price": round2(sell),
                    "stock": round2(stock),
                    "min_limit": 5.0,
                    "unit": unit,
                    "expiry": exp.isoformat(),
                    "sold_qty": 0.0,
                    "offer_active": False,
                    "photo": photo_uri,
                })
                save_all_data(data)
                st.success(f"Saved {brand} {name}!")
                st.rerun()

    st.divider()
    st.subheader("📦 Manage Shelves (Restock, Edit & Delete)")
    for i, p in enumerate(list(products)):
        pid = p["id"]
        with st.expander(f"[{pid}] {p.get('brand','')} — {p.get('name','')} | Stock: {p['stock']} {p['unit']} | Rs.{p['sell_price']}"):
            e1, e2, e3 = st.columns(3)
            new_sell = e1.number_input("Sell Price", min_value=1.0, value=float(p["sell_price"]), step=1.0, key=f"sp_{pid}_{i}")
            new_stock = e2.number_input("Stock", min_value=0.0, value=float(p["stock"]), step=0.5, key=f"st_{pid}_{i}")
            new_exp = e3.date_input("Expiry", value=safe_date(p.get("expiry")), key=f"ex_{pid}_{i}")
            b1, b2 = st.columns(2)
            if b1.button("Save Changes", key=f"sv_{pid}_{i}"):
                p["sell_price"] = round2(new_sell)
                p["stock"] = round2(new_stock)
                p["expiry"] = new_exp.isoformat()
                save_all_data(data)
                st.rerun()
            if b2.button("Delete Item", key=f"dl_{pid}_{i}"):
                products.remove(p)
                save_all_data(data)
                st.rerun()

    low_items = [
        f"- {p.get('brand','')} {p.get('name','')} (Need +{round2(max(0.0, p['min_limit']*2 - p['stock']))} {p['unit']})"
        for p in products
        if p["stock"] <= p["min_limit"]
    ]
    if low_items:
        st.subheader("📋 Distributor Reorder List")
        st.code("\n".join(low_items), language="text")

# TAB 4: Promo Studio
with tab4:
    st.subheader("📢 Profit-Safe Clearance & WhatsApp Group Ads")
    st.caption("Never sells below cost (offer_price >= buy_price + 1). Separate from individual customer receipts.")
    pcols = st.columns(3)
    for idx, p in enumerate(products):
        pid = p["id"]
        d_left = get_days_left(p.get("expiry", ""))
        with pcols[idx % 3]:
            with st.container(border=True):
                render_photo_badge(p.get("photo"), p.get("brand", "Item"))
                st.markdown(f"**{p.get('brand','')} {p.get('name','')}**")
                st.write(f"Price: **Rs. {p['sell_price']}** | Expiry: {d_left}d")
                offer_label = "Remove Offer" if p.get("offer_active") else "Activate Profit-Safe Offer"
                if st.button(offer_label, key=f"off_{pid}_{idx}", use_container_width=True):
                    if not p.get("offer_active"):
                        safe_p = max(round2(p["buy_price"] + 1.0), round2(p["sell_price"] * 0.85))
                        p["orig_price"] = p["sell_price"]
                        p["sell_price"] = safe_p
                        p["offer_active"] = True
                    else:
                        p["sell_price"] = round2(max(1.0, safe_float(p.get("orig_price", p["sell_price"]))))
                        p["offer_active"] = False
                    save_all_data(data)
                    st.rerun()

                ad_txt = (
                    f"{user.get('shop_name', 'Shop')} Special!\n"
                    f"{p.get('brand','')} {p.get('name','')} at Rs. {p['sell_price']} only.\n"
                    f"Limited stock — visit us today!"
                )
                st.code(ad_txt, language="text")
                st.download_button(
                    "⬇️ Download Ad",
                    data=ad_txt,
                    file_name=f"{pid}_ad.txt",
                    mime="text/plain",
                    key=f"dl_ad_{pid}_{idx}",
                    use_container_width=True,
                )

with st.expander("❓ Quick Help Guide (Pure Python — Viva Note: AI Video Walkthrough is in Future Scope)"):
    st.write("1. **Catalog:** Filter by Today/7 Days/All Time; toggle Helper Mode to hide buy price & profit.")
    st.write("2. **POS:** Add multiple items to cart, enter Cash Paid (UPI auto-calculates), add 10-digit WhatsApp for receipt link, or Void Last Bill.")
    st.write("3. **Stockroom:** Use voice typing in Rush-Hour Command (always confirm preview), snap/upload photos, edit/delete items, copy distributor list.")
    st.write("4. **Backup:** Download JSON before Streamlit Cloud sleeps so your demo data is safe.")
