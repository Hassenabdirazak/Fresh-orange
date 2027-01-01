# FRESH ORANGE — Business Management System

A private, web-based management system for **FRESH ORANGE**, a fresh whole-orange
buying and distribution business (not juice / processed beverages). It manages
farmers, money lent to farmers, cash **and orange** repayments, the orange-truck
register (Erer - Addis Ababa) with partial payments received, sales, orange
stock (kg), expenses, other income, employees with role-based permissions,
reports (PDF / Excel / CSV / print) and a full activity / audit log.

**Stack:** Python · Django 5 · PostgreSQL · Bootstrap 5 · Bootstrap Icons · Chart.js
**Brand:** Orange `#F58220` · Dark green `#176B3A` · light + dark mode · fully responsive
**Business:** FRESH ORANGE · 02 ka soo horjedka hiliblaha, Jigjiga, Ethiopia · Tel: +251-905-612-541
(the official logo is in `core/static/core/img/` and appears on the login page, sidebar, favicon and PDF reports)

---

## 1. Project architecture

```
fresh-orange-business-system/
├── manage.py
├── requirements.txt
├── .env.example              # copy to .env and edit
├── docker-compose.yml        # PostgreSQL + web, one command
├── Dockerfile
├── fresh_orange/             # Django project
│   ├── settings.py           # env-based config, PostgreSQL via DATABASE_URL
│   ├── urls.py / wsgi.py / asgi.py
└── core/                     # the business application
    ├── models.py             # EmployeeProfile, Farmer, Loan, Repayment, Customer,
    │                         # Sale, InventoryMovement, Expense, Income,
    │                         # ActivityLog, SystemSetting + business rules
    ├── forms.py              # validated Bootstrap forms, employee account form
    ├── views.py              # dashboard, generic CRUD engine, employees,
    │                         # activity logs, settings, reports + exports
    ├── urls.py
    ├── signals.py            # auto employee profile, login/logout audit log
    ├── context_processors.py # branding, permissions map, stock / low-stock badge
    ├── admin.py
    ├── management/commands/seed_demo.py
    ├── tests/test_business_rules.py
    ├── templates/            # base layout, dashboard, modules, reports, login
    └── static/core/          # app.css (brand theme), app.js (dark mode, calculators)
```

### Core business rules (enforced in `core/models.py`)
- **Outstanding debt = Total loans − cash repayments − orange repayment value.**
- **Orange repayment value = quantity (kg) × price per kg**, calculated automatically,
  subtracted from the loan, and added to orange stock.
- A repayment **cannot exceed the loan's outstanding balance**.
- Partial and multiple repayments per loan are supported; loan status
  (Pending / Partially Paid / Paid) is derived automatically.
- Sales total = quantity × price/kg; stock is reduced automatically and
  **overselling beyond available stock is blocked**.
- **Truck register (Buugga Diiwaanka Liinta):** each truck records date, truck
  number, farm, plate/driver, regular (caadi) kg and small (yaryar) kg, with
  buying and selling prices per kg. Total buying, total selling and profit
  (faa'iido) are calculated automatically; selling prices may be left blank
  until the truck is sold. Partial payments received (lacagaha la helay, qayb
  qayb) are recorded per truck with date, method and recorder, the remaining
  balance (haraaga maqan) is calculated after each payment, and a payment
  cannot exceed that balance.
- All money/quantity fields use `DecimalField` (never floats); financial saves
  run inside database transactions.
- Employees can create records only in modules the admin grants them; **editing or
  deleting financial records is admin-only**, and every create/update/delete,
  login and logout is written to the activity log.

### Roles
| | Super Admin / Admin | Employee |
|---|---|---|
| Dashboard | Full financial view | Only permitted modules |
| Farmers / Loans / Repayments | ✅ | If granted |
| Sales / Inventory / Expenses / Income | ✅ | If granted |
| Reports + exports | ✅ | If granted |
| Employees, activity logs, settings | ✅ | ❌ |

---

## 2. Run it in VS Code (with PostgreSQL)

Prerequisites: Python 3.11+, PostgreSQL 14+ (or use Docker below), VS Code.

```bash
# 1) Open this folder in VS Code, then in the integrated terminal:
python -m venv .venv
# Windows:  .venv\Scripts\activate      macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt

# 2) Create the PostgreSQL database (in psql):
#    CREATE DATABASE fresh_orange;
#    CREATE USER fresh_orange WITH PASSWORD 'fresh_orange_password';
#    GRANT ALL PRIVILEGES ON DATABASE fresh_orange TO fresh_orange;

# 3) Configure environment
cp .env.example .env        # edit DATABASE_URL / secret key if needed

# 4) Build tables + create your admin account
python manage.py migrate
python manage.py createsuperuser

# 5) (Optional) demo data + demo logins
python manage.py seed_demo  # prints generated demo passwords once — save and change them

# 6) Run
python manage.py runserver
# Open http://127.0.0.1:8000/
```

> No PostgreSQL handy for a first look? Comment out `DATABASE_URL` in `.env`
> and Django falls back to SQLite so you can demo instantly. For real daily
> use, run PostgreSQL as above.

### Or with Docker (PostgreSQL included)
```bash
docker compose up --build
docker compose exec web python manage.py createsuperuser
# Open http://localhost:8000/
```

---

## 3. Daily use

1. **Farmers** → add a farmer (ID like `FO-F-0001` is generated). Open the profile
   to see total borrowed / repaid / outstanding, full loan & repayment history.
2. **Farmer Loans** → record each advance separately (`FO-L-0001`…). Old loans are
   never overwritten.
3. **Repayments** → choose *Cash* (amount + method) or *Oranges* (kg × price/kg).
   The value, remaining debt and stock update automatically.
4. **Inventory** → record orange purchases / incoming stock; sales and spoilage
   reduce it. A **Low** badge appears at/below the threshold in Settings.
5. **Sales** → customer, kg, price/kg, paid/partial/unpaid. Totals are automatic.
6. **Expenses / Other Income** → categorized; the dashboard chart combines
   sales + other income vs expenses.
7. **Reports** → 10 reports, filter by date/farmer, export **PDF / Excel / CSV** or print.
8. **Employees** (admin) → create accounts and tick exactly which modules each
   person may use. Deactivate accounts instead of deleting them.
9. **Activity Logs** (admin) → who did what, and when.

## 4. Tests
```bash
python manage.py test
```
Covers orange-repayment valuation, debt math, over-repayment blocking, loan
status transitions, stock/oversell protection, and employee permission walls.

## 5. Deployment notes
- Set `DJANGO_DEBUG=False`, a strong `DJANGO_SECRET_KEY`, real `DJANGO_ALLOWED_HOSTS`,
  and a production `DATABASE_URL` in `.env`.
- Serve with Gunicorn behind Nginx/HTTPS (the Docker setup already uses Gunicorn;
  static files are handled by WhiteNoise).
- Back up PostgreSQL regularly, e.g. `pg_dump fresh_orange > backup.sql`.
- Change the demo passwords immediately if you ran `seed_demo`.
