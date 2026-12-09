"""Sales & Purchase: quotations, orders, invoices, returns, payments, supplier profile."""
from datetime import date, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, jsonify
from sqlalchemy import or_, func

from ..extensions import db
from ..models import (Document, Payment, Customer, Supplier, Product, Warehouse, Account, Approval, Employee)
from .. import services as sv
from ..services import DOCS
from ..utils import perm, can, cur, audit, scope, paginate, parse_date, S, Sf, csv_response, money

bp = Blueprint("trade", __name__, url_prefix="/trade")


def _cfg(dtype):
    if dtype not in DOCS:
        abort(404)
    return DOCS[dtype]


@bp.route("/<dtype>/")
def doc_list(dtype):
    c = _cfg(dtype)
    if not can(c["module"], "view"):
        abort(403)
    q = scope(Document.query.filter_by(dtype=dtype), Document)
    pcol = Document.customer_id if c["party"] == "customer" else Document.supplier_id
    term = (request.args.get("q") or "").strip()
    if term:
        pm = Customer if c["party"] == "customer" else Supplier
        ids = [p.id for p in pm.query.filter(pm.name.ilike(f"%{term}%"))]
        q = q.filter(or_(Document.number.ilike(f"%{term}%"), pcol.in_(ids or [-1])))
    st, party = request.args.get("status"), request.args.get("party")
    if st:
        q = q.filter(Document.status == st)
    if party and party.isdigit():
        q = q.filter(pcol == int(party))
    d0, d1 = parse_date(request.args.get("from")), parse_date(request.args.get("to"))
    if d0:
        q = q.filter(Document.date >= d0)
    if d1:
        q = q.filter(Document.date <= d1)
    q = q.order_by(Document.date.desc(), Document.id.desc())
    if request.args.get("export"):
        rows = [(d.number, d.date, str(d.party), d.status, d.subtotal, d.tax_total, d.total, d.paid, d.balance)
                for d in q.all()]
        return csv_response(f"{dtype}.csv", ["Number", "Date", "Party", "Status", "Subtotal", "Tax", "Total", "Paid", "Balance"], rows)
    total_all = sum(d.total for d in q.filter(Document.status != "Cancelled").all())
    page = paginate(q)
    parties = (Customer if c["party"] == "customer" else Supplier).query.order_by("name").all()
    return render_template("trade/doc_list.html", c=c, dtype=dtype, page=page, parties=parties,
                           total_all=total_all, args={k: v for k, v in request.args.items() if k != "page"})


def _form_ctx(c, dtype, doc, lines):
    parties = (Customer if c["party"] == "customer" else Supplier).query.filter_by(status="Active").order_by("name").all()
    prods = Product.query.filter_by(active=True).order_by(Product.name).all()
    pj = [dict(id=p.id, name=p.name, sku=p.sku, price=(p.sale_price if c["party"] == "customer" else p.purchase_price),
               tax=p.gst_rate, unit=p.unit, stock=p.stock if p.track_stock else None) for p in prods]
    return dict(c=c, dtype=dtype, doc=doc, lines=lines, parties=parties, products=pj,
                warehouses=Warehouse.query.filter_by(active=True).all())


@bp.route("/<dtype>/new", methods=["GET", "POST"])
def doc_new(dtype):
    c = _cfg(dtype)
    if not can(c["module"], "create"):
        abort(403)
    doc = sv.new_doc(dtype)
    if request.method == "POST":
        try:
            sv.save_doc(doc, request.form)
            if c["due"] and not doc.due_date:
                doc.due_date = doc.date + timedelta(days=int(Sf("default_credit_days", 30)))
            audit("create", c["module"], c["title"], doc.id, doc.number)
            db.session.commit()
            flash(f"{c['title']} {doc.number} saved as draft.", "success")
            return redirect(url_for("trade.doc_view", did=doc.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "danger")
            doc = sv.new_doc(dtype)
    pre = request.args.get("party")
    if pre and pre.isdigit():
        setattr(doc, "customer_id" if c["party"] == "customer" else "supplier_id", int(pre))
    doc.due_date = doc.due_date or (date.today() + timedelta(days=int(Sf("default_credit_days", 30)))) if c["due"] else None
    return render_template("trade/doc_form.html", **_form_ctx(c, dtype, doc, []))


@bp.route("/doc/<int:did>/edit", methods=["GET", "POST"])
def doc_edit(did):
    doc = db.session.get(Document, did) or abort(404)
    c = _cfg(doc.dtype)
    if not can(c["module"], "edit"):
        abort(403)
    if doc.status not in c["edit_from"]:
        flash(f"A {doc.status} {c['title'].lower()} can no longer be edited.", "warning")
        return redirect(url_for("trade.doc_view", did=did))
    if request.method == "POST":
        try:
            sv.save_doc(doc, request.form)
            audit("update", c["module"], c["title"], doc.id, doc.number)
            db.session.commit()
            flash(f"{c['title']} {doc.number} updated.", "success")
            return redirect(url_for("trade.doc_view", did=did))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "danger")
            doc = db.session.get(Document, did)
    return render_template("trade/doc_form.html", **_form_ctx(c, doc.dtype, doc, doc.lines))


@bp.route("/doc/<int:did>")
def doc_view(did):
    doc = db.session.get(Document, did) or abort(404)
    c = _cfg(doc.dtype)
    if not can(c["module"], "view"):
        abort(403)
    payments = Payment.query.filter_by(doc_id=did).order_by(Payment.date).all()
    children = Document.query.filter_by(ref_id=did).all()
    pending = Approval.query.filter_by(entity_type=doc.dtype, entity_id=did, status="Pending").first()
    company = {k: S(k) for k in ("company_name", "company_address", "company_city", "company_state",
                                 "company_gstin", "company_phone", "company_email", "invoice_terms")}
    return render_template("trade/doc_view.html", doc=doc, c=c, payments=payments, children=children,
                           pending=pending, co=company, intra=doc.igst == 0,
                           accounts=Account.query.filter_by(active=True).all(), today=date.today())


@bp.route("/doc/<int:did>/status/<new>", methods=["POST"])
def doc_status(did, new):
    doc = db.session.get(Document, did) or abort(404)
    c = _cfg(doc.dtype)
    if not can(c["module"], "edit"):
        abort(403)
    ok, msg = sv.change_status(doc, new)
    db.session.commit()
    flash(msg, "success" if ok else "warning")
    return redirect(url_for("trade.doc_view", did=did))


@bp.route("/doc/<int:did>/convert/<to>", methods=["POST"])
def doc_convert(did, to):
    src = db.session.get(Document, did) or abort(404)
    if not can(DOCS[to]["module"], "create"):
        abort(403)
    try:
        d = sv.convert_doc(src, to)
        db.session.commit()
        flash(f"{DOCS[to]['title']} {d.number} created from {src.number}. Review and post it.", "success")
        return redirect(url_for("trade.doc_edit" if to in sv.RETURN_PARENT else "trade.doc_view", did=d.id))
    except ValueError as e:
        db.session.rollback()
        flash(str(e), "warning")
        return redirect(url_for("trade.doc_view", did=did))


@bp.route("/doc/<int:did>/delete", methods=["POST"])
def doc_delete(did):
    doc = db.session.get(Document, did) or abort(404)
    c = _cfg(doc.dtype)
    if not can(c["module"], "delete"):
        abort(403)
    if doc.status not in ("Draft", "Cancelled"):
        flash("Only draft or cancelled documents can be deleted — cancel it first.", "warning")
        return redirect(url_for("trade.doc_view", did=did))
    if Document.query.filter_by(ref_id=did).first() or Payment.query.filter_by(doc_id=did).first():
        flash("Other documents or payments refer to this one, so it cannot be deleted.", "warning")
        return redirect(url_for("trade.doc_view", did=did))
    audit("delete", c["module"], c["title"], did, doc.number)
    db.session.delete(doc)
    db.session.commit()
    flash(f"{c['title']} deleted.", "success")
    return redirect(url_for("trade.doc_list", dtype=doc.dtype))


# ───────────────────────── Payments ─────────────────────────
PAY = {"receipt": dict(title="Customer Receipts", single="Receipt", module="sales", dtype="invoice", party="customer"),
       "payment": dict(title="Vendor Payments", single="Payment", module="purchase", dtype="purchase-invoice", party="supplier")}


@bp.route("/payments/<kind>/")
def payments(kind):
    k = PAY.get(kind) or abort(404)
    if not can(k["module"], "view"):
        abort(403)
    q = Payment.query.filter_by(kind=kind)
    term = request.args.get("q", "").strip()
    if term:
        pm = Customer if kind == "receipt" else Supplier
        ids = [p.id for p in pm.query.filter(pm.name.ilike(f"%{term}%"))]
        pc = Payment.customer_id if kind == "receipt" else Payment.supplier_id
        q = q.filter(or_(Payment.number.ilike(f"%{term}%"), Payment.reference.ilike(f"%{term}%"), pc.in_(ids or [-1])))
    d0, d1 = parse_date(request.args.get("from")), parse_date(request.args.get("to"))
    if d0:
        q = q.filter(Payment.date >= d0)
    if d1:
        q = q.filter(Payment.date <= d1)
    total = sum(p.amount for p in q.all())
    page = paginate(q.order_by(Payment.date.desc(), Payment.id.desc()))
    open_docs = Document.query.filter(Document.dtype == k["dtype"], Document.status.in_(["Issued", "Posted", "Partial"])).all()
    return render_template("trade/payments.html", kind=kind, k=k, page=page, total=total,
                           outstanding=sum(d.balance for d in open_docs), open_count=len(open_docs),
                           args={x: y for x, y in request.args.items() if x != "page"})


@bp.route("/payments/<kind>/new", methods=["GET", "POST"])
def payment_new(kind):
    k = PAY.get(kind) or abort(404)
    if not can(k["module"], "create"):
        abort(403)
    docs = Document.query.filter(Document.dtype == k["dtype"], Document.status.in_(["Issued", "Posted", "Partial"])) \
        .order_by(Document.due_date).all()
    docs = [d for d in docs if d.balance > 0.005]
    sel = request.values.get("doc", type=int)
    if request.method == "POST":
        try:
            doc = db.session.get(Document, int(request.form["doc_id"]))
            sv.record_payment(doc, float(request.form.get("amount") or 0), parse_date(request.form.get("date"), date.today()),
                              request.form.get("method"), int(request.form["account_id"]) if request.form.get("account_id") else None,
                              request.form.get("reference"), request.form.get("notes"))
            db.session.commit()
            flash(f"{k['single']} recorded against {doc.number}.", "success")
            return redirect(request.args.get("next") or url_for("trade.payments", kind=kind))
        except (ValueError, KeyError, TypeError) as e:
            db.session.rollback()
            flash(str(e) if isinstance(e, ValueError) else "Please select an invoice and enter a valid amount.", "danger")
    return render_template("trade/payment_form.html", kind=kind, k=k, docs=docs, sel=sel,
                           accounts=Account.query.filter_by(active=True).all(), today=date.today())


@bp.route("/payment/<int:pid>/delete", methods=["POST"])
def payment_delete(pid):
    p = db.session.get(Payment, pid) or abort(404)
    if not can(PAY[p.kind]["module"], "delete"):
        abort(403)
    sv.delete_payment(p)
    db.session.commit()
    flash("Payment removed and the invoice balance restored.", "success")
    return redirect(request.referrer or url_for("trade.payments", kind=p.kind))


# ───────────────────────── Supplier profile ─────────────────────────
@bp.route("/supplier/<int:sid>")
@perm("purchase")
def supplier_profile(sid):
    s = db.session.get(Supplier, sid) or abort(404)
    docs = Document.query.filter_by(supplier_id=sid).order_by(Document.date.desc()).all()
    bills = [d for d in docs if d.dtype == "purchase-invoice" and d.status not in ("Draft", "Cancelled")]
    payments = Payment.query.filter_by(supplier_id=sid).order_by(Payment.date.desc()).all()
    stmt, closing = sv.party_statement("supplier", sid)
    return render_template("trade/supplier_profile.html", s=s, docs=docs, billed=sum(b.total for b in bills),
                           paid=sum(b.paid for b in bills), payments=payments, stmt=stmt, closing=closing)
