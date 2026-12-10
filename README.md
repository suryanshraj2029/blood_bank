# Blood Bank & Donor Availability Portal

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![MySQL](https://img.shields.io/badge/MySQL-8.0%20InnoDB-4479A1?logo=mysql&logoColor=white)](https://dev.mysql.com/)
[![Bootstrap](https://img.shields.io/badge/Bootstrap-5.3-7952B3?logo=bootstrap&logoColor=white)](https://getbootstrap.com/)

A centralized, database-driven full-stack web application for real-time blood bank stock management, 90-day medically eligible donor discovery, and prioritized hospital blood requisition processing. Built with **Python 3 (Flask 3.x)**, **MySQL 8.0 (InnoDB)**, **mysql-connector-python**, **Bootstrap 5.3**, and **JavaScript (ES6)**.

---

## Key Features

- **Role-Based Access Control (RBAC)** with `scrypt` salted password hashing (`Werkzeug`) and session-enforced decorators (`Admin`, `Donor`, `Hospital`).
- **Real-Time Blood Stock & Network KPIs**: Live totals across all 8 ABO/Rh blood groups (`A+`, `A-`, `B+`, `B-`, `AB+`, `AB-`, `O+`, `O-`) with `< 20` unit low-stock highlighting.
- **90-Day Eligibility Stored Procedure (`sp_search_available_blood`)**: Returns stocked local blood banks (`units_available > 0`) and active local donors who have either never donated or completed the mandatory 90-day cooling-off interval (`DATEDIFF(CURDATE(), last_donation_date) >= 90`).
- **Automated Donation Trigger (`trg_after_donation_insert`)**: Logging a verified blood donation atomically increments `blood_inventory` (via `ON DUPLICATE KEY UPDATE`), updates `donors.last_donation_date`, and sets `donors.is_available = FALSE`.
- **ACID-Compliant Request Approval**: Approving a pending hospital request uses an explicit InnoDB transaction with `SELECT ... FOR UPDATE` row-level locking to verify stock, deduct `units_required`, and update status atomically—or `ROLLBACK` on insufficient stock.
- **Database-Level Integrity & Exception Handling**: Gracefully intercepts `IntegrityError 1062` (duplicate email/license), `1451` (`ON DELETE RESTRICT` audit-trail protection), `1452` (invalid foreign key), `3819` (`CHECK` constraints for donor age `18–65`, weight `>= 50.00 kg`, hemoglobin `>= 12.50 g/dL`, and non-negative inventory), and connection `Error` states without exposing raw SQL tracebacks.
- **Administrative Analytical Reporting**: City-wise blood shortage alerts (`HAVING SUM(units_available) < 5`), urgency/status triage summaries (`Critical` → `Urgent` → `Normal`), nested subquery reporting for above-average stocked blood banks, and correlated subquery reporting for top active donors exceeding their blood group average.

---

## Architecture & Database Design (3NF)

The database (`blood_bank_portal`) uses the **InnoDB** storage engine and is normalized to **Third Normal Form (3NF)** across 6 relational tables:

| Table | Purpose | Key Constraints |
| :--- | :--- | :--- |
| `users` | Account authentication, contact info, and RBAC `role` (`Admin`, `Donor`, `Hospital`) | `PK (user_id)`, `UNIQUE (email)` |
| `donors` | 1:1 physiological donor profile, city, `last_donation_date`, `is_available` | `PK (donor_id)`, `UNIQUE FK (user_id) ON DELETE CASCADE`, `CHECK (age BETWEEN 18 AND 65)`, `CHECK (weight >= 50.00)` |
| `blood_banks` | Licensed blood bank facility directory | `PK (bank_id)`, `UNIQUE (license_no)`, `UNIQUE (email)` |
| `blood_inventory` | Per-bank stock count across all 8 ABO/Rh blood groups | `PK (inventory_id)`, `UNIQUE (bank_id, blood_group)`, `FK (bank_id) ON DELETE CASCADE`, `CHECK (units_available >= 0)` |
| `donation_records` | Verified whole-blood donation audit log | `PK (donation_id)`, `FK (donor_id, bank_id) ON DELETE RESTRICT`, `CHECK (units_donated BETWEEN 1 AND 2)`, `CHECK (hemoglobin_level >= 12.50)` |
| `blood_requests` | Hospital requisitions prioritized by `urgency` and `status` | `PK (request_id)`, `FK (requester_id, bank_id) ON DELETE RESTRICT`, `CHECK (units_required > 0)` |

### Composite B-Tree Indexes
- `idx_donors_search` on `donors (city, blood_group, is_available, last_donation_date)`
- `idx_banks_city` on `blood_banks (city)`
- `idx_requests_triage` on `blood_requests (status, urgency, request_date)`

---

## Routes & Role Modules

| Route | Access | Description |
| :--- | :--- | :--- |
| `/` | Public | Hero quick search, 4 network KPI cards, and 8-group stock overview |
| `/register` | Public | Donor / Hospital registration with dynamic donor medical fields and `scrypt` hashing |
| `/login`, `/logout` | Public | RBAC-routed authentication and session cleanup |
| `/hospital/search` | Public / Hospital | Executes `CALL sp_search_available_blood(city, bg)` and allows hospitals to submit requests |
| `/hospital/requests` | Hospital | View submitted blood requests and cancel `Pending` requisitions |
| `/blood-banks` | Authenticated | Read-only licensed blood bank directory with total unit stock |
| `/donor/dashboard` | Donor | Medical profile, next 90-day eligible date, AJAX `is_available` toggle, and donation history |
| `/admin/dashboard` | Admin | KPIs, city shortage alerts (`< 5`), urgency breakdown, group stock, and subquery analytics |
| `/admin/inventory` | Admin | Blood bank CRUD (`Edit` / `Delete` with `1451` guard) and per-group stock ledger |
| `/admin/blood-banks/add` | Admin | Register new blood bank with `IntegrityError 1062` duplicate validation |
| `/admin/donations/log` | Admin | Log verified donations (fires `trg_after_donation_insert`) and inspect recent records |
| `/admin/requests` | Admin | Prioritized queue (`Critical` → `Urgent` → `Normal`) with atomic `Approve`, `Reject`, and `Fulfill` |

---

## Project Structure

```text
blood-bank-portal/
├── app.py                   # Flask 3.x backend, RBAC, parameterized SQL & ACID transactions
├── schema.sql               # Database, 6 3NF InnoDB tables, 3 indexes, trigger & stored procedure
├── seed.sql                 # Standalone SQL seed script with sample Karnataka network data
├── seed_db.py               # Python DB initializer & seeder (hashes passwords via Werkzeug scrypt)
├── requirements.txt         # Python dependencies
├── .env.example             # Environment variable template
├── .gitignore               # Excludes .env, .venv, and __pycache__
├── static/
│   ├── style.css            # Clinical Bootstrap 5.3 theme & responsive 8-tile grid styling
│   └── app.js               # Client-side validation, AJAX availability switch & modal wiring
└── templates/
    ├── base.html
    ├── home.html
    ├── register.html
    ├── login.html
    ├── admin_dashboard.html
    ├── admin_inventory.html
    ├── add_blood_bank.html
    ├── admin_donations.html
    ├── admin_requests.html
    ├── donor_dashboard.html
    ├── hospital_search.html
    ├── hospital_requests.html
    └── blood_banks.html
```

---

## Local Setup & Launch (Windows PowerShell)

### Prerequisites
- **Python 3.10+**
- **MySQL Server 8.0+** (or 8.4 LTS)

### 1. Clone & Install Dependencies
```powershell
git clone https://github.com/suryanshraj2029/blood_bank.git
cd blood_bank
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment Variables
```powershell
Copy-Item .env.example .env
```
Edit `.env` with your MySQL credentials:
```ini
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_mysql_password
MYSQL_DB=blood_bank_portal
FLASK_SECRET_KEY=change-this-to-a-secure-random-key
FLASK_DEBUG=1
```

### 3. Initialize Schema & Seed Sample Data
```powershell
python seed_db.py
```
*(Alternatively, execute `schema.sql` followed by `seed.sql` directly in MySQL Workbench 8.0 or the `mysql` CLI.)*

### 4. Run the Application
```powershell
python app.py
```
Open **`http://127.0.0.1:5000/`** in your browser.

---

## Default Seeded Credentials

| Role | Email | Password |
| :--- | :--- | :--- |
| **Admin** | `admin@bmsitbloodportal.org` | `admin123` |
| **Hospital** | `hospital@bmsitbloodportal.org` | `hospital123` |
| **Donor (O-)** | `ananya.rao@example.com` | `donor123` |

*(Additional seeded donors include `karthik.k@example.com`, `rohan.d@example.com`, `megha.nair@example.com`, `suresh.b@example.com`, `divya.s@example.com`, `pranav.j@example.com`, and `neha.g@example.com` — all with password `donor123`.)*

---

## Deploying to Vercel (Cloud MySQL Required)

Vercel runs Flask as stateless serverless functions and does not host a local MySQL database. To deploy cleanly on Vercel:

1. Provision an external **MySQL 8.0** database (e.g., **Aiven for MySQL** or **Railway MySQL**) that supports InnoDB triggers and stored procedures.
2. Initialize and seed that cloud database using `schema.sql` and `seed_db.py`.
3. Add the following **Environment Variables** in your Vercel Project Settings:
   - `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DB`
   - `FLASK_SECRET_KEY` (strong random value)
   - `FLASK_DEBUG=0`
4. Redeploy from the Vercel dashboard.

---

## Authors & Academic Context

Developed for the **Database Management Systems (1BCS303)** Mini Project, Department of Computer Science & Engineering, **BMS Institute of Technology & Management (BMSIT&M), Bengaluru**:

- **Suryansh Raj** (`1BY25CS305`)
- **Abhinav Om** (`1BY25CS015`)
- **Adarsh Raj** (`1BY25CS020`)
- **Pranshav Garg** (`1BY25CS229`)
