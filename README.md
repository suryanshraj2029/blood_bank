# Blood Bank & Donor Availability Portal

Full-stack database-driven web application built with **Python 3 (Flask 3.x)**, **MySQL 8.0 (InnoDB)**, **mysql-connector-python**, **Bootstrap 5.3**, and **JavaScript (ES6)**.

## Project Structure

- `schema.sql` — Database `blood_bank_portal`, 6 3NF InnoDB tables, 3 B-Tree indexes, `trg_after_donation_insert` trigger, and `sp_search_available_blood` stored procedure.
- `seed.sql` — Standalone SQL seed script with realistic Karnataka sample data.
- `seed_db.py` — Python setup & seed runner that executes `schema.sql` and hashes passwords with Werkzeug `scrypt`.
- `app.py` — Flask 3.x backend with RBAC decorators, parameterized SQL, ACID `FOR UPDATE` transactions, and `IntegrityError`/`OperationalError` handling.
- `templates/` — Jinja2 + Bootstrap 5.3 templates (`base.html` + 12 views).
- `static/` — `style.css` and `app.js`.
- `requirements.txt` — Python dependencies.
- `.env.example` — Environment configuration template.

## Local Setup & Run Instructions

1. **Create and activate a virtual environment & install dependencies** (PowerShell):
   ```powershell
   cd C:\Users\surya\.gemini\antigravity\scratch\blood-bank-portal
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Configure MySQL credentials**:
   ```powershell
   Copy-Item .env.example .env
   # Edit .env and set MYSQL_USER / MYSQL_PASSWORD for your local MySQL 8.0 server
   ```

3. **Create schema and seed the database**:
   ```powershell
   python seed_db.py
   ```
   *(Alternatively, run `schema.sql` followed by `seed.sql` in MySQL Workbench 8.0 or the `mysql` CLI.)*

4. **Launch the Flask application**:
   ```powershell
   python app.py
   ```
   Open `http://127.0.0.1:5000/` in your browser.

## Default Seeded Accounts

| Role | Email | Password |
| :--- | :--- | :--- |
| Admin | `admin@bmsitbloodportal.org` | `admin123` |
| Hospital | `hospital@bmsitbloodportal.org` | `hospital123` |
| Donor (O-) | `ananya.rao@example.com` | `donor123` |
