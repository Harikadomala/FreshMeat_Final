
from flask import (
    Flask, send_from_directory, jsonify, request,
    session, Response
)
import os
from functools import wraps
import mysql.connector
from mysql.connector import Error as MySQLError
from mysql.connector import IntegrityError as MySQLIntegrityError
from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)
from werkzeug.utils import secure_filename

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_FOLDER = os.path.join(BASE_DIR, "frontend")
UPLOAD_FOLDER = "/tmp/seller_uploads"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

SECRET_KEY = os.environ.get("FRESHMEAT_SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError("FRESHMEAT_SECRET_KEY is not configured!")

app.secret_key = SECRET_KEY
app.config["SESSION_COOKIE_NAME"] = "seller_session"
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = False

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


# ---------------- PRODUCT IMAGE HELPER ----------------

def read_product_image(uploaded_file):
    if not uploaded_file or not uploaded_file.filename:
        return None, None

    filename = secure_filename(uploaded_file.filename)

    if "." not in filename:
        raise ValueError("Please upload a valid image.")

    extension = filename.rsplit(".", 1)[1].lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError(
            "Only PNG, JPG, JPEG and WEBP images are allowed."
        )

    image_data = uploaded_file.read()

    if not image_data:
        raise ValueError("The uploaded image is empty.")

    mime_types = {
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "webp": "image/webp"
    }

    return image_data, mime_types[extension]


# ---------------- MYSQL DATABASE ----------------

MYSQL_CONFIG = {
    "host": os.environ.get(
        "SELLER_DB_HOST",
        os.environ.get("DB_HOST", "localhost")
    ),
    "port": int(os.environ.get(
        "SELLER_DB_PORT",
        os.environ.get("DB_PORT", "3306")
    )),
    "user": os.environ.get(
        "SELLER_DB_USER",
        os.environ.get("DB_USER", "root")
    ),
    "password": os.environ.get(
        "SELLER_DB_PASSWORD",
        os.environ.get("DB_PASSWORD", "")
    ),
    "database": os.environ.get("SELLER_DB_NAME", "railway"),
    "autocommit": False
}


def get_db():
    return mysql.connector.connect(**MYSQL_CONFIG)


def setup_database():
    connection = get_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sellers (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                full_name VARCHAR(255) NOT NULL,
                shop_name VARCHAR(255) NOT NULL,
                phone VARCHAR(20) NOT NULL,
                email VARCHAR(255) NOT NULL UNIQUE,
                password VARCHAR(255) NOT NULL,
                business_type VARCHAR(255),
                fssai_number VARCHAR(100),
                pan_number VARCHAR(100),
                city VARCHAR(100),
                state VARCHAR(100),
                pincode VARCHAR(20),
                address TEXT,
                status VARCHAR(50) DEFAULT 'Pending',
                reason VARCHAR(500) DEFAULT '',
                aadhaar_file VARCHAR(500),
                pan_file VARCHAR(500),
                fssai_file VARCHAR(500),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                seller_id BIGINT NOT NULL,
                name VARCHAR(255) NOT NULL,
                description TEXT,
                category VARCHAR(100),
                price DECIMAL(10,2) NOT NULL,
                quantity DECIMAL(10,2) NOT NULL DEFAULT 0,
                quantity_unit VARCHAR(30) DEFAULT 'kg',
                image VARCHAR(500) DEFAULT '',
                image_data MEDIUMBLOB NULL,
                image_mime_type VARCHAR(100) NULL,
                status VARCHAR(50) DEFAULT 'Active',
                reason VARCHAR(500) DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NULL,
                FOREIGN KEY (seller_id) REFERENCES sellers(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                customer_name VARCHAR(255) NOT NULL,
                customer_phone VARCHAR(20) NOT NULL,
                customer_address TEXT NOT NULL,
                total_amount DECIMAL(10,2) NOT NULL DEFAULT 0,
                order_status VARCHAR(50) DEFAULT 'Pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS order_items (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                order_id INT NOT NULL,
                product_id BIGINT NOT NULL,
                seller_id BIGINT NOT NULL,
                quantity DECIMAL(10,2) NOT NULL,
                price DECIMAL(10,2) NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders(id),
                FOREIGN KEY (product_id) REFERENCES products(id),
                FOREIGN KEY (seller_id) REFERENCES sellers(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                seller_id BIGINT NOT NULL,
                title VARCHAR(255) NOT NULL,
                message TEXT NOT NULL,
                is_read TINYINT(1) DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (seller_id) REFERENCES sellers(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS return_requests (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                order_id INT NOT NULL,
                order_item_id INT NOT NULL,
                product_id INT NOT NULL,
                seller_id BIGINT NOT NULL,
                customer_name VARCHAR(255) NOT NULL,
                customer_phone VARCHAR(20) NOT NULL,
                customer_address TEXT,
                quantity DECIMAL(10,2) NOT NULL,
                reason TEXT NOT NULL,
                status VARCHAR(50) DEFAULT 'Requested',
                seller_note TEXT,
                item_condition VARCHAR(100) DEFAULT '',
                rider_name VARCHAR(255) DEFAULT '',
                rider_phone VARCHAR(20) DEFAULT '',
                rider_status VARCHAR(50) DEFAULT 'Not Assigned',
                restocked TINYINT(1) DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NULL,
                FOREIGN KEY (order_id) REFERENCES orders(id),
                FOREIGN KEY (order_item_id) REFERENCES order_items(id),
                FOREIGN KEY (product_id) REFERENCES products(id),
                FOREIGN KEY (seller_id) REFERENCES sellers(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                order_id INT NOT NULL,
                product_id INT NOT NULL,
                seller_id BIGINT NOT NULL,
                customer_name VARCHAR(255) NOT NULL,
                rating INT NOT NULL,
                comment TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY unique_order_product (order_id, product_id),
                FOREIGN KEY (order_id) REFERENCES orders(id),
                FOREIGN KEY (product_id) REFERENCES products(id),
                FOREIGN KEY (seller_id) REFERENCES sellers(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS seller_riders (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                seller_id BIGINT NOT NULL,
                rider_name VARCHAR(255) NOT NULL,
                phone VARCHAR(20) NOT NULL,
                vehicle_number VARCHAR(100),
                vehicle_type VARCHAR(100),
                photo VARCHAR(500) DEFAULT '',
                availability VARCHAR(50) DEFAULT 'Available',
                source_rider_id BIGINT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (seller_id) REFERENCES sellers(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS rider_assignments (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                seller_id BIGINT NOT NULL,
                order_id INT NOT NULL,
                rider_id BIGINT NOT NULL,
                delivery_status VARCHAR(50) DEFAULT 'Assigned',
                assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                picked_up_at TIMESTAMP NULL,
                delivered_at TIMESTAMP NULL,
                FOREIGN KEY (seller_id) REFERENCES sellers(id),
                FOREIGN KEY (order_id) REFERENCES orders(id),
                FOREIGN KEY (rider_id) REFERENCES seller_riders(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS seller_order_actions (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                seller_id BIGINT NOT NULL,
                order_id INT NOT NULL,
                status VARCHAR(50) DEFAULT 'Pending',
                UNIQUE KEY unique_seller_order (seller_id, order_id),
                FOREIGN KEY (seller_id) REFERENCES sellers(id),
                FOREIGN KEY (order_id) REFERENCES orders(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS seller_invoices (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                invoice_number VARCHAR(100) NOT NULL UNIQUE,
                seller_id BIGINT NOT NULL,
                order_id BIGINT NOT NULL,
                customer_name VARCHAR(255) NOT NULL,
                customer_phone VARCHAR(20),
                customer_address TEXT,
                subtotal DECIMAL(10,2) NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY unique_seller_invoice (seller_id, order_id),
                FOREIGN KEY (seller_id) REFERENCES sellers(id),
                FOREIGN KEY (order_id) REFERENCES orders(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS seller_invoice_items (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                invoice_id BIGINT NOT NULL,
                order_item_id BIGINT NOT NULL,
                product_id BIGINT NOT NULL,
                product_name VARCHAR(255) NOT NULL,
                quantity DECIMAL(10,2) NOT NULL,
                unit_price DECIMAL(10,2) NOT NULL,
                line_total DECIMAL(10,2) NOT NULL,
                FOREIGN KEY (invoice_id) REFERENCES seller_invoices(id),
                FOREIGN KEY (order_item_id) REFERENCES order_items(id),
                FOREIGN KEY (product_id) REFERENCES products(id)
            )
        """)

        # Migrate existing databases without deleting existing data.
        cursor.execute("SHOW COLUMNS FROM products LIKE 'image_data'")
        if not cursor.fetchone():
            cursor.execute("""
                ALTER TABLE products
                ADD COLUMN image_data MEDIUMBLOB NULL
            """)

        cursor.execute(
            "SHOW COLUMNS FROM products LIKE 'image_mime_type'"
        )
        if not cursor.fetchone():
            cursor.execute("""
                ALTER TABLE products
                ADD COLUMN image_mime_type VARCHAR(100) NULL
            """)

        cursor.execute(
            "SHOW COLUMNS FROM seller_riders LIKE 'source_rider_id'"
        )
        if not cursor.fetchone():
            cursor.execute("""
                ALTER TABLE seller_riders
                ADD COLUMN source_rider_id BIGINT NULL
            """)

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()


# ---------------- COMMON HELPERS ----------------

def get_seller_id():
    return session.get("seller_id")


def request_value(key, default=""):
    if request.is_json:
        data = request.get_json(silent=True) or {}
        return data.get(key, default)

    return request.form.get(key, default)


def seller_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        seller_id = session.get("seller_id")

        if not seller_id:
            return jsonify({
                "error": "Please log in first."
            }), 401

        connection = get_db()
        cursor = connection.cursor(dictionary=True)

        try:
            cursor.execute("""
                SELECT id, status
                FROM sellers
                WHERE id = %s
            """, (seller_id,))

            seller = cursor.fetchone()

        finally:
            cursor.close()
            connection.close()

        if not seller:
            session.clear()
            return jsonify({
                "error": "Seller account not found."
            }), 403

        if str(seller.get("status", "")).strip().lower() not in (
            "active", "approved"
        ):
            session.clear()
            return jsonify({
                "error": "Your account is waiting for Admin approval."
            }), 403

        return function(*args, **kwargs)

    return wrapper


# ---------------- FRONTEND ----------------

@app.route("/")
@app.route("/seller")
@app.route("/seller/")
def home():
    return send_from_directory(FRONTEND_FOLDER, "index.html")


@app.route("/<path:filename>")
@app.route("/seller/<path:filename>")
def frontend_files(filename):
    return send_from_directory(FRONTEND_FOLDER, filename)


@app.route("/uploads/<path:filename>")
def uploaded_images(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)


@app.route("/api/test")
def test():
    return jsonify({
        "message": "FreshMeet seller backend is running successfully!"
    })


# ---------------- SELLER REGISTRATION ----------------

@app.route("/api/seller/register", methods=["POST"])
def register_seller():
    data = request.get_json(silent=True) or {}

    required = [
        "name", "shop", "phone", "email",
        "password", "category", "city", "state",
        "address", "pincode"
    ]

    if any(
        not str(data.get(field, "")).strip()
        for field in required
    ):
        return jsonify({
            "error": "Please fill all required fields."
        }), 400

    if len(data["password"]) < 6:
        return jsonify({
            "error": "Password must contain at least 6 characters."
        }), 400

    connection = get_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            INSERT INTO sellers (
                full_name, shop_name, phone, email, password,
                business_type, fssai_number, pan_number,
                city, state, pincode, address, status, reason
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, 'Pending', ''
            )
        """, (
            data["name"].strip(),
            data["shop"].strip(),
            data["phone"].strip(),
            data["email"].strip().lower(),
            generate_password_hash(data["password"]),
            data["category"].strip(),
            data.get("fssai", ""),
            data.get("pan", ""),
            data["city"].strip(),
            data["state"].strip(),
            data["pincode"].strip(),
            data["address"].strip()
        ))

        connection.commit()

        return jsonify({
            "message": (
                "Registration successful. "
                "Your account is waiting for Admin approval."
            )
        }), 201

    except MySQLIntegrityError:
        connection.rollback()
        return jsonify({
            "error": "This email is already registered."
        }), 409

    except MySQLError as error:
        connection.rollback()
        print("Registration error:", error)
        return jsonify({
            "error": "Database error during registration."
        }), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- SELLER LOGIN ----------------

@app.route("/api/seller/login", methods=["POST"])
def seller_login():
    data = request.get_json(silent=True) or {}

    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not email or not password:
        return jsonify({
            "error": "Enter your email and password."
        }), 400

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT * FROM sellers WHERE email = %s",
            (email,)
        )
        seller = cursor.fetchone()

        if not seller or not check_password_hash(
            seller["password"], password
        ):
            return jsonify({
                "error": "Invalid email or password."
            }), 401

        if str(seller.get("status", "")).strip().lower() not in (
            "active", "approved"
        ):
            return jsonify({
                "error": "Your account is waiting for Admin approval."
            }), 403

        session.clear()
        session["seller_id"] = seller["id"]

        return jsonify({
            "message": "Login successful.",
            "seller": {
                "id": seller["id"],
                "name": seller["full_name"],
                "shop": seller["shop_name"],
                "email": seller["email"]
            }
        })

    except MySQLError as error:
        print("Login error:", error)
        return jsonify({
            "error": "Unable to log in."
        }), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- SELLER LOGOUT ----------------

@app.route("/api/seller/logout", methods=["POST"])
def seller_logout():
    session.clear()
    return jsonify({
        "message": "Logged out successfully."
    })


# ---------------- SELLER PROFILE ----------------

@app.route("/api/seller/me", methods=["GET"])
@seller_required
def seller_profile():
    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                id, full_name, phone, email, shop_name,
                business_type, address, city, state,
                pincode, fssai_number, pan_number, status, created_at
            FROM sellers
            WHERE id = %s
        """, (get_seller_id(),))

        seller = cursor.fetchone()
        return jsonify({"seller": seller})

    except MySQLError as error:
        print("Profile error:", error)
        return jsonify({
            "error": "Unable to load profile."
        }), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- DASHBOARD ANALYTICS ----------------

@app.route("/api/seller/stats", methods=["GET"])
@seller_required
def seller_stats():
    connection = get_db()
    cursor = connection.cursor(dictionary=True)
    seller_id = get_seller_id()

    try:
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM products
            WHERE seller_id = %s
        """, (seller_id,))
        products = cursor.fetchone()["total"]

        cursor.execute("""
            SELECT COUNT(DISTINCT order_id) AS total
            FROM order_items
            WHERE seller_id = %s
        """, (seller_id,))
        orders = cursor.fetchone()["total"]

        cursor.execute("""
            SELECT COUNT(DISTINCT oi.order_id) AS total
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            WHERE oi.seller_id = %s
              AND LOWER(TRIM(o.order_status)) = 'pending'
        """, (seller_id,))
        pending = cursor.fetchone()["total"]

        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM notifications
            WHERE seller_id = %s AND is_read = 0
        """, (seller_id,))
        notifications = cursor.fetchone()["total"]

        cursor.execute("""
            SELECT COALESCE(SUM(oi.quantity * oi.price), 0) AS total
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            WHERE oi.seller_id = %s
              AND LOWER(TRIM(o.order_status)) = 'delivered'
        """, (seller_id,))
        revenue = cursor.fetchone()["total"]

        cursor.execute("""
            SELECT COALESCE(SUM(oi.quantity * oi.price), 0) AS total
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            WHERE oi.seller_id = %s
              AND LOWER(TRIM(o.order_status)) = 'delivered'
              AND DATE(o.created_at) = CURDATE()
        """, (seller_id,))
        today_sales = cursor.fetchone()["total"]

        cursor.execute("""
            SELECT COALESCE(SUM(oi.quantity * oi.price), 0) AS total
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            WHERE oi.seller_id = %s
              AND LOWER(TRIM(o.order_status)) = 'delivered'
              AND YEAR(o.created_at) = YEAR(CURDATE())
              AND MONTH(o.created_at) = MONTH(CURDATE())
        """, (seller_id,))
        month_sales = cursor.fetchone()["total"]

        cursor.execute("""
            SELECT id, name, category, price, quantity
            FROM products
            WHERE seller_id = %s AND quantity <= 5
            ORDER BY quantity ASC
        """, (seller_id,))
        low_stock_products = cursor.fetchall()

        cursor.execute("""
            SELECT
                DATE(o.created_at) AS sale_date,
                COALESCE(SUM(oi.quantity * oi.price), 0) AS total
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            WHERE oi.seller_id = %s
              AND LOWER(TRIM(o.order_status)) = 'delivered'
              AND DATE(o.created_at) >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)
            GROUP BY DATE(o.created_at)
            ORDER BY sale_date ASC
        """, (seller_id,))
        chart_rows = cursor.fetchall()

        sales_chart = [
            {
                "date": str(row["sale_date"]),
                "amount": float(row["total"])
            }
            for row in chart_rows
        ]

        return jsonify({
            "products": products,
            "orders": orders,
            "pending": pending,
            "notifications": notifications,
            "revenue": float(revenue),
            "today_sales": float(today_sales),
            "month_sales": float(month_sales),
            "low_stock_count": len(low_stock_products),
            "low_stock_products": low_stock_products,
            "sales_chart": sales_chart
        })

    except MySQLError as error:
        print("Dashboard error:", error)
        return jsonify({
            "error": "Unable to load dashboard analytics."
        }), 500

    finally:
        cursor.close()
        connection.close()

# ============================================================
# PART 2 - PRODUCT MANAGEMENT, ORDERS AND RIDERS
# ============================================================

# ---------------- PRODUCT IMAGE DISPLAY ----------------

@app.route("/product-image/<int:product_id>")
def product_image(product_id):
    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT image_data, image_mime_type
            FROM products
            WHERE id = %s
        """, (product_id,))

        product = cursor.fetchone()

        if not product or not product.get("image_data"):
            return "Image not found", 404

        return Response(
            product["image_data"],
            mimetype=product.get("image_mime_type") or "image/jpeg",
            headers={"Cache-Control": "public, max-age=3600"}
        )

    finally:
        cursor.close()
        connection.close()


# ---------------- GET SELLER PRODUCTS ----------------

@app.route("/api/seller/products", methods=["GET"])
@seller_required
def get_products():
    seller_id = get_seller_id()

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                id,
                seller_id,
                name,
                description,
                category,
                price,
                quantity,
                quantity_unit,
                image,
                CASE
                    WHEN image_data IS NOT NULL THEN
                        CONCAT('/product-image/', id)
                    ELSE image
                END AS image_url
            FROM products
            WHERE seller_id = %s
            ORDER BY id DESC
        """, (seller_id,))

        products = cursor.fetchall()

        for product in products:
            if product.get("price") is not None:
                product["price"] = float(product["price"])

            if product.get("quantity") is not None:
                product["quantity"] = float(product["quantity"])

        return jsonify({"success": True, "products": products})

    except Exception as e:
        print("GET PRODUCTS ERROR:", e)
        return jsonify({"success": False, "message": "Unable to load products"}), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- ADD PRODUCT ----------------

@app.route("/api/seller/products", methods=["POST"])
@seller_required
def add_product():
    seller_id = get_seller_id()

    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()
    category = request.form.get("category", "").strip()
    price = request.form.get("price")
    quantity = request.form.get("quantity")
    quantity_unit = request.form.get("quantity_unit", "kg").strip()

    if not name or not price or quantity is None:
        return jsonify({
            "success": False,
            "message": "Product name, price and quantity are required"
        }), 400

    try:
        price = float(price)
        quantity = float(quantity)

        if price <= 0 or quantity < 0:
            raise ValueError("Invalid price or quantity")

    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "message": "Enter a valid price and quantity"
        }), 400

    image_data = None
    image_mime_type = None

    if "image" in request.files:
        uploaded_image = request.files["image"]

        if uploaded_image and uploaded_image.filename:
            try:
                image_data, image_mime_type = read_product_image(uploaded_image)
            except ValueError as e:
                return jsonify({"success": False, "message": str(e)}), 400

    connection = get_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            INSERT INTO products (
                seller_id,
                name,
                description,
                category,
                price,
                quantity,
                quantity_unit,
                image,
                image_data,
                image_mime_type
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            seller_id,
            name,
            description,
            category,
            price,
            quantity,
            quantity_unit,
            None,
            image_data,
            image_mime_type
        ))

        product_id = cursor.lastrowid

        if image_data:
            cursor.execute("""
                UPDATE products
                SET image = %s
                WHERE id = %s AND seller_id = %s
            """, (
                f"/product-image/{product_id}",
                product_id,
                seller_id
            ))

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Product added successfully",
            "product_id": product_id,
            "image": f"/product-image/{product_id}" if image_data else None
        }), 201

    except Exception as e:
        connection.rollback()
        print("ADD PRODUCT ERROR:", e)
        return jsonify({
            "success": False,
            "message": "Unable to add product"
        }), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- UPDATE PRODUCT ----------------

@app.route("/api/seller/products/<int:product_id>", methods=["PUT"])
@seller_required
def update_product(product_id):
    seller_id = get_seller_id()

    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()
    category = request.form.get("category", "").strip()
    price = request.form.get("price")
    quantity = request.form.get("quantity")
    quantity_unit = request.form.get("quantity_unit", "kg").strip()

    if not name or price is None or quantity is None:
        return jsonify({
            "success": False,
            "message": "Product name, price and quantity are required"
        }), 400

    try:
        price = float(price)
        quantity = float(quantity)

        if price <= 0 or quantity < 0:
            raise ValueError("Invalid values")

    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "message": "Enter valid price and quantity"
        }), 400

    image_data = None
    image_mime_type = None

    if "image" in request.files:
        uploaded_image = request.files["image"]

        if uploaded_image and uploaded_image.filename:
            try:
                image_data, image_mime_type = read_product_image(uploaded_image)
            except ValueError as e:
                return jsonify({"success": False, "message": str(e)}), 400

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT id
            FROM products
            WHERE id = %s AND seller_id = %s
        """, (product_id, seller_id))

        if not cursor.fetchone():
            return jsonify({
                "success": False,
                "message": "Product not found"
            }), 404

        cursor.execute("""
            UPDATE products
            SET
                name = %s,
                description = %s,
                category = %s,
                price = %s,
                quantity = %s,
                quantity_unit = %s,
                image_data = COALESCE(%s, image_data),
                image_mime_type = COALESCE(%s, image_mime_type),
                image = CASE
                    WHEN %s IS NOT NULL THEN %s
                    ELSE image
                END
            WHERE id = %s AND seller_id = %s
        """, (
            name,
            description,
            category,
            price,
            quantity,
            quantity_unit,
            image_data,
            image_mime_type,
            image_data,
            f"/product-image/{product_id}",
            product_id,
            seller_id
        ))

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Product updated successfully"
        })

    except Exception as e:
        connection.rollback()
        print("UPDATE PRODUCT ERROR:", e)
        return jsonify({
            "success": False,
            "message": "Unable to update product"
        }), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- DELETE PRODUCT ----------------

@app.route("/api/seller/products/<int:product_id>", methods=["DELETE"])
@seller_required
def delete_product(product_id):
    seller_id = get_seller_id()

    connection = get_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            DELETE FROM products
            WHERE id = %s AND seller_id = %s
        """, (product_id, seller_id))

        if cursor.rowcount == 0:
            connection.rollback()
            return jsonify({
                "success": False,
                "message": "Product not found"
            }), 404

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Product deleted successfully"
        })

    except Exception as e:
        connection.rollback()
        print("DELETE PRODUCT ERROR:", e)
        return jsonify({
            "success": False,
            "message": "Unable to delete product"
        }), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- SELLER ORDERS ----------------

@app.route("/api/seller/orders", methods=["GET"])
@seller_required
def get_seller_orders():
    seller_id = get_seller_id()

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                o.id AS order_id,
                o.customer_name,
                o.customer_phone,
                o.customer_address,
                o.total_amount,
                o.order_status AS status,
                o.created_at,

                oi.id AS order_item_id,
                oi.product_id,
                oi.quantity,
                oi.price,

                p.name AS product_name,

                ra.rider_id,
                ra.delivery_status AS rider_delivery_status,
                sr.rider_name AS rider_name

            FROM orders o

            JOIN order_items oi
                ON oi.order_id = o.id

            JOIN products p
                ON p.id = oi.product_id

            LEFT JOIN rider_assignments ra
                ON ra.order_id = o.id
                AND ra.seller_id = %s

            LEFT JOIN seller_riders sr
                ON sr.id = ra.rider_id

            WHERE p.seller_id = %s

            ORDER BY o.created_at DESC
        """, (seller_id, seller_id))

        orders = cursor.fetchall()

        for order in orders:
            for field in ("total_amount", "price", "quantity"):
                if order.get(field) is not None:
                    order[field] = float(order[field])

            if order.get("created_at"):
                order["created_at"] = str(order["created_at"])

        return jsonify({
            "success": True,
            "orders": orders
        })

    except Exception as e:
        print("SELLER ORDERS ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to load orders"
        }), 500

    finally:
        cursor.close()
        connection.close()



# ---------------- GET AVAILABLE RIDERS ----------------

@app.route("/api/seller/riders", methods=["GET"])
@seller_required
def get_riders():
    seller_id = get_seller_id()
    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        # Get approved and verified riders from Rider Portal
        cursor.execute("""
            SELECT rider_id, full_name, phone, vehicle_number
            FROM riders
            WHERE LOWER(TRIM(status)) = 'approved'
              AND verification_submitted = 1
            ORDER BY full_name
        """)
        approved_riders = cursor.fetchall()

        # Sync approved riders into this seller's rider list
        for rider in approved_riders:
            cursor.execute("""
                SELECT id
                FROM seller_riders
                WHERE seller_id = %s AND source_rider_id = %s
            """, (seller_id, rider["rider_id"]))

            if not cursor.fetchone():
                cursor.execute("""
                    INSERT INTO seller_riders
                    (seller_id, source_rider_id, rider_name,
                     phone, vehicle_number, availability)
                    VALUES (%s, %s, %s, %s, %s, 'Available')
                """, (
                    seller_id,
                    rider["rider_id"],
                    rider["full_name"],
                    rider["phone"],
                    rider["vehicle_number"]
                ))

        connection.commit()

        # Get this seller's riders
        cursor.execute("""
            SELECT
                sr.id,
                sr.source_rider_id,
                sr.rider_name,
                sr.phone,
                sr.vehicle_number,
                sr.availability
            FROM seller_riders sr
            WHERE sr.seller_id = %s
            ORDER BY sr.rider_name
        """, (seller_id,))

        riders = cursor.fetchall()

        # Check whether each rider has an active assignment
        for rider in riders:
            cursor.execute("""
                SELECT COUNT(*) AS active_count
                FROM rider_assignments
                WHERE rider_id = %s
                  AND seller_id = %s
                  AND delivery_status IN (
                      'Assigned', 'Pending', 'Accepted',
                      'Picked Up', 'On the Way'
                  )
            """, (rider["id"], seller_id))

            active_count = cursor.fetchone()["active_count"]
            rider["is_available"] = active_count == 0

        return jsonify({
            "success": True,
            "riders": riders
        })

    except Exception as e:
        connection.rollback()
        print("GET RIDERS ERROR:", e)
        return jsonify({
            "success": False,
            "message": "Unable to load riders"
        }), 500

    finally:
        cursor.close()
        connection.close()



# ---------------- ADD SELLER RIDER ----------------

@app.route("/api/seller/riders", methods=["POST"])
@seller_required
def add_seller_rider():
    seller_id = get_seller_id()
    data = request.get_json() or {}

    full_name = str(
        data.get("full_name") or data.get("rider_name") or ""
    ).strip()

    phone = str(data.get("phone") or "").strip()
    vehicle_number = str(data.get("vehicle_number") or "").strip()

    if not full_name or not phone:
        return jsonify({
            "success": False,
            "message": "Rider name and phone are required"
        }), 400

    connection = get_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            INSERT INTO seller_riders
            (seller_id, source_rider_id, rider_name,
             phone, vehicle_number, availability)
            VALUES (%s, NULL, %s, %s, %s, 'Available')
        """, (
            seller_id,
            full_name,
            phone,
            vehicle_number or None
        ))

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Rider added successfully"
        })

    except Exception as e:
        connection.rollback()
        print("ADD SELLER RIDER ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to add rider"
        }), 500

    finally:
        cursor.close()
        connection.close()





# ---------------- ACCEPT SELLER ORDER ----------------

@app.route("/api/seller/orders/<int:order_id>/accept", methods=["POST"])
@seller_required
def accept_seller_order(order_id):
    seller_id = get_seller_id()

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT o.order_status
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            JOIN products p ON p.id = oi.product_id
            WHERE o.id = %s
              AND p.seller_id = %s
            LIMIT 1
        """, (order_id, seller_id))

        order = cursor.fetchone()

        if not order:
            return jsonify({
                "success": False,
                "message": "Order not found for this seller"
            }), 404

        current_status = str(
            order["order_status"] or ""
        ).strip().lower()

        if current_status != "pending":
            return jsonify({
                "success": False,
                "message": f"Order cannot be accepted. Current status: {order['order_status']}"
            }), 400

        cursor.execute("""
            UPDATE orders
            SET order_status = 'Accepted'
            WHERE id = %s
              AND LOWER(TRIM(order_status)) = 'pending'
        """, (order_id,))

        if cursor.rowcount == 0:
            connection.rollback()
            return jsonify({
                "success": False,
                "message": "Order status could not be updated"
            }), 400

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Order accepted successfully",
            "status": "Accepted"
        })

    except Exception as e:
        connection.rollback()
        print("ACCEPT ORDER ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to accept order"
        }), 500

    finally:
        cursor.close()
        connection.close()


# ============================================================
# PART 3 - RIDER ASSIGNMENTS, INVOICES, NOTIFICATIONS,
# RETURNS, PASSWORD, REVIEWS AND SERVER STARTUP
# ============================================================


# ---------------- ASSIGN RIDER TO ORDER ----------------
@app.route(
    "/api/seller/orders/<int:order_id>/assign-rider",
    methods=["POST"]
)
@seller_required
def assign_rider_to_order(order_id):
    seller_id = get_seller_id()
    data = request.get_json() or {}

    rider_id = data.get("rider_id")

    if not rider_id:
        return jsonify({
            "success": False,
            "message": "Please select a rider"
        }), 400

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        # Check that this order belongs to this seller
        cursor.execute("""
            SELECT o.id
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            WHERE o.id = %s AND oi.seller_id = %s
            LIMIT 1
        """, (order_id, seller_id))

        if not cursor.fetchone():
            return jsonify({
                "success": False,
                "message": "Order not found"
            }), 404

        # Get the seller's selected rider
        cursor.execute("""
            SELECT id, availability
            FROM seller_riders
            WHERE id = %s AND seller_id = %s
        """, (rider_id, seller_id))

        rider = cursor.fetchone()

        if not rider:
            return jsonify({
                "success": False,
                "message": "Rider not found"
            }), 404

        if str(rider["availability"] or "").strip().lower() != "available":
            return jsonify({
                "success": False,
                "message": "This rider is not available"
            }), 400

        # Check whether this rider has another active delivery
        cursor.execute("""
            SELECT id
            FROM rider_assignments
            WHERE rider_id = %s
              AND seller_id = %s
              AND order_id != %s
              AND delivery_status IN (
                  'Assigned', 'Pending', 'Accepted',
                  'Picked Up', 'On the Way'
              )
            LIMIT 1
        """, (rider["id"], seller_id, order_id))

        if cursor.fetchone():
            return jsonify({
                "success": False,
                "message": "This rider already has an active delivery"
            }), 400

        # Check whether this order already has an assignment
        cursor.execute("""
            SELECT id
            FROM rider_assignments
            WHERE order_id = %s AND seller_id = %s
            LIMIT 1
        """, (order_id, seller_id))

        existing_assignment = cursor.fetchone()

        if existing_assignment:
            cursor.execute("""
                UPDATE rider_assignments
                SET rider_id = %s,
                    delivery_status = 'Assigned',
                    rejection_reason = NULL
                WHERE id = %s
            """, (rider["id"], existing_assignment["id"]))
        else:
            cursor.execute("""
                INSERT INTO rider_assignments
                (seller_id, order_id, rider_id, delivery_status)
                VALUES (%s, %s, %s, 'Assigned')
            """, (seller_id, order_id, rider["id"]))

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Rider assigned successfully"
        })

    except Exception as e:
        connection.rollback()
        print("ASSIGN RIDER ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to assign rider"
        }), 500

    finally:
        cursor.close()
        connection.close()



# ---------------- GET RIDER ASSIGNMENTS ----------------

@app.route("/api/seller/rider-assignments", methods=["GET"])
@seller_required
def get_rider_assignments():
    seller_id = get_seller_id()

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                ra.id AS assignment_id,
                ra.order_id,
                ra.rider_id,
                ra.delivery_status,
                ra.rejection_reason,

                sr.rider_name AS rider_name,
                sr.phone AS rider_phone,

                o.order_status AS order_status,
                o.total_amount,
                o.created_at

            FROM rider_assignments ra

            LEFT JOIN seller_riders sr
                ON sr.id = ra.rider_id
                AND sr.seller_id = ra.seller_id

            LEFT JOIN orders o
                ON o.id = ra.order_id

            WHERE ra.seller_id = %s

            ORDER BY ra.id DESC
        """, (seller_id,))

        assignments = cursor.fetchall()

        for item in assignments:
            if item.get("total_amount") is not None:
                item["total_amount"] = float(item["total_amount"])

            if item.get("created_at"):
                item["created_at"] = str(item["created_at"])

        return jsonify({
            "success": True,
            "assignments": assignments
        })

    except Exception as e:
        print("RIDER ASSIGNMENTS ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to load rider assignments"
        }), 500

    finally:
        cursor.close()
        connection.close()




# ---------------- UPDATE RIDER ASSIGNMENT STATUS ----------------

@app.route(
    "/api/seller/rider-assignments/<int:assignment_id>",
    methods=["PUT", "POST"]
)
@seller_required
def update_rider_assignment(assignment_id):
    seller_id = get_seller_id()
    data = request.get_json(silent=True) or {}

    delivery_status = str(
        data.get("delivery_status") or data.get("status") or ""
    ).strip()

    rejection_reason = data.get("rejection_reason")

    allowed_statuses = [
        "Assigned",
        "Pending",
        "Accepted",
        "Picked Up",
        "On the Way",
        "Delivered",
        "Rejected"
    ]

    if delivery_status not in allowed_statuses:
        return jsonify({
            "success": False,
            "message": "Invalid delivery status"
        }), 400

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        # Confirm this assignment belongs to the logged-in seller.
        cursor.execute("""
            SELECT id, order_id, delivery_status
            FROM rider_assignments
            WHERE id = %s AND seller_id = %s
        """, (assignment_id, seller_id))

        assignment = cursor.fetchone()

        if not assignment:
            return jsonify({
                "success": False,
                "message": "Assignment not found"
            }), 404

        # Update rider delivery status and timestamps.
        cursor.execute("""
            UPDATE rider_assignments
            SET
                delivery_status = %s,
                rejection_reason = %s,
                picked_up_at = CASE
                    WHEN %s = 'Picked Up' AND picked_up_at IS NULL
                    THEN NOW()
                    ELSE picked_up_at
                END,
                delivered_at = CASE
                    WHEN %s = 'Delivered' AND delivered_at IS NULL
                    THEN NOW()
                    ELSE delivered_at
                END
            WHERE id = %s AND seller_id = %s
        """, (
            delivery_status,
            rejection_reason,
            delivery_status,
            delivery_status,
            assignment_id,
            seller_id
        ))

        # Mark the actual order as Delivered.
        if delivery_status == "Delivered":
            cursor.execute("""
                UPDATE orders
                SET order_status = 'Delivered'
                WHERE id = %s
            """, (assignment["order_id"],))

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Delivery status updated successfully",
            "delivery_status": delivery_status
        })

    except Exception as e:
        connection.rollback()
        print("UPDATE ASSIGNMENT ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to update delivery status"
        }), 500

    finally:
        cursor.close()
        connection.close()




# ---------------- GENERATE / GET INVOICE ----------------

@app.route("/api/seller/orders/<int:order_id>/invoice", methods=["GET", "POST"])
@seller_required
def seller_invoice(order_id):
    seller_id = get_seller_id()

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        # Get order and customer details
        cursor.execute("""
            SELECT
                o.id AS order_id,
                o.customer_name,
                o.customer_phone,
                o.customer_address,
                o.created_at,
                o.order_status
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            WHERE o.id = %s
              AND oi.seller_id = %s
            LIMIT 1
        """, (order_id, seller_id))

        order = cursor.fetchone()

        # Check whether the order exists
        if not order:
            return jsonify({
                "success": False,
                "message": "Order not found"
            }), 404

        # Invoice can only be generated after delivery
        if str(order["order_status"] or "").strip().lower() != "delivered":
            return jsonify({
                "success": False,
                "message": "Invoice can only be generated after delivery."
            }), 400

        # Get only this seller's products in the order
        cursor.execute("""
            SELECT
                oi.id AS order_item_id,
                oi.product_id,
                oi.quantity,
                oi.price,
                p.name AS product_name
            FROM order_items oi
            JOIN products p ON p.id = oi.product_id
            WHERE oi.order_id = %s
              AND oi.seller_id = %s
        """, (order_id, seller_id))

        items = cursor.fetchall()

        if not items:
            return jsonify({
                "success": False,
                "message": "No products found for this order"
            }), 404

        subtotal = sum(
            float(item["quantity"] or 0) * float(item["price"] or 0)
            for item in items
        )

        # Check whether an invoice already exists
        cursor.execute("""
            SELECT id, invoice_number, created_at
            FROM seller_invoices
            WHERE seller_id = %s AND order_id = %s
            LIMIT 1
        """, (seller_id, order_id))

        invoice = cursor.fetchone()

        if not invoice:
            invoice_number = f"FM-{seller_id}-{order_id}"

            # Save invoice
            cursor.execute("""
                INSERT INTO seller_invoices (
                    invoice_number,
                    seller_id,
                    order_id,
                    customer_name,
                    customer_phone,
                    customer_address,
                    subtotal
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (
                invoice_number,
                seller_id,
                order_id,
                order["customer_name"],
                order["customer_phone"],
                order["customer_address"],
                subtotal
            ))

            invoice_id = cursor.lastrowid

            # Save invoice products
            for item in items:
                quantity = float(item["quantity"] or 0)
                price = float(item["price"] or 0)

                cursor.execute("""
                    INSERT INTO seller_invoice_items (
                        invoice_id,
                        order_item_id,
                        product_id,
                        product_name,
                        quantity,
                        unit_price,
                        line_total
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """, (
                    invoice_id,
                    item["order_item_id"],
                    item["product_id"],
                    item["product_name"],
                    quantity,
                    price,
                    quantity * price
                ))

            connection.commit()

            cursor.execute("""
                SELECT id, invoice_number, created_at
                FROM seller_invoices
                WHERE id = %s
            """, (invoice_id,))

            invoice = cursor.fetchone()

        else:
            invoice_id = invoice["id"]

            # Load previously saved invoice items
            cursor.execute("""
                SELECT
                    order_item_id,
                    product_id,
                    product_name,
                    quantity,
                    unit_price AS price,
                    line_total
                FROM seller_invoice_items
                WHERE invoice_id = %s
            """, (invoice_id,))

            items = cursor.fetchall()

            subtotal = sum(
                float(item["line_total"] or 0)
                for item in items
            )

        # Convert database values for JSON
        for item in items:
            item["quantity"] = float(item["quantity"] or 0)
            item["price"] = float(item["price"] or 0)

            if "line_total" in item:
                item["line_total"] = float(item["line_total"] or 0)

        invoice_date = invoice["created_at"]

        if invoice_date:
            invoice_date = str(invoice_date)

        return jsonify({
            "success": True,
            "invoice": {
                "invoice_id": invoice["id"],
                "invoice_number": invoice["invoice_number"],
                "order_id": order["order_id"],
                "seller_id": seller_id,
                "customer_id": None,
                "customer_name": order["customer_name"],
                "customer_phone": order["customer_phone"],
                "customer_address": order["customer_address"],
                "date": invoice_date,
                "total_amount": subtotal,
                "items": items
            }
        })

    except Exception as e:
        connection.rollback()
        print("INVOICE ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to generate invoice"
        }), 500

    finally:
        cursor.close()
        connection.close()



# ---------------- SELLER NOTIFICATIONS ----------------

@app.route("/api/seller/notifications", methods=["GET"])
@seller_required
def get_seller_notifications():
    seller_id = get_seller_id()

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT *
            FROM notifications
            WHERE seller_id = %s
            ORDER BY id DESC
            LIMIT 100
        """, (seller_id,))

        notifications = cursor.fetchall()

        for notification in notifications:
            for key, value in notification.items():
                if hasattr(value, "isoformat"):
                    notification[key] = value.isoformat()

        return jsonify({
            "success": True,
            "notifications": notifications
        })

    except Exception as e:
        print("NOTIFICATIONS ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to load notifications"
        }), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- MARK NOTIFICATION AS READ ----------------

@app.route(
    "/api/seller/notifications/<int:notification_id>/read",
    methods=["POST", "PUT"]
)
@seller_required
def mark_notification_read(notification_id):
    seller_id = get_seller_id()

    connection = get_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            UPDATE notifications
            SET is_read = 1
            WHERE id = %s AND seller_id = %s
        """, (notification_id, seller_id))

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Notification marked as read"
        })

    except Exception as e:
        connection.rollback()
        print("MARK NOTIFICATION ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to update notification"
        }), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- MARK ALL NOTIFICATIONS AS READ ----------------

@app.route("/api/seller/notifications/read-all", methods=["POST"])
@seller_required
def mark_all_notifications_read():
    seller_id = get_seller_id()

    connection = get_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            UPDATE notifications
            SET is_read = 1
            WHERE seller_id = %s
        """, (seller_id,))

        connection.commit()

        return jsonify({
            "success": True,
            "message": "All notifications marked as read"
        })

    except Exception as e:
        connection.rollback()
        print("READ ALL NOTIFICATIONS ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to update notifications"
        }), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- GET SELLER RETURNS ----------------

@app.route("/api/seller/returns", methods=["GET"])
@seller_required
def get_seller_returns():
    seller_id = get_seller_id()

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                rr.*,
                p.name AS product_name,
                o.id AS order_id
            FROM return_requests rr
            LEFT JOIN products p
                ON p.id = rr.product_id
            LEFT JOIN orders o
                ON o.id = rr.order_id
            WHERE p.seller_id = %s
            ORDER BY rr.id DESC
        """, (seller_id,))

        returns = cursor.fetchall()

        for item in returns:
            for key, value in item.items():
                if hasattr(value, "isoformat"):
                    item[key] = value.isoformat()

        return jsonify({
            "success": True,
            "returns": returns
        })

    except Exception as e:
        print("GET RETURNS ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to load return requests"
        }), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- UPDATE RETURN REQUEST ----------------

@app.route(
    "/api/seller/returns/<int:return_id>",
    methods=["PUT", "POST"]
)
@seller_required
def update_seller_return(return_id):
    seller_id = get_seller_id()
    data = request.get_json(silent=True) or {}

    status = data.get("status", "").strip()
    allowed_statuses = ["Approved", "Rejected", "Pending"]

    if status not in allowed_statuses:
        return jsonify({
            "success": False,
            "message": "Invalid return status"
        }), 400

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT rr.id
            FROM return_requests rr
            JOIN products p ON p.id = rr.product_id
            WHERE rr.id = %s AND p.seller_id = %s
        """, (return_id, seller_id))

        if not cursor.fetchone():
            return jsonify({
                "success": False,
                "message": "Return request not found"
            }), 404

        cursor.execute("""
            UPDATE return_requests
            SET status = %s
            WHERE id = %s
        """, (status, return_id))

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Return request updated"
        })

    except Exception as e:
        connection.rollback()
        print("UPDATE RETURN ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to update return request"
        }), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- CHANGE SELLER PASSWORD ----------------

@app.route("/api/seller/change-password", methods=["POST"])
@seller_required
def change_seller_password():
    from werkzeug.security import check_password_hash, generate_password_hash

    seller_id = get_seller_id()
    data = request.get_json(silent=True) or {}

    current_password = data.get("current_password", "")
    new_password = data.get("new_password", "")
    confirm_password = data.get("confirm_password", "")

    if not current_password or not new_password:
        return jsonify({
            "success": False,
            "message": "Please enter your current and new password"
        }), 400

    if len(new_password) < 8:
        return jsonify({
            "success": False,
            "message": "New password must contain at least 8 characters"
        }), 400

    if new_password != confirm_password:
        return jsonify({
            "success": False,
            "message": "New passwords do not match"
        }), 400

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT password
            FROM sellers
            WHERE id = %s
        """, (seller_id,))

        seller = cursor.fetchone()

        if not seller:
            return jsonify({
                "success": False,
                "message": "Seller account not found"
            }), 404

        stored_password = seller["password"]

        password_valid = False

        try:
            password_valid = check_password_hash(
                stored_password,
                current_password
            )
        except Exception:
            password_valid = False

        # Support older accounts that may still have plain-text passwords.
        if not password_valid:
            password_valid = stored_password == current_password

        if not password_valid:
            return jsonify({
                "success": False,
                "message": "Current password is incorrect"
            }), 400

        new_password_hash = generate_password_hash(new_password)

        cursor.execute("""
            UPDATE sellers
            SET password = %s
            WHERE id = %s
        """, (new_password_hash, seller_id))

        connection.commit()

        return jsonify({
            "success": True,
            "message": "Password changed successfully"
        })

    except Exception as e:
        connection.rollback()
        print("CHANGE PASSWORD ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to change password"
        }), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- GET SELLER REVIEWS ----------------

@app.route("/api/seller/reviews", methods=["GET"])
@seller_required
def get_seller_reviews():
    seller_id = get_seller_id()

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                rv.*,
                p.name AS product_name
            FROM reviews rv
            JOIN products p ON p.id = rv.product_id
            WHERE p.seller_id = %s
            ORDER BY rv.id DESC
        """, (seller_id,))

        reviews = cursor.fetchall()

        for review in reviews:
            for key, value in review.items():
                if hasattr(value, "isoformat"):
                    review[key] = value.isoformat()

        return jsonify({
            "success": True,
            "reviews": reviews
        })

    except Exception as e:
        print("REVIEWS ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to load reviews"
        }), 500

    finally:
        cursor.close()
        connection.close()


# ---------------- GET CUSTOMER ORDER DETAILS ----------------

@app.route("/api/seller/customer-orders", methods=["GET"])
@seller_required
def get_customer_orders():
    seller_id = get_seller_id()

    connection = get_db()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                o.id AS order_id,
                o.customer_name,
                o.customer_phone,
                o.customer_address,
                o.order_status AS status,
                o.total_amount,
                o.created_at,
                oi.id AS order_item_id,
                oi.product_id,
                oi.quantity,
                oi.price,
                p.name AS product_name
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            JOIN products p ON p.id = oi.product_id
            WHERE oi.seller_id = %s
            ORDER BY o.created_at DESC
        """, (seller_id,))

        orders = cursor.fetchall()

        for order in orders:
            order["total_amount"] = float(order["total_amount"] or 0)
            order["quantity"] = float(order["quantity"] or 0)
            order["price"] = float(order["price"] or 0)

            if order.get("created_at"):
                order["created_at"] = str(order["created_at"])

        return jsonify({
            "success": True,
            "orders": orders
        })

    except Exception as e:
        connection.rollback()
        print("CUSTOMER ORDERS ERROR:", e)

        return jsonify({
            "success": False,
            "message": "Unable to load customer orders"
        }), 500

    finally:
        cursor.close()
        connection.close()



# ============================================================
# SERVER STARTUP
# ============================================================

if __name__ == "__main__":
    setup_database()

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )



