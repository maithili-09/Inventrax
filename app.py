from flask import Flask, render_template, request, jsonify, session, redirect
import mysql.connector
from mysql.connector import Error
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import date, datetime
from zoneinfo import ZoneInfo


# ============================================================
# FLASK APPLICATION
# ============================================================

app = Flask(__name__)

app.secret_key = "CHANGE_THIS_INVENTRAX_SECRET_KEY"


# ============================================================
# TIMEZONE
# ============================================================

# Inventrax uses Indian Standard Time.
# This is used for application-side date/time operations.
IST = ZoneInfo("Asia/Kolkata")


def current_ist():
    """
    Return the current date and time in Indian Standard Time.
    """
    return datetime.now(IST)


def today_ist():
    """
    Return today's date in Indian Standard Time.
    """
    return current_ist().date()


# ============================================================
# MYSQL CONFIGURATION
# ============================================================

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "root123",
    "database": "inventrax_final"
}


# ============================================================
# DATABASE CONNECTION
# ============================================================

def get_connection():
    """
    Create a MySQL database connection.

    The MySQL session timezone is set to IST so that
    CURRENT_TIMESTAMP values use Indian Standard Time.
    """

    connection = mysql.connector.connect(**DB_CONFIG)

    if connection.is_connected():
        cursor = connection.cursor()

        try:
            cursor.execute("SET time_zone = '+05:30'")
        finally:
            cursor.close()

    return connection


# ============================================================
# AUTHENTICATION DECORATORS
# ============================================================

def login_required(function):
    """
    Allow access only to logged-in users.
    """

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:

            if request.path.startswith("/api/"):

                return jsonify({
                    "success": False,
                    "message": "Login required."
                }), 401

            return redirect("/login")

        return function(*args, **kwargs)

    return wrapper


def admin_required(function):
    """
    Allow access only to logged-in administrators.
    """

    @wraps(function)
    def wrapper(*args, **kwargs):

        is_api_request = request.path.startswith("/api/")

        # ----------------------------------------------------
        # User is not logged in
        # ----------------------------------------------------

        if "user_id" not in session:

            if is_api_request:

                return jsonify({
                    "success": False,
                    "message": "Login required."
                }), 401

            return redirect("/login")

        # ----------------------------------------------------
        # User is logged in but is not an admin
        # ----------------------------------------------------

        if session.get("role") != "admin":

            if is_api_request:

                return jsonify({
                    "success": False,
                    "message": "Administrator access required."
                }), 403

            return redirect("/stock")

        # ----------------------------------------------------
        # Administrator is allowed
        # ----------------------------------------------------

        return function(*args, **kwargs)

    return wrapper


# ============================================================
# DATABASE HELPER FUNCTIONS
# ============================================================

def fetch_rows(sql, params=()):
    """
    Execute a SELECT query and return all rows as dictionaries.
    """

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(dictionary=True)

        cursor.execute(sql, params)

        return cursor.fetchall()

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


def fetch_one(sql, params=()):
    """
    Execute a SELECT query and return one row as a dictionary.
    """

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(dictionary=True)

        cursor.execute(sql, params)

        return cursor.fetchone()

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# JINJA FILTERS
# ============================================================

@app.template_filter("money")
def money_filter(value):
    """
    Format numbers as Indian Rupees.
    """

    try:

        return f"₹{float(value or 0):,.2f}"

    except (TypeError, ValueError):

        return "₹0.00"


@app.template_filter("date_time")
def date_time_filter(value):
    """
    Format database date/time values.

    Example:
    24 Aug 2026, 05:30 AM
    """

    if not value:
        return "—"

    if hasattr(value, "strftime"):

        return value.strftime("%d %b %Y, %I:%M %p")

    return str(value)


# ============================================================
# PUBLIC PAGE ROUTES
# ============================================================

@app.route("/")
def home():

    return render_template("index.html")


@app.route("/login")
def login_page():

    return render_template("login.html")


@app.route("/register")
def register_page():

    return render_template("register.html")


@app.route("/contact")
def contact_page():

    return render_template("contact.html")


@app.route("/about")
def about_page():

    return render_template("about.html")


# ============================================================
# USER DASHBOARD
# ============================================================

@app.route("/dashboard")
@login_required
def dashboard_page():

    user_id = session["user_id"]

    stats = fetch_one(
        """
        SELECT

            (
                SELECT COUNT(*)
                FROM stock
                WHERE user_id = %s
            ) AS total_products,

            (
                SELECT COALESCE(SUM(quantity * price), 0)
                FROM stock
                WHERE user_id = %s
            ) AS inventory_value,

            (
                SELECT COUNT(*)
                FROM stock
                WHERE user_id = %s
                AND quantity <= minimum_stock
            ) AS low_stock,

            (
                SELECT COUNT(*)
                FROM suppliers
                WHERE user_id = %s
            ) AS suppliers,

            (
                SELECT COUNT(*)
                FROM purchase_orders
                WHERE user_id = %s
            ) AS orders,

            (
                SELECT COUNT(*)
                FROM sales
                WHERE user_id = %s
            ) AS sales,

            (
                SELECT COALESCE(SUM(total_amount), 0)
                FROM sales
                WHERE user_id = %s
            ) AS revenue
        """,
        (
            user_id,
            user_id,
            user_id,
            user_id,
            user_id,
            user_id,
            user_id
        )
    )

    return render_template(
        "dashboard.html",
        stats=stats
    )


# ============================================================
# STOCK PAGE
# ============================================================

@app.route("/stock")
@login_required
def stock_page():

    q = request.args.get("q", "").strip()

    like = f"%{q}%"

    products = fetch_rows(
        """
        SELECT *
        FROM stock
        WHERE user_id = %s
        AND (
            product_name LIKE %s
            OR category LIKE %s
        )
        ORDER BY id DESC
        LIMIT 100
        """,
        (
            session["user_id"],
            like,
            like
        )
    )

    return render_template(
        "stock.html",
        products=products,
        search=q
    )


# ============================================================
# SUPPLIERS PAGE
# ============================================================

@app.route("/suppliers")
@login_required
def suppliers_page():

    q = request.args.get("q", "").strip()

    like = f"%{q}%"

    suppliers = fetch_rows(
        """
        SELECT *
        FROM suppliers
        WHERE user_id = %s
        AND (
            supplier_name LIKE %s
            OR contact_person LIKE %s
            OR email LIKE %s
            OR phone LIKE %s
        )
        ORDER BY id DESC
        LIMIT 100
        """,
        (
            session["user_id"],
            like,
            like,
            like,
            like
        )
    )

    return render_template(
        "suppliers.html",
        suppliers=suppliers,
        search=q
    )


# ============================================================
# PURCHASE ORDERS PAGE
# ============================================================

@app.route("/purchase-orders")
@login_required
def purchase_orders_page():

    q = request.args.get("q", "").strip()

    like = f"%{q}%"

    orders = fetch_rows(
        """
        SELECT *
        FROM purchase_orders
        WHERE user_id = %s
        AND (
            supplier_name LIKE %s
            OR product_name LIKE %s
            OR status LIKE %s
        )
        ORDER BY order_date DESC
        LIMIT 100
        """,
        (
            session["user_id"],
            like,
            like,
            like
        )
    )

    return render_template(
        "purchase_orders.html",
        orders=orders,
        search=q
    )


# ============================================================
# SALES PAGE
# ============================================================

@app.route("/sales")
@login_required
def sales_page():

    q = request.args.get("q", "").strip()

    sales = fetch_rows(
        """
        SELECT *
        FROM sales
        WHERE user_id = %s
        AND product_name LIKE %s
        ORDER BY sale_date DESC
        LIMIT 100
        """,
        (
            session["user_id"],
            f"%{q}%"
        )
    )

    return render_template(
        "sales.html",
        sales=sales,
        search=q
    )


# ============================================================
# LOW STOCK PAGE
# ============================================================

@app.route("/low-stock")
@login_required
def low_stock_page():

    products = fetch_rows(
        """
        SELECT *
        FROM stock
        WHERE user_id = %s
        AND quantity <= minimum_stock
        ORDER BY quantity ASC
        """,
        (
            session["user_id"],
        )
    )

    return render_template(
        "low_stock.html",
        products=products
    )


# ============================================================
# REPORTS PAGE
# ============================================================

@app.route("/reports")
@login_required
def reports_page():

    today = today_ist().isoformat()

    from_date = request.args.get(
        "from_date",
        today
    )

    to_date = request.args.get(
        "to_date",
        today
    )

    # --------------------------------------------------------
    # Sales summary
    # --------------------------------------------------------

    sales_summary = fetch_one(
        """
        SELECT
            COUNT(*) AS total_sales,
            COALESCE(SUM(quantity), 0) AS units_sold,
            COALESCE(SUM(total_amount), 0) AS revenue
        FROM sales
        WHERE user_id = %s
        AND DATE(sale_date)
        BETWEEN %s AND %s
        """,
        (
            session["user_id"],
            from_date,
            to_date
        )
    )

    # --------------------------------------------------------
    # Purchase summary
    # --------------------------------------------------------

    purchase_summary = fetch_one(
        """
        SELECT
            COUNT(*) AS total_orders,
            COALESCE(SUM(quantity), 0) AS units_ordered,
            COALESCE(SUM(total_amount), 0) AS purchase_value
        FROM purchase_orders
        WHERE user_id = %s
        AND DATE(order_date)
        BETWEEN %s AND %s
        """,
        (
            session["user_id"],
            from_date,
            to_date
        )
    )

    # --------------------------------------------------------
    # Sales records
    # --------------------------------------------------------

    sales_records = fetch_rows(
        """
        SELECT *
        FROM sales
        WHERE user_id = %s
        AND DATE(sale_date)
        BETWEEN %s AND %s
        ORDER BY sale_date DESC
        LIMIT 100
        """,
        (
            session["user_id"],
            from_date,
            to_date
        )
    )

    # --------------------------------------------------------
    # Purchase records
    # --------------------------------------------------------

    purchase_records = fetch_rows(
        """
        SELECT *
        FROM purchase_orders
        WHERE user_id = %s
        AND DATE(order_date)
        BETWEEN %s AND %s
        ORDER BY order_date DESC
        LIMIT 100
        """,
        (
            session["user_id"],
            from_date,
            to_date
        )
    )

    return render_template(
        "reports.html",
        from_date=from_date,
        to_date=to_date,
        sales_summary=sales_summary,
        purchase_summary=purchase_summary,
        sales_records=sales_records,
        purchase_records=purchase_records
    )


# ============================================================
# ADMIN DASHBOARD PAGE
# ============================================================

@app.route("/admin/dashboard")
@admin_required
def admin_dashboard_page():

    stats = fetch_one(
        """
        SELECT

            (
                SELECT COUNT(*)
                FROM users
                WHERE role = 'user'
            ) AS total_users,

            (
                SELECT COUNT(*)
                FROM stock
            ) AS total_products,

            (
                SELECT COALESCE(
                    SUM(quantity * price), 0
                )
                FROM stock
            ) AS inventory_value,

            (
                SELECT COUNT(*)
                FROM stock
                WHERE quantity <= minimum_stock
            ) AS low_stock,

            (
                SELECT COUNT(*)
                FROM suppliers
            ) AS suppliers,

            (
                SELECT COUNT(*)
                FROM purchase_orders
            ) AS orders,

            (
                SELECT COUNT(*)
                FROM sales
            ) AS sales,

            (
                SELECT COALESCE(
                    SUM(total_amount), 0
                )
                FROM sales
            ) AS revenue
        """
    )

    recent_users = fetch_rows(
        """
        SELECT
            id,
            email,
            role,
            status,
            created_at,
            last_login
        FROM users
        ORDER BY created_at DESC
        LIMIT 8
        """
    )

    recent_sales = fetch_rows(
        """
        SELECT
            sales.*,
            users.email
        FROM sales
        JOIN users
            ON sales.user_id = users.id
        ORDER BY sale_date DESC
        LIMIT 8
        """
    )

    low_stock_items = fetch_rows(
        """
        SELECT
            stock.*,
            users.email
        FROM stock
        JOIN users
            ON stock.user_id = users.id
        WHERE stock.quantity <= stock.minimum_stock
        ORDER BY stock.quantity ASC
        LIMIT 8
        """
    )

    return render_template(
        "admin_dashboard.html",
        admin_page=True,
        stats=stats,
        recent_users=recent_users,
        recent_sales=recent_sales,
        low_stock_items=low_stock_items
    )


# ============================================================
# ADMIN USERS PAGE
# ============================================================

@app.route("/admin/users")
@admin_required
def admin_users_page():

    q = request.args.get("q", "").strip()

    users = fetch_rows(
        """
        SELECT

            u.id,
            u.email,
            u.role,
            u.status,
            u.created_at,
            u.last_login,

            (
                SELECT COUNT(*)
                FROM stock s
                WHERE s.user_id = u.id
            ) AS products,

            (
                SELECT COUNT(*)
                FROM suppliers sp
                WHERE sp.user_id = u.id
            ) AS suppliers,

            (
                SELECT COUNT(*)
                FROM purchase_orders po
                WHERE po.user_id = u.id
            ) AS orders,

            (
                SELECT COUNT(*)
                FROM sales sa
                WHERE sa.user_id = u.id
            ) AS sales

        FROM users u

        WHERE u.email LIKE %s

        ORDER BY u.created_at DESC
        """,
        (
            f"%{q}%",
        )
    )

    selected_id = request.args.get(
        "user_id",
        type=int
    )

    selected = None

    if selected_id:

        selected = fetch_one(
            """
            SELECT
                id,
                email,
                role,
                status,
                created_at,
                last_login
            FROM users
            WHERE id = %s
            """,
            (
                selected_id,
            )
        )

        if selected:

            selected["products_data"] = fetch_rows(
                """
                SELECT *
                FROM stock
                WHERE user_id = %s
                ORDER BY id DESC
                LIMIT 100
                """,
                (
                    selected_id,
                )
            )

            selected["suppliers_data"] = fetch_rows(
                """
                SELECT *
                FROM suppliers
                WHERE user_id = %s
                ORDER BY id DESC
                LIMIT 100
                """,
                (
                    selected_id,
                )
            )

            selected["orders_data"] = fetch_rows(
                """
                SELECT *
                FROM purchase_orders
                WHERE user_id = %s
                ORDER BY order_date DESC
                LIMIT 100
                """,
                (
                    selected_id,
                )
            )

            selected["sales_data"] = fetch_rows(
                """
                SELECT *
                FROM sales
                WHERE user_id = %s
                ORDER BY sale_date DESC
                LIMIT 100
                """,
                (
                    selected_id,
                )
            )

            selected["low_stock"] = fetch_rows(
                """
                SELECT *
                FROM stock
                WHERE user_id = %s
                AND quantity <= minimum_stock
                ORDER BY quantity ASC
                """,
                (
                    selected_id,
                )
            )

    return render_template(
        "admin_users.html",
        admin_page=True,
        users=users,
        selected=selected,
        search=q
    )


# ============================================================
# REGISTER API
# ============================================================

@app.post("/api/register")
def register():

    data = request.get_json() or {}

    email = data.get(
        "email",
        ""
    ).strip().lower()

    password = data.get(
        "password",
        ""
    )

    if not email or not password:

        return jsonify({
            "success": False,
            "message": "Email and password are required."
        }), 400

    if len(password) < 6:

        return jsonify({
            "success": False,
            "message": "Password must contain at least 6 characters."
        }), 400

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT id
            FROM users
            WHERE email = %s
            """,
            (
                email,
            )
        )

        if cursor.fetchone():

            return jsonify({
                "success": False,
                "message": "An account with this email already exists."
            }), 409

        password_hash = generate_password_hash(
            password
        )

        cursor.execute(
            """
            INSERT INTO users
            (
                email,
                password,
                role,
                status
            )
            VALUES
            (
                %s,
                %s,
                'user',
                'Active'
            )
            """,
            (
                email,
                password_hash
            )
        )

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Registration successful."
        })

    except Error as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# LOGIN API
# ============================================================

@app.post("/api/login")
def login():

    data = request.get_json() or {}

    email = data.get(
        "email",
        ""
    ).strip().lower()

    password = data.get(
        "password",
        ""
    )

    if not email or not password:

        return jsonify({
            "success": False,
            "message": "Email and password are required."
        }), 400

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT *
            FROM users
            WHERE email = %s
            """,
            (
                email,
            )
        )

        user = cursor.fetchone()

        if not user:

            return jsonify({
                "success": False,
                "message": "Account not found."
            }), 404

        if user["status"] != "Active":

            return jsonify({
                "success": False,
                "message": "This account is inactive."
            }), 403

        if not check_password_hash(
            user["password"],
            password
        ):

            return jsonify({
                "success": False,
                "message": "Incorrect email or password."
            }), 401

        # ----------------------------------------------------
        # Update last login
        # ----------------------------------------------------

        cursor.execute(
            """
            UPDATE users
            SET last_login = CURRENT_TIMESTAMP
            WHERE id = %s
            """,
            (
                user["id"],
            )
        )

        connection.commit()

        # ----------------------------------------------------
        # Create session
        # ----------------------------------------------------

        session.clear()

        session["user_id"] = user["id"]
        session["user_email"] = user["email"]
        session["role"] = user["role"]

        # ----------------------------------------------------
        # Redirect based on role
        # ----------------------------------------------------

        if user["role"] == "admin":

            return jsonify({
                "success": True,
                "redirect": "/admin/dashboard"
            })

        return jsonify({
            "success": True,
            "redirect": "/stock"
        })

    except Error as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# LOGOUT API
# ============================================================

@app.post("/api/logout")
def logout():

    session.clear()

    return jsonify({
        "success": True,
        "redirect": "/"
    })


# ============================================================
# SESSION API
# ============================================================

@app.get("/api/session")
def current_session():

    return jsonify({
        "logged_in": "user_id" in session,
        "user_id": session.get("user_id"),
        "email": session.get("user_email"),
        "role": session.get("role")
    })


# ============================================================
# STOCK LOW-STOCK HELPER
# ============================================================

def refresh_low_stock(
    cursor,
    connection,
    user_id,
    product_id
):
    """
    Check the current stock level.

    If quantity is at or below minimum stock,
    create an active low-stock history record.

    If quantity becomes normal again,
    resolve the active low-stock record.
    """

    cursor.execute(
        """
        SELECT *
        FROM stock
        WHERE id = %s
        AND user_id = %s
        """,
        (
            product_id,
            user_id
        )
    )

    product = cursor.fetchone()

    if not product:
        return

    # --------------------------------------------------------
    # Product is low in stock
    # --------------------------------------------------------

    if product["quantity"] <= product["minimum_stock"]:

        cursor.execute(
            """
            SELECT id
            FROM low_stock_history
            WHERE product_id = %s
            AND user_id = %s
            AND status = 'Active'
            """,
            (
                product_id,
                user_id
            )
        )

        active = cursor.fetchone()

        if not active:

            cursor.execute(
                """
                INSERT INTO low_stock_history
                (
                    user_id,
                    product_id,
                    product_name,
                    quantity,
                    minimum_stock,
                    status
                )
                VALUES
                (
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    'Active'
                )
                """,
                (
                    user_id,
                    product_id,
                    product["product_name"],
                    product["quantity"],
                    product["minimum_stock"]
                )
            )

    # --------------------------------------------------------
    # Product is back above minimum stock
    # --------------------------------------------------------

    else:

        cursor.execute(
            """
            UPDATE low_stock_history
            SET
                status = 'Resolved',
                resolved_at = CURRENT_TIMESTAMP
            WHERE product_id = %s
            AND user_id = %s
            AND status = 'Active'
            """,
            (
                product_id,
                user_id
            )
        )

    connection.commit()


# ============================================================
# STOCK API - GET
# ============================================================

@app.get("/api/stock")
@login_required
def get_stock():

    search = request.args.get(
        "search",
        ""
    ).strip()

    try:

        page = max(
            int(request.args.get("page", 1)),
            1
        )

    except ValueError:

        page = 1

    limit = 25

    offset = (page - 1) * limit

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        if search:

            keyword = f"%{search}%"

            cursor.execute(
                """
                SELECT COUNT(*) AS total
                FROM stock
                WHERE user_id = %s
                AND
                (
                    product_name LIKE %s
                    OR category LIKE %s
                )
                """,
                (
                    session["user_id"],
                    keyword,
                    keyword
                )
            )

            total = cursor.fetchone()["total"]

            cursor.execute(
                """
                SELECT *
                FROM stock
                WHERE user_id = %s
                AND
                (
                    product_name LIKE %s
                    OR category LIKE %s
                )
                ORDER BY id DESC
                LIMIT %s OFFSET %s
                """,
                (
                    session["user_id"],
                    keyword,
                    keyword,
                    limit,
                    offset
                )
            )

        else:

            cursor.execute(
                """
                SELECT COUNT(*) AS total
                FROM stock
                WHERE user_id = %s
                """,
                (
                    session["user_id"],
                )
            )

            total = cursor.fetchone()["total"]

            cursor.execute(
                """
                SELECT *
                FROM stock
                WHERE user_id = %s
                ORDER BY id DESC
                LIMIT %s OFFSET %s
                """,
                (
                    session["user_id"],
                    limit,
                    offset
                )
            )

        products = cursor.fetchall()

        return jsonify({
            "success": True,
            "products": products,
            "total": total,
            "page": page,
            "pages": (total + limit - 1) // limit
        })

    except Error as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# STOCK API - ADD / UPDATE
# ============================================================

@app.post("/api/stock")
@login_required
def add_stock():

    data = request.get_json() or {}

    product_name = data.get(
        "product_name",
        ""
    ).strip()

    category = data.get(
        "category",
        ""
    ).strip()

    try:

        quantity = int(
            data.get("quantity", 0)
        )

        price = float(
            data.get("price", 0)
        )

        minimum_stock = int(
            data.get("minimum_stock", 0)
        )

    except (ValueError, TypeError):

        return jsonify({
            "success": False,
            "message": "Invalid numeric values."
        }), 400

    if not product_name or not category:

        return jsonify({
            "success": False,
            "message": "Product name and category are required."
        }), 400

    if (
        quantity < 0
        or price < 0
        or minimum_stock < 0
    ):

        return jsonify({
            "success": False,
            "message": "Values cannot be negative."
        }), 400

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT id
            FROM stock
            WHERE user_id = %s
            AND LOWER(product_name) = LOWER(%s)
            """,
            (
                session["user_id"],
                product_name
            )
        )

        existing = cursor.fetchone()

        # ----------------------------------------------------
        # Update existing product
        # ----------------------------------------------------

        if existing:

            cursor.execute(
                """
                UPDATE stock
                SET
                    category = %s,
                    quantity = %s,
                    price = %s,
                    minimum_stock = %s
                WHERE id = %s
                AND user_id = %s
                """,
                (
                    category,
                    quantity,
                    price,
                    minimum_stock,
                    existing["id"],
                    session["user_id"]
                )
            )

            product_id = existing["id"]

            message = "Product updated successfully."

        # ----------------------------------------------------
        # Add new product
        # ----------------------------------------------------

        else:

            cursor.execute(
                """
                INSERT INTO stock
                (
                    user_id,
                    product_name,
                    category,
                    quantity,
                    price,
                    minimum_stock
                )
                VALUES
                (
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s
                )
                """,
                (
                    session["user_id"],
                    product_name,
                    category,
                    quantity,
                    price,
                    minimum_stock
                )
            )

            product_id = cursor.lastrowid

            message = "Product added successfully."

        connection.commit()

        refresh_low_stock(
            cursor,
            connection,
            session["user_id"],
            product_id
        )

        return jsonify({
            "success": True,
            "message": message
        })

    except Error as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# SUPPLIER API - GET
# ============================================================

@app.get("/api/suppliers")
@login_required
def get_suppliers():

    search = request.args.get(
        "search",
        ""
    ).strip()

    try:

        page = max(
            int(request.args.get("page", 1)),
            1
        )

    except ValueError:

        page = 1

    limit = 25

    offset = (page - 1) * limit

    keyword = f"%{search}%"

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT COUNT(*) AS total
            FROM suppliers
            WHERE user_id = %s
            AND
            (
                supplier_name LIKE %s
                OR contact_person LIKE %s
                OR email LIKE %s
                OR phone LIKE %s
            )
            """,
            (
                session["user_id"],
                keyword,
                keyword,
                keyword,
                keyword
            )
        )

        total = cursor.fetchone()["total"]

        cursor.execute(
            """
            SELECT *
            FROM suppliers
            WHERE user_id = %s
            AND
            (
                supplier_name LIKE %s
                OR contact_person LIKE %s
                OR email LIKE %s
                OR phone LIKE %s
            )
            ORDER BY id DESC
            LIMIT %s OFFSET %s
            """,
            (
                session["user_id"],
                keyword,
                keyword,
                keyword,
                limit,
                offset
            )
        )

        suppliers = cursor.fetchall()

        return jsonify({
            "success": True,
            "suppliers": suppliers,
            "total": total,
            "page": page,
            "pages": (total + limit - 1) // limit
        })

    except Error as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# SUPPLIER API - ADD
# ============================================================

@app.post("/api/suppliers")
@login_required
def add_supplier():

    data = request.get_json() or {}

    supplier_name = data.get(
        "supplier_name",
        ""
    ).strip()

    contact_person = data.get(
        "contact_person",
        ""
    ).strip()

    email = data.get(
        "email",
        ""
    ).strip()

    phone = data.get(
        "phone",
        ""
    ).strip()

    address = data.get(
        "address",
        ""
    ).strip()

    if not supplier_name:

        return jsonify({
            "success": False,
            "message": "Supplier name is required."
        }), 400

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO suppliers
            (
                user_id,
                supplier_name,
                contact_person,
                email,
                phone,
                address
            )
            VALUES
            (
                %s,
                %s,
                %s,
                %s,
                %s,
                %s
            )
            """,
            (
                session["user_id"],
                supplier_name,
                contact_person,
                email,
                phone,
                address
            )
        )

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Supplier added successfully."
        })

    except Error as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# PURCHASE ORDERS API - GET
# ============================================================

@app.get("/api/purchase-orders")
@login_required
def get_purchase_orders():

    search = request.args.get(
        "search",
        ""
    ).strip()

    try:

        page = max(
            int(request.args.get("page", 1)),
            1
        )

    except ValueError:

        page = 1

    limit = 25

    offset = (page - 1) * limit

    keyword = f"%{search}%"

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT COUNT(*) AS total
            FROM purchase_orders
            WHERE user_id = %s
            AND
            (
                supplier_name LIKE %s
                OR product_name LIKE %s
                OR status LIKE %s
            )
            """,
            (
                session["user_id"],
                keyword,
                keyword,
                keyword
            )
        )

        total = cursor.fetchone()["total"]

        cursor.execute(
            """
            SELECT *
            FROM purchase_orders
            WHERE user_id = %s
            AND
            (
                supplier_name LIKE %s
                OR product_name LIKE %s
                OR status LIKE %s
            )
            ORDER BY order_date DESC
            LIMIT %s OFFSET %s
            """,
            (
                session["user_id"],
                keyword,
                keyword,
                keyword,
                limit,
                offset
            )
        )

        orders = cursor.fetchall()

        return jsonify({
            "success": True,
            "orders": orders,
            "total": total,
            "page": page,
            "pages": (total + limit - 1) // limit
        })

    except Error as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# PURCHASE ORDERS API - ADD
# ============================================================

@app.post("/api/purchase-orders")
@login_required
def add_purchase_order():

    data = request.get_json() or {}

    supplier_name = data.get(
        "supplier_name",
        ""
    ).strip()

    product_name = data.get(
        "product_name",
        ""
    ).strip()

    status = data.get(
        "status",
        "Pending"
    )

    # Only allow valid statuses.
    allowed_statuses = {
        "Pending",
        "Received",
        "Cancelled"
    }

    if status not in allowed_statuses:

        status = "Pending"

    try:

        quantity = int(
            data.get("quantity", 0)
        )

        unit_price = float(
            data.get("unit_price", 0)
        )

    except (ValueError, TypeError):

        return jsonify({
            "success": False,
            "message": "Invalid quantity or price."
        }), 400

    if not supplier_name or not product_name:

        return jsonify({
            "success": False,
            "message": "Supplier and product are required."
        }), 400

    if quantity <= 0 or unit_price < 0:

        return jsonify({
            "success": False,
            "message": "Invalid purchase values."
        }), 400

    total_amount = quantity * unit_price

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        # ----------------------------------------------------
        # Insert purchase order
        # ----------------------------------------------------

        cursor.execute(
            """
            INSERT INTO purchase_orders
            (
                user_id,
                supplier_name,
                product_name,
                quantity,
                unit_price,
                total_amount,
                status
            )
            VALUES
            (
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s
            )
            """,
            (
                session["user_id"],
                supplier_name,
                product_name,
                quantity,
                unit_price,
                total_amount,
                status
            )
        )

        # ----------------------------------------------------
        # If purchase is already Received,
        # increase stock immediately.
        # ----------------------------------------------------

        if status == "Received":

            cursor.execute(
                """
                SELECT id
                FROM stock
                WHERE user_id = %s
                AND LOWER(product_name) = LOWER(%s)
                """,
                (
                    session["user_id"],
                    product_name
                )
            )

            product = cursor.fetchone()

            if product:

                cursor.execute(
                    """
                    UPDATE stock
                    SET quantity = quantity + %s
                    WHERE id = %s
                    AND user_id = %s
                    """,
                    (
                        quantity,
                        product["id"],
                        session["user_id"]
                    )
                )

                refresh_low_stock(
                    cursor,
                    connection,
                    session["user_id"],
                    product["id"]
                )

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Purchase order recorded successfully."
        })

    except Error as error:

        if connection:
            connection.rollback()

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()
    # ============================================================
# PURCHASE ORDERS API - UPDATE STATUS
# ============================================================

@app.post("/api/purchase-orders/<int:order_id>")
@login_required
def update_purchase_order(order_id):

    data = request.get_json() or {}

    status = data.get(
        "status",
        ""
    ).strip()

    allowed_statuses = {
        "Received",
        "Cancelled"
    }

    if status not in allowed_statuses:

        return jsonify({
            "success": False,
            "message":
                "Only Received or Cancelled status is allowed."
        }), 400

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        # ----------------------------------------------------
        # Find purchase order
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT *
            FROM purchase_orders
            WHERE id = %s
            AND user_id = %s
            """,
            (
                order_id,
                session["user_id"]
            )
        )

        order = cursor.fetchone()

        if not order:

            return jsonify({
                "success": False,
                "message":
                    "Purchase order not found."
            }), 404

        # ----------------------------------------------------
        # Only Pending orders can be updated
        # ----------------------------------------------------

        if order["status"] != "Pending":

            return jsonify({
                "success": False,
                "message":
                    "Only pending orders can be updated."
            }), 400

        # ----------------------------------------------------
        # Update purchase order status
        # ----------------------------------------------------

        cursor.execute(
            """
            UPDATE purchase_orders
            SET status = %s
            WHERE id = %s
            AND user_id = %s
            """,
            (
                status,
                order_id,
                session["user_id"]
            )
        )

        # ----------------------------------------------------
        # If changed to Received,
        # increase stock
        # ----------------------------------------------------

        if status == "Received":

            cursor.execute(
                """
                SELECT id
                FROM stock
                WHERE user_id = %s
                AND LOWER(product_name) = LOWER(%s)
                """,
                (
                    session["user_id"],
                    order["product_name"]
                )
            )

            product = cursor.fetchone()

            if not product:

                connection.rollback()

                return jsonify({
                    "success": False,
                    "message":
                        "Product does not exist in stock."
                }), 400

            cursor.execute(
                """
                UPDATE stock
                SET quantity = quantity + %s
                WHERE id = %s
                AND user_id = %s
                """,
                (
                    order["quantity"],
                    product["id"],
                    session["user_id"]
                )
            )

            refresh_low_stock(
                cursor,
                connection,
                session["user_id"],
                product["id"]
            )

        connection.commit()

        return jsonify({
            "success": True,
            "message":
                "Purchase order updated successfully."
        })

    except Error as error:

        if connection:
            connection.rollback()

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()



# ============================================================
# SALES API - GET
# ============================================================

@app.get("/api/sales")
@login_required
def get_sales():

    search = request.args.get(
        "search",
        ""
    ).strip()

    try:

        page = max(
            int(request.args.get("page", 1)),
            1
        )

    except ValueError:

        page = 1

    limit = 25

    offset = (page - 1) * limit

    keyword = f"%{search}%"

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT COUNT(*) AS total
            FROM sales
            WHERE user_id = %s
            AND product_name LIKE %s
            """,
            (
                session["user_id"],
                keyword
            )
        )

        total = cursor.fetchone()["total"]

        cursor.execute(
            """
            SELECT *
            FROM sales
            WHERE user_id = %s
            AND product_name LIKE %s
            ORDER BY sale_date DESC
            LIMIT %s OFFSET %s
            """,
            (
                session["user_id"],
                keyword,
                limit,
                offset
            )
        )

        sales = cursor.fetchall()

        return jsonify({
            "success": True,
            "sales": sales,
            "total": total,
            "page": page,
            "pages": (total + limit - 1) // limit
        })

    except Error as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# SALES API - ADD
# ============================================================

@app.post("/api/sales")
@login_required
def add_sale():

    data = request.get_json() or {}

    product_name = data.get(
        "product_name",
        ""
    ).strip()

    try:

        quantity = int(
            data.get("quantity", 0)
        )

        unit_price = float(
            data.get("unit_price", 0)
        )

    except (ValueError, TypeError):

        return jsonify({
            "success": False,
            "message": "Invalid sales values."
        }), 400

    if not product_name:

        return jsonify({
            "success": False,
            "message": "Product name is required."
        }), 400

    if quantity <= 0 or unit_price < 0:

        return jsonify({
            "success": False,
            "message": "Invalid quantity or price."
        }), 400

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        # ----------------------------------------------------
        # Find product
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT *
            FROM stock
            WHERE user_id = %s
            AND LOWER(product_name) = LOWER(%s)
            """,
            (
                session["user_id"],
                product_name
            )
        )

        product = cursor.fetchone()

        if not product:

            return jsonify({
                "success": False,
                "message": "Product not found."
            }), 404

        # ----------------------------------------------------
        # Check available stock
        # ----------------------------------------------------

        if product["quantity"] < quantity:

            return jsonify({
                "success": False,
                "message":
                    f"Only {product['quantity']} units are available."
            }), 400

        # ----------------------------------------------------
        # Calculate sale
        # ----------------------------------------------------

        total_amount = quantity * unit_price

        # ----------------------------------------------------
        # Insert sale
        # ----------------------------------------------------

        cursor.execute(
            """
            INSERT INTO sales
            (
                user_id,
                product_name,
                quantity,
                unit_price,
                total_amount
            )
            VALUES
            (
                %s,
                %s,
                %s,
                %s,
                %s
            )
            """,
            (
                session["user_id"],
                product["product_name"],
                quantity,
                unit_price,
                total_amount
            )
        )

        # ----------------------------------------------------
        # Reduce stock
        # ----------------------------------------------------

        cursor.execute(
            """
            UPDATE stock
            SET quantity = quantity - %s
            WHERE id = %s
            AND user_id = %s
            """,
            (
                quantity,
                product["id"],
                session["user_id"]
            )
        )

        connection.commit()

        # ----------------------------------------------------
        # Refresh low-stock status
        # ----------------------------------------------------

        refresh_low_stock(
            cursor,
            connection,
            session["user_id"],
            product["id"]
        )

        return jsonify({
            "success": True,
            "message": "Sale recorded and stock updated."
        })

    except Error as error:

        if connection:
            connection.rollback()

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# LOW STOCK API
# ============================================================

@app.get("/api/low-stock")
@login_required
def get_low_stock():

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT *
            FROM stock
            WHERE user_id = %s
            AND quantity <= minimum_stock
            ORDER BY quantity ASC
            """,
            (
                session["user_id"],
            )
        )

        products = cursor.fetchall()

        return jsonify({
            "success": True,
            "products": products
        })

    except Error as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# REPORT API
# ============================================================

@app.get("/api/reports")
@login_required
def get_reports():

    today = today_ist().isoformat()

    from_date = request.args.get(
        "from_date",
        today
    )

    to_date = request.args.get(
        "to_date",
        today
    )

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        # ----------------------------------------------------
        # Sales summary
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_sales,
                COALESCE(SUM(quantity), 0)
                    AS units_sold,
                COALESCE(SUM(total_amount), 0)
                    AS revenue
            FROM sales
            WHERE user_id = %s
            AND DATE(sale_date)
            BETWEEN %s AND %s
            """,
            (
                session["user_id"],
                from_date,
                to_date
            )
        )

        sales_summary = cursor.fetchone()

        # ----------------------------------------------------
        # Purchase summary
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_orders,
                COALESCE(SUM(quantity), 0)
                    AS units_ordered,
                COALESCE(SUM(total_amount), 0)
                    AS purchase_value
            FROM purchase_orders
            WHERE user_id = %s
            AND DATE(order_date)
            BETWEEN %s AND %s
            """,
            (
                session["user_id"],
                from_date,
                to_date
            )
        )

        purchase_summary = cursor.fetchone()

        # ----------------------------------------------------
        # Sales records
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT *
            FROM sales
            WHERE user_id = %s
            AND DATE(sale_date)
            BETWEEN %s AND %s
            ORDER BY sale_date DESC
            LIMIT 100
            """,
            (
                session["user_id"],
                from_date,
                to_date
            )
        )

        sales_records = cursor.fetchall()

        # ----------------------------------------------------
        # Purchase records
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT *
            FROM purchase_orders
            WHERE user_id = %s
            AND DATE(order_date)
            BETWEEN %s AND %s
            ORDER BY order_date DESC
            LIMIT 100
            """,
            (
                session["user_id"],
                from_date,
                to_date
            )
        )

        purchase_records = cursor.fetchall()

        # ----------------------------------------------------
        # Current inventory
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_products,
                COALESCE(
                    SUM(quantity * price),
                    0
                ) AS inventory_value
            FROM stock
            WHERE user_id = %s
            """,
            (
                session["user_id"],
            )
        )

        inventory = cursor.fetchone()

        return jsonify({
            "success": True,
            "from_date": from_date,
            "to_date": to_date,
            "sales_summary": sales_summary,
            "purchase_summary": purchase_summary,
            "inventory": inventory,
            "sales_records": sales_records,
            "purchase_records": purchase_records
        })

    except Error as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# ADMIN DASHBOARD API
# ============================================================

@app.get("/api/admin/dashboard")
@admin_required
def admin_dashboard_api():

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        # ----------------------------------------------------
        # Total users
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT COUNT(*) AS total_users
            FROM users
            WHERE role = 'user'
            """
        )

        total_users = cursor.fetchone()["total_users"]

        # ----------------------------------------------------
        # Total products
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT COUNT(*) AS total_products
            FROM stock
            """
        )

        total_products = cursor.fetchone()["total_products"]

        # ----------------------------------------------------
        # Inventory value
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT
                COALESCE(
                    SUM(quantity * price),
                    0
                ) AS inventory_value
            FROM stock
            """
        )

        inventory_value = cursor.fetchone()["inventory_value"]

        # ----------------------------------------------------
        # Low stock
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT COUNT(*) AS low_stock
            FROM stock
            WHERE quantity <= minimum_stock
            """
        )

        low_stock = cursor.fetchone()["low_stock"]

        # ----------------------------------------------------
        # Suppliers
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT COUNT(*) AS suppliers
            FROM suppliers
            """
        )

        suppliers = cursor.fetchone()["suppliers"]

        # ----------------------------------------------------
        # Purchase orders
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT COUNT(*) AS orders
            FROM purchase_orders
            """
        )

        orders = cursor.fetchone()["orders"]

        # ----------------------------------------------------
        # Sales and revenue
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT
                COUNT(*) AS sales,
                COALESCE(
                    SUM(total_amount),
                    0
                ) AS revenue
            FROM sales
            """
        )

        sales = cursor.fetchone()

        # ----------------------------------------------------
        # Recent users
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT
                id,
                email,
                role,
                status,
                created_at,
                last_login
            FROM users
            ORDER BY created_at DESC
            LIMIT 8
            """
        )

        recent_users = cursor.fetchall()

        # ----------------------------------------------------
        # Recent sales
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT
                sales.*,
                users.email
            FROM sales
            JOIN users
                ON sales.user_id = users.id
            ORDER BY sale_date DESC
            LIMIT 8
            """
        )

        recent_sales = cursor.fetchall()

        # ----------------------------------------------------
        # System-wide low stock
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT
                stock.*,
                users.email
            FROM stock
            JOIN users
                ON stock.user_id = users.id
            WHERE stock.quantity <= stock.minimum_stock
            ORDER BY stock.quantity ASC
            LIMIT 8
            """
        )

        low_stock_items = cursor.fetchall()

        return jsonify({
            "success": True,

            "stats": {
                "users": total_users,
                "products": total_products,
                "inventory_value": inventory_value,
                "low_stock": low_stock,
                "suppliers": suppliers,
                "orders": orders,
                "sales": sales["sales"],
                "revenue": sales["revenue"]
            },

            "recent_users": recent_users,
            "recent_sales": recent_sales,
            "low_stock_items": low_stock_items
        })

    except Error as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# ADMIN USERS API
# ============================================================

@app.get("/api/admin/users")
@admin_required
def admin_users():

    search = request.args.get(
        "search",
        ""
    ).strip()

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        keyword = f"%{search}%"

        cursor.execute(
            """
            SELECT

                u.id,
                u.email,
                u.role,
                u.status,
                u.created_at,
                u.last_login,

                (
                    SELECT COUNT(*)
                    FROM stock s
                    WHERE s.user_id = u.id
                ) AS products,

                (
                    SELECT COUNT(*)
                    FROM suppliers sp
                    WHERE sp.user_id = u.id
                ) AS suppliers,

                (
                    SELECT COUNT(*)
                    FROM purchase_orders po
                    WHERE po.user_id = u.id
                ) AS orders,

                (
                    SELECT COUNT(*)
                    FROM sales sa
                    WHERE sa.user_id = u.id
                ) AS sales

            FROM users u

            WHERE u.email LIKE %s

            ORDER BY u.created_at DESC
            """,
            (
                keyword,
            )
        )

        users = cursor.fetchall()

        return jsonify({
            "success": True,
            "users": users
        })

    except Error as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# ADMIN SELECTED USER DETAILS API
# ============================================================

@app.get("/api/admin/users/<int:user_id>")
@admin_required
def admin_user_details(user_id):

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor(
            dictionary=True
        )

        # ----------------------------------------------------
        # User
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT
                id,
                email,
                role,
                status,
                created_at,
                last_login
            FROM users
            WHERE id = %s
            """,
            (
                user_id,
            )
        )

        user = cursor.fetchone()

        if not user:

            return jsonify({
                "success": False,
                "message": "User not found."
            }), 404

        # ----------------------------------------------------
        # Products
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT *
            FROM stock
            WHERE user_id = %s
            ORDER BY id DESC
            LIMIT 100
            """,
            (
                user_id,
            )
        )

        products = cursor.fetchall()

        # ----------------------------------------------------
        # Suppliers
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT *
            FROM suppliers
            WHERE user_id = %s
            ORDER BY id DESC
            LIMIT 100
            """,
            (
                user_id,
            )
        )

        supplier_list = cursor.fetchall()

        # ----------------------------------------------------
        # Purchase orders
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT *
            FROM purchase_orders
            WHERE user_id = %s
            ORDER BY order_date DESC
            LIMIT 100
            """,
            (
                user_id,
            )
        )

        orders = cursor.fetchall()

        # ----------------------------------------------------
        # Sales
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT *
            FROM sales
            WHERE user_id = %s
            ORDER BY sale_date DESC
            LIMIT 100
            """,
            (
                user_id,
            )
        )

        sales_list = cursor.fetchall()

        # ----------------------------------------------------
        # Low stock
        # ----------------------------------------------------

        cursor.execute(
            """
            SELECT *
            FROM stock
            WHERE user_id = %s
            AND quantity <= minimum_stock
            ORDER BY quantity ASC
            """,
            (
                user_id,
            )
        )

        low_stock_items = cursor.fetchall()

        return jsonify({
            "success": True,
            "user": user,
            "products": products,
            "suppliers": supplier_list,
            "orders": orders,
            "sales": sales_list,
            "low_stock": low_stock_items
        })

    except Error as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# CONTACT API
# ============================================================

@app.post("/api/contact")
def contact():

    data = request.get_json() or {}

    name = data.get(
        "name",
        ""
    ).strip()

    email = data.get(
        "email",
        ""
    ).strip()

    message = data.get(
        "message",
        ""
    ).strip()

    if not name or not email or not message:

        return jsonify({
            "success": False,
            "message": "Please complete all fields."
        }), 400

    connection = None
    cursor = None

    try:

        connection = get_connection()

        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO contact_messages
            (
                name,
                email,
                message
            )
            VALUES
            (
                %s,
                %s,
                %s
            )
            """,
            (
                name,
                email,
                message
            )
        )

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Message sent successfully."
        })

    except Error as error:

        if connection:
            connection.rollback()

        return jsonify({
            "success": False,
            "message": str(error)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ============================================================
# ERROR HANDLERS
# ============================================================

@app.errorhandler(404)
def page_not_found(error):

    if request.path.startswith("/api/"):

        return jsonify({
            "success": False,
            "message": "API endpoint not found."
        }), 404

    return render_template(
        "index.html"
    ), 404


# ============================================================
# APPLICATION START
# ============================================================

if __name__ == "__main__":

    app.run(
        debug=True,
        host="127.0.0.1",
        port=5000
    )