"""First-run setup (roles, admin, accounts) and a realistic demo dataset."""
import json
import random
from datetime import date, datetime, timedelta

from flask import g

from .extensions import db
from .models import *
from . import services as sv
from .views.hr import compute_payroll, apply_leave_decision
from .utils import save_setting, DEFAULT_SETTINGS

ALL = ["view", "create", "edit", "delete", "approve"]
RW = ["view", "create", "edit"]
MODS = ["crm", "sales", "purchase", "inventory", "accounts", "hr", "projects", "ops", "reports"]

ROLES = {
    "Administrator": (True, "Full access to everything including system administration", {}),
    "Manager": (False, "All business modules, can approve requests", {m: ALL for m in MODS}),
    "Sales Executive": (False, "CRM and sales; read-only stock and reports",
                        {"crm": RW, "sales": RW, "inventory": ["view"], "reports": ["view"], "projects": RW, "ops": ["view", "create"]}),
    "Accountant": (False, "Accounting, payments, purchase and reports",
                   {"accounts": ALL, "sales": RW, "purchase": RW, "inventory": ["view"], "reports": ["view"], "ops": ["view", "create"]}),
    "HR Manager": (False, "Employees, attendance, leave and payroll",
                   {"hr": ALL, "ops": ["view", "create", "approve"], "reports": ["view"], "projects": ["view"]}),
    "Store Keeper": (False, "Inventory and goods movement",
                     {"inventory": ALL[:4], "purchase": ["view"], "sales": ["view"], "ops": ["view", "create"]}),
    "Employee": (False, "Tasks, daily operations and basic CRM visibility",
                 {"projects": RW, "ops": ["view", "create"], "crm": ["view"]}),
}


def seed_core(app):
    """Essential records so the system is usable on first run."""
    if User.query.first():
        return
    ho = Branch(code="HO", name="Head Office – Mumbai", city="Mumbai", state="Maharashtra", manager="Admin", active=True,
                address="12, Business Park, Andheri East", phone="+91 22 4000 1234")
    db.session.add(ho)
    roles = {}
    for name, (adm, desc, perms) in ROLES.items():
        roles[name] = Role(name=name, description=desc, is_admin=adm, permissions=json.dumps(perms))
        db.session.add(roles[name])
    db.session.flush()
    admin = User(username="admin", full_name="System Administrator", email="admin@yourcompany.com", role_id=roles["Administrator"].id,
                 branch_id=None, active=True)
    admin.set_password("admin123")
    db.session.add(admin)
    db.session.add_all([Account(name="Cash in Hand", kind="Cash", opening_balance=50000),
                        Account(name="HDFC Current A/c", kind="Bank", bank_name="HDFC Bank", account_no="50200012345678",
                                ifsc="HDFC0000123", opening_balance=2500000)])
    db.session.add(Warehouse(code="WH-001", name="Main Warehouse", location="Andheri East, Mumbai", branch_id=ho.id, manager="Store Keeper"))
    mgr = roles["Manager"]
    db.session.add_all([ApprovalRule(name="Large invoices need manager approval", entity_type="invoice", min_amount=100000, approver_role_id=mgr.id),
                        ApprovalRule(name="Large purchase orders need approval", entity_type="purchase-order", min_amount=150000, approver_role_id=mgr.id)])
    db.session.add_all([
        Process(name="Purchase Request", description="Internal purchase request to goods receipt",
                stages="Request, Manager Approval, PO Issued, Goods Received, Invoice Verified, Closed"),
        Process(name="Employee Onboarding", description="New joiner formalities", stages="Offer Accepted, Documents, IT Setup, Induction, Probation Review"),
        Process(name="Customer Complaint", description="Complaint handling workflow", stages="Logged, Investigation, Resolution, Customer Confirmation")])
    for k, v in DEFAULT_SETTINGS.items():
        db.session.add(Setting(key=k, value=v))
    db.session.commit()


def _fake_login(role_name_or_user):
    g.user = role_name_or_user


def seed_demo(app):
    if Customer.query.first():
        return
    rnd = random.Random(7)
    today = date.today()
    ho = Branch.query.first()
    roles = {r.name: r for r in Role.query.all()}
    admin = User.query.filter_by(username="admin").first()
    blr = Branch(code="BLR", name="Bengaluru Branch", city="Bengaluru", state="Karnataka", manager="Rohit Nair", address="MG Road", phone="+91 80 4000 5678")
    db.session.add(blr)
    db.session.flush()
    admin.branch_id = None
    users = {}
    for uname, full, role, pw, br in [("manager", "Anita Deshmukh", "Manager", "manager123", ho), ("sales", "Rahul Verma", "Sales Executive", "sales123", ho),
                                      ("accounts", "Meera Iyer", "Accountant", "accounts123", ho), ("hr", "Kavita Rao", "HR Manager", "hr123", ho),
                                      ("store", "Imran Sheikh", "Store Keeper", "store123", ho), ("staff", "Vikram Singh", "Employee", "staff123", ho)]:
        u = User(username=uname, full_name=full, email=f"{uname}@yourcompany.com", role_id=roles[role].id, branch_id=br.id, active=True)
        u.set_password(pw)
        db.session.add(u)
        users[uname] = u
    users["admin"] = admin
    db.session.flush()
    wh1 = Warehouse.query.first()
    wh2 = Warehouse(code="WH-002", name="Bengaluru Hub", location="Peenya Industrial Area, Bengaluru", branch_id=blr.id, manager="Rohit Nair")
    db.session.add(wh2)
    bank, cash = Account.query.filter_by(kind="Bank").first(), Account.query.filter_by(kind="Cash").first()

    app.test_request_context("/").push()
    _fake_login(admin)

    # ── customers & suppliers ──
    cust_rows = [
        ("Acme Technologies Pvt Ltd", "Acme Technologies", "Maharashtra", "Mumbai", "27AAACA1234F1Z5"),
        ("Bharat Retail Solutions", "Bharat Retail", "Karnataka", "Bengaluru", "29AABCB5678G1Z2"),
        ("Cosmos Logistics LLP", "Cosmos Logistics", "Gujarat", "Ahmedabad", "24AACFC4321H1Z9"),
        ("Delta Healthcare", "Delta Healthcare", "Delhi", "New Delhi", "07AAECD9876J1Z3"),
        ("Evergreen Schools Trust", "Evergreen Schools", "Maharashtra", "Pune", None),
        ("Fusion Foods Pvt Ltd", "Fusion Foods", "Tamil Nadu", "Chennai", "33AAGCF2468K1Z1"),
        ("Globe Travels", "Globe Travels", "Maharashtra", "Mumbai", "27AAHCG1357L1Z6"),
        ("Horizon Realty", "Horizon Realty", "Telangana", "Hyderabad", "36AAICH8642M1Z7"),
        ("Ivy Education Services", "Ivy Education", "Karnataka", "Mysuru", None),
        ("Jupiter Textiles", "Jupiter Textiles", "Gujarat", "Surat", "24AAJCJ9753N1Z4"),
    ]
    customers = []
    for i, (nm, co, st, city, gst) in enumerate(cust_rows, 1):
        c = Customer(code=f"CUS-{i:04d}", name=nm, company=co, state=st, city=city, gstin=gst, email=f"accounts@{co.split()[0].lower()}.com",
                     phone=f"+91 98{rnd.randint(10000000, 99999999)}", status="Active", credit_limit=rnd.choice([100000, 250000, 500000, 1000000]),
                     assigned_to_id=users["sales"].id, address=f"{rnd.randint(1, 99)}, Main Road")
        customers.append(c)
    customers[8].status = "Prospect"
    db.session.add_all(customers)
    sup_rows = [("TechSource Distributors", "Maharashtra", "Mumbai", "27AAKCT1111A1Z1", "Net 30"), ("Delta Components Ltd", "Karnataka", "Bengaluru", "29AALCD2222B1Z2", "Net 45"),
                ("Prime Peripherals", "Delhi", "New Delhi", "07AAMCP3333C1Z3", "Net 15"), ("NetGear Wholesale", "Gujarat", "Vadodara", "24AANCN4444D1Z4", "Net 30"),
                ("OfficeMart Supplies", "Maharashtra", "Thane", "27AAOCO5555E1Z5", "Net 7"), ("PowerSafe Energy", "Tamil Nadu", "Coimbatore", "33AAPCP6666F1Z6", "Net 30")]
    suppliers = []
    for i, (nm, st, city, gst, terms) in enumerate(sup_rows, 1):
        suppliers.append(Supplier(code=f"SUP-{i:04d}", name=nm, state=st, city=city, gstin=gst, payment_terms=terms,
                                  contact_person=rnd.choice(["Suresh Kumar", "Priya Shah", "Arjun Mehta", "Neha Kapoor"]),
                                  phone=f"+91 97{rnd.randint(10000000, 99999999)}", email=f"sales@{nm.split()[0].lower()}.com"))
    db.session.add_all(suppliers)

    # ── products ──
    P = {}
    prod_rows = [("LAP-001", "Business Laptop 14\"", "Computers", "Nos", "8471", 45000, 52000, 18, 5, 10, 14),
                 ("DSK-001", "Desktop PC i5 / 16GB", "Computers", "Nos", "8471", 31000, 38000, 18, 4, 8, 9),
                 ("MON-024", "24\" Full-HD Monitor", "Peripherals", "Nos", "8528", 9200, 11500, 18, 8, 12, 25),
                 ("KBD-001", "Wireless Keyboard", "Peripherals", "Nos", "8471", 800, 1200, 18, 15, 30, 60),
                 ("MSE-001", "Optical Mouse", "Peripherals", "Nos", "8471", 280, 450, 18, 20, 40, 90),
                 ("PRN-001", "Laser Printer A4", "Printers", "Nos", "8443", 14800, 18500, 18, 4, 6, 3),
                 ("RTR-001", "Dual-band WiFi Router", "Networking", "Nos", "8517", 2700, 3800, 18, 10, 20, 35),
                 ("SWT-008", "8-Port Gigabit Switch", "Networking", "Nos", "8517", 1700, 2400, 18, 8, 15, 22),
                 ("UPS-1K", "1 KVA UPS", "Power", "Nos", "8504", 6100, 7800, 18, 5, 8, 4),
                 ("CAB-C6", "Cat6 Cable 305m Box", "Networking", "Box", "8544", 3700, 4900, 18, 6, 10, 15),
                 ("HDD-1T", "External HDD 1TB", "Storage", "Nos", "8471", 3400, 4500, 18, 8, 15, 28),
                 ("SSD-512", "SSD 512GB NVMe", "Storage", "Nos", "8471", 3100, 4200, 18, 10, 20, 40),
                 ("TON-001", "Printer Toner Cartridge", "Consumables", "Nos", "3707", 2300, 3200, 18, 8, 15, 6),
                 ("PPR-A4", "A4 Paper Ream (500 sheets)", "Consumables", "Nos", "4802", 290, 380, 12, 50, 100, 220),
                 ("SVC-INS", "Installation & Setup Service", "Services", "Hrs", "9987", 0, 1500, 18, 0, 0, 0),
                 ("SVC-AMC", "Annual Maintenance Contract", "Services", "Nos", "9987", 0, 12000, 18, 0, 0, 0)]
    for sku, nm, cat, unit, hsn, cost, price, gst, rl, rq, opening in prod_rows:
        if cost:
            price = round(max(price, cost * 1.3) / 100) * 100  # healthy ~30% trading margin
        p = Product(sku=sku, name=nm, category=cat, unit=unit, hsn=hsn, purchase_price=cost, sale_price=price, gst_rate=gst,
                    reorder_level=rl, reorder_qty=rq, track_stock=cat != "Services")
        db.session.add(p)
        P[sku] = (p, opening)
    db.session.flush()
    for sku, (p, opening) in P.items():
        if p.track_stock and opening:
            q1 = opening if sku in ("PRN-001", "UPS-1K", "TON-001") else int(opening * 1.6)
            sv.add_movement(p, wh1.id, q1, "Stock In", note="Opening stock", cost=p.purchase_price)
            if sku not in ("PRN-001", "UPS-1K", "TON-001") and int(opening * 0.6):
                sv.add_movement(p, wh2.id, int(opening * 0.6), "Stock In", note="Opening stock", cost=p.purchase_price)
    db.session.flush()
    prods = {k: v[0] for k, v in P.items()}
    stockable = [p for p in prods.values() if p.track_stock]

    # ── documents helpers ──
    def make(dtype, party, items, when, wh=None, status=None, who=None):
        _fake_login(who or admin)
        d = sv.new_doc(dtype)
        d.date = when
        d.warehouse_id = (wh or wh1).id
        if sv.DOCS[dtype]["party"] == "customer":
            d.customer_id = party.id
        else:
            d.supplier_id = party.id
        for prod, qty, *rest in items:
            price = rest[0] if rest else (prod.sale_price if d.customer_id else prod.purchase_price)
            disc = rest[1] if len(rest) > 1 else 0
            d.lines.append(DocLine(product_id=prod.id, description=prod.name, qty=qty, unit_price=price, discount_pct=disc, tax_rate=prod.gst_rate))
        if sv.DOCS[dtype]["due"]:
            term = int(party.payment_terms.split()[1]) if getattr(party, "payment_terms", "").startswith("Net") else 30
            d.due_date = when + timedelta(days=term)
        db.session.add(d)
        db.session.flush()
        db.session.refresh(d)
        d.recalc("Maharashtra")
        if status:
            ok, _m = sv.change_status(d, status)
            if not ok:
                return None
            db.session.query(StockMovement).filter(StockMovement.doc_id == d.id).update({"date": datetime.combine(when, datetime.min.time()) + timedelta(hours=11)})
        db.session.flush()
        _fake_login(admin)
        return d

    def pay(doc, frac, when, method=None):
        if not doc or doc.balance <= 0:
            return
        amt = round(doc.balance * frac, 2) if frac < 1 else doc.balance
        when = min(when, today)
        sv.record_payment(doc, amt, when, method or rnd.choice(["Bank Transfer", "UPI", "Cheque", "NEFT"]),
                          bank.id if rnd.random() < .85 else cash.id, f"REF{rnd.randint(100000, 999999)}")

    # ── 6 months of trading ──
    months = []
    y, m = today.year, today.month
    for _ in range(6):
        months.append(date(y, m, 1))
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    months.reverse()
    sales_pool = [p for p in stockable] + [prods["SVC-INS"]] * 3
    pos = []
    for mi, ms in enumerate(months):
        last = (months[mi + 1] - timedelta(days=1)) if mi < 5 else today
        # purchases: restock
        for _ in range(1):
            sup = rnd.choice(suppliers)
            items = [(p, rnd.randint(4, 12)) for p in rnd.sample(stockable, 4)]
            when = min(ms + timedelta(days=rnd.randint(2, 9)), last)
            po = make("purchase-order", sup, items, when, status="Ordered")
            if po:
                po.status = "Received"
                bill = sv.convert_doc(po, "purchase-invoice")
                bill.date = min(when + timedelta(days=3), today)
                bill.due_date = bill.date + timedelta(days=30)
                ok, _ = sv.change_status(bill, "Posted")
                db.session.query(StockMovement).filter(StockMovement.doc_id == bill.id).update({"date": datetime.combine(bill.date, datetime.min.time()) + timedelta(hours=10)})
                if ok and mi < 5:
                    pay(bill, 1 if rnd.random() < .85 else .5, bill.date + timedelta(days=rnd.randint(10, 35)))
        # sales
        for k in range(rnd.randint(13, 17)):
            cu = rnd.choice(customers[:9])
            items = [(p, rnd.randint(1, 5), None, rnd.choice([0, 0, 5, 10])) for p in rnd.sample(sales_pool, rnd.randint(2, 3))]
            items = [(p, q, p.sale_price, d) for p, q, _x, d in items]
            when = min(ms + timedelta(days=rnd.randint(3, 27)), last)
            wh = wh2 if cu.state == "Karnataka" and rnd.random() < .6 else wh1
            doc = make("invoice", cu, items, when, wh, status="Issued", who=users["sales"] if False else admin)
            if not doc:
                continue
            age = (today - when).days
            if age > 60:
                pay(doc, 1 if rnd.random() < .8 else .6, when + timedelta(days=rnd.randint(5, 40)))
            elif age > 20 and rnd.random() < .6:
                pay(doc, 1 if rnd.random() < .6 else .5, when + timedelta(days=rnd.randint(5, 20)))
        # a few quotes/orders
        if mi >= 3:
            for _ in range(2):
                cu = rnd.choice(customers)
                items = [(p, rnd.randint(1, 4), p.sale_price, 0) for p in rnd.sample(stockable, 2)]
                q = make("quotation", cu, items, min(ms + timedelta(days=rnd.randint(5, 20)), today))
                q.due_date = q.date + timedelta(days=15)
                q.status = rnd.choice(["Sent", "Accepted", "Draft", "Sent"])
                if mi == 5 and q.status == "Accepted":
                    sv.convert_doc(q, "order")
    # make a few items genuinely low on stock so alerts are visible
    for sku, target in (("PRN-001", 2), ("UPS-1K", 3), ("TON-001", 5), ("KBD-001", 12)):
        pr = prods[sku]
        diff = target - pr.stock
        if diff < 0:
            sv.add_movement(pr, wh1.id, diff, "Adjustment", note="Stock-take correction")
    db.session.flush()
    # confirmed sales order in progress
    so = make("order", customers[2], [(prods["LAP-001"], 4), (prods["MON-024"], 4)], today - timedelta(days=3), status="Confirmed")
    db.session.flush()
    # a sales return
    inv = Document.query.filter_by(dtype="invoice", status="Paid").order_by(Document.id.desc()).first() or Document.query.filter_by(dtype="invoice").first()
    if inv:
        sr = sv.convert_doc(inv, "sales-return")
        sr.lines[:] = [DocLine(product_id=inv.lines[0].product_id, description=inv.lines[0].description, qty=1, unit_price=inv.lines[0].unit_price,
                               discount_pct=inv.lines[0].discount_pct, tax_rate=inv.lines[0].tax_rate)]
        sr.reason = "Defective on arrival"
        db.session.flush(); db.session.refresh(sr); sr.recalc("Maharashtra")
        sv.change_status(sr, "Posted")
    # a draft purchase order + pending-approval invoice raised by a salesperson
    make("purchase-order", suppliers[1], [(prods["LAP-001"], 12), (prods["DSK-001"], 6)], today - timedelta(days=1))
    big = make("invoice", customers[0], [(prods["LAP-001"], 2, prods["LAP-001"].sale_price, 0), (prods["MON-024"], 2, prods["MON-024"].sale_price, 5)], today, status=None, who=users["sales"])
    _fake_login(users["sales"])
    ok, msg = sv.change_status(big, "Issued")
    _fake_login(admin)
    db.session.flush()

    # ── manual income & expenses ──
    for ms in months:
        for cat, amt, party, acc in [("Rent", 30000, "Prime Estates", bank), ("Utilities", rnd.randint(9000, 16000), "MSEDCL", bank),
                                      ("Software & IT", rnd.randint(6000, 14000), "Cloud Vendors", bank), ("Marketing", rnd.randint(5000, 12000), "Google Ads", bank),
                                      ("Office Supplies", rnd.randint(2000, 6000), "Stationery Mart", cash), ("Travel", rnd.randint(4000, 18000), "Various", cash)]:
            sv.add_txn("Expense", cat, amt, acc.id, party, f"{cat} – {ms:%b %Y}", "manual", None, min(ms + timedelta(days=rnd.randint(1, 20)), today))
        sv.add_txn("Income", "Interest Income", rnd.randint(2000, 6000), bank.id, "HDFC Bank", f"Interest – {ms:%b %Y}", "manual", None, min(ms + timedelta(days=27), today))
    sv.add_txn("Income", "Service Income", 35000, bank.id, "Walk-in clients", "Consulting service", "manual", None, today - timedelta(days=12))

    # ── HR ──
    emp_rows = [("Anita Deshmukh", "Management", "General Manager", "manager", 95000, 40000, 15000, 15, "Female"),
                ("Rahul Verma", "Sales", "Sales Executive", "sales", 45000, 18000, 7000, 10, "Male"),
                ("Meera Iyer", "Finance", "Senior Accountant", "accounts", 52000, 20000, 8000, 10, "Female"),
                ("Kavita Rao", "HR", "HR Manager", "hr", 58000, 23000, 9000, 10, "Female"),
                ("Imran Sheikh", "Warehouse", "Store Keeper", "store", 28000, 11000, 4000, 5, "Male"),
                ("Vikram Singh", "Operations", "Operations Associate", "staff", 32000, 12000, 5000, 5, "Male"),
                ("Sneha Kulkarni", "Sales", "Business Development", None, 38000, 15000, 6000, 5, "Female"),
                ("Arjun Nair", "IT", "System Engineer", None, 60000, 24000, 10000, 10, "Male"),
                ("Pooja Mehta", "Support", "Customer Support Lead", None, 34000, 13000, 5000, 5, "Female"),
                ("Rohit Nair", "Management", "Branch Manager – BLR", None, 70000, 28000, 12000, 10, "Male")]
    emps = []
    for i, (nm, dept, des, uname, basic, hra, alw, tds, gen) in enumerate(emp_rows, 1):
        basic, hra, alw = (round(x * .25 / 500) * 500 for x in (basic, hra, alw))
        e = Employee(code=f"EMP-{i:03d}", name=nm, department=dept, designation=des, gender=gen, basic=basic, hra=hra, allowances=alw,
                     tds_percent=tds, status="Active", join_date=today - timedelta(days=rnd.randint(200, 1500)),
                     email=f"{nm.split()[0].lower()}@yourcompany.com", phone=f"+91 99{rnd.randint(10000000, 99999999)}",
                     user_id=users[uname].id if uname else None, branch_id=blr.id if "BLR" in des else ho.id,
                     bank_name="HDFC Bank", bank_account=f"5020{rnd.randint(10000000, 99999999)}", pan=f"ABCDE{rnd.randint(1000, 9999)}F",
                     dob=date(rnd.randint(1980, 1998), rnd.randint(1, 12), rnd.randint(1, 28)))
        emps.append(e)
    db.session.add_all(emps)
    db.session.flush()
    d = today - timedelta(days=75)
    while d <= today:
        if d.weekday() != 6:
            for e in emps:
                if d == today and rnd.random() < .25:
                    continue
                r = rnd.random()
                st = "Present" if r < .9 else "Half Day" if r < .94 else "Absent"
                a = Attendance(employee_id=e.id, date=d, status=st, check_in=f"09:{rnd.randint(0, 40):02d}" if st != "Absent" else None,
                               check_out=f"18:{rnd.randint(0, 40):02d}" if st == "Present" and d < today else None)
                db.session.add(a)
        d += timedelta(days=1)
    db.session.flush()
    leave_rows = [(emps[1], "Casual", 5, 6, "Family function", "Approved"), (emps[5], "Sick", 12, 12, "Fever", "Approved"),
                  (emps[6], "Earned", -3, -2, "Vacation", "Pending"), (emps[8], "Casual", -6, -6, "Personal work", "Pending"),
                  (emps[2], "Sick", 20, 21, "Medical", "Rejected")]
    for e, lt, a, b, why, st in leave_rows:
        f, t = today - timedelta(days=a) if a > 0 else today - timedelta(days=a), today - timedelta(days=b) if b > 0 else today - timedelta(days=b)
        if a > 0:
            f, t = today - timedelta(days=a), today - timedelta(days=b)
        else:
            f, t = today + timedelta(days=-a), today + timedelta(days=-b)
        lr = LeaveRequest(employee_id=e.id, leave_type=lt, from_date=f, to_date=t, days=(t - f).days + 1, reason=why)
        db.session.add(lr)
        db.session.flush()
        if st != "Pending":
            _fake_login(users["hr"])
            apply_leave_decision(lr, st)
            _fake_login(admin)
    # payroll for the two previous months, paid
    pm = []
    y, m = today.year, today.month
    for _ in range(2):
        m -= 1
        if m == 0:
            m, y = 12, y - 1
        pm.append(f"{y}-{m:02d}")
    for mth in reversed(pm):
        yy, mm = map(int, mth.split("-"))
        eom = (date(yy + (mm == 12), mm % 12 + 1, 1) - timedelta(days=1))
        for e in emps:
            p = compute_payroll(e, mth)
            db.session.add(p)
            db.session.flush()
            sv.add_txn("Expense", "Salaries", p.net, bank.id, e.name, f"Salary {mth} – {e.code}", "payroll", p.id, eom)
            p.status, p.paid_date, p.account_id = "Paid", eom, bank.id

    # ── CRM ──
    lead_rows = [("ERP rollout for Kiran Industries", "Kiran Patel", "Kiran Industries", "Website", "Proposal", 850000), ("Laptop refresh – 40 seats", "Divya Menon", "Zenith Consulting", "Referral", "Qualified", 2080000),
                 ("Network revamp", "Sanjay Gupta", "Lotus Hospitals", "Cold Call", "Contacted", 640000), ("Annual maintenance – 3 sites", "Farah Khan", "Bluewave Media", "Email Campaign", "New", 360000),
                 ("School lab setup", "Mr. Joshi", "Sunrise School", "Trade Show", "Proposal", 1200000), ("Printer fleet lease", "Amit Shah", "Sterling Law", "Partner", "Won", 450000),
                 ("CCTV & networking", "Ritu Arora", "Gold Jewellers", "Social Media", "Lost", 520000), ("Office relocation IT", "Naveen Reddy", "Pinnacle Finance", "Referral", "Qualified", 780000),
                 ("Server upgrade", "Tara Bose", "Nimbus Cloud", "Website", "New", 940000), ("Desktop bulk order", "Harsh Vora", "Crown Exports", "Cold Call", "Contacted", 310000),
                 ("POS hardware", "Lata Pillai", "Fresh Basket", "Partner", "Proposal", 270000), ("Wi-Fi for campus", "Dr. Rao", "Medicare Institute", "Trade Show", "New", 690000)]
    leads = []
    for t, n, co, src, st, v in lead_rows:
        l = Lead(title=t, name=n, company=co, source=src, status=st, value=v, owner_id=users["sales"].id if rnd.random() < .7 else users["manager"].id,
                 expected_close=today + timedelta(days=rnd.randint(-5, 60)), phone=f"+91 98{rnd.randint(10000000, 99999999)}", email=f"{n.split()[-1].lower()}@{co.split()[0].lower()}.com")
        leads.append(l)
    db.session.add_all(leads)
    db.session.flush()
    fus = [("Send revised quotation", "Email", 0, customers[0], None), ("Demo of ERP modules", "Demo", 2, None, leads[0]), ("Payment reminder – overdue invoice", "Call", -2, customers[2], None),
           ("Contract renewal discussion", "Meeting", 5, customers[3], None), ("Site visit for survey", "Visit", 1, None, leads[2]), ("Check feedback on laptops", "Call", -1, customers[1], None),
           ("Negotiate pricing", "Call", 3, None, leads[4]), ("Introduce new AMC plans", "Email", 7, customers[5], None)]
    for s, k, off, c, l in fus:
        db.session.add(FollowUp(subject=s, kind=k, due_date=today + timedelta(days=off), customer_id=c.id if c else None, lead_id=l.id if l else None,
                                assigned_to_id=users["sales"].id, priority=rnd.choice(["Medium", "High"]), status="Pending"))
    for i, c in enumerate(customers[:8]):
        for ch, sub, msg in rnd.sample([("Email", "Quotation shared", "Shared the quotation and datasheets as discussed."), ("Call", "Intro call", "Discussed requirements and delivery timelines."),
                                        ("Meeting", "On-site review", "Reviewed the existing setup with their IT head."), ("WhatsApp", "Delivery update", "Shared courier tracking details.")], 2):
            db.session.add(Communication(customer_id=c.id, channel=ch, direction=rnd.choice(["Outbound", "Inbound"]), subject=sub, message=msg,
                                         when=datetime.now() - timedelta(days=rnd.randint(1, 60), hours=rnd.randint(0, 8)), user_id=users["sales"].id))

    # ── Projects ──
    proj_rows = [("Office Network Upgrade – Acme", customers[0], "Active", 18, "High", 450000, "Structured cabling, switches and Wi-Fi for 3 floors."),
                 ("School Computer Lab – Evergreen", customers[4], "Active", 40, "Medium", 900000, "40-seat computer lab with LAN and UPS backup."),
                 ("Internal ERP Rollout", None, "Planning", 75, "High", 250000, "Roll out NexusERP to all branches with training."),
                 ("Warehouse Barcode Setup", None, "Completed", -10, "Low", 120000, "Barcode labelling and scanning at Main Warehouse.")]
    task_bank = ["Site survey", "Bill of materials", "Procurement", "Installation", "Configuration", "Testing & QA", "User training", "Handover & sign-off"]
    team = [users["sales"], users["staff"], users["store"], users["manager"]]
    for i, (nm, cu, st, dl, pr, bud, desc) in enumerate(proj_rows, 1):
        p = Project(code=f"PRJ-{i:03d}", name=nm, customer_id=cu.id if cu else None, manager_id=users["manager"].id, status=st, priority=pr, budget=bud,
                    start_date=today - timedelta(days=45), deadline=today + timedelta(days=dl), description=desc)
        db.session.add(p)
        db.session.flush()
        for u in team[:3]:
            db.session.add(ProjectMember(project_id=p.id, user_id=u.id, role=rnd.choice(["Member", "Coordinator", "Engineer"])))
        for j, tt in enumerate(task_bank[:6 + i % 2]):
            if st == "Completed":
                ts, pg = "Done", 100
            else:
                ts, pg = [("Done", 100), ("Done", 100), ("In Progress", rnd.randint(20, 80)), ("Review", 90), ("To Do", 0), ("To Do", 0), ("To Do", 0)][j % 7]
            t = Task(project_id=p.id, title=tt, assignee_id=rnd.choice(team).id, status=ts, progress=pg, priority=rnd.choice(["Low", "Medium", "High"]),
                     due_date=today + timedelta(days=rnd.randint(-6, 25)) if st != "Completed" else today - timedelta(days=15), est_hours=rnd.randint(6, 30),
                     spent_hours=round(rnd.uniform(2, 28), 1) if pg else 0)
            db.session.add(t)
            db.session.flush()
            if pg:
                db.session.add(TaskUpdate(task_id=t.id, user_id=t.assignee_id, note="Progress update logged", progress=pg, hours=round(rnd.uniform(1, 6), 1), status=ts))

    # ── Operations ──
    for i, (ti, cat, st, hrs) in enumerate([("Morning stock verification", "Logistics", "Completed", 1.5), ("Dispatch of 6 invoices", "Logistics", "Completed", 3),
                                            ("UPS battery maintenance – Main Warehouse", "Maintenance", "In Progress", 2), ("Vendor call – delayed shipment", "Admin", "Completed", .5),
                                            ("Month-end closing checklist", "Finance", "Planned", 4), ("Customer escalation – printer replacement", "Customer Support", "Blocked", 1)]):
        db.session.add(DailyOperation(date=today - timedelta(days=0 if i < 4 else 1), title=ti, category=cat, status=st, hours=hrs, branch_id=ho.id,
                                      user_id=users[rnd.choice(["staff", "store", "manager"])].id, details="Logged from demo data."))
    for ti, to, st, off, pr in [("Prepare GST return working papers", "accounts", "In Progress", 3, "High"), ("Reconcile bank statement", "accounts", "Assigned", 5, "Medium"),
                                ("Follow up pending quotations", "sales", "Assigned", 2, "High"), ("Cycle count – networking items", "store", "Assigned", 4, "Medium"),
                                ("Onboard new support lead", "hr", "In Progress", 6, "Medium"), ("Update product price list", "staff", "Completed", -2, "Low")]:
        db.session.add(WorkAllocation(title=ti, assigned_to_id=users[to].id, assigned_by_id=users["manager"].id, status=st, due_date=today + timedelta(days=off),
                                      priority=pr, details="Assigned from the operations desk."))
    db.session.flush()
    procs = Process.query.all()
    for pr, ti, ref, idx in [(procs[0], "Purchase of 10 laptops", "PR-2041", 2), (procs[0], "Replace warehouse UPS", "PR-2044", 1), (procs[1], "Onboard: Sneha Kulkarni", "EMP-007", 3),
                             (procs[2], "Complaint #118 – late delivery", "CMP-118", 1)]:
        r = ProcessRun(process_id=pr.id, title=ti, reference=ref, stage_index=idx, owner_id=users["manager"].id)
        db.session.add(r)
        db.session.flush()
        for i2, s in enumerate(pr.stage_list[:idx + 1]):
            db.session.add(ProcessLog(run_id=r.id, stage=s, note="Process started" if i2 == 0 else f"Completed “{pr.stage_list[i2 - 1]}”", user_id=users["manager"].id))
    db.session.add(Approval(title="Approve overtime budget – Warehouse", entity_type="manual", amount=24000, requested_by_id=users["store"].id,
                            approver_role_id=roles["Manager"].id, note="Extra shifts needed for quarter-end stock take."))
    db.session.commit()
    _fake_login(None)
    try:
        from flask import _request_ctx_stack  # noqa
    except Exception:
        pass
