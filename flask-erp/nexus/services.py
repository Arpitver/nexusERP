"""Business logic shared by views: documents, stock, approvals, payments, statements."""
from datetime import date, timedelta

from sqlalchemy import func

from .extensions import db
from .models import (Document, DocLine, Payment, Transaction, StockMovement, Product, Warehouse, Approval,
                     ApprovalRule, Customer, Supplier, Account)
from .utils import S, Sf, cur, audit, next_number, parse_date, active_branch_id, money

# ─────────────────────────── Document configuration ───────────────────────────
DOCS = {
    "quotation": dict(prefix="QT", title="Quotation", plural="Quotations", module="sales", party="customer",
                      due="Valid Until", icon="bi-file-earmark-text",
                      statuses=["Draft", "Sent", "Accepted", "Rejected", "Converted"],
                      flow={"Draft": [("Sent", "Mark as Sent", "primary")],
                            "Sent": [("Accepted", "Customer Accepted", "success"), ("Rejected", "Customer Rejected", "danger")]},
                      cancel_from=[], post=None, stock=0, gate=None, edit_from=["Draft", "Sent"],
                      convert=[("order", "Create Sales Order")], convert_from=["Draft", "Sent", "Accepted"],
                      converted_status="Converted"),
    "order": dict(prefix="SO", title="Sales Order", plural="Sales Orders", module="sales", party="customer",
                  due="Delivery Date", icon="bi-cart-check",
                  statuses=["Draft", "Confirmed", "Delivered", "Invoiced", "Cancelled"],
                  flow={"Draft": [("Confirmed", "Confirm Order", "primary")],
                        "Confirmed": [("Delivered", "Mark Delivered", "success")]},
                  cancel_from=["Draft", "Confirmed"], post=None, stock=0, gate="Confirmed", edit_from=["Draft"],
                  convert=[("invoice", "Create Invoice")], convert_from=["Confirmed", "Delivered"],
                  converted_status="Invoiced"),
    "invoice": dict(prefix="INV", title="Invoice", plural="Sales Invoices", module="sales", party="customer",
                    due="Due Date", icon="bi-receipt",
                    statuses=["Draft", "Issued", "Partial", "Paid", "Cancelled"],
                    flow={"Draft": [("Issued", "Issue Invoice", "primary")]},
                    cancel_from=["Draft", "Issued"], post="Issued", stock=-1, gate="Issued", edit_from=["Draft"],
                    convert=[("sales-return", "Create Sales Return")], convert_from=["Issued", "Partial", "Paid"],
                    converted_status=None),
    "sales-return": dict(prefix="SR", title="Sales Return", plural="Sales Returns", module="sales",
                         party="customer", due="", icon="bi-arrow-return-left",
                         statuses=["Draft", "Posted", "Cancelled"],
                         flow={"Draft": [("Posted", "Post Return", "primary")]},
                         cancel_from=["Draft", "Posted"], post="Posted", stock=+1, gate="Posted",
                         edit_from=["Draft"], convert=[], convert_from=[], converted_status=None),
    "purchase-order": dict(prefix="PO", title="Purchase Order", plural="Purchase Orders", module="purchase",
                           party="supplier", due="Expected Delivery", icon="bi-bag-check",
                           statuses=["Draft", "Ordered", "Received", "Billed", "Cancelled"],
                           flow={"Draft": [("Ordered", "Place Order", "primary")],
                                 "Ordered": [("Received", "Mark Received", "success")]},
                           cancel_from=["Draft", "Ordered"], post=None, stock=0, gate="Ordered",
                           edit_from=["Draft"], convert=[("purchase-invoice", "Create Purchase Invoice")],
                           convert_from=["Ordered", "Received"], converted_status="Billed"),
    "purchase-invoice": dict(prefix="PB", title="Purchase Invoice", plural="Purchase Invoices",
                             module="purchase", party="supplier", due="Due Date", icon="bi-receipt-cutoff",
                             statuses=["Draft", "Posted", "Partial", "Paid", "Cancelled"],
                             flow={"Draft": [("Posted", "Post Bill", "primary")]},
                             cancel_from=["Draft", "Posted"], post="Posted", stock=+1, gate="Posted",
                             edit_from=["Draft"], convert=[("purchase-return", "Create Purchase Return")],
                             convert_from=["Posted", "Partial", "Paid"], converted_status=None),
    "purchase-return": dict(prefix="PR", title="Purchase Return", plural="Purchase Returns", module="purchase",
                            party="supplier", due="", icon="bi-arrow-return-right",
                            statuses=["Draft", "Posted", "Cancelled"],
                            flow={"Draft": [("Posted", "Post Return", "primary")]},
                            cancel_from=["Draft", "Posted"], post="Posted", stock=-1, gate="Posted",
                            edit_from=["Draft"], convert=[], convert_from=[], converted_status=None),
}
STOCK_KIND = {"invoice": "Sale", "purchase-invoice": "Purchase", "sales-return": "Sales Return",
              "purchase-return": "Purchase Return"}
INVOICE_TYPES = ("invoice", "purchase-invoice")
RETURN_PARENT = {"sales-return": "invoice", "purchase-return": "purchase-invoice"}


def cfg(dtype):
    return DOCS[dtype]


def is_posted(doc):
    c = DOCS[doc.dtype]
    return bool(c["post"]) and doc.status not in ("Draft", "Cancelled")


# ─────────────────────────── Stock ───────────────────────────
def available(product_id, wh_id):
    v = db.session.query(func.coalesce(func.sum(StockMovement.qty), 0)).filter(
        StockMovement.product_id == product_id, StockMovement.warehouse_id == wh_id).scalar()
    return float(v or 0)


def add_movement(product, wh_id, qty, kind, ref="", doc_id=None, cost=0, note=""):
    db.session.add(StockMovement(product_id=product.id, warehouse_id=wh_id, qty=qty, kind=kind, ref=ref,
                                 doc_id=doc_id, unit_cost=cost, note=note, user_id=cur().id if cur() else None))


def post_stock(doc, reverse=False):
    """Apply (or reverse) the stock effect of a posted document."""
    c = DOCS[doc.dtype]
    sign = c["stock"] * (-1 if reverse else 1)
    if not sign:
        return
    kind = STOCK_KIND[doc.dtype]
    if reverse:
        kind = "Reversal · " + kind
    for ln in doc.lines:
        if ln.product and ln.product.track_stock:
            add_movement(ln.product, doc.warehouse_id, sign * ln.qty, kind, doc.number, doc.id,
                         cost=ln.unit_price, note=f"{c['title']} {doc.number}")
            if doc.dtype == "purchase-invoice" and not reverse and ln.unit_price:
                ln.product.purchase_price = round(ln.taxable / ln.qty, 2) if ln.qty else ln.unit_price


def check_stock(doc):
    """Return error text if an outbound document would drive stock negative."""
    if DOCS[doc.dtype]["stock"] >= 0 or S("allow_negative_stock") == "1":
        return None
    need = {}
    for ln in doc.lines:
        if ln.product and ln.product.track_stock:
            need[ln.product] = need.get(ln.product, 0) + ln.qty
    short = []
    for p, q in need.items():
        have = available(p.id, doc.warehouse_id)
        if have < q - 1e-9:
            short.append(f"{p.name} (need {q:g}, have {have:g})")
    if short:
        return "Insufficient stock in " + (doc.warehouse.name if doc.warehouse else "warehouse") + ": " + "; ".join(short)
    return None


# ─────────────────────────── Approvals ───────────────────────────
def approval_rule(doc):
    return (ApprovalRule.query.filter_by(entity_type=doc.dtype, active=True)
            .filter(ApprovalRule.min_amount <= (doc.total or 0))
            .order_by(ApprovalRule.min_amount.desc()).first())


def gate_ok(doc):
    """True if the document may proceed; otherwise raises an approval request and returns message."""
    rule = approval_rule(doc)
    if not rule:
        return True, None
    u = cur()
    if u.is_admin or u.role_id == rule.approver_role_id or doc.approval_status == "Approved":
        return True, None
    pending = Approval.query.filter_by(entity_type=doc.dtype, entity_id=doc.id, status="Pending").first()
    if not pending:
        db.session.add(Approval(title=f"{DOCS[doc.dtype]['title']} {doc.number} – {doc.party}",
                                entity_type=doc.dtype, entity_id=doc.id, amount=doc.total,
                                requested_by_id=u.id, approver_role_id=rule.approver_role_id,
                                note=f"Rule: {rule.name}"))
        audit("approval-request", DOCS[doc.dtype]["module"], DOCS[doc.dtype]["title"], doc.id, doc.number)
    doc.approval_status = "Pending"
    return False, (f"{doc.number} ({money(doc.total)}) needs approval from {rule.approver_role}. "
                   f"An approval request has been raised — you can proceed once it is approved.")


# ─────────────────────────── Status & lifecycle ───────────────────────────
def refresh_payment_status(doc):
    c = DOCS[doc.dtype]
    if doc.dtype not in INVOICE_TYPES or doc.status in ("Draft", "Cancelled"):
        return
    if doc.balance <= 0.005:
        doc.status = "Paid"
    elif (doc.paid or 0) + (doc.credited or 0) > 0.005:
        doc.status = "Partial"
    else:
        doc.status = c["post"]


def apply_credit(doc, reverse=False):
    """Posted returns reduce the balance of the invoice they reference."""
    parent = doc.ref
    if doc.dtype in RETURN_PARENT and parent is not None:
        parent.credited = round((parent.credited or 0) + (-1 if reverse else 1) * doc.total, 2)
        refresh_payment_status(parent)


def change_status(doc, new):
    c = DOCS[doc.dtype]
    old = doc.status
    allowed = [s for s, _l, _c in c["flow"].get(old, [])]
    if old in c["cancel_from"]:
        allowed.append("Cancelled")
    if new not in allowed:
        return False, f"Cannot move {c['title']} from {old} to {new}."
    if new == "Cancelled" and old == c["post"] and ((doc.paid or 0) > 0 or (doc.credited or 0) > 0):
        return False, "Payments or returns exist against this document — remove them before cancelling."
    if new != "Cancelled" and c["gate"] == new:
        if not doc.lines:
            return False, "Add line items first."
        if c["post"] and not doc.warehouse_id:
            return False, "Select a warehouse before posting."
        ok, msg = gate_ok(doc)
        if not ok:
            return False, msg
        err = check_stock(doc) if c["post"] else None
        if err:
            return False, err
        if doc.dtype in RETURN_PARENT and doc.ref is not None:
            room = doc.ref.total - (doc.ref.credited or 0)
            if doc.total > room + 0.005:
                return False, f"Return value exceeds the {money(room)} still returnable on {doc.ref.number}."
    if c["post"]:
        if new == c["post"]:
            post_stock(doc)
            doc.status = new
            apply_credit(doc)
        elif new == "Cancelled" and old == c["post"]:
            post_stock(doc, reverse=True)
            apply_credit(doc, reverse=True)
            doc.status = new
        else:
            doc.status = new
    else:
        doc.status = new
    audit("status", c["module"], c["title"], doc.id, f"{doc.number}: {old} → {doc.status}")
    return True, f"{c['title']} {doc.number} is now {doc.status}."


# ─────────────────────────── Create / save / convert ───────────────────────────
def _f(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def new_doc(dtype):
    c = DOCS[dtype]
    d = Document(dtype=dtype, number=next_number(Document, "number", c["prefix"], 4, with_year=True),
                 date=date.today(), status="Draft", created_by_id=cur().id,
                 branch_id=active_branch_id() or cur().branch_id)
    wh = Warehouse.query.filter_by(active=True).order_by(Warehouse.id).first()
    d.warehouse_id = wh.id if wh else None
    return d


def save_doc(doc, form):
    c = DOCS[doc.dtype]
    doc.date = parse_date(form.get("date")) or date.today()
    doc.due_date = parse_date(form.get("due_date"))
    pid = form.get("party_id")
    if not pid:
        raise ValueError(f"Select a {c['party']}.")
    if c["party"] == "customer":
        doc.customer_id, doc.supplier_id = int(pid), None
    else:
        doc.supplier_id, doc.customer_id = int(pid), None
    doc.warehouse_id = int(form["warehouse_id"]) if form.get("warehouse_id") else None
    doc.notes = form.get("notes") or None
    doc.reason = form.get("reason") or None
    if form.get("ref_id"):
        doc.ref_id = int(form["ref_id"])
    pids = form.getlist("product_id")
    descs = form.getlist("description")
    qtys, prices = form.getlist("qty"), form.getlist("unit_price")
    discs, taxes = form.getlist("discount_pct"), form.getlist("tax_rate")
    lines = []
    for i in range(len(descs)):
        prod = int(pids[i]) if pids[i] else None
        qty = _f(qtys[i])
        if not prod and not descs[i].strip():
            continue
        if qty <= 0:
            raise ValueError("Quantities must be greater than zero.")
        lines.append(DocLine(product_id=prod, description=descs[i].strip(), qty=qty,
                             unit_price=_f(prices[i]), discount_pct=_f(discs[i]), tax_rate=_f(taxes[i])))
    if not lines:
        raise ValueError("Add at least one line item.")
    doc.lines[:] = lines
    db.session.add(doc)
    doc.party  # noqa – ensure relationship loads after id assignment
    db.session.flush()
    db.session.refresh(doc)
    doc.recalc(S("company_state"))
    # an edited document must be re-approved
    if doc.approval_status:
        doc.approval_status = None
        for a in Approval.query.filter_by(entity_type=doc.dtype, entity_id=doc.id, status="Pending"):
            a.status = "Withdrawn"


def convert_doc(src, to):
    sc, tc = DOCS[src.dtype], DOCS[to]
    if to not in [t for t, _ in sc["convert"]]:
        raise ValueError("Conversion not supported.")
    if src.status not in sc["convert_from"]:
        raise ValueError(f"{sc['title']} must be {' / '.join(sc['convert_from'])} before converting.")
    d = new_doc(to)
    d.customer_id, d.supplier_id, d.warehouse_id = src.customer_id, src.supplier_id, src.warehouse_id or d.warehouse_id
    d.ref_id = src.id
    d.notes = src.notes
    if tc["due"]:
        days = int(Sf("default_credit_days", 30))
        if src.supplier and src.supplier.payment_terms and src.supplier.payment_terms.startswith("Net"):
            days = int(src.supplier.payment_terms.split()[1])
        d.due_date = date.today() + timedelta(days=days if to in INVOICE_TYPES else 7)
    for ln in src.lines:
        d.lines.append(DocLine(product_id=ln.product_id, description=ln.description, qty=ln.qty,
                               unit_price=ln.unit_price, discount_pct=ln.discount_pct, tax_rate=ln.tax_rate))
    db.session.add(d)
    db.session.flush()
    db.session.refresh(d)
    d.recalc(S("company_state"))
    if sc["converted_status"]:
        src.status = sc["converted_status"]
    audit("convert", tc["module"], tc["title"], d.id, f"{src.number} → {d.number}")
    return d


# ─────────────────────────── Payments ───────────────────────────
def add_txn(kind, category, amount, account_id, party, description, source, ref_id=None, when=None):
    db.session.add(Transaction(date=when or date.today(), kind=kind, category=category, amount=round(amount, 2),
                               account_id=account_id, party=party, description=description, source=source,
                               ref_id=ref_id, user_id=cur().id if cur() else None,
                               branch_id=active_branch_id() or (cur().branch_id if cur() else None)))


def record_payment(doc, amount, when, method, account_id, reference="", notes=""):
    if not is_posted(doc) or doc.dtype not in INVOICE_TYPES:
        raise ValueError("Payments can only be recorded against issued invoices / posted bills.")
    if amount <= 0:
        raise ValueError("Amount must be greater than zero.")
    if amount > doc.balance + 0.005:
        raise ValueError(f"Amount exceeds the outstanding balance of {money(doc.balance)}.")
    if not account_id:
        raise ValueError("Select the cash/bank account.")
    receipt = doc.dtype == "invoice"
    p = Payment(number=next_number(Payment, "number", "RC" if receipt else "PV", 4, with_year=True),
                kind="receipt" if receipt else "payment", doc_id=doc.id, customer_id=doc.customer_id,
                supplier_id=doc.supplier_id, date=when, amount=round(amount, 2), method=method,
                account_id=account_id, reference=reference or None, notes=notes or None,
                created_by_id=cur().id)
    db.session.add(p)
    db.session.flush()
    add_txn("Income" if receipt else "Expense", "Sales Receipt" if receipt else "Vendor Payment", amount,
            account_id, str(doc.party), f"{p.number} against {doc.number}",
            "customer_payment" if receipt else "vendor_payment", p.id, when)
    doc.paid = round((doc.paid or 0) + amount, 2)
    refresh_payment_status(doc)
    audit("payment", DOCS[doc.dtype]["module"], "Payment", p.id, f"{p.number} {money(amount)} on {doc.number}")
    return p


def delete_payment(p):
    Transaction.query.filter(Transaction.source.in_(["customer_payment", "vendor_payment"]),
                             Transaction.ref_id == p.id).delete(synchronize_session=False)
    if p.doc:
        p.doc.paid = round(max(0, (p.doc.paid or 0) - p.amount), 2)
        refresh_payment_status(p.doc)
    audit("delete", "payments", "Payment", p.id, f"{p.number} {money(p.amount)}")
    db.session.delete(p)


# ─────────────────────────── Statements ───────────────────────────
def party_statement(kind, pid):
    """Chronological ledger for a customer or supplier → (rows, closing balance)."""
    inv, ret = ("invoice", "sales-return") if kind == "customer" else ("purchase-invoice", "purchase-return")
    col = Document.customer_id if kind == "customer" else Document.supplier_id
    pcol = Payment.customer_id if kind == "customer" else Payment.supplier_id
    ev = []
    for d in Document.query.filter(col == pid, Document.dtype.in_([inv, ret]),
                                   Document.status.notin_(["Draft", "Cancelled"])):
        if d.dtype == inv:
            ev.append((d.date, d.id, "Invoice" if kind == "customer" else "Bill", d.number, d.total, 0))
        else:
            ev.append((d.date, d.id, "Return", d.number, 0, d.total))
    for p in Payment.query.filter(pcol == pid):
        ev.append((p.date, p.id + 10 ** 6, "Receipt" if kind == "customer" else "Payment", p.number, 0, p.amount))
    ev.sort(key=lambda e: (e[0], e[1]))
    bal, rows = 0.0, []
    for dt, _i, typ, ref, chg, stl in ev:
        bal += chg - stl
        rows.append(dict(date=dt, type=typ, ref=ref, charge=chg, settle=stl, balance=round(bal, 2)))
    return rows, round(bal, 2)


# ─────────────────────────── Stock summaries ───────────────────────────
def stock_totals():
    rows = db.session.query(StockMovement.product_id, func.sum(StockMovement.qty)).group_by(StockMovement.product_id).all()
    return {pid: float(q or 0) for pid, q in rows}


def stock_matrix():
    rows = db.session.query(StockMovement.product_id, StockMovement.warehouse_id, func.sum(StockMovement.qty)) \
        .group_by(StockMovement.product_id, StockMovement.warehouse_id).all()
    return {(p, w): float(q or 0) for p, w, q in rows}


def low_stock_list():
    tot = stock_totals()
    out = []
    for p in Product.query.filter_by(active=True, track_stock=True).order_by(Product.name):
        s = tot.get(p.id, 0.0)
        if s <= (p.reorder_level or 0):
            out.append((p, s))
    return out


# ─────────────────────────── Financial summaries ───────────────────────────
NON_PL_INCOME = ("Sales Receipt", "Transfer", "Capital Introduced")
NON_PL_EXPENSE = ("Vendor Payment", "Transfer")


def compute_pnl(d0, d1, branch_id=None):
    """Profit & loss: accrual revenue/COGS from documents, other income/expenses from the ledger."""
    def docs(dtype):
        q = Document.query.filter(Document.dtype == dtype, Document.date >= d0, Document.date <= d1,
                                  Document.status.notin_(["Draft", "Cancelled"]))
        if branch_id:
            q = q.filter((Document.branch_id == branch_id) | (Document.branch_id.is_(None)))
        return q.all()

    sales = docs("invoice")
    rets = docs("sales-return")
    revenue = sum(d.subtotal for d in sales)
    returns = sum(d.subtotal for d in rets)

    def cogs(ds):
        t = 0.0
        for d in ds:
            for ln in d.lines:
                if ln.product and ln.product.track_stock:
                    t += ln.qty * (ln.product.purchase_price or 0)
        return t
    cost = cogs(sales) - cogs(rets)

    tq = Transaction.query.filter(Transaction.date >= d0, Transaction.date <= d1)
    if branch_id:
        tq = tq.filter((Transaction.branch_id == branch_id) | (Transaction.branch_id.is_(None)))
    inc, exp = {}, {}
    for t in tq.all():
        if t.kind == "Income" and t.category not in NON_PL_INCOME:
            inc[t.category or "Other"] = inc.get(t.category or "Other", 0) + t.amount
        elif t.kind == "Expense" and t.category not in NON_PL_EXPENSE:
            exp[t.category or "Other"] = exp.get(t.category or "Other", 0) + t.amount
    net_rev = revenue - returns
    gross = net_rev - cost
    other_inc = sum(inc.values())
    opex = sum(exp.values())
    return dict(revenue=revenue, returns=returns, net_revenue=net_rev, cogs=cost, gross_profit=gross,
                other_income=inc, total_other_income=other_inc, expenses=dict(sorted(exp.items(), key=lambda x: -x[1])),
                total_expenses=opex, net_profit=gross + other_inc - opex,
                margin=(gross + other_inc - opex) / net_rev * 100 if net_rev else 0)
