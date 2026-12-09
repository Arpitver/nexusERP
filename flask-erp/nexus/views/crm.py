from datetime import date, datetime

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort

from ..extensions import db
from ..models import (Customer, Lead, FollowUp, Communication, Document, Payment, Project, User)
from ..services import party_statement
from ..utils import perm, cur, audit, next_number, parse_date, can

bp = Blueprint("crm", __name__, url_prefix="/crm")

STAGES = ["New", "Contacted", "Qualified", "Proposal", "Won", "Lost"]


def convert_lead(lead):
    """Turn a lead into a customer (called from a CRUD row action)."""
    if lead.customer_id:
        return
    c = Customer(code=next_number(Customer, "code", "CUS"), name=lead.company or lead.name,
                 company=lead.company, email=lead.email, phone=lead.phone, status="Active",
                 assigned_to_id=lead.owner_id, notes=f"Converted from lead: {lead.title}")
    db.session.add(c)
    db.session.flush()
    lead.customer_id = c.id
    lead.status = "Won"
    audit("convert", "crm", "Lead", lead.id, f"{lead.title} → customer {c.code}")
    flash(f"Lead converted — customer {c.code} created.", "success")


@bp.route("/customer/<int:cid>")
@perm("crm")
def profile(cid):
    c = db.session.get(Customer, cid) or abort(404)
    docs = Document.query.filter(Document.customer_id == cid).order_by(Document.date.desc(), Document.id.desc()).all()
    invoices = [d for d in docs if d.dtype == "invoice" and d.status not in ("Draft", "Cancelled")]
    billed = sum(d.total for d in invoices)
    paid = sum(d.paid for d in invoices)
    stmt, closing = party_statement("customer", cid)
    comms = Communication.query.filter_by(customer_id=cid).order_by(Communication.when.desc()).all()
    fus = FollowUp.query.filter_by(customer_id=cid).order_by(FollowUp.due_date.desc()).all()
    leads = Lead.query.filter_by(customer_id=cid).all()
    payments = Payment.query.filter_by(customer_id=cid).order_by(Payment.date.desc()).all()
    projects = Project.query.filter_by(customer_id=cid).all()
    # unified history timeline
    tl = []
    for d in docs:
        tl.append((datetime.combine(d.date, datetime.min.time()), "bi-receipt", "primary",
                   f"{d.dtype.replace('-', ' ').title()} {d.number}", f"{d.status} · total {d.total:,.2f}",
                   url_for("trade.doc_view", did=d.id)))
    for p in payments:
        tl.append((datetime.combine(p.date, datetime.min.time()), "bi-cash-coin", "success",
                   f"Payment {p.number}", f"{p.amount:,.2f} via {p.method}", None))
    for m in comms:
        tl.append((m.when, "bi-chat-dots", "info", f"{m.channel} · {m.subject or ''}", (m.message or "")[:140], None))
    for f in fus:
        tl.append((datetime.combine(f.due_date, datetime.min.time()), "bi-alarm", "warning",
                   f"Follow-up: {f.subject}", f"{f.status} · {f.kind}", None))
    tl.sort(key=lambda x: x[0], reverse=True)
    return render_template("crm/profile.html", c=c, docs=docs, billed=billed, paid=paid, stmt=stmt,
                           closing=closing, comms=comms, fus=fus, leads=leads, payments=payments,
                           projects=projects, timeline=tl[:40], today=date.today())


@bp.route("/customer/<int:cid>/communicate", methods=["POST"])
@perm("crm", "create")
def add_comm(cid):
    db.session.get(Customer, cid) or abort(404)
    f = request.form
    db.session.add(Communication(customer_id=cid, channel=f.get("channel"), direction=f.get("direction"),
                                 subject=f.get("subject"), message=f.get("message"), user_id=cur().id))
    audit("create", "crm", "Communication", cid, f.get("subject"))
    db.session.commit()
    flash("Communication logged.", "success")
    return redirect(url_for("crm.profile", cid=cid) + "#comms")


@bp.route("/customer/<int:cid>/followup", methods=["POST"])
@perm("crm", "create")
def add_followup(cid):
    db.session.get(Customer, cid) or abort(404)
    f = request.form
    db.session.add(FollowUp(customer_id=cid, subject=f.get("subject") or "Follow up", kind=f.get("kind"),
                            due_date=parse_date(f.get("due_date"), date.today()), priority=f.get("priority"),
                            assigned_to_id=cur().id, notes=f.get("notes")))
    audit("create", "crm", "FollowUp", cid, f.get("subject"))
    db.session.commit()
    flash("Follow-up scheduled.", "success")
    return redirect(url_for("crm.profile", cid=cid) + "#followups")


@bp.route("/pipeline")
@perm("crm")
def pipeline():
    leads = Lead.query.order_by(Lead.value.desc()).all()
    cols = {s: [l for l in leads if l.status == s] for s in STAGES}
    totals = {s: sum(l.value or 0 for l in cols[s]) for s in STAGES}
    return render_template("crm/pipeline.html", cols=cols, totals=totals, stages=STAGES)


@bp.route("/lead/<int:lid>/stage", methods=["POST"])
@perm("crm", "edit")
def lead_stage(lid):
    l = db.session.get(Lead, lid) or abort(404)
    new = request.form.get("stage")
    if new in STAGES:
        audit("update", "crm", "Lead", lid, f"{l.title}: {l.status} → {new}")
        l.status = new
        db.session.commit()
    return redirect(url_for("crm.pipeline"))
