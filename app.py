"""Blood Bank & Donor Availability Portal - Flask 3.x Application Backend.

Implements Role-Based Access Control (RBAC), Werkzeug scrypt password hashing,
parameterized MySQL 8.0 queries via mysql-connector-python, stored procedure
invocation, trigger-backed donation logging, and explicit InnoDB ACID
transactions for atomic blood request approval.
"""

from datetime import date, timedelta
from functools import wraps
import os

from dotenv import load_dotenv
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
import mysql.connector
from mysql.connector import errorcode
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-blood-portal-secret-2026")

BLOOD_GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
GENDERS = ("Male", "Female", "Other")
URGENCIES = ("Critical", "Urgent", "Normal")


def get_db_connection():
    """Create and return a MySQL connection with autocommit disabled."""
    return mysql.connector.connect(
        host=os.environ.get("MYSQL_HOST", "127.0.0.1"),
        port=int(os.environ.get("MYSQL_PORT", "3306")),
        user=os.environ.get("MYSQL_USER", "root"),
        password=os.environ.get("MYSQL_PASSWORD", ""),
        database=os.environ.get("MYSQL_DB", "blood_bank_portal"),
        autocommit=False,
    )


def role_required(*allowed_roles):
    """Enforce session authentication and role-based access control."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            user_id = session.get("user_id")
            user_role = session.get("role")
            if not user_id or not user_role:
                flash("Please sign in to access that portal module.", "warning")
                return redirect(url_for("login"))
            if allowed_roles and user_role not in allowed_roles:
                flash(
                    f"Unauthorized access. Required role: {' / '.join(allowed_roles)}.",
                    "danger",
                )
                return redirect(dashboard_url_for_role(user_role))
            return view_func(*args, **kwargs)

        return wrapped

    return decorator


def dashboard_url_for_role(role: str) -> str:
    """Return the landing dashboard URL for a given RBAC role."""
    if role == "Admin":
        return url_for("admin_dashboard")
    if role == "Donor":
        return url_for("donor_dashboard")
    if role == "Hospital":
        return url_for("hospital_search")
    return url_for("home")


def close_resources(cursor, conn) -> None:
    """Safely close database cursor and connection."""
    if cursor is not None:
        cursor.close()
    if conn is not None and conn.is_connected():
        conn.close()


def rows_from_stored_result(result_cursor) -> list[dict]:
    """Normalize a stored_results() cursor into a list of dictionaries."""
    rows = result_cursor.fetchall()
    if not rows:
        return []
    if isinstance(rows[0], dict):
        return rows
    cols = result_cursor.column_names
    return [dict(zip(cols, row)) for row in rows]


@app.context_processor
def inject_globals():
    """Expose common constants and current user session info to all templates."""
    return {
        "blood_groups": BLOOD_GROUPS,
        "genders": GENDERS,
        "urgencies": URGENCIES,
        "current_user": {
            "user_id": session.get("user_id"),
            "full_name": session.get("full_name"),
            "email": session.get("email"),
            "role": session.get("role"),
            "city": session.get("city"),
        },
    }


# ============================================================================
# 1. PUBLIC HOME & AUTHENTICATION ROUTES
# ============================================================================


@app.route("/")
def home():
    """Home page with quick emergency search, 4 KPI cards, and 8-group stock tiles."""
    conn, cursor = None, None
    stats = {
        "bank_count": 0,
        "total_units": 0,
        "eligible_donors": 0,
        "fulfillment_rate": 0.0,
    }
    stock_tiles = [{"blood_group": bg, "units": 0} for bg in BLOOD_GROUPS]
    cities = ["Bengaluru", "Mysuru", "Hubballi", "Mangaluru"]

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT COUNT(*) AS cnt FROM blood_banks")
        stats["bank_count"] = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COALESCE(SUM(units_available), 0) AS total FROM blood_inventory")
        stats["total_units"] = int(cursor.fetchone()["total"])

        cursor.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM donors
            WHERE is_available = TRUE
              AND (last_donation_date IS NULL OR DATEDIFF(CURDATE(), last_donation_date) >= 90)
            """
        )
        stats["eligible_donors"] = cursor.fetchone()["cnt"]

        cursor.execute(
            """
            SELECT COUNT(*) AS total_req,
                   COALESCE(SUM(CASE WHEN status IN ('Approved', 'Fulfilled') THEN 1 ELSE 0 END), 0) AS ok_req
            FROM blood_requests
            """
        )
        req_row = cursor.fetchone()
        if req_row["total_req"] > 0:
            stats["fulfillment_rate"] = round(
                (req_row["ok_req"] / req_row["total_req"]) * 100, 1
            )

        cursor.execute(
            """
            SELECT blood_group, COALESCE(SUM(units_available), 0) AS total_units
            FROM blood_inventory
            GROUP BY blood_group
            """
        )
        totals_map = {row["blood_group"]: int(row["total_units"]) for row in cursor.fetchall()}
        stock_tiles = [
            {"blood_group": bg, "units": totals_map.get(bg, 0)} for bg in BLOOD_GROUPS
        ]

        cursor.execute("SELECT DISTINCT city FROM blood_banks ORDER BY city ASC")
        db_cities = [row["city"] for row in cursor.fetchall()]
        if db_cities:
            cities = db_cities
    except mysql.connector.OperationalError:
        flash("Database connection unavailable. Please verify MySQL 8.0 is running.", "warning")
    finally:
        close_resources(cursor, conn)

    return render_template("home.html", stats=stats, stock_tiles=stock_tiles, cities=cities)


@app.route("/register", methods=["GET", "POST"])
def register():
    """Register a new Donor or Hospital user account (and Donor medical profile)."""
    if request.method == "GET":
        return render_template("register.html", form_data={})

    full_name = request.form.get("full_name", "").strip()
    role = request.form.get("role", "Donor").strip()
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()
    city = request.form.get("city", "").strip()
    password = request.form.get("password", "")

    blood_group = request.form.get("blood_group", "").strip()
    age_raw = request.form.get("age", "").strip()
    weight_raw = request.form.get("weight", "").strip()
    gender = request.form.get("gender", "").strip()

    form_data = request.form.to_dict()

    if role not in ("Donor", "Hospital"):
        flash("Invalid account role selected. Allowed roles: Donor or Hospital.", "danger")
        return render_template("register.html", form_data=form_data), 400

    if not all([full_name, email, phone, city, password]):
        flash("All required account fields must be completed.", "danger")
        return render_template("register.html", form_data=form_data), 400

    if len(password) < 6:
        flash("Password must be at least 6 characters long.", "danger")
        return render_template("register.html", form_data=form_data), 400

    age = None
    weight = None
    if role == "Donor":
        if blood_group not in BLOOD_GROUPS or gender not in GENDERS:
            flash("Please select a valid Blood Group and Gender for donor registration.", "danger")
            return render_template("register.html", form_data=form_data), 400
        try:
            age = int(age_raw)
            weight = float(weight_raw)
        except ValueError:
            flash("Age must be a whole number and weight must be numeric.", "danger")
            return render_template("register.html", form_data=form_data), 400

    password_hash = generate_password_hash(password, method="scrypt")

    conn, cursor = None, None
    try:
        conn = get_db_connection()
        if not conn.in_transaction:
            conn.start_transaction()
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO users (full_name, email, password_hash, phone, role, city)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (full_name, email, password_hash, phone, role, city),
        )
        new_user_id = cursor.lastrowid

        if role == "Donor":
            cursor.execute(
                """
                INSERT INTO donors (user_id, blood_group, age, weight, gender, is_available, city)
                VALUES (%s, %s, %s, %s, %s, TRUE, %s)
                """,
                (new_user_id, blood_group, age, weight, gender, city),
            )

        conn.commit()
        flash(
            f"Account created for {full_name} ({role}). Please sign in to continue.",
            "success",
        )
        return redirect(url_for("login"))

    except mysql.connector.OperationalError:
        if conn:
            conn.rollback()
        flash("Database connection unavailable. Please retry shortly.", "warning")
        return render_template("register.html", form_data=form_data), 503

    except (mysql.connector.IntegrityError, mysql.connector.DatabaseError) as err:
        if conn:
            conn.rollback()
        if err.errno == errorcode.ER_DUP_ENTRY:
            flash(
                f"ERROR (IntegrityError 1062): An account with email '{email}' already exists.",
                "danger",
            )
        elif err.errno == 3819:
            flash(
                "ERROR (CHECK Constraint 3819): Donor eligibility requires Age 18-65 years and Weight >= 50.00 kg.",
                "danger",
            )
        else:
            flash(f"Registration integrity error: {err.msg}", "danger")
        return render_template("register.html", form_data=form_data), 400

    finally:
        close_resources(cursor, conn)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate user credentials against Werkzeug scrypt password hashes."""
    if request.method == "GET":
        if session.get("user_id") and session.get("role"):
            return redirect(dashboard_url_for_role(session["role"]))
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:
        flash("Please enter both email address and password.", "danger")
        return render_template("login.html"), 400

    conn, cursor = None, None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT user_id, full_name, email, password_hash, role, city
            FROM users
            WHERE email = %s
            """,
            (email,),
        )
        user = cursor.fetchone()

        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password. Please check your credentials.", "danger")
            return render_template("login.html"), 401

        session.clear()
        session["user_id"] = user["user_id"]
        session["full_name"] = user["full_name"]
        session["email"] = user["email"]
        session["role"] = user["role"]
        session["city"] = user["city"]

        flash(f"Welcome back, {user['full_name']} ({user['role']}).", "success")
        return redirect(dashboard_url_for_role(user["role"]))

    except mysql.connector.OperationalError:
        flash("Database connection unavailable. Please verify MySQL 8.0 is running.", "warning")
        return render_template("login.html"), 503

    finally:
        close_resources(cursor, conn)


@app.route("/logout")
def logout():
    """Clear user session and redirect to login."""
    session.clear()
    flash("You have been securely signed out.", "info")
    return redirect(url_for("login"))


# ============================================================================
# 2. DONOR MODULE ROUTES
# ============================================================================


@app.route("/donor/dashboard")
@role_required("Donor")
def donor_dashboard():
    """Donor medical profile, real-time availability toggle, and donation history."""
    conn, cursor = None, None
    donor = None
    donations = []
    next_eligible_info = {"date_str": "Eligible Now", "status_text": "Ready to Donate", "eligible": True}

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT d.donor_id, d.blood_group, d.age, d.weight, d.gender,
                   d.last_donation_date, d.is_available, d.city,
                   u.full_name, u.email, u.phone
            FROM donors d
            INNER JOIN users u ON d.user_id = u.user_id
            WHERE d.user_id = %s
            """,
            (session["user_id"],),
        )
        donor = cursor.fetchone()

        if donor:
            last_dt = donor["last_donation_date"]
            if last_dt is not None:
                if hasattr(last_dt, "date") and callable(last_dt.date):
                    last_dt = last_dt.date()
                eligible_dt = last_dt + timedelta(days=90)
                days_since = (date.today() - last_dt).days
                if days_since >= 90:
                    next_eligible_info = {
                        "date_str": eligible_dt.strftime("%Y-%m-%d"),
                        "status_text": "90-Day OK",
                        "eligible": True,
                    }
                else:
                    remaining = 90 - days_since
                    next_eligible_info = {
                        "date_str": eligible_dt.strftime("%Y-%m-%d"),
                        "status_text": f"{remaining} days remaining",
                        "eligible": False,
                    }

            cursor.execute(
                """
                SELECT dr.donation_id, bb.bank_name, dr.donation_date,
                       dr.units_donated, dr.hemoglobin_level
                FROM donation_records dr
                INNER JOIN blood_banks bb ON dr.bank_id = bb.bank_id
                WHERE dr.donor_id = %s
                ORDER BY dr.donation_date DESC, dr.donation_id DESC
                """,
                (donor["donor_id"],),
            )
            donations = cursor.fetchall()

    except mysql.connector.OperationalError:
        flash("Database connection unavailable.", "warning")
    finally:
        close_resources(cursor, conn)

    return render_template(
        "donor_dashboard.html",
        donor=donor,
        donations=donations,
        next_eligible=next_eligible_info,
    )


@app.route("/donor/toggle-availability", methods=["POST"])
@role_required("Donor")
def donor_toggle_availability():
    """Toggle real-time donor availability flag (supports JSON fetch and form POST)."""
    conn, cursor = None, None
    wants_json = request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest"

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT donor_id, is_available FROM donors WHERE user_id = %s",
            (session["user_id"],),
        )
        donor = cursor.fetchone()
        if not donor:
            if wants_json:
                return jsonify({"ok": False, "error": "Donor profile not found"}), 404
            flash("Donor profile not found.", "danger")
            return redirect(url_for("donor_dashboard"))

        if request.is_json and "is_available" in (request.get_json(silent=True) or {}):
            new_state = bool(request.get_json()["is_available"])
        else:
            new_state = not bool(donor["is_available"])

        cursor.execute(
            "UPDATE donors SET is_available = %s WHERE donor_id = %s",
            (new_state, donor["donor_id"]),
        )
        conn.commit()

        if wants_json:
            return jsonify({"ok": True, "is_available": new_state})

        status_label = "AVAILABLE" if new_state else "UNAVAILABLE"
        flash(f"Real-time donor availability updated to {status_label}.", "success")
        return redirect(url_for("donor_dashboard"))

    except mysql.connector.OperationalError:
        if conn:
            conn.rollback()
        if wants_json:
            return jsonify({"ok": False, "error": "Database unavailable"}), 503
        flash("Database connection unavailable.", "warning")
        return redirect(url_for("donor_dashboard"))

    finally:
        close_resources(cursor, conn)


@app.route("/donor/update-profile", methods=["POST"])
@role_required("Donor")
def donor_update_profile():
    """Update donor medical attributes with CHECK constraint error handling."""
    blood_group = request.form.get("blood_group", "").strip()
    gender = request.form.get("gender", "").strip()
    city = request.form.get("city", "").strip()
    phone = request.form.get("phone", "").strip()

    try:
        age = int(request.form.get("age", ""))
        weight = float(request.form.get("weight", ""))
    except ValueError:
        flash("Age and weight must be valid numbers.", "danger")
        return redirect(url_for("donor_dashboard"))

    if blood_group not in BLOOD_GROUPS or gender not in GENDERS or not city:
        flash("Please provide valid blood group, gender, and preferred city.", "danger")
        return redirect(url_for("donor_dashboard"))

    conn, cursor = None, None
    try:
        conn = get_db_connection()
        if not conn.in_transaction:
            conn.start_transaction()
        cursor = conn.cursor()

        cursor.execute(
            """
            UPDATE donors
            SET blood_group = %s, age = %s, weight = %s, gender = %s, city = %s
            WHERE user_id = %s
            """,
            (blood_group, age, weight, gender, city, session["user_id"]),
        )
        if phone:
            cursor.execute(
                "UPDATE users SET city = %s, phone = %s WHERE user_id = %s",
                (city, phone, session["user_id"]),
            )
        else:
            cursor.execute(
                "UPDATE users SET city = %s WHERE user_id = %s",
                (city, session["user_id"]),
            )

        conn.commit()
        session["city"] = city
        flash("Medical profile updated successfully.", "success")

    except mysql.connector.OperationalError:
        if conn:
            conn.rollback()
        flash("Database connection unavailable.", "warning")

    except (mysql.connector.IntegrityError, mysql.connector.DatabaseError) as err:
        if conn:
            conn.rollback()
        if err.errno == 3819:
            flash(
                "ERROR (CHECK Constraint 3819): Age must be 18-65 years and Weight >= 50.00 kg.",
                "danger",
            )
        else:
            flash(f"Integrity error updating profile: {err.msg}", "danger")

    finally:
        close_resources(cursor, conn)

    return redirect(url_for("donor_dashboard"))


# ============================================================================
# 3. HOSPITAL / EMERGENCY SEARCH & BLOOD REQUEST ROUTES
# ============================================================================


@app.route("/hospital/search")
def hospital_search():
    """Execute sp_search_available_blood(city, bg) for stocked banks & 90-day eligible donors."""
    city = (request.args.get("city") or session.get("city") or "Bengaluru").strip()
    bg = request.args.get("bg", "O-").strip()
    if bg not in BLOOD_GROUPS:
        bg = "O-"

    conn, cursor = None, None
    banks = []
    donors = []
    cities = ["Bengaluru", "Mysuru", "Hubballi", "Mangaluru"]

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.callproc("sp_search_available_blood", (city, bg))
        stored = [rows_from_stored_result(res) for res in cursor.stored_results()]
        if len(stored) >= 1:
            banks = stored[0]
        if len(stored) >= 2:
            donors = stored[1]

        cursor.execute("SELECT DISTINCT city FROM blood_banks ORDER BY city ASC")
        db_cities = [row["city"] for row in cursor.fetchall()]
        if db_cities:
            cities = db_cities

    except mysql.connector.OperationalError:
        flash("Database connection unavailable.", "warning")
    finally:
        close_resources(cursor, conn)

    return render_template(
        "hospital_search.html",
        city=city,
        bg=bg,
        banks=banks,
        donors=donors,
        cities=cities,
    )


@app.route("/hospital/request", methods=["POST"])
@role_required("Hospital", "Admin")
def submit_blood_request():
    """Submit a new prioritized blood requisition to a target blood bank."""
    patient_name = request.form.get("patient_name", "").strip()
    blood_group = request.form.get("blood_group", "").strip()
    urgency = request.form.get("urgency", "Normal").strip()
    search_city = request.form.get("search_city", "Bengaluru").strip()

    try:
        bank_id = int(request.form.get("bank_id", ""))
        units_required = int(request.form.get("units_required", ""))
    except ValueError:
        flash("Invalid blood bank or units required.", "danger")
        return redirect(url_for("hospital_search", city=search_city, bg=blood_group or "O-"))

    if not patient_name or blood_group not in BLOOD_GROUPS or urgency not in URGENCIES:
        flash("Please provide patient name, valid blood group, and urgency level.", "danger")
        return redirect(url_for("hospital_search", city=search_city, bg=blood_group or "O-"))

    conn, cursor = None, None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO blood_requests
                (requester_id, bank_id, patient_name, blood_group, units_required, urgency)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (session["user_id"], bank_id, patient_name, blood_group, units_required, urgency),
        )
        req_id = cursor.lastrowid
        conn.commit()
        flash(
            f"Blood request #{req_id} for {patient_name} ({units_required} units of {blood_group}, {urgency}) submitted with Pending status.",
            "success",
        )
        if session.get("role") == "Hospital":
            return redirect(url_for("hospital_requests"))
        return redirect(url_for("admin_requests"))

    except mysql.connector.OperationalError:
        if conn:
            conn.rollback()
        flash("Database connection unavailable.", "warning")

    except (mysql.connector.IntegrityError, mysql.connector.DatabaseError) as err:
        if conn:
            conn.rollback()
        if err.errno == 3819:
            flash("ERROR (CHECK Constraint 3819): Units required must be greater than 0.", "danger")
        elif err.errno == 1452:
            flash("ERROR (Foreign Key 1452): Referenced blood bank does not exist.", "danger")
        else:
            flash(f"Integrity error submitting request: {err.msg}", "danger")

    finally:
        close_resources(cursor, conn)

    return redirect(url_for("hospital_search", city=search_city, bg=blood_group))


@app.route("/hospital/requests")
@role_required("Hospital")
def hospital_requests():
    """View and track blood requests submitted by the logged-in hospital coordinator."""
    conn, cursor = None, None
    requests_list = []
    banks = []

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT br.request_id, br.patient_name, br.blood_group, br.units_required,
                   br.urgency, br.status, br.request_date,
                   bb.bank_name, bb.city, bb.contact_no
            FROM blood_requests br
            INNER JOIN blood_banks bb ON br.bank_id = bb.bank_id
            WHERE br.requester_id = %s
            ORDER BY FIELD(br.urgency, 'Critical', 'Urgent', 'Normal'), br.request_date DESC
            """,
            (session["user_id"],),
        )
        requests_list = cursor.fetchall()

        cursor.execute("SELECT bank_id, bank_name, city FROM blood_banks ORDER BY city, bank_name")
        banks = cursor.fetchall()

    except mysql.connector.OperationalError:
        flash("Database connection unavailable.", "warning")
    finally:
        close_resources(cursor, conn)

    return render_template(
        "hospital_requests.html",
        requests_list=requests_list,
        banks=banks,
    )


@app.route("/hospital/requests/cancel/<int:request_id>", methods=["POST"])
@role_required("Hospital")
def cancel_hospital_request(request_id: int):
    """Cancel a Pending blood request owned by the logged-in hospital."""
    conn, cursor = None, None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            DELETE FROM blood_requests
            WHERE request_id = %s AND requester_id = %s AND status = 'Pending'
            """,
            (request_id, session["user_id"]),
        )
        conn.commit()
        if cursor.rowcount > 0:
            flash(f"Pending request #{request_id} cancelled and removed.", "info")
        else:
            flash(
                f"Request #{request_id} could not be cancelled (already processed or not found).",
                "warning",
            )
    except mysql.connector.OperationalError:
        if conn:
            conn.rollback()
        flash("Database connection unavailable.", "warning")
    finally:
        close_resources(cursor, conn)

    return redirect(url_for("hospital_requests"))


@app.route("/blood-banks")
@role_required("Admin", "Donor", "Hospital")
def blood_banks_directory():
    """Role-aware Blood Banks directory view for Donors and Hospitals."""
    if session.get("role") == "Admin":
        return redirect(url_for("admin_inventory"))

    conn, cursor = None, None
    banks = []
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT bb.bank_id, bb.bank_name, bb.license_no, bb.address, bb.city, bb.contact_no,
                   COALESCE(SUM(bi.units_available), 0) AS total_units
            FROM blood_banks bb
            LEFT JOIN blood_inventory bi ON bb.bank_id = bi.bank_id
            GROUP BY bb.bank_id, bb.bank_name, bb.license_no, bb.address, bb.city, bb.contact_no
            ORDER BY bb.city, bb.bank_name
            """
        )
        banks = cursor.fetchall()
    except mysql.connector.OperationalError:
        flash("Database connection unavailable.", "warning")
    finally:
        close_resources(cursor, conn)

    return render_template("blood_banks.html", banks=banks)


@app.route("/requests")
@role_required("Admin", "Donor", "Hospital")
def requests_router():
    """Route the shared navbar Requests link to the appropriate role screen."""
    role = session.get("role")
    if role == "Admin":
        return redirect(url_for("admin_requests"))
    if role == "Hospital":
        return redirect(url_for("hospital_requests"))
    return redirect(url_for("hospital_search", city=session.get("city") or "Bengaluru"))


# ============================================================================
# 4. ADMINISTRATOR MODULE ROUTES
# ============================================================================


@app.route("/admin/dashboard")
@role_required("Admin")
def admin_dashboard():
    """Admin analytical overview: 4 KPIs, city shortage alerts (<5), urgency triage."""
    conn, cursor = None, None
    kpis = {
        "bank_count": 0,
        "total_units": 0,
        "critical_pending": 0,
        "shortage_alerts_count": 0,
    }
    shortage_alerts = []
    urgency_summary = []
    above_avg_banks = []
    top_donors = []
    stock_tiles = [{"blood_group": bg, "units": 0} for bg in BLOOD_GROUPS]

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT COUNT(*) AS cnt FROM blood_banks")
        kpis["bank_count"] = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COALESCE(SUM(units_available), 0) AS total FROM blood_inventory")
        kpis["total_units"] = int(cursor.fetchone()["total"])

        cursor.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM blood_requests
            WHERE urgency = 'Critical' AND status = 'Pending'
            """
        )
        kpis["critical_pending"] = cursor.fetchone()["cnt"]

        cursor.execute(
            """
            SELECT bb.city, bi.blood_group, SUM(bi.units_available) AS total_city_units,
                   COUNT(DISTINCT bb.bank_id) AS banks_stocking
            FROM blood_inventory bi
            INNER JOIN blood_banks bb ON bi.bank_id = bb.bank_id
            GROUP BY bb.city, bi.blood_group
            HAVING SUM(bi.units_available) < 5
            ORDER BY total_city_units ASC, bb.city ASC
            """
        )
        shortage_alerts = cursor.fetchall()
        kpis["shortage_alerts_count"] = len(shortage_alerts)

        cursor.execute(
            """
            SELECT urgency,
                   COUNT(*) AS total_requests,
                   SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END) AS pending_count,
                   SUM(CASE WHEN status = 'Approved' THEN 1 ELSE 0 END) AS approved_count,
                   SUM(CASE WHEN status = 'Fulfilled' THEN 1 ELSE 0 END) AS fulfilled_count
            FROM blood_requests
            GROUP BY urgency
            ORDER BY FIELD(urgency, 'Critical', 'Urgent', 'Normal')
            """
        )
        urgency_summary = cursor.fetchall()

        # Query 4 (Nested Subquery): Blood banks holding more total units than network average
        cursor.execute(
            """
            SELECT bb.bank_id, bb.bank_name, bb.city, SUM(bi.units_available) AS total_units
            FROM blood_banks bb
            INNER JOIN blood_inventory bi ON bb.bank_id = bi.bank_id
            GROUP BY bb.bank_id, bb.bank_name, bb.city
            HAVING SUM(bi.units_available) > (
                SELECT AVG(bank_total)
                FROM (SELECT SUM(units_available) AS bank_total
                      FROM blood_inventory GROUP BY bank_id) AS avg_calc
            )
            ORDER BY total_units DESC
            """
        )
        above_avg_banks = cursor.fetchall()

        # Query 5 (Correlated Subquery): Top active donors exceeding their blood group's average
        cursor.execute(
            """
            SELECT u.full_name, d.blood_group, d.city,
                   (SELECT SUM(dr.units_donated) FROM donation_records dr
                    WHERE dr.donor_id = d.donor_id) AS total_donated
            FROM donors d
            INNER JOIN users u ON d.user_id = u.user_id
            WHERE (SELECT COALESCE(SUM(dr1.units_donated), 0) FROM donation_records dr1
                   WHERE dr1.donor_id = d.donor_id) > (
                SELECT AVG(donor_sum)
                FROM (SELECT d2.donor_id, d2.blood_group, SUM(dr2.units_donated) AS donor_sum
                      FROM donors d2
                      INNER JOIN donation_records dr2 ON d2.donor_id = dr2.donor_id
                      GROUP BY d2.donor_id, d2.blood_group) AS bg_stats
                WHERE bg_stats.blood_group = d.blood_group
            )
            ORDER BY total_donated DESC, u.full_name ASC
            """
        )
        top_donors = cursor.fetchall()

        # Total blood units available per blood group across all cities
        cursor.execute(
            """
            SELECT blood_group, COALESCE(SUM(units_available), 0) AS total_units
            FROM blood_inventory
            GROUP BY blood_group
            """
        )
        totals_map = {row["blood_group"]: int(row["total_units"]) for row in cursor.fetchall()}
        stock_tiles = [
            {"blood_group": bg, "units": totals_map.get(bg, 0)} for bg in BLOOD_GROUPS
        ]

    except mysql.connector.OperationalError:
        flash("Database connection unavailable.", "warning")
    finally:
        close_resources(cursor, conn)

    return render_template(
        "admin_dashboard.html",
        kpis=kpis,
        shortage_alerts=shortage_alerts,
        urgency_summary=urgency_summary,
        above_avg_banks=above_avg_banks,
        top_donors=top_donors,
        stock_tiles=stock_tiles,
    )


@app.route("/admin/inventory")
@role_required("Admin")
def admin_inventory():
    """Blood Bank Directory & Real-Time Inventory CRUD management."""
    selected_bank_id = request.args.get("bank_id", type=int)

    conn, cursor = None, None
    banks = []
    inventory_rows = []
    selected_bank = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM blood_banks ORDER BY bank_id ASC")
        banks = cursor.fetchall()

        if selected_bank_id is None and banks:
            selected_bank_id = banks[0]["bank_id"]

        if selected_bank_id:
            selected_bank = next(
                (b for b in banks if b["bank_id"] == selected_bank_id), None
            )
            cursor.execute(
                """
                SELECT bi.inventory_id, bi.bank_id, bb.bank_name, bi.blood_group,
                       bi.units_available, bi.last_updated
                FROM blood_inventory bi
                INNER JOIN blood_banks bb ON bi.bank_id = bb.bank_id
                WHERE bi.bank_id = %s
                ORDER BY FIELD(bi.blood_group, 'O-','O+','A+','A-','B+','B-','AB+','AB-')
                """,
                (selected_bank_id,),
            )
            inventory_rows = cursor.fetchall()

    except mysql.connector.OperationalError:
        flash("Database connection unavailable.", "warning")
    finally:
        close_resources(cursor, conn)

    return render_template(
        "admin_inventory.html",
        banks=banks,
        inventory_rows=inventory_rows,
        selected_bank=selected_bank,
        selected_bank_id=selected_bank_id,
    )


@app.route("/admin/blood-banks/add", methods=["GET", "POST"])
@role_required("Admin")
def add_blood_bank():
    """Create a new blood bank record with IntegrityError 1062 handling."""
    if request.method == "GET":
        return render_template("add_blood_bank.html", form_data={})

    bank_name = request.form.get("bank_name", "").strip()
    license_no = request.form.get("license_no", "").strip()
    address = request.form.get("address", "").strip()
    city = request.form.get("city", "").strip()
    contact_no = request.form.get("contact_no", "").strip()
    email = request.form.get("email", "").strip().lower()
    form_data = request.form.to_dict()

    if not all([bank_name, license_no, address, city, contact_no, email]):
        flash("All blood bank fields are required.", "danger")
        return render_template("add_blood_bank.html", form_data=form_data), 400

    conn, cursor = None, None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO blood_banks (bank_name, license_no, address, city, contact_no, email)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (bank_name, license_no, address, city, contact_no, email),
        )
        conn.commit()
        flash(f"Blood bank '{bank_name}' ({license_no}) registered successfully.", "success")
        return redirect(url_for("admin_inventory"))

    except mysql.connector.IntegrityError as err:
        if conn:
            conn.rollback()
        if err.errno == errorcode.ER_DUP_ENTRY:
            err_lower = (err.msg or "").lower()
            if "license_no" in err_lower:
                flash(
                    f"ERROR (IntegrityError 1062 Caught): A blood bank with license number '{license_no}' already exists. "
                    "Transaction rolled back safely. No duplicate record was inserted; please verify the unique regulatory license number.",
                    "danger",
                )
            elif "email" in err_lower:
                flash(
                    f"ERROR (IntegrityError 1062 Caught): A blood bank with email '{email}' already exists. "
                    "Transaction rolled back safely.",
                    "danger",
                )
            else:
                flash(
                    f"ERROR (IntegrityError 1062 Caught): Duplicate license number '{license_no}' or email '{email}'. "
                    "Transaction rolled back safely.",
                    "danger",
                )
        else:
            flash(f"Data integrity violation: {err.msg}", "danger")
        return render_template("add_blood_bank.html", form_data=form_data), 409

    except mysql.connector.OperationalError:
        if conn:
            conn.rollback()
        flash("Database connection unavailable. Please retry shortly.", "warning")
        return render_template("add_blood_bank.html", form_data=form_data), 503

    finally:
        close_resources(cursor, conn)


@app.route("/admin/blood-banks/edit/<int:bank_id>", methods=["POST"])
@role_required("Admin")
def edit_blood_bank(bank_id: int):
    """Update an existing blood bank record."""
    bank_name = request.form.get("bank_name", "").strip()
    license_no = request.form.get("license_no", "").strip()
    address = request.form.get("address", "").strip()
    city = request.form.get("city", "").strip()
    contact_no = request.form.get("contact_no", "").strip()
    email = request.form.get("email", "").strip().lower()

    if not all([bank_name, license_no, address, city, contact_no, email]):
        flash("All blood bank fields are required for update.", "danger")
        return redirect(url_for("admin_inventory", bank_id=bank_id))

    conn, cursor = None, None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE blood_banks
            SET bank_name = %s, license_no = %s, address = %s,
                city = %s, contact_no = %s, email = %s
            WHERE bank_id = %s
            """,
            (bank_name, license_no, address, city, contact_no, email, bank_id),
        )
        conn.commit()
        flash(f"Blood bank #{bank_id} ('{bank_name}') updated successfully.", "success")

    except mysql.connector.IntegrityError as err:
        if conn:
            conn.rollback()
        if err.errno == errorcode.ER_DUP_ENTRY:
            flash(
                "ERROR (IntegrityError 1062 Caught): Duplicate license number or email address. Changes rolled back.",
                "danger",
            )
        else:
            flash(f"Integrity error updating blood bank: {err.msg}", "danger")

    except mysql.connector.OperationalError:
        if conn:
            conn.rollback()
        flash("Database connection unavailable.", "warning")

    finally:
        close_resources(cursor, conn)

    return redirect(url_for("admin_inventory", bank_id=bank_id))


@app.route("/admin/blood-banks/delete/<int:bank_id>", methods=["POST"])
@role_required("Admin")
def delete_blood_bank(bank_id: int):
    """Delete a blood bank; gracefully catches IntegrityError 1451 on audited links."""
    conn, cursor = None, None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM blood_banks WHERE bank_id = %s", (bank_id,))
        conn.commit()
        if cursor.rowcount > 0:
            flash(
                f"Blood bank #{bank_id} and its inventory rows deleted cleanly (ON DELETE CASCADE).",
                "success",
            )
        else:
            flash(f"Blood bank #{bank_id} not found.", "warning")

    except mysql.connector.IntegrityError as err:
        if conn:
            conn.rollback()
        if err.errno == errorcode.ER_ROW_IS_REFERENCED_2 or err.errno == 1451:
            flash(
                f"ERROR (IntegrityError 1451 Caught): Cannot delete Blood Bank #{bank_id} because it has linked "
                "donation_records or blood_requests. Clinical audit trails are protected by ON DELETE RESTRICT.",
                "danger",
            )
        else:
            flash(f"Integrity error deleting blood bank: {err.msg}", "danger")

    except mysql.connector.OperationalError:
        if conn:
            conn.rollback()
        flash("Database connection unavailable.", "warning")

    finally:
        close_resources(cursor, conn)

    return redirect(url_for("admin_inventory"))


@app.route("/admin/inventory/update", methods=["POST"])
@role_required("Admin")
def update_inventory_stock():
    """Update or insert per-group blood unit stock with non-negative CHECK enforcement."""
    bank_id = request.form.get("bank_id", type=int)
    inventory_id = request.form.get("inventory_id", type=int)
    blood_group = request.form.get("blood_group", "").strip()

    try:
        units_available = int(request.form.get("units_available", ""))
    except ValueError:
        flash("Units available must be an integer.", "danger")
        return redirect(url_for("admin_inventory", bank_id=bank_id))

    conn, cursor = None, None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        if inventory_id:
            cursor.execute(
                """
                UPDATE blood_inventory
                SET units_available = %s, last_updated = CURRENT_TIMESTAMP
                WHERE inventory_id = %s
                """,
                (units_available, inventory_id),
            )
        elif bank_id and blood_group in BLOOD_GROUPS:
            cursor.execute(
                """
                INSERT INTO blood_inventory (bank_id, blood_group, units_available, last_updated)
                VALUES (%s, %s, %s, CURRENT_TIMESTAMP)
                ON DUPLICATE KEY UPDATE
                    units_available = VALUES(units_available),
                    last_updated = CURRENT_TIMESTAMP
                """,
                (bank_id, blood_group, units_available),
            )
        else:
            flash("Invalid inventory parameters.", "danger")
            return redirect(url_for("admin_inventory", bank_id=bank_id))

        conn.commit()
        flash(f"Stock updated successfully to {units_available} units.", "success")

    except mysql.connector.OperationalError:
        if conn:
            conn.rollback()
        flash("Database connection unavailable.", "warning")

    except (mysql.connector.IntegrityError, mysql.connector.DatabaseError) as err:
        if conn:
            conn.rollback()
        if err.errno == 3819:
            flash(
                "ERROR (CHECK Constraint 3819): Negative stock rejected (units_available >= 0 required).",
                "danger",
            )
        else:
            flash(f"Integrity error updating stock: {err.msg}", "danger")

    finally:
        close_resources(cursor, conn)

    return redirect(url_for("admin_inventory", bank_id=bank_id))


@app.route("/admin/donations/log", methods=["GET", "POST"])
@role_required("Admin")
def admin_donations_log():
    """Log verified blood donations (fires trg_after_donation_insert) and list history."""
    conn, cursor = None, None

    if request.method == "POST":
        donor_id = request.form.get("donor_id", type=int)
        bank_id = request.form.get("bank_id", type=int)
        donation_date = request.form.get("donation_date", "").strip()

        try:
            units_donated = int(request.form.get("units_donated", "1"))
            hemoglobin_level = float(request.form.get("hemoglobin_level", ""))
        except ValueError:
            flash("Units donated and hemoglobin level must be valid numbers.", "danger")
            return redirect(url_for("admin_donations_log"))

        if not donor_id or not bank_id or not donation_date:
            flash("Please select a verified donor, collecting blood bank, and date.", "danger")
            return redirect(url_for("admin_donations_log"))

        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute(
                """
                SELECT d.donor_id, d.blood_group, u.full_name
                FROM donors d
                INNER JOIN users u ON d.user_id = u.user_id
                WHERE d.donor_id = %s
                """,
                (donor_id,),
            )
            donor = cursor.fetchone()
            cursor.execute(
                "SELECT bank_id, bank_name FROM blood_banks WHERE bank_id = %s",
                (bank_id,),
            )
            bank = cursor.fetchone()

            if not donor or not bank:
                flash("Selected donor or blood bank does not exist.", "danger")
                return redirect(url_for("admin_donations_log"))

            cursor.execute(
                """
                SELECT units_available
                FROM blood_inventory
                WHERE bank_id = %s AND blood_group = %s
                """,
                (bank_id, donor["blood_group"]),
            )
            before_inv = cursor.fetchone()
            old_units = before_inv["units_available"] if before_inv else 0

            cursor.execute(
                """
                INSERT INTO donation_records
                    (donor_id, bank_id, donation_date, units_donated, hemoglobin_level)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (donor_id, bank_id, donation_date, units_donated, hemoglobin_level),
            )
            donation_id = cursor.lastrowid
            conn.commit()

            new_units = old_units + units_donated
            flash(
                f"SUCCESS: Donation #{donation_id} recorded for Donor {donor['full_name']} ({donor['blood_group']}) "
                f"at {bank['bank_name']}. Trigger trg_after_donation_insert fired: inventory incremented "
                f"({old_units} -> {new_units} units) & donor last_donation_date updated.",
                "success",
            )
            return redirect(url_for("admin_donations_log"))

        except mysql.connector.OperationalError:
            if conn:
                conn.rollback()
            flash("Database connection unavailable.", "warning")
            return redirect(url_for("admin_donations_log"))

        except (mysql.connector.IntegrityError, mysql.connector.DatabaseError) as err:
            if conn:
                conn.rollback()
            if err.errno == 3819:
                flash(
                    "ERROR (CHECK Constraint 3819): Donation rejected. Verify Units Donated (1-2) and Hemoglobin >= 12.50 g/dL.",
                    "danger",
                )
            else:
                flash(f"Integrity error logging donation: {err.msg}", "danger")
            return redirect(url_for("admin_donations_log"))

        finally:
            close_resources(cursor, conn)

    # GET: Render logging form and recent verified donations
    donors_list = []
    banks_list = []
    recent_donations = []
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT d.donor_id, u.full_name, d.blood_group, d.city
            FROM donors d
            INNER JOIN users u ON d.user_id = u.user_id
            ORDER BY d.donor_id ASC
            """
        )
        donors_list = cursor.fetchall()

        cursor.execute("SELECT bank_id, bank_name, city FROM blood_banks ORDER BY bank_id ASC")
        banks_list = cursor.fetchall()

        cursor.execute(
            """
            SELECT dr.donation_id, u.full_name AS donor_name, d.blood_group,
                   bb.bank_name, dr.donation_date, dr.units_donated, dr.hemoglobin_level
            FROM donation_records dr
            INNER JOIN donors d ON dr.donor_id = d.donor_id
            INNER JOIN users u ON d.user_id = u.user_id
            INNER JOIN blood_banks bb ON dr.bank_id = bb.bank_id
            ORDER BY dr.donation_id DESC
            LIMIT 20
            """
        )
        recent_donations = cursor.fetchall()

    except mysql.connector.OperationalError:
        flash("Database connection unavailable.", "warning")
    finally:
        close_resources(cursor, conn)

    return render_template(
        "admin_donations.html",
        donors_list=donors_list,
        banks_list=banks_list,
        recent_donations=recent_donations,
        today_str=date.today().strftime("%Y-%m-%d"),
    )


@app.route("/admin/requests")
@role_required("Admin")
def admin_requests():
    """Prioritized hospital blood requisition queue ordered by Critical -> Urgent -> Normal."""
    conn, cursor = None, None
    requests_list = []
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT br.request_id, br.patient_name, br.blood_group, br.units_required,
                   br.urgency, br.status, br.request_date,
                   bb.bank_id, bb.bank_name, bb.city AS bank_city,
                   u.full_name AS hospital_contact,
                   COALESCE(bi.units_available, 0) AS bank_stock
            FROM blood_requests br
            INNER JOIN blood_banks bb ON br.bank_id = bb.bank_id
            INNER JOIN users u ON br.requester_id = u.user_id
            LEFT JOIN blood_inventory bi
                ON bi.bank_id = br.bank_id AND bi.blood_group = br.blood_group
            ORDER BY FIELD(br.urgency, 'Critical', 'Urgent', 'Normal'), br.request_date ASC
            """
        )
        requests_list = cursor.fetchall()
    except mysql.connector.OperationalError:
        flash("Database connection unavailable.", "warning")
    finally:
        close_resources(cursor, conn)

    return render_template("admin_requests.html", requests_list=requests_list)


@app.route("/admin/requests/approve/<int:request_id>", methods=["POST"])
@role_required("Admin")
def approve_blood_request(request_id: int):
    """Approve a Pending blood request atomically using FOR UPDATE row locking."""
    conn, cursor = None, None
    try:
        conn = get_db_connection()
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT br.request_id, br.bank_id, br.blood_group, br.units_required, br.status,
                   bb.bank_name
            FROM blood_requests br
            INNER JOIN blood_banks bb ON br.bank_id = bb.bank_id
            WHERE br.request_id = %s
            FOR UPDATE
            """,
            (request_id,),
        )
        req_row = cursor.fetchone()
        if not req_row:
            conn.rollback()
            flash(f"Request #{request_id} not found.", "danger")
            return redirect(url_for("admin_requests"))

        if req_row["status"] != "Pending":
            conn.rollback()
            flash(
                f"Request #{request_id} is already '{req_row['status']}' and cannot be approved again.",
                "warning",
            )
            return redirect(url_for("admin_requests"))

        cursor.execute(
            """
            SELECT units_available
            FROM blood_inventory
            WHERE bank_id = %s AND blood_group = %s
            FOR UPDATE
            """,
            (req_row["bank_id"], req_row["blood_group"]),
        )
        inv_row = cursor.fetchone()
        available = inv_row["units_available"] if inv_row else 0

        if available < req_row["units_required"]:
            conn.rollback()
            flash(
                f"TRANSACTION ROLLED BACK: Insufficient {req_row['blood_group']} stock at "
                f"{req_row['bank_name']} (Available: {available}, Required: {req_row['units_required']}).",
                "danger",
            )
            return redirect(url_for("admin_requests"))

        cursor.execute(
            """
            UPDATE blood_inventory
            SET units_available = units_available - %s,
                last_updated = CURRENT_TIMESTAMP
            WHERE bank_id = %s AND blood_group = %s AND units_available >= %s
            """,
            (
                req_row["units_required"],
                req_row["bank_id"],
                req_row["blood_group"],
                req_row["units_required"],
            ),
        )
        if cursor.rowcount != 1:
            conn.rollback()
            flash("TRANSACTION ROLLED BACK: Concurrent inventory update detected.", "danger")
            return redirect(url_for("admin_requests"))

        cursor.execute(
            """
            UPDATE blood_requests
            SET status = 'Approved'
            WHERE request_id = %s AND status = 'Pending'
            """,
            (request_id,),
        )
        conn.commit()

        new_units = available - req_row["units_required"]
        flash(
            f"TRANSACTION COMMITTED: Request #{request_id} Approved atomically. "
            f"{req_row['units_required']} units of {req_row['blood_group']} deducted from "
            f"{req_row['bank_name']} ({available} -> {new_units}).",
            "success",
        )

    except (mysql.connector.IntegrityError, mysql.connector.OperationalError, mysql.connector.DatabaseError) as err:
        if conn:
            conn.rollback()
        flash(f"TRANSACTION ROLLED BACK: Database error ({err}).", "danger")

    finally:
        close_resources(cursor, conn)

    return redirect(url_for("admin_requests"))


@app.route("/admin/requests/reject/<int:request_id>", methods=["POST"])
@role_required("Admin")
def reject_blood_request(request_id: int):
    """Reject a Pending blood request without modifying inventory."""
    conn, cursor = None, None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE blood_requests
            SET status = 'Rejected'
            WHERE request_id = %s AND status = 'Pending'
            """,
            (request_id,),
        )
        conn.commit()
        if cursor.rowcount == 1:
            flash(f"Request #{request_id} marked as Rejected.", "warning")
        else:
            flash(f"Request #{request_id} could not be rejected (not Pending).", "info")
    except mysql.connector.OperationalError:
        if conn:
            conn.rollback()
        flash("Database connection unavailable.", "warning")
    finally:
        close_resources(cursor, conn)

    return redirect(url_for("admin_requests"))


@app.route("/admin/requests/fulfill/<int:request_id>", methods=["POST"])
@role_required("Admin")
def fulfill_blood_request(request_id: int):
    """Transition an Approved blood request to Fulfilled upon dispatch."""
    conn, cursor = None, None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE blood_requests
            SET status = 'Fulfilled'
            WHERE request_id = %s AND status = 'Approved'
            """,
            (request_id,),
        )
        conn.commit()
        if cursor.rowcount == 1:
            flash(f"Request #{request_id} marked as Fulfilled.", "success")
        else:
            flash(f"Request #{request_id} must be Approved before marking Fulfilled.", "info")
    except mysql.connector.OperationalError:
        if conn:
            conn.rollback()
        flash("Database connection unavailable.", "warning")
    finally:
        close_resources(cursor, conn)

    return redirect(url_for("admin_requests"))


if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "1") == "1"
    app.run(host="127.0.0.1", port=5000, debug=debug_mode)
