# NexusERP

A complete, self-contained business management suite in Python (Flask + SQLite).
No internet needed after install — Bootstrap, icons and Chart.js are bundled.

## Run it
```bash
pip install -r requirements.txt
python run.py            # opens http://localhost:5000
```
First run creates the database and loads **demo data** (6 months of trading, staff, projects…).
Use `python run.py --clean` for an empty system, or `--reset` to wipe and start again.
Options: `--port 8080`, `--host 0.0.0.0` (LAN access), `--no-browser`.

**Login:** `admin / admin123` (also `manager`, `sales`, `accounts`, `hr`, `store`, `staff` — password is `<username>123`).
Change passwords under *Profile* / *Users* and delete demo users before real use.

## Modules
| Module | What you get |
|---|---|
| **CRM** | Customers with 360° profile & statement, leads + kanban pipeline, lead→customer conversion, follow-ups, communication log |
| **Sales** | Quotation → Order → Invoice → Return, GST (CGST/SGST vs IGST by state), print/PDF, payment tracking |
| **Purchase** | Suppliers, PO → Purchase invoice → Return, vendor payments, supplier statement |
| **Inventory** | Products, multi-warehouse stock, stock in/out/adjust, transfers, movement audit trail, low-stock alerts |
| **Accounting** | Income & expenses, cash/bank ledgers & transfers, receivables/payables ageing, Profit & Loss, GST reports (3B summary, rate/HSN wise, B2B) |
| **HR** | Employee profiles, daily/monthly attendance, punch in/out, leave + balances, payroll (LOP, PF, PT, TDS), payslips, salary records |
| **Projects** | Projects, kanban task board, assignments, deadlines, progress log & hours, team workload |
| **Operations** | Daily ops log, work allocation, process templates + stage tracking, approval inbox, activity records |
| **Reports** | Sales, purchase, financial, performance, and a **custom report builder** (any dataset, columns, filters, save, CSV) |
| **Admin** | Users, roles & permission matrix, branches, approval rules, audit log, system configuration, DB backup |

## How the business logic works
* **Stock** moves when an *invoice / purchase invoice / return* is posted (orders and quotes do not move stock). Cancelling reverses it. Negative stock is blocked (toggle in System Configuration).
* **Approvals:** Approval Settings define "documents ≥ ₹X need role Y". Users without that role can't post until approved (Operations → Approvals). Admins/approver roles pass straight through.
* **Payments** post to Cash/Bank automatically; invoice status becomes Partial/Paid. Deleting a payment reverses it.
* **P&L:** revenue & COGS (at product cost) from documents; other income/expenses from the ledger; payroll is booked when salaries are paid.
* **Payroll:** working days exclude Sundays; unmarked days are treated as present only if the employee has no attendance rows that month.
* **Branches:** non-admin users are limited to their branch; admins can switch branch from the top bar.

## Project layout
```
run.py                  launcher
nexus/models.py         database models
nexus/services.py       business rules (documents, stock, approvals, payments, P&L)
nexus/crud.py           generic list/form engine   · nexus/resources.py  its declarations
nexus/views/*.py        one blueprint per module
nexus/templates, static UI
instance/               database + secret key (created on first run — back this up)
```
Security notes: passwords are hashed, all forms use CSRF tokens, every route checks role permissions.
For production use put it behind a WSGI server (e.g. `waitress`) and HTTPS.
