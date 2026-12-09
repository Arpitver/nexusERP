# NexusERP — Complete Enterprise Management Suite

A modular, interactive ERP web application built with HTML5, Tailwind CSS, Chart.js, and Vanilla JavaScript with automatic `localStorage` persistence.

## Included Modules
1. **Dashboard & Sales Analytics**: Interactive Daily, Weekly, Monthly, and Yearly sales charts, stock category distribution, and live KPI cards.
2. **Billing & POS**: Create itemized invoices with automatic 10% tax calculation, real-time stock deduction, payment status toggles, and printable tax receipts.
3. **Stock & Inventory Control**: Search/filter SKUs, monitor low-stock alerts, adjust stock levels in one click, and add new products.
4. **Staff Attendance**: Employee roster with live Clock-In, Clock-Out, and Absent tracking.
5. **Team Messaging**: Multi-channel internal chat (`#general`, `#sales-alerts`, `#warehouse`) with live team presence indicators.
6. **Appointment Planning**: Schedule client demos and meetings with date/time slots, staff assignment, and status completion.
7. **Reports Center**: Live preview and one-click CSV (Excel) export or print for Sales, Stock, Attendance, and Appointments.

## How to Run
Simply extract the ZIP folder and double-click `index.html` in any modern web browser (Chrome, Edge, Firefox, Safari). No build tools or backend installation required!

## Flask & SQLite edition
The separate server-backed ERP is in [`flask-erp/`](flask-erp/). To run it:

```bash
cd flask-erp
python -m pip install -r requirements.txt
python run.py
```

It starts at `http://localhost:5000` and initializes its local database on first run. See [`flask-erp/README.md`](flask-erp/README.md) for login and setup options.
