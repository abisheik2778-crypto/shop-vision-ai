from flask import Flask, render_template, request, redirect, session, flash, make_response
import sqlite3
import csv
import os
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.tree import DecisionTreeClassifier
import numpy as np
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "shopvision_secret_key")

DB = "shopvision.db"
CSV_FILE = "data/sample_sales.csv"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")  # Optional future API setup. If not added, default DB-based AI works.


def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_column(cur, table, column, definition):
    cur.execute(f"PRAGMA table_info({table})")
    columns = [c[1] for c in cur.fetchall()]
    if column not in columns:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db():
    conn = db()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT UNIQUE,
        password TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS products(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product TEXT,
        category TEXT,
        price REAL,
        cost REAL,
        stock INTEGER,
        sold INTEGER,
        branch TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS bills(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer TEXT,
        subtotal REAL,
        gst REAL,
        grand_total REAL,
        created_at TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS bill_items(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bill_id INTEGER,
        product_id INTEGER,
        product TEXT,
        qty INTEGER,
        price REAL,
        total REAL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS expenses(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        amount REAL,
        created_at TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS customers(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        phone TEXT,
        created_at TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS chat_history(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question TEXT,
        answer TEXT,
        created_at TEXT
    )
    """)

    ensure_column(cur, "users", "role", "TEXT DEFAULT 'staff'")

    cur.execute("SELECT * FROM users WHERE email=?", ("admin@shopvision.com",))
    admin = cur.fetchone()
    if not admin:
        cur.execute("""
        INSERT INTO users(name, email, password, role)
        VALUES(?,?,?,?)
        """, ("Admin", "admin@shopvision.com", "admin123", "admin"))
    else:
        cur.execute("UPDATE users SET role='admin' WHERE email=?", ("admin@shopvision.com",))

    conn.commit()
    conn.close()


def import_csv_once():
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM products")
    count = cur.fetchone()[0]

    if count == 0 and os.path.exists(CSV_FILE):
        with open(CSV_FILE, "r", encoding="utf-8") as file:
            reader = csv.DictReader(file)
            for row in reader:
                cur.execute("""
                INSERT INTO products(product, category, price, cost, stock, sold, branch)
                VALUES(?,?,?,?,?,?,?)
                """, (
                    row["product"], row["category"], float(row["price"]),
                    float(row["cost"]), int(row["stock"]), int(row["sold"]), row["branch"]
                ))
    conn.commit()
    conn.close()


def predict_future_sales():
    try:
        df = pd.read_csv(CSV_FILE)
        if df.empty or "sold" not in df.columns:
            return 0
        X = np.array(range(len(df))).reshape(-1, 1)
        y = df["sold"]
        model = LinearRegression()
        model.fit(X, y)
        future = model.predict([[len(df) + 1]])
        return round(float(future[0]), 2)
    except Exception:
        return 0


def classify_demand(sold, stock):
    """Decision Tree based demand classification.
    Input features: sold quantity and current stock.
    Output: High Demand, Medium Demand, Low Demand.
    """
    try:
        X_train = np.array([
            [280, 20], [240, 45], [210, 80], [160, 20],
            [130, 60], [95, 90], [75, 45], [55, 120],
            [35, 150], [20, 80], [10, 200]
        ])
        y_train = np.array([
            "High Demand", "High Demand", "High Demand", "High Demand",
            "Medium Demand", "Medium Demand", "Medium Demand", "Low Demand",
            "Low Demand", "Low Demand", "Low Demand"
        ])
        model = DecisionTreeClassifier(random_state=42)
        model.fit(X_train, y_train)
        prediction = model.predict([[int(sold or 0), int(stock or 0)]])
        return str(prediction[0])
    except Exception:
        sold = int(sold or 0)
        stock = int(stock or 0)
        if sold >= 200 or (sold >= 120 and stock <= 30):
            return "High Demand"
        if sold >= 70:
            return "Medium Demand"
        return "Low Demand"


def demand_class(demand):
    if demand == "High Demand":
        return "demand-high"
    if demand == "Medium Demand":
        return "demand-medium"
    return "demand-low"


def ai_recommendation(product, sold, stock):
    demand = classify_demand(sold, stock)
    if demand == "High Demand" and stock <= 30:
        return f"Restock {product} soon. Demand is high and stock is low."
    if demand == "High Demand":
        return f"{product} is a fast-moving product. Keep extra stock."
    if demand == "Medium Demand":
        return f"{product} has stable demand. Maintain current stock level."
    return f"{product} is low demand. Avoid overstock and monitor sales."


def product_with_ml(products):
    rows = []
    for p in products:
        price = float(p["price"] or 0)
        cost = float(p["cost"] or 0)
        sold = int(p["sold"] or 0)
        stock = int(p["stock"] or 0)
        demand = classify_demand(sold, stock)
        profit_per_unit = round(price - cost, 2)
        total_profit = round(profit_per_unit * sold, 2)
        rows.append({
            "id": p["id"],
            "product": p["product"],
            "category": p["category"],
            "price": price,
            "cost": cost,
            "stock": stock,
            "sold": sold,
            "branch": p["branch"],
            "demand": demand,
            "demand_class": demand_class(demand),
            "profit_per_unit": profit_per_unit,
            "profit": total_profit,
            "suggestion": ai_recommendation(p["product"], sold, stock),
            "risk": "High Risk" if stock <= 10 or sold <= 40 else ("Medium Risk" if stock <= 20 or sold <= 70 else "Low Risk")
        })
    return rows


def business_health(total_sales, gross_profit, low_stock, dead_stock, high_demand, products_count):
    margin = (gross_profit / total_sales * 100) if total_sales else 0
    score = 100
    score -= min(30, low_stock * 4)
    score -= min(25, dead_stock * 2)
    score += min(15, high_demand * 3)
    if margin < 10:
        score -= 18
    elif margin >= 20:
        score += 8
    score = max(0, min(100, int(score)))
    if score >= 80:
        mood = "Excellent 😎"
        status = "Healthy"
    elif score >= 60:
        mood = "Stable 🙂"
        status = "Moderate"
    else:
        mood = "Needs Attention ⚠️"
        status = "Risk"
    return score, mood, status


def growth_gauge_score(total_sales, gross_profit, bills_count, high_demand, low_stock, dead_stock):
    margin = (gross_profit / total_sales * 100) if total_sales else 0
    score = int(45 + margin + min(25, bills_count * 2) + min(20, high_demand * 4) - min(25, low_stock * 3) - min(20, dead_stock * 2))
    return max(0, min(100, score))


def profit_prediction_meter(gross_profit):
    predicted = round(float(gross_profit or 0) * 1.12, 2)
    meter = min(100, int((predicted / 100000) * 100)) if predicted else 0
    return predicted, meter


def ai_risk_detection(low_stock, dead_stock, profit_margin):
    risks = []
    if low_stock:
        risks.append(f"Low stock risk detected in {low_stock} products.")
    if dead_stock:
        risks.append(f"Dead stock risk detected in {dead_stock} slow-moving products.")
    if profit_margin < 10:
        risks.append("Profit margin is low. Review pricing and cost.")
    if not risks:
        risks.append("No major business risk detected now.")
    return risks


def daily_business_report(total_sales, gross_profit, net_profit, best_product, high_demand, low_stock):
    return [
        f"Today business revenue summary: Total sales value is ₹{round(total_sales, 2)}.",
        f"Gross profit is ₹{round(gross_profit, 2)} and net profit is ₹{round(net_profit, 2)}.",
        f"Best selling product is {best_product}.",
        f"ML identified {high_demand} high demand products.",
        f"{low_stock} products need stock attention."
    ]


def customer_recommendation_rows(cur):
    cur.execute("""
    SELECT b.customer AS customer, bi.product AS product, COUNT(*) AS purchase_count, SUM(bi.qty) AS total_qty
    FROM bills b
    JOIN bill_items bi ON b.id = bi.bill_id
    GROUP BY b.customer, bi.product
    ORDER BY b.customer ASC, total_qty DESC
    """)
    raw = cur.fetchall()
    grouped = {}
    for r in raw:
        customer = r["customer"] or "Walk-in Customer"
        grouped.setdefault(customer, []).append(r)
    rows = []
    for customer, items in grouped.items():
        regular = [i["product"] for i in items[:3]]
        if regular:
            rows.append({
                "customer": customer,
                "regular_products": ", ".join(regular),
                "recommendation": f"Recommend combo offer for {regular[0]} and related products."
            })
    return rows[:10]


def check_login():
    return "user_id" in session


def is_admin():
    return session.get("role") == "admin"


@app.route("/")
def home():
    if check_login():
        return redirect("/dashboard")
    return render_template("home.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        conn = db()
        cur = conn.cursor()
        try:
            email = request.form["email"].strip()
            role = "admin" if email == "admin@shopvision.com" else "staff"
            cur.execute("""
            INSERT INTO users(name, email, password, role)
            VALUES(?,?,?,?)
            """, (request.form["name"], email, request.form["password"], role))
            conn.commit()
            flash("Registration successful", "success")
            return redirect("/login")
        except Exception:
            flash("Email already exists", "danger")
        finally:
            conn.close()
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        conn = db()
        cur = conn.cursor()
        cur.execute("""
        SELECT * FROM users WHERE email=? AND password=?
        """, (request.form["email"], request.form["password"]))
        user = cur.fetchone()
        conn.close()
        if user:
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["email"] = user["email"]
            session["role"] = user["role"] if "role" in user.keys() else "staff"
            return redirect("/dashboard")
        flash("Invalid email or password", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


@app.route("/dashboard")
def dashboard():
    if not check_login():
        return redirect("/login")

    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM products")
    products = cur.fetchall()

    cur.execute("SELECT SUM(price * sold) FROM products")
    total_sales = cur.fetchone()[0] or 0
    cur.execute("SELECT SUM((price - cost) * sold) FROM products")
    gross_profit = cur.fetchone()[0] or 0
    cur.execute("SELECT SUM(amount) FROM expenses")
    expenses = cur.fetchone()[0] or 0
    net_profit = gross_profit - expenses
    cur.execute("SELECT COUNT(*) FROM products")
    products_count = cur.fetchone()[0] or 0
    cur.execute("SELECT COUNT(*) FROM bills")
    bills_count = cur.fetchone()[0] or 0
    cur.execute("SELECT product FROM products ORDER BY sold DESC LIMIT 1")
    best = cur.fetchone()
    best_product = best["product"] if best else "No Data"
    future_sales = predict_future_sales()
    cur.execute("SELECT product, sold FROM products ORDER BY sold DESC LIMIT 6")
    chart_data = cur.fetchall()
    cur.execute("SELECT * FROM products WHERE stock <= 15 ORDER BY stock ASC LIMIT 8")
    low_products = cur.fetchall()

    ml_products = product_with_ml(products)
    low_stock = len([p for p in products if int(p["stock"] or 0) <= 15])
    dead_stock = len([p for p in products if int(p["sold"] or 0) <= 70])
    high_demand = len([p for p in ml_products if p["demand"] == "High Demand"])
    medium_demand = len([p for p in ml_products if p["demand"] == "Medium Demand"])
    low_demand = len([p for p in ml_products if p["demand"] == "Low Demand"])
    profit_margin = round((gross_profit / total_sales) * 100, 2) if total_sales else 0
    health_score, business_mood, health_status = business_health(total_sales, gross_profit, low_stock, dead_stock, high_demand, products_count)
    growth_score = growth_gauge_score(total_sales, gross_profit, bills_count, high_demand, low_stock, dead_stock)
    predicted_profit, profit_meter = profit_prediction_meter(gross_profit)
    risk_alerts = ai_risk_detection(low_stock, dead_stock, profit_margin)
    daily_report = daily_business_report(total_sales, gross_profit, net_profit, best_product, high_demand, low_stock)

    ai_insights = []
    if best_product != "No Data":
        ai_insights.append(f"Focus more on {best_product}; it is the best selling product.")
    if low_stock:
        ai_insights.append(f"{low_stock} products are low stock. Restocking needed.")
    if dead_stock:
        ai_insights.append(f"{dead_stock} products are slow moving/dead stock. Avoid overstock.")
    if high_demand:
        ai_insights.append(f"{high_demand} products are High Demand based on ML classification.")
    if not ai_insights:
        ai_insights.append("Business status is stable. Continue monitoring sales and inventory.")

    conn.close()

    return render_template(
        "dashboard.html",
        total_sales=round(total_sales, 2),
        gross_profit=round(gross_profit, 2),
        expenses=round(expenses, 2),
        net_profit=round(net_profit, 2),
        products_count=products_count,
        bills_count=bills_count,
        best_product=best_product,
        future_sales=future_sales,
        chart_data=chart_data,
        low_products=low_products,
        low_stock=low_stock,
        dead_stock=dead_stock,
        profit_margin=profit_margin,
        ml_products=ml_products[:8],
        ai_insights=ai_insights,
        high_demand=high_demand,
        medium_demand=medium_demand,
        low_demand=low_demand,
        health_score=health_score,
        business_mood=business_mood,
        health_status=health_status,
        growth_score=growth_score,
        predicted_profit=predicted_profit,
        profit_meter=profit_meter,
        risk_alerts=risk_alerts,
        daily_report=daily_report,
        is_admin=is_admin()
    )


@app.route("/inventory")
def inventory():
    if not check_login():
        return redirect("/login")

    search = request.args.get("search", "").strip()
    conn = db()
    cur = conn.cursor()
    if search:
        cur.execute("""
        SELECT * FROM products
        WHERE product LIKE ? OR category LIKE ? OR branch LIKE ?
        ORDER BY stock ASC
        """, (f"%{search}%", f"%{search}%", f"%{search}%"))
    else:
        cur.execute("SELECT * FROM products ORDER BY stock ASC")
    products = cur.fetchall()
    conn.close()

    return render_template(
        "inventory.html",
        products=products,
        product_rows=product_with_ml(products),
        search=search,
        is_admin=is_admin()
    )


@app.route("/add_product", methods=["POST"])
def add_product():
    if not check_login():
        return redirect("/login")
    if not is_admin():
        flash("Only admin can add products", "danger")
        return redirect("/inventory")

    conn = db()
    cur = conn.cursor()
    cur.execute("""
    INSERT INTO products(product, category, price, cost, stock, sold, branch)
    VALUES(?,?,?,?,?,?,?)
    """, (
        request.form.get("product"),
        request.form.get("category"),
        float(request.form.get("price", 0)),
        float(request.form.get("cost", 0)),
        int(request.form.get("stock", 0)),
        int(request.form.get("sold", 0)),
        request.form.get("branch", "Main")
    ))
    conn.commit()
    conn.close()
    flash("Product added successfully", "success")
    return redirect("/inventory")


@app.route("/update_product/<int:product_id>", methods=["POST"])
def update_product(product_id):
    if not check_login():
        return redirect("/login")
    if not is_admin():
        flash("Only admin can update products", "danger")
        return redirect("/inventory")

    conn = db()
    cur = conn.cursor()
    cur.execute("""
    UPDATE products
    SET product=?, category=?, price=?, cost=?, stock=?, sold=?, branch=?
    WHERE id=?
    """, (
        request.form.get("product"),
        request.form.get("category"),
        float(request.form.get("price", 0)),
        float(request.form.get("cost", 0)),
        int(request.form.get("stock", 0)),
        int(request.form.get("sold", 0)),
        request.form.get("branch", "Main"),
        product_id
    ))
    conn.commit()
    conn.close()
    flash("Product updated successfully", "success")
    return redirect("/inventory")


@app.route("/delete_product/<int:product_id>")
def delete_product(product_id):
    if not check_login():
        return redirect("/login")
    if not is_admin():
        flash("Only admin can delete products", "danger")
        return redirect("/inventory")

    conn = db()
    cur = conn.cursor()
    cur.execute("DELETE FROM products WHERE id=?", (product_id,))
    conn.commit()
    conn.close()
    flash("Product deleted successfully", "success")
    return redirect("/inventory")


@app.route("/billing", methods=["GET", "POST"])
def billing():
    if not check_login():
        return redirect("/login")

    conn = db()
    cur = conn.cursor()

    if request.method == "POST":
        customer = request.form.get("customer", "Walk-in Customer").strip() or "Walk-in Customer"
        phone = request.form.get("phone", "").strip()
        product_ids = request.form.getlist("product_id")
        qtys = request.form.getlist("qty")

        if not product_ids:
            flash("Please add at least one product", "danger")
            conn.close()
            return redirect("/billing")

        subtotal = 0
        bill_items = []

        try:
            for product_id, qty in zip(product_ids, qtys):
                if not product_id:
                    continue
                qty = int(qty or 1)
                if qty <= 0:
                    continue
                cur.execute("SELECT * FROM products WHERE id=?", (int(product_id),))
                p = cur.fetchone()
                if not p:
                    continue
                if qty > int(p["stock"] or 0):
                    flash(f"Not enough stock for {p['product']}", "danger")
                    conn.close()
                    return redirect("/billing")
                total = round(float(p["price"]) * qty, 2)
                subtotal += total
                bill_items.append((p, qty, total))

            if not bill_items:
                flash("Please select valid products", "danger")
                conn.close()
                return redirect("/billing")

            subtotal = round(subtotal, 2)
            gst = round(subtotal * 0.05, 2)
            grand_total = round(subtotal + gst, 2)
            created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            cur.execute("""
            INSERT INTO bills(customer, subtotal, gst, grand_total, created_at)
            VALUES(?,?,?,?,?)
            """, (customer, subtotal, gst, grand_total, created_at))
            bill_id = cur.lastrowid

            for p, qty, total in bill_items:
                cur.execute("""
                INSERT INTO bill_items(bill_id, product_id, product, qty, price, total)
                VALUES(?,?,?,?,?,?)
                """, (bill_id, p["id"], p["product"], qty, p["price"], total))
                cur.execute("""
                UPDATE products SET stock = stock - ?, sold = sold + ? WHERE id=?
                """, (qty, qty, p["id"]))

            cur.execute("""
            INSERT INTO customers(name, phone, created_at)
            VALUES(?,?,?)
            """, (customer, phone, created_at))
            conn.commit()
            conn.close()
            flash("Bill generated successfully", "success")
            return redirect(f"/invoice/{bill_id}")

        except Exception:
            conn.rollback()
            conn.close()
            flash("Bill generation failed", "danger")
            return redirect("/billing")

    cur.execute("SELECT * FROM products WHERE stock > 0 ORDER BY product ASC")
    products = cur.fetchall()
    conn.close()
    return render_template("billing.html", products=products)


@app.route("/invoice/<int:bill_id>")
def invoice(bill_id):
    if not check_login():
        return redirect("/login")
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM bills WHERE id=?", (bill_id,))
    bill = cur.fetchone()
    cur.execute("SELECT * FROM bill_items WHERE bill_id=?", (bill_id,))
    items = cur.fetchall()
    conn.close()
    if not bill:
        flash("Invoice not found", "danger")
        return redirect("/reports")
    return render_template("invoice.html", bill=bill, items=items)


@app.route("/analytics")
def analytics():
    if not check_login():
        return redirect("/login")

    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM products ORDER BY sold DESC")
    products = cur.fetchall()
    ml_rows = product_with_ml(products)

    cur.execute("SELECT SUM(grand_total) FROM bills")
    billing_sales = cur.fetchone()[0] or 0
    cur.execute("SELECT COUNT(*) FROM bills")
    bills_count = cur.fetchone()[0] or 0
    cur.execute("SELECT COUNT(*) FROM customers")
    customer_count = cur.fetchone()[0] or 0
    cur.execute("""
    SELECT customer, COUNT(*) AS bill_count, SUM(grand_total) AS total_purchase
    FROM bills GROUP BY customer ORDER BY total_purchase DESC LIMIT 1
    """)
    top_customer_row = cur.fetchone()
    top_customer = top_customer_row["customer"] if top_customer_row else "No Data"
    cur.execute("""
    SELECT customer, COUNT(*) AS bill_count, SUM(grand_total) AS total_purchase
    FROM bills GROUP BY customer ORDER BY total_purchase DESC LIMIT 10
    """)
    customers = cur.fetchall()

    demand_stats = {
        "high": len([p for p in ml_rows if p["demand"] == "High Demand"]),
        "medium": len([p for p in ml_rows if p["demand"] == "Medium Demand"]),
        "low": len([p for p in ml_rows if p["demand"] == "Low Demand"]),
    }
    customer_recommendations = customer_recommendation_rows(cur)
    conn.close()

    return render_template(
        "analytics.html",
        products=products,
        billing_sales=round(billing_sales, 2),
        bills_count=bills_count,
        customer_count=customer_count,
        top_customer=top_customer,
        customers=customers,
        profit_rows=ml_rows,
        demand_stats=demand_stats,
        customer_recommendations=customer_recommendations
    )


@app.route("/reports")
def reports():
    if not check_login():
        return redirect("/login")
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM bills ORDER BY id DESC")
    bills = cur.fetchall()
    conn.close()
    return render_template("reports.html", bills=bills)


@app.route("/export_bills_csv")
def export_bills_csv():
    if not check_login():
        return redirect("/login")
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM bills ORDER BY id DESC")
    bills = cur.fetchall()
    conn.close()

    output = "Bill ID,Customer,Subtotal,GST,Grand Total,Created At\n"
    for b in bills:
        output += f"{b['id']},{b['customer']},{b['subtotal']},{b['gst']},{b['grand_total']},{b['created_at']}\n"
    response = make_response(output)
    response.headers["Content-Disposition"] = "attachment; filename=bills_report.csv"
    response.headers["Content-Type"] = "text/csv"
    return response


@app.route("/monthly_report")
def monthly_report():
    if not check_login():
        return redirect("/login")
    current_month = datetime.now().strftime("%Y-%m")
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM bills WHERE created_at LIKE ?", (f"{current_month}%",))
    bills = cur.fetchall()
    cur.execute("SELECT SUM(grand_total) FROM bills WHERE created_at LIKE ?", (f"{current_month}%",))
    total_revenue = cur.fetchone()[0] or 0
    cur.execute("SELECT SUM(gst) FROM bills WHERE created_at LIKE ?", (f"{current_month}%",))
    total_gst = cur.fetchone()[0] or 0
    estimated_profit = round(total_revenue * 0.20, 2)
    conn.close()
    return render_template(
        "monthly_report.html",
        total_bills=len(bills),
        total_revenue=round(total_revenue, 2),
        total_gst=round(total_gst, 2),
        estimated_profit=estimated_profit
    )


@app.route("/ai", methods=["GET", "POST"])
def ai():
    if not check_login():
        return redirect("/login")

    answer = ""
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM products")
    products = cur.fetchall()

    if request.method == "POST":
        question = request.form["question"]
        q = question.lower().strip()

        if not products:
            answer = "No product data available. Please add products first."
        else:
            matched_product = None
            for p in products:
                pname = p["product"].lower()
                if pname in q:
                    matched_product = p
                    break
                for word in pname.split():
                    if len(word) >= 3 and word in q:
                        matched_product = p
                        break
                if matched_product:
                    break

            if matched_product:
                p = matched_product
                profit_per_unit = round(p["price"] - p["cost"], 2)
                total_profit = round((p["price"] - p["cost"]) * p["sold"], 2)
                predicted = int(p["sold"] * 1.15)
                demand = classify_demand(p["sold"], p["stock"])
                suggestion = ai_recommendation(p["product"], p["sold"], p["stock"])

                if "demand" in q or "restock" in q or "reorder" in q:
                    answer = f"""
🧠 ML Demand Classification

Product: {p['product']}
Sold: {p['sold']} units
Stock: {p['stock']} units
Demand: {demand}
AI Recommendation: {suggestion}
"""
                elif "stock" in q or "available" in q:
                    answer = f"""
📦 Stock Details

Product: {p['product']}
Current Stock: {p['stock']} units
Sold: {p['sold']} units
Demand: {demand}
Status: {'Low stock. Reorder needed.' if p['stock'] <= 15 else 'Stock available.'}
AI Suggestion: {suggestion}
"""
                elif "price" in q or "rate" in q:
                    answer = f"""
💵 Price Details

Product: {p['product']}
Selling Price: ₹{p['price']}
Cost Price: ₹{p['cost']}
Profit Per Unit: ₹{profit_per_unit}
"""
                elif "profit" in q:
                    answer = f"""
💰 Profit Details

Product: {p['product']}
Profit Per Unit: ₹{profit_per_unit}
Total Profit: ₹{total_profit}
"""
                elif "sales" in q or "sold" in q:
                    answer = f"""
📈 Sales Details

Product: {p['product']}
Sold Units: {p['sold']} units
Demand: {demand}
"""
                elif "predict" in q or "prediction" in q:
                    answer = f"""
🤖 Product Prediction

Product: {p['product']}
Current Sold: {p['sold']} units
Predicted Next Month: {predicted} units
ML Demand: {demand}
AI Suggestion: {suggestion}
"""
                else:
                    answer = f"""
🛒 Product Details

Product: {p['product']}
Category: {p['category']}
Price: ₹{p['price']}
Stock: {p['stock']} units
Sold: {p['sold']} units
Demand: {demand}
Suggestion: {suggestion}
"""
            elif "reorder" in q or "restock" in q or "low stock" in q:
                low = [p for p in products if p["stock"] <= 15]
                answer = "⚠️ Products Need Reorder\n\n"
                answer += "\n".join([f"{p['product']} - Stock: {p['stock']} - {classify_demand(p['sold'], p['stock'])}" for p in low]) or "No low stock products found."
            elif "demand" in q:
                rows = product_with_ml(products)
                answer = "🧠 ML Demand Summary\n\n"
                for r in rows[:10]:
                    answer += f"{r['product']} - {r['demand']} - {r['suggestion']}\n"
            elif "highest profit" in q or "high profit" in q:
                best_profit = max(products, key=lambda x: (x["price"] - x["cost"]) * x["sold"])
                total_profit = round((best_profit["price"] - best_profit["cost"]) * best_profit["sold"], 2)
                answer = f"💰 Highest Profit Product\n\nProduct: {best_profit['product']}\nTotal Profit: ₹{total_profit}\nSold: {best_profit['sold']} units"
            elif "slow" in q or "dead" in q:
                slow = [p for p in products if p["sold"] <= 70]
                answer = "🐢 Slow Moving Products\n\n"
                for p in slow:
                    answer += f"{p['product']} - Sold: {p['sold']} units - Stock: {p['stock']} units\n"
            elif "best" in q:
                best = max(products, key=lambda x: x["sold"])
                answer = f"🏆 Best Selling Product\n\n{best['product']}\nSold: {best['sold']} units\nDemand: {classify_demand(best['sold'], best['stock'])}"
            elif "predict" in q or "high" in q or "low" in q:
                high_product = max(products, key=lambda x: x["sold"])
                low_product = min(products, key=lambda x: x["sold"])
                answer = f"""
📈 High & Low Product Prediction

🔥 High Selling Product: {high_product['product']}
Current Sold: {high_product['sold']} units
Predicted: {int(high_product['sold'] * 1.20)} units

🐢 Low Selling Product: {low_product['product']}
Current Sold: {low_product['sold']} units
Predicted: {int(low_product['sold'] * 0.90)} units
"""
            elif "ml" in q or "machine learning" in q:
                answer = f"""
🤖 Machine Learning Forecast

Model: Linear Regression
Future Sales Prediction: {predict_future_sales()} units
Extra ML Feature: Decision Tree Demand Classification
Output: High Demand, Medium Demand, Low Demand
"""
            elif "health" in q or "business score" in q:
                ml_rows = product_with_ml(products)
                total_sales = sum(float(p["price"] or 0) * int(p["sold"] or 0) for p in products)
                gross_profit = sum((float(p["price"] or 0) - float(p["cost"] or 0)) * int(p["sold"] or 0) for p in products)
                low_stock = len([p for p in products if int(p["stock"] or 0) <= 15])
                dead_stock = len([p for p in products if int(p["sold"] or 0) <= 70])
                high_demand = len([p for p in ml_rows if p["demand"] == "High Demand"])
                score, mood, status = business_health(total_sales, gross_profit, low_stock, dead_stock, high_demand, len(products))
                answer = f"🧠 AI Business Health Score\n\nScore: {score}/100\nStatus: {status}\nMood: {mood}"
            elif "risk" in q:
                total_sales = sum(float(p["price"] or 0) * int(p["sold"] or 0) for p in products)
                gross_profit = sum((float(p["price"] or 0) - float(p["cost"] or 0)) * int(p["sold"] or 0) for p in products)
                low_stock = len([p for p in products if int(p["stock"] or 0) <= 15])
                dead_stock = len([p for p in products if int(p["sold"] or 0) <= 70])
                margin = round((gross_profit / total_sales) * 100, 2) if total_sales else 0
                answer = "⚠️ AI Risk Detection\n\n" + "\n".join(ai_risk_detection(low_stock, dead_stock, margin))
            elif "daily report" in q or "business report" in q:
                total_sales = sum(float(p["price"] or 0) * int(p["sold"] or 0) for p in products)
                gross_profit = sum((float(p["price"] or 0) - float(p["cost"] or 0)) * int(p["sold"] or 0) for p in products)
                net_profit = gross_profit
                best = max(products, key=lambda x: x["sold"])
                ml_rows = product_with_ml(products)
                high_demand = len([p for p in ml_rows if p["demand"] == "High Demand"])
                low_stock = len([p for p in products if int(p["stock"] or 0) <= 15])
                answer = "📄 AI Daily Business Report\n\n" + "\n".join(daily_business_report(total_sales, gross_profit, net_profit, best["product"], high_demand, low_stock))
            else:
                answer = """
Ask Like:
stock of milk
price of milk
profit of milk
sales of milk
prediction of milk
demand of milk
restock milk
best selling product
highest profit product
show slow moving products
show demand summary
machine learning forecast
"""

        cur.execute("""
        INSERT INTO chat_history(question, answer, created_at)
        VALUES(?,?,?)
        """, (question, answer, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()

    conn.close()
    return render_template("ai.html", answer=answer)


if __name__ == "__main__":
    init_db()
    import_csv_once()
    app.run(debug=True)
