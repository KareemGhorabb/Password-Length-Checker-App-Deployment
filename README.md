# SecureCheck — Privacy-First Password Strength Checker

SecureCheck is a full-stack, privacy-focused web application built with **HTML5 / CSS3 / Vanilla JavaScript**, **Python Flask**, and **MySQL**, designed to run locally on **Windows**.

---

## 1. Project Structure

```text
project/
├── backend/
│   ├── app.py              # Flask REST API & static frontend server
│   ├── config.py           # Environment variable configuration
│   ├── database.py         # SQLAlchemy engine & atomic MySQL upsert
│   ├── models.py           # ORM model for daily_strength_stats
│   ├── requirements.txt    # Python dependencies
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── checks.py       # POST /api/checks
│   │   └── statistics.py   # GET /api/stats and GET /api/stats/daily
│   └── tests/
│       └── test_api.py     # Automated API & privacy tests
├── database/
│   └── schema.sql          # MySQL database & table creation script
├── frontend/
│   ├── index.html          # Password Strength Checker page
│   ├── analytics.html      # Strength Analysis & Statistics Dashboard page
│   ├── style.css           # Responsive styling
│   └── script.js           # Client-side password evaluator & Canvas chart
├── .env.example            # Template environment file
├── .gitignore
└── README.md
```

---

## 2. Privacy & Security Design

- **100% Client-Side Evaluation**: Password checks (length, uppercase, lowercase, numbers, special characters, common passwords, and predictable patterns) run strictly in the browser in `frontend/script.js`.
- **Zero-Knowledge Backend**: The actual password is **never** sent to Flask, **never** logged, **never** saved in `localStorage` or `sessionStorage`, and **never** stored or hashed in MySQL.
- **Category-Only Payload**: `POST /api/checks` accepts only `{"category": "weak" | "medium" | "strong"}` and rejects any payload containing extra fields.

---

## 3. Database Setup on Windows (MySQL)

1. Make sure **MySQL Server** (MySQL Installer / MySQL Workbench / XAMPP MariaDB) is installed and running on port `3306`.
2. Run [`database/schema.sql`](database/schema.sql) in MySQL Workbench, phpMyAdmin, or PowerShell:

   ```powershell
   mysql -u root -p < database/schema.sql
   ```

3. Create the application database user and grant privileges:

   ```sql
   CREATE USER IF NOT EXISTS 'securecheck_user'@'localhost' IDENTIFIED BY 'YOUR_STRONG_PASSWORD';
   CREATE USER IF NOT EXISTS 'securecheck_user'@'127.0.0.1' IDENTIFIED BY 'YOUR_STRONG_PASSWORD';
   GRANT ALL PRIVILEGES ON securecheck.* TO 'securecheck_user'@'localhost';
   GRANT ALL PRIVILEGES ON securecheck.* TO 'securecheck_user'@'127.0.0.1';
   FLUSH PRIVILEGES;
   ```

---

## 4. Environment Configuration

Edit `.env` (copied from `.env.example`) with your MySQL credentials:

```env
FLASK_ENV=development
FLASK_DEBUG=false
APP_HOST=127.0.0.1
APP_PORT=5000

DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=securecheck
DB_USER=securecheck_user
DB_PASSWORD=YOUR_STRONG_PASSWORD
```

---

## 5. Installing Python Dependencies & Running on Windows

Open PowerShell in the project root folder:

```powershell
# 1. (Recommended) Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install backend dependencies
pip install -r backend\requirements.txt

# 3. Start the Flask backend (also serves the frontend)
python backend\app.py
```

Then open **`http://127.0.0.1:5000`** in your browser.

> **Important:** Open `http://127.0.0.1:5000` (served by Flask), or if you open `frontend/index.html` via VS Code Live Server, ensure `python backend\app.py` is running so the dashboard can reach the API.

---

## 6. REST API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Checks Flask backend status and MySQL connectivity |
| `GET` | `/api/live` | Lightweight backend liveness check |
| `POST` | `/api/checks` | Accepts `{"category": "weak" \| "medium" \| "strong"}` and atomically increments today's count |
| `GET` | `/api/stats` | Returns overall totals and recent daily records |
| `GET` | `/api/stats/daily?days=14` | Returns chronological daily series for the dashboard chart |

---

## 7. Running Automated Tests

```powershell
python -m pytest backend\tests\test_api.py -v
```
