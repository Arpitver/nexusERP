from collections import defaultdict
from datetime import date, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort

from ..extensions import db
from ..models import Account, Transaction, Document, Customer, Supplier, Product
from .. import services as sv
from ..utils import perm, cur, audit, date_range, parse_date, csv_response, active_branch_id, scope, money

bp = Blueprint("accounting", __name__, url_prefix="/accounts")


@bp.route("/cash-bank")
@perm("accounts")
def cash_bank():
    accounts = Account.query.order_by(Account.kind.desc(), Account.name).all()
    recent = scope(Transaction.query, Transaction).order_by(Transaction.date.desc(), Transaction.id.desc()).limit(10).all()
    return render_template("accounts/cash_bank.html", accounts=accounts, total=sum(a.balance for a in accounts if a.active),
                           recent=recent)


@bp.route("/ledger/<int:aid>")
@perm("accounts")
def ledger(aid):
    a = db.session.get(Account, aid) or abort(404)
    d0, d1 = date_range("year")
    before = Transaction.query.filter(Transaction.account_id == aid, Transaction.date < d0).all()
    bal = (a.opening_balance or 0) + sum(t.amount if t.kind == "Income" else -t.amount for t in before)
    opening = bal
    rows = []
    for t in Transaction.query.filter(Transaction.account_id == aid, Transaction.date >= d0, Transaction.date <= d1) \
            .order_by(Transaction.date, Transaction.id):
        bal += t.amount if t.kind == "Income" else -t.amount
        rows.append((t, round(bal, 2)))
    if request.args.get("export"):
        return csv_response(f"ledger_{a.name}.csv", ["Date", "Description", "Category", "In", "Out", "Balance"],
                            [(t.date, t.description, t.category, t.amount if t.kind == "Income" else "",
                              t.amount if t.kind == "Expense" else "", b) for t, b in rows])
    return render_template("accounts/ledger.html", a=a, rows=rows, opening=opening, closing=bal, d0=d0, d1=d1,
                           inflow=sum(t.amount for t, _ in rows if t.kind == "Income"),
                           outflow=sum(t.amount for t, _ in rows if t.kind == "Expense"))


@bp.route("/transfer", methods=["GET", "POST"])
@perm("accounts", "create")
def transfer():
    accounts = Account.query.filter_by(active=True).all()
    if request.method == "POST":
        try:
            a, b = int(request.form.get("from_id") or 0), int(request.form.get("to_id") or 0)
            amt = float(request.form.get("amount") or 0)
            if not a or not b or a == b:
                raise ValueError("Choose two different accounts.")
            if amt <= 0:
                raise ValueError("Amount must be greater than zero.")
            fa, ta = db.session.get(Account, a), db.session.get(Account, b)
            if amt > fa.balance + 0.005:
                raise ValueError(f"{fa.name} only has {money(fa.balance)}.")
            when = parse_date(request.form.get("date"), date.today())
            note = request.form.get("note") or ""
            sv.add_txn("Expense", "Transfer", amt, a, ta.name, f"Transfer to {ta.name}. {note}".strip(), "transfer", None, when)
            sv.add_txn("Income", "Transfer", amt, b, fa.name, f"Transfer from {fa.name}. {note}".strip(), "transfer", None, when)
            audit("transfer", "accounts", "Transfer", None, f"{fa.name} → {ta.name}: {money(amt)}")
            db.session.commit()
            flash(f"{money(amt)} transferred from {fa.name} to {ta.name}.", "success")
            return redirect(url_for("accounting.cash_bank"))
        except ValueError as e:
            flash(str(e), "danger")
    return render_template("accounts/transfer.html", accounts=accounts, today=date.today())


def _aging(kind):
    dtype = "invoice" if kind == "customer" else "purchase-invoice"
    docs = Document.query.filter(Document.dtype == dtype, Document.status.in_(["Issued", "Posted", "Partial"])).all()
    today = date.today()
    rows, by_party = [], defaultdict(lambda: dict(name="", total=0, buckets=[0, 0, 0, 0, 0], id=None))
    for d in docs:
        if d.balance <= 0.005:
            continue
        late = (today - d.due_date).days if d.due_date else 0
        b = 0 if late <= 0 else 1 if late <= 30 else 2 if late <= 60 else 3 if late <= 90 else 4
        rows.append((d, late, b))
        p = by_party[d.party.id]
        p["name"], p["id"] = d.party.name, d.party.id
        p["total"] += d.balance
        p["buckets"][b] += d.balance
    rows.sort(key=lambda r: -r[1])
    return rows, sorted(by_party.values(), key=lambda p: -p["total"])


@bp.route("/<kind>")
@perm("accounts")
def outstanding(kind):
    if kind not in ("receivable", "payable"):
        abort(404)
    rows, parties = _aging("customer" if kind == "receivable" else "supplier")
    tot = sum(r[0].balance for r in rows)
    over = sum(r[0].balance for r in rows if r[1] > 0)
    if request.args.get("export"):
        return csv_response(f"{kind}.csv", ["Document", "Party", "Date", "Due", "Days overdue", "Total", "Paid", "Balance"],
                            [(d.number, d.party.name, d.date, d.due_date, max(l, 0), d.total, d.paid + d.credited, d.balance) for d, l, _ in rows])
    return render_template("accounts/outstanding.html", kind=kind, rows=rows, parties=parties, total=tot, overdue=over)


@bp.route("/pnl")
@perm("accounts")
def pnl():
    d0, d1 = date_range("year")
    p = sv.compute_pnl(d0, d1, active_branch_id())
    if request.args.get("export"):
        rows = [("Revenue (net of tax)", p["revenue"]), ("Less: Sales returns", -p["returns"]), ("Net revenue", p["net_revenue"]),
                ("Cost of goods sold", -p["cogs"]), ("Gross profit", p["gross_profit"])]
        rows += [(f"Other income – {k}", v) for k, v in p["other_income"].items()]
        rows += [(f"Expense – {k}", -v) for k, v in p["expenses"].items()]
        rows.append(("Net profit", p["net_profit"]))
        return csv_response("profit_and_loss.csv", ["Line", "Amount"], rows)
    return render_template("accounts/pnl.html", p=p, d0=d0, d1=d1)


# ───────────────────────── GST ─────────────────────────
def gst_data(d0, d1):
    def docs(dt):
        return Document.query.filter(Document.dtype == dt, Document.date >= d0, Document.date <= d1,
                                     Document.status.in_(["Issued", "Posted", "Partial", "Paid"])).order_by(Document.date).all()
    sales, sret, purch, pret = docs("invoice"), docs("sales-return"), docs("purchase-invoice"), docs("purchase-return")

    def tot(ds, sign=1):
        return dict(taxable=sign * sum(d.subtotal for d in ds), cgst=sign * sum(d.cgst for d in ds),
                    sgst=sign * sum(d.sgst for d in ds), igst=sign * sum(d.igst for d in ds),
                    tax=sign * sum(d.tax_total for d in ds))
    out_s, out_r, in_p, in_r = tot(sales), tot(sret, -1), tot(purch), tot(pret, -1)
    output = {k: out_s[k] + out_r[k] for k in out_s}
    inputs = {k: in_p[k] + in_r[k] for k in in_p}
    net = {k: output[k] - inputs[k] for k in output}

    rate = defaultdict(lambda: dict(taxable=0.0, tax=0.0))
    hsn = defaultdict(lambda: dict(desc="", qty=0.0, taxable=0.0, tax=0.0, rate=0))
    for ds, sign in ((sales, 1), (sret, -1)):
        for d in ds:
            for ln in d.lines:
                rate[ln.tax_rate]["taxable"] += sign * ln.taxable
                rate[ln.tax_rate]["tax"] += sign * ln.tax_amount
                key = (ln.product.hsn if ln.product and ln.product.hsn else "—", ln.tax_rate)
                h = hsn[key]
                h["desc"] = ln.product.name if ln.product else ln.description
                h["qty"] += sign * ln.qty
                h["taxable"] += sign * ln.taxable
                h["tax"] += sign * ln.tax_amount
    in_rate = defaultdict(lambda: dict(taxable=0.0, tax=0.0))
    for ds, sign in ((purch, 1), (pret, -1)):
        for d in ds:
            for ln in d.lines:
                in_rate[ln.tax_rate]["taxable"] += sign * ln.taxable
                in_rate[ln.tax_rate]["tax"] += sign * ln.tax_amount
    return dict(sales=sales, sret=sret, purch=purch, pret=pret, output=output, inputs=inputs, net=net,
                rate=sorted(rate.items()), in_rate=sorted(in_rate.items()),
                hsn=sorted(((k[0], k[1], v) for k, v in hsn.items()), key=lambda x: (x[0], x[1])),
                b2b=[d for d in sales if d.customer and d.customer.gstin],
                b2c=[d for d in sales if not (d.customer and d.customer.gstin)])


@bp.route("/gst")
@perm("accounts")
def gst():
    d0, d1 = date_range("month")
    g = gst_data(d0, d1)
    exp = request.args.get("export")
    if exp:
        hdr = ["Type", "Number", "Date", "Party", "GSTIN", "Taxable", "CGST", "SGST", "IGST", "Total"]
        rows = []
        for label, ds in (("Sales", g["sales"]), ("Sales return", g["sret"]), ("Purchase", g["purch"]), ("Purchase return", g["pret"])):
            for d in ds:
                rows.append((label, d.number, d.date, d.party.name, d.party.gstin, d.subtotal, d.cgst, d.sgst, d.igst, d.total))
        return csv_response("gst_register.csv", hdr, rows)
    return render_template("accounts/gst.html", g=g, d0=d0, d1=d1)
