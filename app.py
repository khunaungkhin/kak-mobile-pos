"""
=============================================================================
MOBILE PHONE RETAIL SHOP - POS & INVENTORY MANAGEMENT SYSTEM
Built with Streamlit & SQLite
=============================================================================
Run with: streamlit run app.py
"""

import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
import os

# -----------------------------------------------------------------------------
# DATABASE INITIALIZATION & RECOVERY
# -----------------------------------------------------------------------------
DB_FILE = "phone_shop.db"

# 8 Mandatory Accessory Categories
ACCESSORY_CATEGORIES = [
    "Screen Glass",
    "Cover",
    "Cooling Fan",
    "BT Earphones",
    "Hand Fan",
    "BT Speaker",
    "Phone Stand",
    "Power Bank"
]

def get_db_connection():
    """Create a database connection with row factory enabled."""
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize database tables with try-except safety blocks."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # 1. Settings Table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS settings (
                id INTEGER PRIMARY KEY,
                initial_capital REAL DEFAULT 100000.0,
                monthly_rent REAL DEFAULT 15000.0,
                cash_on_hand REAL DEFAULT 100000.0,
                currency TEXT DEFAULT 'MMK'
            )
        ''')

        # 2. Phones Inventory Table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS phones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                brand TEXT NOT NULL,
                model TEXT NOT NULL,
                imei TEXT UNIQUE,
                buy_price REAL NOT NULL,
                expected_sell_price REAL,
                status TEXT NOT NULL, -- 'In Stock', 'Incoming (Paid)', 'Incoming (COD)', 'Direct Flip', 'Sold'
                inbound_payment TEXT, -- 'Advanced Transfer', 'Pay on Delivery', 'N/A'
                supplier TEXT,
                tracking_number TEXT,
                eta_days INTEGER DEFAULT 3,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                arrived_at TEXT
            )
        ''')

        # 3. Accessories / Gifts Inventory Table (8 specific categories)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS accessories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT UNIQUE NOT NULL,
                wholesale_cost REAL NOT NULL,
                stock_qty INTEGER NOT NULL DEFAULT 0,
                low_stock_threshold INTEGER DEFAULT 5
            )
        ''')

        # 4. Sales Ledger Table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_type TEXT NOT NULL, -- 'Retail Phone (Gifts)', 'Wholesale Phone', 'Accessory Only'
                item_description TEXT NOT NULL,
                phone_id INTEGER,
                buy_price REAL DEFAULT 0.0,
                sell_price REAL NOT NULL,
                gifts_cost REAL DEFAULT 0.0,
                gifts_details TEXT, -- JSON/string summary of gifts given
                gross_profit REAL NOT NULL,
                payment_method TEXT NOT NULL, -- 'Cash/Transfer', 'Flash Express COD'
                cod_status TEXT DEFAULT 'N/A', -- 'Pending Payout', 'Settled', 'N/A'
                cod_payout_date TEXT,
                customer_name TEXT,
                customer_phone TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Ensure default settings row exists
        cursor.execute("SELECT COUNT(*) FROM settings")
        if cursor.fetchone()[0] == 0:
            cursor.execute('''
                INSERT INTO settings (id, initial_capital, monthly_rent, cash_on_hand, currency)
                VALUES (1, 100000.0, 15000.0, 100000.0, 'MMK')
            ''')

        # Ensure default 8 accessory categories exist
        default_accessories = [
            ("Screen Glass", 30.0, 50),
            ("Cover", 150.0, 40),
            ("Cooling Fan", 80.0, 25),
            ("BT Earphones", 80.0, 30),
            ("Hand Fan", 20.0, 45),
            ("BT Speaker", 180.0, 15),
            ("Phone Stand", 40.0, 35),
            ("Power Bank", 350.0, 12)
        ]
        for cat, cost, qty in default_accessories:
            cursor.execute('''
                INSERT OR IGNORE INTO accessories (category, wholesale_cost, stock_qty)
                VALUES (?, ?, ?)
            ''', (cat, cost, qty))

        # Seed sample phones if empty
        cursor.execute("SELECT COUNT(*) FROM phones")
        if cursor.fetchone()[0] == 0:
            sample_phones = [
                ("Apple", "iPhone 15 Pro (256GB Natural)", "IMEI-984210", 15500.0, 17500.0, "In Stock", "Advanced Transfer", "Yangon Distributor", "FX-88219", 0),
                ("Samsung", "Galaxy S24 Ultra (512GB Titanium)", "IMEI-771204", 18000.0, 20500.0, "In Stock", "Advanced Transfer", "BKK Mobile Import", "FX-88220", 0),
                ("Xiaomi", "Redmi Note 13 Pro (8/256)", "IMEI-663190", 4200.0, 5000.0, "In Stock", "Advanced Transfer", "Mandalay Hub", "FX-88221", 0),
                ("Apple", "iPhone 13 (128GB Midnight)", "IMEI-551982", 8500.0, 9800.0, "Incoming (Paid)", "Advanced Transfer", "Yangon Distributor", "FX-99012", 3),
                ("Vivo", "V30 5G (12/256)", "IMEI-442199", 5800.0, 6800.0, "Incoming (COD)", "Pay on Delivery", "China Direct Express", "FX-99044", 4),
            ]
            for brand, model, imei, buy, exp, status, pay_mode, sup, trk, eta in sample_phones:
                cursor.execute('''
                    INSERT INTO phones (brand, model, imei, buy_price, expected_sell_price, status, inbound_payment, supplier, tracking_number, eta_days)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (brand, model, imei, buy, exp, status, pay_mode, sup, trk, eta))

        conn.commit()
        conn.close()
    except Exception as e:
        st.error(f"Database Initialization Error: {e}")

# -----------------------------------------------------------------------------
# HELPER FUNCTIONS FOR FINANCIALS & DATA
# -----------------------------------------------------------------------------
def get_settings():
    try:
        conn = get_db_connection()
        row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
        conn.close()
        return dict(row) if row else {"initial_capital": 100000.0, "monthly_rent": 15000.0, "cash_on_hand": 100000.0, "currency": "MMK"}
    except Exception:
        return {"initial_capital": 100000.0, "monthly_rent": 15000.0, "cash_on_hand": 100000.0, "currency": "MMK"}

def update_settings(initial_capital, monthly_rent):
    try:
        conn = get_db_connection()
        conn.execute("UPDATE settings SET initial_capital = ?, monthly_rent = ? WHERE id = 1", (initial_capital, monthly_rent))
        conn.commit()
        conn.close()
    except Exception as e:
        st.error(f"Error updating settings: {e}")

def get_financial_summary():
    """Calculate all key financial metrics accurately."""
    try:
        conn = get_db_connection()
        settings = get_settings()
        
        # 1. Total Gross Profit
        sales_profit_row = conn.execute("SELECT SUM(gross_profit) as total_profit FROM sales").fetchone()
        total_gross_profit = sales_profit_row["total_profit"] if sales_profit_row and sales_profit_row["total_profit"] else 0.0
        
        # 2. Total Net Profit (Gross Profit - Monthly Shop Rent)
        monthly_rent = settings.get("monthly_rent", 15000.0)
        total_net_profit = total_gross_profit - monthly_rent
        
        # 3. Pending COD Money (Flash Express sales with 'Pending Payout')
        cod_row = conn.execute("SELECT SUM(sell_price) as pending_cod FROM sales WHERE payment_method = 'Flash Express COD' AND cod_status = 'Pending Payout'").fetchone()
        pending_cod = cod_row["pending_cod"] if cod_row and cod_row["pending_cod"] else 0.0
        
        # 4. Total Stock Value
        # Phones currently in stock
        phone_stock_row = conn.execute("SELECT SUM(buy_price) as phone_val FROM phones WHERE status = 'In Stock'").fetchone()
        phone_stock_value = phone_stock_row["phone_val"] if phone_stock_row and phone_stock_row["phone_val"] else 0.0
        
        # Accessories stock value
        acc_stock_row = conn.execute("SELECT SUM(wholesale_cost * stock_qty) as acc_val FROM accessories").fetchone()
        acc_stock_value = acc_stock_row["acc_val"] if acc_stock_row and acc_stock_row["acc_val"] else 0.0
        total_stock_value = phone_stock_value + acc_stock_value
        
        # 5. Cash on Hand: Initial Capital + Cash Sales - Paid Inbound Stock - Settled COD additions
        # Direct Cash/Transfer sales
        cash_sales_row = conn.execute("SELECT SUM(sell_price) as cash_in FROM sales WHERE payment_method = 'Cash/Transfer'").fetchone()
        cash_from_sales = cash_sales_row["cash_in"] if cash_sales_row and cash_sales_row["cash_in"] else 0.0
        
        # Settled COD sales
        settled_cod_row = conn.execute("SELECT SUM(sell_price) as settled_in FROM sales WHERE payment_method = 'Flash Express COD' AND cod_status = 'Settled'").fetchone()
        settled_cod_amount = settled_cod_row["settled_in"] if settled_cod_row and settled_cod_row["settled_in"] else 0.0
        
        # Paid inbound phones
        paid_phones_row = conn.execute("SELECT SUM(buy_price) as spent FROM phones WHERE inbound_payment = 'Advanced Transfer' OR (inbound_payment = 'Pay on Delivery' AND status = 'In Stock')").fetchone()
        spent_on_phones = paid_phones_row["spent"] if paid_phones_row and paid_phones_row["spent"] else 0.0

        cash_on_hand = settings.get("initial_capital", 100000.0) + cash_from_sales + settled_cod_amount - spent_on_phones

        conn.close()
        return {
            "initial_capital": settings.get("initial_capital", 100000.0),
            "monthly_rent": monthly_rent,
            "total_gross_profit": total_gross_profit,
            "total_net_profit": total_net_profit,
            "cash_on_hand": cash_on_hand,
            "pending_cod": pending_cod,
            "total_stock_value": total_stock_value,
            "phone_stock_value": phone_stock_value,
            "acc_stock_value": acc_stock_value
        }
    except Exception as e:
        st.error(f"Error calculating financial summary: {e}")
        return {
            "initial_capital": 0, "monthly_rent": 0, "total_gross_profit": 0,
            "total_net_profit": 0, "cash_on_hand": 0, "pending_cod": 0,
            "total_stock_value": 0, "phone_stock_value": 0, "acc_stock_value": 0
        }

# -----------------------------------------------------------------------------
# MAIN APP ENTRY
# -----------------------------------------------------------------------------
st.set_page_config(page_title="Mobile Phone Shop POS & Inventory", layout="wide", page_icon="📱")
init_db()

# Custom Styling
st.markdown("""
<style>
    .metric-card {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 16px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }
    .profit-badge {
        background-color: #ecfdf5;
        color: #047857;
        font-weight: bold;
        padding: 6px 12px;
        border-radius: 6px;
        display: inline-block;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
    .stTabs [data-baseweb="tab"] {
        padding-top: 10px;
        padding-bottom: 10px;
        font-weight: 600;
    }
</style>
""", unsafe_allow_html=True)

st.title("📱 Mobile Shop POS & Inventory Management System")

# Top Navigation Tabs
tab_dashboard, tab_phone_sales, tab_acc_sales, tab_inventory, tab_logistics = st.tabs([
    "📊 Financial Dashboard",
    "🛒 Phone Sales (Retail & Wholesale)",
    "🎧 Accessory Sales",
    "📦 Inventory Management",
    "🚚 Logistics & COD"
])

# =============================================================================
# TAB 1: FINANCIAL DASHBOARD
# =============================================================================
with tab_dashboard:
    st.subheader("Financial Overview & Cashflow Health")
    
    fin = get_financial_summary()
    
    # Key Financial Metrics
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(
            label="💵 Cash on Hand",
            value=f"{fin['cash_on_hand']:,.2f} MMK",
            help="Initial Capital + Instant Cash Sales + Settled COD - Inbound Paid Stock"
        )
    with col2:
        st.metric(
            label="⏳ Pending Flash Express COD",
            value=f"{fin['pending_cod']:,.2f} MMK",
            delta="Pending 2-day payout",
            delta_color="off"
        )
    with col3:
        st.metric(
            label="📦 Total Stock Value",
            value=f"{fin['total_stock_value']:,.2f} MMK",
            help=f"Phones: {fin['phone_stock_value']:,.2f} | Accessories: {fin['acc_stock_value']:,.2f}"
        )
    with col4:
        st.metric(
            label="📈 Total Gross Profit",
            value=f"{fin['total_gross_profit']:,.2f} MMK",
            delta="All completed sales"
        )
        
    st.markdown("---")
    
    # Net Profit & Monthly Budgeting
    col_np1, col_np2, col_np3 = st.columns([1.5, 1.5, 2])
    with col_np1:
        st.metric(
            label="🏢 Monthly Shop Rent (Fixed)",
            value=f"{fin['monthly_rent']:,.2f} MMK"
        )
    with col_np2:
        net_color = "normal" if fin['total_net_profit'] >= 0 else "inverse"
        st.metric(
            label="🎯 Total Net Profit (Profit - Rent)",
            value=f"{fin['total_net_profit']:,.2f} MMK",
            delta=f"{'In Profit' if fin['total_net_profit'] >= 0 else 'Below Rent'}",
            delta_color=net_color
        )
    with col_np3:
        with st.expander("⚙️ Adjust Capital & Rent Settings"):
            with st.form("settings_form"):
                new_cap = st.number_input("Initial Monthly Capital (MMK)", value=float(fin["initial_capital"]), step=5000.0)
                new_rent = st.number_input("Monthly Shop Rent (MMK)", value=float(fin["monthly_rent"]), step=1000.0)
                if st.form_submit_button("Save Settings"):
                    update_settings(new_cap, new_rent)
                    st.success("Settings updated successfully!")
                    st.rerun()

    st.markdown("### 📋 Recent Sales Transactions")
    try:
        conn = get_db_connection()
        sales_df = pd.read_sql_query("SELECT id, sale_type, item_description, buy_price, sell_price, gifts_cost, gross_profit, payment_method, cod_status, created_at FROM sales ORDER BY id DESC LIMIT 20", conn)
        conn.close()
        if not sales_df.empty:
            st.dataframe(sales_df, use_container_width=True)
        else:
            st.info("No sales records found yet. Make your first sale in the Phone Sales or Accessory Sales tab!")
    except Exception as e:
        st.error(f"Error loading sales records: {e}")

# =============================================================================
# TAB 2: PHONE SALES (RETAIL WITH GIFTS & WHOLESALE)
# =============================================================================
with tab_phone_sales:
    st.subheader("🛒 Phone Sales Terminal")
    
    sale_mode = st.radio("Select Sale Mode", ["Retail Phone Sale (With Gifts)", "Wholesale Phone Sale (No Gifts)"], horizontal=True)
    
    conn = get_db_connection()
    # Fetch available phones
    available_phones = conn.execute("SELECT * FROM phones WHERE status IN ('In Stock', 'Direct Flip')").fetchall()
    accessories_data = conn.execute("SELECT * FROM accessories").fetchall()
    conn.close()

    if not available_phones:
        st.warning("⚠️ No phones available in stock! Go to 'Inventory Management' to add phones.")
    else:
        phone_options = {f"{p['brand']} {p['model']} (IMEI: {p['imei']}) - Buy: {p['buy_price']:,.2f} MMK [{p['status']}]": p['id'] for p in available_phones}
        selected_phone_label = st.selectbox("Select Phone from Inventory", list(phone_options.keys()))
        selected_phone_id = phone_options[selected_phone_label]
        
        # Get selected phone details
        phone_item = next(p for p in available_phones if p['id'] == selected_phone_id)
        phone_buy_price = float(phone_item['buy_price'])
        default_sell = float(phone_item['expected_sell_price'] or (phone_buy_price * 1.15))

        col_sale1, col_sale2 = st.columns([1.2, 1])

        with col_sale1:
            st.markdown("#### 1. Price & Customer Info")
            custom_sell_price = st.number_input("Custom Sell Price (MMK)", value=default_sell, min_value=1.0, step=500.0)
            
            payment_method = st.selectbox(
                "Payment Method / Logistics",
                ["Cash/Transfer", "Flash Express COD"],
                help="Cash/Transfer adds money immediately. Flash Express COD marks money as pending payout for 2 days."
            )
            
            col_c1, col_c2 = st.columns(2)
            with col_c1:
                cust_name = st.text_input("Customer Name / Partner Shop", value="Walk-in Customer")
            with col_c2:
                cust_phone = st.text_input("Phone Number", value="")

        with col_sale2:
            st.markdown("#### 2. Cost & Profit Breakdown")
            
            selected_gifts = []
            total_gifts_cost = 0.0

            if sale_mode == "Retail Phone Sale (With Gifts)":
                st.markdown("**Select Free Gifts Given to Customer (8 Categories):**")
                
                # Checkboxes for each of the 8 categories
                for acc in accessories_data:
                    cat_name = acc["category"]
                    cost = float(acc["wholesale_cost"])
                    stock = int(acc["stock_qty"])
                    
                    is_available = stock > 0
                    label_text = f"{cat_name} (Cost: {cost:,.2f} MMK | Stock: {stock})"
                    
                    checked = st.checkbox(label_text, value=False, disabled=(not is_available), key=f"gift_{cat_name}")
                    if checked:
                        selected_gifts.append({
                            "category": cat_name,
                            "cost": cost,
                            "qty": 1
                        })
                        total_gifts_cost += cost
            else:
                st.info("Wholesale mode: No gifts are attached. Selling directly to partner shop.")

            # PROFIT FORMULA ENGINE
            calculated_profit = custom_sell_price - (phone_buy_price + total_gifts_cost)

            st.markdown(f"""
            <div class="metric-card">
                <h5>📊 Live Profit Calculation Formula</h5>
                <p><b>Phone Buy Price:</b> {phone_buy_price:,.2f} MMK</p>
                <p><b>Custom Sell Price:</b> {custom_sell_price:,.2f} MMK</p>
                <p><b>Total Gifts Wholesale Cost:</b> -{total_gifts_cost:,.2f} MMK</p>
                <hr style="margin: 8px 0;"/>
                <p style="font-size: 1.1rem;">
                    <b>Net Profit:</b> 
                    <span class="profit-badge" style="background-color: {'#ecfdf5' if calculated_profit >= 0 else '#fef2f2'}; color: {'#047857' if calculated_profit >= 0 else '#b91c1c'};">
                        {calculated_profit:,.2f} MMK
                    </span>
                </p>
                <small style="color: #64748b;">Formula: Profit = {custom_sell_price:,.0f} - ({phone_buy_price:,.0f} + {total_gifts_cost:,.0f})</small>
            </div>
            """, unsafe_allow_html=True)

        # Checkout Button
        st.markdown("---")
        if st.button("🚀 Complete Sale & Deduct Inventory", type="primary", use_container_width=True):
            try:
                conn = get_db_connection()
                cursor = conn.cursor()
                
                # 1. Update phone status to 'Sold'
                cursor.execute("UPDATE phones SET status = 'Sold' WHERE id = ?", (selected_phone_id,))
                
                # 2. Deduct gifts from accessory inventory
                gift_summary_list = []
                for g in selected_gifts:
                    cursor.execute("UPDATE accessories SET stock_qty = stock_qty - 1 WHERE category = ? AND stock_qty > 0", (g["category"],))
                    gift_summary_list.append(f"{g['category']} ({g['cost']:,.0f} MMK)")
                
                gifts_str = ", ".join(gift_summary_list) if gift_summary_list else "None"
                
                # 3. Record Sale
                cod_status = "Pending Payout" if payment_method == "Flash Express COD" else "N/A"
                cod_payout_date = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d") if payment_method == "Flash Express COD" else None
                
                cursor.execute('''
                    INSERT INTO sales (
                        sale_type, item_description, phone_id, buy_price, sell_price, 
                        gifts_cost, gifts_details, gross_profit, payment_method, 
                        cod_status, cod_payout_date, customer_name, customer_phone
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    sale_mode,
                    f"{phone_item['brand']} {phone_item['model']} (IMEI: {phone_item['imei']})",
                    selected_phone_id,
                    phone_buy_price,
                    custom_sell_price,
                    total_gifts_cost,
                    gifts_str,
                    calculated_profit,
                    payment_method,
                    cod_status,
                    cod_payout_date,
                    cust_name,
                    cust_phone
                ))
                
                conn.commit()
                conn.close()
                
                st.success(f"🎉 Sale completed successfully! Profit: {calculated_profit:,.2f} MMK recorded.")
                if payment_method == "Flash Express COD":
                    st.info("📦 Payment routed to 'Flash Express COD' (Pending 2 days for payout). Check the Logistics tab.")
                else:
                    st.info("💵 Cash/Transfer received and added to Cash on Hand.")
                st.rerun()
            except Exception as e:
                st.error(f"Error processing sale: {e}")

# =============================================================================
# TAB 3: ACCESSORY ONLY SALES
# =============================================================================
with tab_acc_sales:
    st.subheader("🎧 Standalone Accessory Sales (Sold Separately)")
    
    conn = get_db_connection()
    acc_list = conn.execute("SELECT * FROM accessories").fetchall()
    conn.close()
    
    col_a1, col_a2 = st.columns([1.2, 1])
    
    with col_a1:
        acc_options = {f"{a['category']} (Stock: {a['stock_qty']} | Cost: {a['wholesale_cost']:,.2f} MMK)": a['id'] for a in acc_list}
        selected_acc_label = st.selectbox("Select Accessory Category", list(acc_options.keys()))
        selected_acc_id = acc_options[selected_acc_label]
        
        selected_acc = next(a for a in acc_list if a['id'] == selected_acc_id)
        acc_wholesale = float(selected_acc['wholesale_cost'])
        max_qty = max(1, int(selected_acc['stock_qty']))
        
        sell_qty = st.number_input("Quantity to Sell", min_value=1, max_value=max_qty, value=1)
        acc_sell_price = st.number_input("Sell Price per unit (MMK)", value=float(acc_wholesale * 1.5), step=50.0)
        
        acc_pay_method = st.selectbox("Payment Method", ["Cash/Transfer", "Flash Express COD"], key="acc_pay")
        acc_cust = st.text_input("Customer Name", value="Walk-in", key="acc_cust_input")

    with col_a2:
        total_acc_sell = acc_sell_price * sell_qty
        total_acc_cost = acc_wholesale * sell_qty
        acc_profit = total_acc_sell - total_acc_cost
        
        st.markdown(f"""
        <div class="metric-card">
            <h5>📊 Accessory Profit Calculation</h5>
            <p><b>Category:</b> {selected_acc['category']}</p>
            <p><b>Quantity:</b> {sell_qty}</p>
            <p><b>Total Wholesale Cost:</b> {total_acc_cost:,.2f} MMK</p>
            <p><b>Total Sell Price:</b> {total_acc_sell:,.2f} MMK</p>
            <hr style="margin: 8px 0;"/>
            <p style="font-size: 1.1rem;">
                <b>Net Profit:</b> 
                <span class="profit-badge">+{acc_profit:,.2f} MMK</span>
            </p>
        </div>
        """, unsafe_allow_html=True)
        
        st.markdown("<br/>", unsafe_allow_html=True)
        if st.button("🛒 Sell Accessory", type="primary", use_container_width=True, disabled=(selected_acc['stock_qty'] <= 0)):
            try:
                conn = get_db_connection()
                cursor = conn.cursor()
                
                # Deduct accessory stock
                cursor.execute("UPDATE accessories SET stock_qty = stock_qty - ? WHERE id = ?", (sell_qty, selected_acc_id))
                
                # Record sale
                cod_status = "Pending Payout" if acc_pay_method == "Flash Express COD" else "N/A"
                cod_date = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d") if acc_pay_method == "Flash Express COD" else None
                
                cursor.execute('''
                    INSERT INTO sales (
                        sale_type, item_description, buy_price, sell_price, gifts_cost, 
                        gross_profit, payment_method, cod_status, cod_payout_date, customer_name
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    "Accessory Only",
                    f"{selected_acc['category']} x{sell_qty}",
                    total_acc_cost,
                    total_acc_sell,
                    0.0,
                    acc_profit,
                    acc_pay_method,
                    cod_status,
                    cod_date,
                    acc_cust
                ))
                
                conn.commit()
                conn.close()
                st.success(f"Accessory sale registered! Profit: {acc_profit:,.2f} MMK.")
                st.rerun()
            except Exception as e:
                st.error(f"Error selling accessory: {e}")

# =============================================================================
# TAB 4: INVENTORY MANAGEMENT
# =============================================================================
with tab_inventory:
    st.subheader("📦 Inventory & Stock Control")
    
    inv_view = st.radio("Select View", ["📱 Phone Inventory", "🎁 8 Gift / Accessory Stock"], horizontal=True)
    
    if inv_view == "📱 Phone Inventory":
        with st.expander("➕ Add New Phone to Inventory", expanded=False):
            with st.form("add_phone_form"):
                col_p1, col_p2, col_p3 = st.columns(3)
                with col_p1:
                    new_brand = st.text_input("Brand", placeholder="e.g. Apple, Samsung, Xiaomi")
                    new_model = st.text_input("Model & Spec", placeholder="e.g. iPhone 15 Pro Max 256GB")
                    new_imei = st.text_input("IMEI / Serial", placeholder="e.g. IMEI-123456")
                with col_p2:
                    new_buy_price = st.number_input("Buy Price (MMK)", min_value=0.0, step=500.0)
                    new_exp_sell = st.number_input("Expected Sell Price (MMK)", min_value=0.0, step=500.0)
                    new_supplier = st.text_input("Supplier Name", placeholder="e.g. Yangon Wholesale Hub")
                with col_p3:
                    new_status = st.selectbox("Stock Status", ["In Stock", "Incoming (Paid)", "Incoming (COD)", "Direct Flip"])
                    new_inbound_pay = st.selectbox("Inbound Payment Mode", ["Advanced Transfer", "Pay on Delivery"])
                    new_tracking = st.text_input("Logistics Tracking / Reference", placeholder="e.g. FX-10293")
                    new_eta = st.slider("ETA Days (if Incoming)", min_value=1, max_value=7, value=3)

                if st.form_submit_button("Save Phone into Inventory"):
                    if new_brand and new_model:
                        try:
                            conn = get_db_connection()
                            conn.execute('''
                                INSERT INTO phones (
                                    brand, model, imei, buy_price, expected_sell_price, 
                                    status, inbound_payment, supplier, tracking_number, eta_days
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ''', (new_brand, new_model, new_imei, new_buy_price, new_exp_sell, new_status, new_inbound_pay, new_supplier, new_tracking, new_eta))
                            conn.commit()
                            conn.close()
                            st.success(f"Phone {new_brand} {new_model} added successfully!")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Error adding phone: {e}")
                    else:
                        st.error("Please provide Brand and Model.")

        # Phone Filter and Table
        conn = get_db_connection()
        filter_status = st.multiselect("Filter by Status", ["In Stock", "Incoming (Paid)", "Incoming (COD)", "Direct Flip", "Sold"], default=["In Stock", "Incoming (Paid)", "Incoming (COD)", "Direct Flip"])
        
        query = "SELECT id, brand, model, imei, buy_price, expected_sell_price, status, inbound_payment, supplier, tracking_number FROM phones"
        if filter_status:
            placeholders = ",".join("?" * len(filter_status))
            query += f" WHERE status IN ({placeholders})"
            phones_df = pd.read_sql_query(query, conn, params=filter_status)
        else:
            phones_df = pd.read_sql_query(query, conn)
        conn.close()
        
        st.dataframe(phones_df, use_container_width=True)

    else:
        st.markdown("#### 🎁 8 Mandatory Gift / Accessory Categories")
        st.info("Manage wholesale cost and available stock for free gift giveaways or accessory sales.")
        
        conn = get_db_connection()
        acc_df = pd.read_sql_query("SELECT id, category, wholesale_cost, stock_qty, (wholesale_cost * stock_qty) as total_value FROM accessories", conn)
        conn.close()
        
        st.dataframe(acc_df, use_container_width=True)
        
        with st.expander("🔄 Restock or Update Accessory Wholesale Cost"):
            conn = get_db_connection()
            all_accs = conn.execute("SELECT * FROM accessories").fetchall()
            conn.close()
            
            with st.form("restock_acc_form"):
                acc_to_edit = st.selectbox("Category", [a["category"] for a in all_accs])
                current_acc_obj = next(a for a in all_accs if a["category"] == acc_to_edit)
                
                col_r1, col_r2 = st.columns(2)
                with col_r1:
                    new_cost = st.number_input("Wholesale Cost per unit (MMK)", value=float(current_acc_obj["wholesale_cost"]), step=10.0)
                with col_r2:
                    qty_to_add = st.number_input("Add Quantity to Stock", value=10, step=5)
                
                if st.form_submit_button("Update Stock & Cost"):
                    try:
                        conn = get_db_connection()
                        conn.execute("UPDATE accessories SET wholesale_cost = ?, stock_qty = stock_qty + ? WHERE category = ?", (new_cost, qty_to_add, acc_to_edit))
                        conn.commit()
                        conn.close()
                        st.success(f"{acc_to_edit} restocked with +{qty_to_add} units!")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error restocking accessory: {e}")

# =============================================================================
# TAB 5: LOGISTICS & COD CASHFLOW
# =============================================================================
with tab_logistics:
    st.subheader("🚚 Logistics & Cashflow Tracker")
    
    col_log1, col_log2 = st.columns(2)
    
    with col_log1:
        st.markdown("### 📤 Outbound: Flash Express COD Tracker")
        st.caption("Track pending COD money from customers. Flash Express holds money for ~2 days before payout.")
        
        conn = get_db_connection()
        pending_cod_sales = conn.execute("SELECT * FROM sales WHERE payment_method = 'Flash Express COD' AND cod_status = 'Pending Payout'").fetchall()
        conn.close()
        
        if not pending_cod_sales:
            st.success("✅ No pending Flash Express COD payouts. All COD orders settled!")
        else:
            for s in pending_cod_sales:
                with st.container():
                    st.markdown(f"""
                    <div class="metric-card" style="margin-bottom: 12px;">
                        <b>Sale #{s['id']} - {s['item_description']}</b><br/>
                        <span>Customer: {s['customer_name']} ({s['customer_phone'] or 'N/A'})</span><br/>
                        <span style="color: #2563eb; font-weight: bold;">Amount: {s['sell_price']:,.2f} MMK</span> | 
                        <span>ETA Payout: {s['cod_payout_date']}</span>
                    </div>
                    """, unsafe_allow_html=True)
                    if st.button(f"💵 Settle Payout for Sale #{s['id']}", key=f"settle_{s['id']}"):
                        try:
                            conn = get_db_connection()
                            conn.execute("UPDATE sales SET cod_status = 'Settled' WHERE id = ?", (s['id'],))
                            conn.commit()
                            conn.close()
                            st.success(f"Sale #{s['id']} marked as Settled. Money moved to Cash on Hand!")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Error settling COD: {e}")

    with col_log2:
        st.markdown("### 📥 Inbound: Purchasing Stock Tracker")
        st.caption("Track phones arriving from suppliers (takes 2-6 days). Advanced Transfer vs Pay on Delivery.")
        
        conn = get_db_connection()
        incoming_phones = conn.execute("SELECT * FROM phones WHERE status IN ('Incoming (Paid)', 'Incoming (COD)')").fetchall()
        conn.close()
        
        if not incoming_phones:
            st.info("No incoming shipments currently in transit.")
        else:
            for p in incoming_phones:
                with st.container():
                    pay_badge = "🔴 Pay on Delivery (COD)" if p['inbound_payment'] == "Pay on Delivery" else "🟢 Advanced Transfer (Prepaid)"
                    st.markdown(f"""
                    <div class="metric-card" style="margin-bottom: 12px;">
                        <b>{p['brand']} {p['model']}</b> (IMEI: {p['imei'] or 'Pending'})<br/>
                        <span>Supplier: {p['supplier']} | Tracking: {p['tracking_number'] or 'N/A'}</span><br/>
                        <span>Payment: {pay_badge}</span><br/>
                        <span>Buy Cost: <b>{p['buy_price']:,.2f} MMK</b> | In Transit: ~{p['eta_days']} days</span>
                    </div>
                    """, unsafe_allow_html=True)
                    if st.button(f"📦 Mark Arrived & Move to 'In Stock' #{p['id']}", key=f"arrive_{p['id']}"):
                        try:
                            conn = get_db_connection()
                            conn.execute("UPDATE phones SET status = 'In Stock', arrived_at = CURRENT_TIMESTAMP WHERE id = ?", (p['id'],))
                            conn.commit()
                            conn.close()
                            st.success(f"{p['brand']} {p['model']} marked as Arrived and now In Stock!")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Error marking arrival: {e}")

# Footer
st.markdown("---")
st.caption("Mobile Phone Retail Shop POS & Inventory Management • Streamlit & SQLite Engine")
