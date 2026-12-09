import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from sqlalchemy import func

from ..extensions import db
from ..models import *
from .. import services as sv
from ..utils import (perm, cur, audit, date_range, parse_date, csv_response, scope, active_branch_id, resolve,
                     fmt_date, fmt_num, month_labels)

bp = Blueprint("reports", __name__, url_prefix="/reports")


@bp.route("/")
@perm("reports")
def index():
    return render_template("reports/index.html", saved=SavedReport.query.order_by(SavedReport.id.desc()).all())


def _docs(dtype, d0, d1, party=None):
    q = scope(Document.query.filter(Document.dtype == dtype, Document.date >= d0, Document.date <= d1,
                                    Document.status.notin_(["Draft", "Cancelled"])), Document)
    if party:
        q = q.filter((Document.customer_id if dtype == "invoice" else Document.supplier_id) == party)
    return q.order_by(Document.date).all()


def _trade_report(kind):
    sales = kind == "sales"
    dt, rt = ("invoice", "sales-return") if sales else ("purchase-invoice", "purchase-return")
    d0, d1 = date_range("year")
    party = request.args.get("party", type=int)
    docs, rets = _docs(dt, d0, d1, party), _docs(rt, d0, d1, party)
    monthly = defaultdict(float)
    for d in docs:
        monthly[d.date.strftime("%Y-%m")] += d.total
    by_party = defaultdict(lambda: dict(name="", n=0, total=0.0, paid=0.0))
    by_prod = defaultdict(lambda: dict(name="", sku="", qty=0.0, value=0.0))
    for d in docs:
        p = by_party[d.party.id]
        p["name"] = d.party.name
        p["n"] += 1
        p["total"] += d.total
        p["paid"] += d.paid
        for ln in d.lines:
            k = ln.product_id or ln.description
            x = by_prod[k]
            x["name"] = ln.product.name if ln.product else ln.description
            x["sku"] = ln.product.sku if ln.product else ""
            x["qty"] += ln.qty
            x["value"] += ln.taxable
    if request.args.get("export"):
        return csv_response(f"{kind}_report.csv", ["Number", "Date", "Party", "Status", "Taxable", "Tax", "Total", "Paid", "Balance"],
                            [(d.number, d.date, d.party.name, d.status, d.subtotal, d.tax_total, d.total, d.paid, d.balance) for d in docs])
    m = sorted(monthly)
    total = sum(d.total for d in docs)
    return render_template("reports/trade.html", kind=kind, sales=sales, docs=docs, rets=rets, d0=d0, d1=d1, party=party,
                           parties=(Customer if sales else Supplier).query.order_by("name").all(),
                           kpi=dict(total=total, taxable=sum(d.subtotal for d in docs), tax=sum(d.tax_total for d in docs),
                                    n=len(docs), avg=total / len(docs) if docs else 0, returns=sum(r.total for r in rets),
                                    paid=sum(d.paid for d in docs), due=sum(d.balance for d in docs)),
                           chart=dict(labels=[datetime.strptime(x, "%Y-%m").strftime("%b %y") for x in m], values=[round(monthly[x], 2) for x in m]),
                           top_parties=sorted(by_party.values(), key=lambda x: -x["total"])[:10],
                           top_prods=sorted(by_prod.values(), key=lambda x: -x["value"])[:10])


@bp.route("/sales")
@perm("reports")
def sales():
    return _trade_report("sales")


@bp.route("/purchase")
@perm("reports")
def purchase():
    return _trade_report("purchase")


@bp.route("/financial")
@perm("reports")
def financial():
    d0, d1 = date_range("year")
    p = sv.compute_pnl(d0, d1, active_branch_id())
    tx = scope(Transaction.query.filter(Transaction.date >= d0, Transaction.date <= d1, Transaction.category != "Transfer"), Transaction).all()
    mi, me = defaultdict(float), defaultdict(float)
    for t in tx:
        (mi if t.kind == "Income" else me)[t.date.strftime("%Y-%m")] += t.amount
    months = sorted(set(mi) | set(me))
    accounts = Account.query.filter_by(active=True).all()
    inv = Document.query.filter(Document.dtype == "invoice", Document.status.in_(["Issued", "Partial"])).all()
    bills = Document.query.filter(Document.dtype == "purchase-invoice", Document.status.in_(["Posted", "Partial"])).all()
    stock_val = sum(sv.stock_totals().get(pr.id, 0) * (pr.purchase_price or 0) for pr in Product.query.filter_by(track_stock=True))
    if request.args.get("export"):
        return csv_response("cash_flow.csv", ["Month", "Cash in", "Cash out", "Net"],
                            [(m, mi[m], me[m], mi[m] - me[m]) for m in months])
    cash = sum(a.balance for a in accounts)
    return render_template("reports/financial.html", p=p, d0=d0, d1=d1, accounts=accounts, cash=cash,
                           receivable=sum(d.balance for d in inv), payable=sum(d.balance for d in bills), stock_val=stock_val,
                           flow=dict(labels=[datetime.strptime(m, "%Y-%m").strftime("%b %y") for m in months],
                                     inc=[round(mi[m], 2) for m in months], exp=[round(me[m], 2) for m in months]),
                           cats=dict(labels=list(p["expenses"].keys()), values=[round(v, 2) for v in p["expenses"].values()]))


@bp.route("/performance")
@perm("reports")
def performance():
    d0, d1 = date_range("year")
    # sales by salesperson
    by_user = defaultdict(lambda: dict(name="", n=0, total=0.0, paid=0.0))
    for d in _docs("invoice", d0, d1):
        u = by_user[d.created_by_id or 0]
        u["name"] = d.created_by.full_name if d.created_by else "—"
        u["n"] += 1
        u["total"] += d.total
        u["paid"] += d.paid
    leads = defaultdict(lambda: dict(name="", total=0, won=0, lost=0, value=0.0, won_value=0.0))
    for l in Lead.query.filter(Lead.created_at >= datetime.combine(d0, datetime.min.time())):
        x = leads[l.owner_id or 0]
        x["name"] = l.owner.full_name if l.owner else "Unassigned"
        x["total"] += 1
        x["value"] += l.value or 0
        if l.status == "Won":
            x["won"] += 1
            x["won_value"] += l.value or 0
        if l.status == "Lost":
            x["lost"] += 1
    tasks = []
    for u in User.query.filter_by(active=True):
        ts = Task.query.filter_by(assignee_id=u.id).all()
        if ts:
            done = sum(1 for t in ts if t.status == "Done")
            tasks.append(dict(name=u.full_name, total=len(ts), done=done, overdue=sum(1 for t in ts if t.overdue),
                              hours=sum(t.spent_hours or 0 for t in ts), rate=round(done * 100 / len(ts))))
    today = date.today()
    m0 = today.replace(day=1)
    wd = sum(1 for i in range((today - m0).days + 1) if (m0 + timedelta(days=i)).weekday() != 6) or 1
    att = []
    for e in Employee.query.filter_by(status="Active").order_by(Employee.name):
        recs = Attendance.query.filter(Attendance.employee_id == e.id, Attendance.date >= m0, Attendance.date <= today).all()
        pr = sum({"Present": 1, "Half Day": .5, "Leave": 1}.get(r.status, 0) for r in recs)
        att.append(dict(name=e.name, dept=e.department, present=pr, rate=min(100, round(pr * 100 / wd))))
    projects = Project.query.filter(Project.status != "Cancelled").order_by(Project.deadline).all()
    inv = _docs("invoice", d0, d1)
    billed, collected = sum(d.total for d in inv), sum(d.paid for d in inv)
    if request.args.get("export"):
        return csv_response("performance_sales_by_user.csv", ["User", "Invoices", "Sales", "Collected"],
                            [(u["name"], u["n"], u["total"], u["paid"]) for u in by_user.values()])
    return render_template("reports/performance.html", d0=d0, d1=d1, users=sorted(by_user.values(), key=lambda x: -x["total"]),
                           leads=sorted(leads.values(), key=lambda x: -x["won_value"]), tasks=tasks, att=att, projects=projects,
                           billed=billed, collected=collected, wd=wd)


# ───────────────────────── Custom report builder ─────────────────────────
def _ds():
    D = {}

    def add(key, title, model, cols, base=None):
        D[key] = dict(title=title, model=model, cols=cols, base=base)
    add("customers", "Customers", Customer, [("code", "Code"), ("name", "Name"), ("company", "Company"), ("email", "Email"), ("phone", "Phone"),
        ("city", "City"), ("state", "State"), ("gstin", "GSTIN"), ("status", "Status"), ("credit_limit", "Credit Limit"),
        ("outstanding", "Outstanding"), ("assigned_to.full_name", "Account Owner"), ("created_at", "Created")])
    add("leads", "Leads", Lead, [("title", "Title"), ("name", "Contact"), ("company", "Company"), ("source", "Source"), ("status", "Stage"),
        ("value", "Value"), ("owner.full_name", "Owner"), ("expected_close", "Expected Close"), ("created_at", "Created")])
    add("suppliers", "Suppliers", Supplier, [("code", "Code"), ("name", "Name"), ("contact_person", "Contact"), ("phone", "Phone"),
        ("city", "City"), ("state", "State"), ("gstin", "GSTIN"), ("payment_terms", "Terms"), ("outstanding", "Payable")])
    add("products", "Products", Product, [("sku", "SKU"), ("name", "Name"), ("category", "Category"), ("unit", "Unit"), ("hsn", "HSN"),
        ("purchase_price", "Cost"), ("sale_price", "Price"), ("gst_rate", "GST %"), ("stock", "Stock"), ("reorder_level", "Reorder Level")])
    docs = [("number", "Number"), ("date", "Date"), ("due_date", "Due"), ("party.name", "Party"), ("status", "Status"),
            ("subtotal", "Taxable"), ("tax_total", "Tax"), ("total", "Total"), ("paid", "Paid"), ("balance", "Balance"),
            ("created_by.full_name", "Created By"), ("branch.name", "Branch")]
    for key, title, dt in (("sales-invoices", "Sales Invoices", "invoice"), ("quotations", "Quotations", "quotation"),
                           ("sales-orders", "Sales Orders", "order"), ("purchase-bills", "Purchase Invoices", "purchase-invoice"),
                           ("purchase-orders", "Purchase Orders", "purchase-order")):
        add(key, title, Document, docs, lambda q, dt=dt: q.filter(Document.dtype == dt))
    add("payments", "Payments (receipts & vendor)", Payment, [("number", "Number"), ("kind", "Kind"), ("date", "Date"), ("party.name", "Party"),
        ("doc.number", "Against"), ("amount", "Amount"), ("method", "Method"), ("account.name", "Account"), ("reference", "Reference")])
    add("transactions", "Income & Expenses", Transaction, [("date", "Date"), ("kind", "Type"), ("category", "Category"), ("party", "Party"),
        ("description", "Description"), ("amount", "Amount"), ("account.name", "Account"), ("source", "Source")])
    add("stock-movements", "Stock Movements", StockMovement, [("date", "Date"), ("product.name", "Product"), ("warehouse.name", "Warehouse"),
        ("kind", "Type"), ("qty", "Qty"), ("ref", "Reference"), ("note", "Note")])
    add("employees", "Employees", Employee, [("code", "ID"), ("name", "Name"), ("department", "Department"), ("designation", "Designation"),
        ("join_date", "Joined"), ("status", "Status"), ("basic", "Basic"), ("hra", "HRA"), ("allowances", "Allowances"), ("gross", "Gross"), ("branch.name", "Branch")])
    add("attendance", "Attendance", Attendance, [("date", "Date"), ("employee.name", "Employee"), ("status", "Status"), ("check_in", "In"), ("check_out", "Out")])
    add("payroll", "Payroll", Payroll, [("month", "Month"), ("employee.name", "Employee"), ("paid_days", "Paid Days"), ("gross", "Gross"),
        ("total_deductions", "Deductions"), ("net", "Net Pay"), ("status", "Status"), ("paid_date", "Paid On")])
    add("projects", "Projects", Project, [("code", "Code"), ("name", "Name"), ("customer.name", "Client"), ("manager.full_name", "Manager"),
        ("start_date", "Start"), ("deadline", "Deadline"), ("status", "Status"), ("priority", "Priority"), ("progress", "Progress %"), ("budget", "Budget")])
    add("tasks", "Tasks", Task, [("title", "Task"), ("project.name", "Project"), ("assignee.full_name", "Assignee"), ("status", "Status"),
        ("priority", "Priority"), ("due_date", "Deadline"), ("progress", "Progress %"), ("est_hours", "Est. Hrs"), ("spent_hours", "Spent Hrs")])
    return D


OPS = [("contains", "contains"), ("eq", "equals"), ("ne", "not equals"), ("gt", ">"), ("ge", "≥"), ("lt", "<"), ("le", "≤"),
       ("empty", "is empty"), ("notempty", "is not empty")]


def _match(val, op, raw):
    if op == "empty":
        return val in (None, "")
    if op == "notempty":
        return val not in (None, "")
    if val is None:
        return op == "ne"
    if op == "contains":
        return raw.lower() in str(val).lower()
    try:
        if isinstance(val, (datetime, date)):
            rhs = parse_date(raw)
            lhs = val.date() if isinstance(val, datetime) else val
            if rhs is None:
                return False
        elif isinstance(val, bool):
            lhs, rhs = val, raw.lower() in ("1", "true", "yes", "y")
        elif isinstance(val, (int, float)):
            lhs, rhs = float(val), float(raw)
        else:
            lhs, rhs = str(val).lower(), raw.lower()
    except ValueError:
        return False
    return {"eq": lhs == rhs, "ne": lhs != rhs, "gt": lhs > rhs, "ge": lhs >= rhs, "lt": lhs < rhs, "le": lhs <= rhs}.get(op, False)


def _cell(v):
    if isinstance(v, (datetime, date)):
        return fmt_date(v, "%d %b %Y %H:%M" if isinstance(v, datetime) else "%d %b %Y")
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, float):
        return f"{v:,.2f}"
    return "" if v is None else v


@bp.route("/custom")
@perm("reports")
def custom():
    DS = _ds()
    key = request.args.get("dataset") or ""
    ds = DS.get(key)
    result = None
    if ds:
        labels = dict(ds["cols"])
        selected = [c for c in request.args.getlist("col") if c in labels] or [c for c, _ in ds["cols"][:6]]
        q = ds["model"].query
        if ds["base"]:
            q = ds["base"](q)
        q = scope(q, ds["model"])
        rows = q.limit(20000).all()
        for i in range(1, 4):
            f, op, v = request.args.get(f"f{i}"), request.args.get(f"op{i}"), (request.args.get(f"v{i}") or "").strip()
            if f in labels and op and (v or op in ("empty", "notempty")):
                rows = [r for r in rows if _match(resolve(r, f), op, v)]
        sort = request.args.get("sort")
        if sort in labels:
            rows.sort(key=lambda r: (resolve(r, sort) is None, str(resolve(r, sort)) if not isinstance(resolve(r, sort), (int, float, date, datetime)) else resolve(r, sort)),
                      reverse=request.args.get("desc") == "1")
        limit = min(request.args.get("limit", 500, type=int) or 500, 5000)
        total_rows = len(rows)
        rows = rows[:limit]
        data = [[resolve(r, c) for c in selected] for r in rows]
        sums = [sum(v for v in col if isinstance(v, (int, float)) and not isinstance(v, bool)) if all(isinstance(v, (int, float)) or v is None for v in col) and any(isinstance(v, (int, float)) for v in col) else None
                for col in zip(*data)] if data else []
        if request.args.get("export"):
            return csv_response(f"{key}_report.csv", [labels[c] for c in selected],
                                [[(_cell(v) if isinstance(v, (date, datetime)) else v) for v in row] for row in data])
        result = dict(headers=[labels[c] for c in selected], rows=[[_cell(v) for v in row] for row in data], sums=sums,
                      selected=selected, total=total_rows, shown=len(data))
    return render_template("reports/custom.html", DS=DS, key=key, ds=ds, result=result, ops=OPS,
                           qs=urlencode(request.args, doseq=True), a=request.args,
                           saved=SavedReport.query.order_by(SavedReport.name).all(),
                           selected=result["selected"] if result else [])


@bp.route("/custom/save", methods=["POST"])
@perm("reports", "create")
def custom_save():
    name, qs = request.form.get("name"), request.form.get("qs")
    ds = request.form.get("dataset")
    if name and ds:
        db.session.add(SavedReport(name=name, dataset=ds, config=qs, user_id=cur().id))
        audit("create", "reports", "SavedReport", None, name)
        db.session.commit()
        flash(f"Report “{name}” saved.", "success")
    return redirect(url_for("reports.custom") + "?" + (qs or ""))


@bp.route("/custom/open/<int:rid>")
@perm("reports")
def custom_open(rid):
    r = db.session.get(SavedReport, rid) or abort(404)
    return redirect(url_for("reports.custom") + "?" + (r.config or ""))


@bp.route("/custom/delete/<int:rid>", methods=["POST"])
@perm("reports", "delete")
def custom_delete(rid):
    r = db.session.get(SavedReport, rid) or abort(404)
    db.session.delete(r)
    db.session.commit()
    flash("Saved report deleted.", "success")
    return redirect(url_for("reports.index"))
