"""Database initializer and seed script for Blood Bank & Donor Availability Portal.

Creates the `blood_bank_portal` database from `schema.sql` (6 InnoDB tables,
3 indexes, trigger, and stored procedure) and seeds realistic sample data
using Werkzeug scrypt password hashing.
"""

import os
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent


def get_server_connection(database: str | None = None):
    """Connect to MySQL 8.0 server using environment configuration."""
    kwargs = {
        "host": os.environ.get("MYSQL_HOST", "127.0.0.1"),
        "port": int(os.environ.get("MYSQL_PORT", "3306")),
        "user": os.environ.get("MYSQL_USER", "root"),
        "password": os.environ.get("MYSQL_PASSWORD", ""),
    }
    if database:
        kwargs["database"] = database
    return mysql.connector.connect(**kwargs)


def execute_schema_sql(schema_path: Path) -> None:
    """Parse and execute schema.sql including DELIMITER // trigger & procedure blocks."""
    raw_sql = schema_path.read_text(encoding="utf-8")
    conn = get_server_connection()
    cursor = conn.cursor()

    delimiter = ";"
    buffer: list[str] = []

    try:
        for line in raw_sql.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("--"):
                continue

            if stripped.upper().startswith("DELIMITER "):
                delimiter = stripped.split(None, 1)[1].strip()
                continue

            buffer.append(line)
            joined = "\n".join(buffer).rstrip()
            if joined.endswith(delimiter):
                stmt = joined[: -len(delimiter)].strip()
                buffer.clear()
                if stmt:
                    cursor.execute(stmt)

        leftover = "\n".join(buffer).strip()
        if leftover:
            cursor.execute(leftover)

        conn.commit()
    finally:
        cursor.close()
        conn.close()


def seed_database() -> None:
    """Populate tables with realistic Karnataka blood bank, donor, and request data."""
    db_name = os.environ.get("MYSQL_DB", "blood_bank_portal")
    conn = get_server_connection(database=db_name)
    cursor = conn.cursor()

    try:
        cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
        for table in (
            "blood_requests",
            "donation_records",
            "blood_inventory",
            "blood_banks",
            "donors",
            "users",
        ):
            cursor.execute(f"TRUNCATE TABLE {table}")
        cursor.execute("SET FOREIGN_KEY_CHECKS = 1")

        admin_hash = generate_password_hash("admin123", method="scrypt")
        hospital_hash = generate_password_hash("hospital123", method="scrypt")
        donor_hash = generate_password_hash("donor123", method="scrypt")

        users_data = [
            (1, "System Administrator", "admin@bmsitbloodportal.org", admin_hash, "9845000001", "Admin", "Bengaluru"),
            (2, "BMS Hospital Coordinator", "hospital@bmsitbloodportal.org", hospital_hash, "08028561570", "Hospital", "Bengaluru"),
            (3, "Ananya Rao", "ananya.rao@example.com", donor_hash, "9845012345", "Donor", "Bengaluru"),
            (4, "Karthik Kulkarni", "karthik.k@example.com", donor_hash, "9900123456", "Donor", "Bengaluru"),
            (5, "Rohan Deshmukh", "rohan.d@example.com", donor_hash, "9880456789", "Donor", "Bengaluru"),
            (6, "Megha Nair", "megha.nair@example.com", donor_hash, "9845112233", "Donor", "Bengaluru"),
            (7, "Suresh Babu", "suresh.b@example.com", donor_hash, "9900223344", "Donor", "Mysuru"),
            (8, "Divya Shetty", "divya.s@example.com", donor_hash, "9740334455", "Donor", "Mangaluru"),
            (9, "Pranav Joshi", "pranav.j@example.com", donor_hash, "9611445566", "Donor", "Hubballi"),
            (10, "Neha Gowda", "neha.g@example.com", donor_hash, "9886556677", "Donor", "Bengaluru"),
        ]
        cursor.executemany(
            """
            INSERT INTO users (user_id, full_name, email, password_hash, phone, role, city)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            users_data,
        )

        donors_data = [
            (1, 3, "O-", 24, 58.50, "Female", "2026-06-15", True, "Bengaluru"),
            (2, 4, "O-", 29, 72.00, "Male", "2026-05-01", True, "Bengaluru"),
            (3, 5, "O-", 22, 65.00, "Male", None, True, "Bengaluru"),
            (4, 6, "A+", 27, 55.00, "Female", "2026-07-10", True, "Bengaluru"),
            (5, 7, "B+", 31, 74.50, "Male", "2026-06-20", True, "Mysuru"),
            (6, 8, "AB+", 25, 54.00, "Female", "2026-08-01", True, "Mangaluru"),
            (7, 9, "O+", 28, 70.00, "Male", "2026-10-15", True, "Hubballi"),
            (8, 10, "A-", 26, 56.00, "Female", "2026-04-10", True, "Bengaluru"),
        ]
        cursor.executemany(
            """
            INSERT INTO donors (donor_id, user_id, blood_group, age, weight, gender,
                                last_donation_date, is_available, city)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            donors_data,
        )

        banks_data = [
            (1, "Indian Red Cross Blood Bank", "KA-BLR-BB-001", "Race Course Rd, Bengaluru", "Bengaluru", "080-22264205", "redcross.blr@bloodportal.org"),
            (2, "BMS Hospital Blood Centre", "KA-BLR-BB-014", "Avalahalli, Yelahanka, Bengaluru", "Bengaluru", "080-28561576", "bmshospital@bloodportal.org"),
            (3, "KRS Regional Blood Bank", "KA-MYS-BB-007", "Irwin Road, Mysuru", "Mysuru", "0821-2420108", "krsbank.mys@bloodportal.org"),
            (4, "KIMS Hubballi Blood Centre", "KA-HBL-BB-003", "Vidyanagar, Hubballi", "Hubballi", "0836-2372051", "kims.hbl@bloodportal.org"),
            (5, "Wenlock Regional Blood Bank", "KA-MGL-BB-005", "Hampankatta, Mangaluru", "Mangaluru", "0824-2423410", "wenlock.mgl@bloodportal.org"),
        ]
        cursor.executemany(
            """
            INSERT INTO blood_banks (bank_id, bank_name, license_no, address, city, contact_no, email)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            banks_data,
        )

        # Pre-adjusted inventory so trigger increments from donation_records yield target counts
        inventory_data = [
            (1, "A+", 19), (1, "A-", 6), (1, "B+", 22), (1, "B-", 3),
            (1, "AB+", 11), (1, "AB-", 2), (1, "O+", 26), (1, "O-", 5),
            (2, "A+", 15), (2, "A-", 5), (2, "B+", 14), (2, "B-", 2),
            (2, "AB+", 9), (2, "AB-", 0), (2, "O+", 18), (2, "O-", 4),
            (3, "A+", 14), (3, "A-", 5), (3, "B+", 15), (3, "B-", 5),
            (3, "AB+", 8), (3, "AB-", 5), (3, "O+", 24), (3, "O-", 2),
            (4, "A+", 12), (4, "A-", 5), (4, "B+", 15), (4, "B-", 4),
            (4, "AB+", 7), (4, "AB-", 5), (4, "O+", 19), (4, "O-", 6),
            (5, "A+", 15), (5, "A-", 4), (5, "B+", 18), (5, "B-", 5),
            (5, "AB+", 9), (5, "AB-", 5), (5, "O+", 22), (5, "O-", 6),
        ]
        cursor.executemany(
            """
            INSERT INTO blood_inventory (bank_id, blood_group, units_available)
            VALUES (%s, %s, %s)
            """,
            inventory_data,
        )

        donations_data = [
            (1, 3, "2025-10-05", 1, 13.90),
            (1, 2, "2026-02-10", 1, 13.50),
            (1, 1, "2026-06-15", 1, 13.80),
            (2, 1, "2026-05-01", 2, 14.20),
            (4, 5, "2026-07-10", 1, 12.90),
            (5, 3, "2026-06-20", 1, 14.60),
            (7, 4, "2026-10-15", 1, 14.10),
        ]
        cursor.executemany(
            """
            INSERT INTO donation_records (donor_id, bank_id, donation_date, units_donated, hemoglobin_level)
            VALUES (%s, %s, %s, %s, %s)
            """,
            donations_data,
        )

        # Keep donors available (sp_search_available_blood enforces the 90-day check)
        cursor.execute("UPDATE donors SET is_available = TRUE WHERE donor_id IN (1, 2, 4, 5, 6, 7, 8)")

        requests_data = [
            (101, 2, 1, "Ramesh Gowda", "O-", 2, "Critical", "Pending", "2026-12-09 09:15:00"),
            (102, 2, 2, "Priya Menon", "AB-", 1, "Critical", "Pending", "2026-12-09 10:30:00"),
            (103, 2, 1, "Vikram Shetty", "B+", 3, "Urgent", "Pending", "2026-12-09 11:45:00"),
            (104, 2, 3, "Lakshmi Devi", "A+", 2, "Normal", "Fulfilled", "2026-12-08 14:20:00"),
            (105, 2, 2, "Arjun Verma", "O+", 1, "Normal", "Pending", "2026-12-10 08:10:00"),
            (106, 2, 1, "Kiran Hegde", "A-", 2, "Urgent", "Approved", "2026-12-07 16:00:00"),
            (107, 2, 4, "Sneha Patil", "O+", 2, "Critical", "Fulfilled", "2026-12-06 12:00:00"),
            (108, 2, 5, "Manoj Kamath", "B+", 1, "Normal", "Approved", "2026-12-05 15:40:00"),
            (109, 2, 3, "Kavya Bhat", "AB+", 1, "Urgent", "Fulfilled", "2026-12-04 11:10:00"),
            (110, 2, 1, "Deepak Acharya", "O+", 2, "Normal", "Fulfilled", "2026-12-03 09:50:00"),
        ]
        cursor.executemany(
            """
            INSERT INTO blood_requests
                (request_id, requester_id, bank_id, patient_name, blood_group,
                 units_required, urgency, status, request_date)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            requests_data,
        )

        conn.commit()
        print("Database seeded successfully.")
        print("Sample logins:")
        print("  Admin:    admin@bmsitbloodportal.org / admin123")
        print("  Hospital: hospital@bmsitbloodportal.org / hospital123")
        print("  Donor:    ananya.rao@example.com / donor123")
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    schema_file = BASE_DIR / "schema.sql"
    print(f"Applying schema from {schema_file} ...")
    execute_schema_sql(schema_file)
    print("Seeding database with sample data ...")
    seed_database()
