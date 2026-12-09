from collections import defaultdict
from datetime import date, datetime, timedelta

from flask import (Blueprint, render_template, request, redirect, url_for, flash, session, abort)
from sqlalchemy import func

from ..extensions import db
from ..models import *
from .. import services as sv
from ..utils import (cur, can, audit, scope, month_labels, parse_date, active_branch_id)

bp = Blueprint("main", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if cur():
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        u = User.query.filter_by(username=(request.form.get("username") or "").strip()).first()
        if u and u.active and u.check_password(request.form.get("password", "")):
            session.clear()
            session["uid"] = u.id
            session.permanent = True
            u.last_login = datetime.now()
            from flask import g
            g.user = u
            audit("login", "auth", "User", u.id, "Signed in")
            db.session.commit()
            nxt = request.args.get("next")
            return redirect(nxt if nxt and nxt.startswith("/") else url_for("main.dashboard"))
        flash("Invalid username or password.", "danger")
    return render_template("login.html")


@bp.route("/logout")
def logout():
    if cur():
        audit("logout", "auth", "User", cur().id, "Signed out")
        db.session.commit()
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("main.login"))


@bp.route("/switch-branch", methods=["POST"])
def switch_branch():
    if cur().is_admin:
        session["branch"] = request.form.get("branch") or "all"
    return redirect(request.referrer or url_for("main.dashboard"))


@bp.route("/profile", methods=["GET", "POST"])
def profile():
    u = cur()
    if request.method == "POST":
        f = request.form
        if f.get("action") == "password":
            if not u.check_password(f.get("current", "")):
                flash("Current password is incorrect.", "danger")
            elif len(f.get("new", "")) < 6 or f.get("new") != f.get("confirm"):
                flash("New password must be 6+ characters and match the confirmation.", "danger")
            else:
                u.set_password(f["new"])
                audit("update", "auth", "User", u.id, "Password changed")
                db.session.commit()
                flash("Password changed.", "success")
        else:
            u.full_name, u.email, u.phone = f.get("full_name") or u.full_name, f.get("email"), f.get("phone")
            audit("update", "auth", "User", u.id, "Profile updated")
            db.session.commit()
            flash("Profile updated.", "success")
        return redirect(url_for("main.profile"))
    return render_template("profile.html")


def _month_totals(dtype, keys, status_ok):
    start = datetime.strptime(keys[0] + "-01", "%Y-%m-%d").date()
    q = scope(Document.query.filter(Document.dtype == dtype, Document.date >= start, Document.status.in_(status_ok)), Document)
    t = defaultdict(float)
    for d in q:
        t[d.date.strftime("%Y-%m")] += d.subtotal
    return [round(t[k], 2) for k in keys]


@bp.route("/")
def dashboard():
    u = cur()
    today = date.today()
    keys, labels = month_labels(6)
    D = dict(today=today)
    posted_s, posted_p = ["Issued", "Partial", "Paid"], ["Posted", "Partial", "Paid"]
    if can("sales"):
        sales_m = _month_totals("invoice", keys, posted_s)
        D["sales_chart"] = sales_m
        this, last = sales_m[-1], sales_m[-2]
        D["sales_month"], D["sales_delta"] = this, ((this - last) / last * 100 if last else 0)
        D["receivable"] = sum(d.balance for d in Document.query.filter(Document.dtype == "invoice", Document.status.in_(["Issued", "Partial"])))
        D["recent_docs"] = scope(Document.query.filter(Document.dtype.in_(["invoice", "quotation", "order"])), Document).order_by(Document.id.desc()).limit(6).all()
        rows = db.session.query(Product.name, func.sum(DocLine.taxable)).join(DocLine, DocLine.product_id == Product.id) \
            .join(Document, Document.id == DocLine.doc_id).filter(Document.dtype == "invoice", Document.status.in_(posted_s),
                                                               Document.date >= today - timedelta(days=90)) \
            .group_by(Product.id).order_by(func.sum(DocLine.taxable).desc()).limit(5).all()
        D["top_products"] = [(n, round(v, 2)) for n, v in rows]
    if can("purchase"):
        D["purchase_chart"] = _month_totals("purchase-invoice", keys, posted_p)
        D["payable"] = sum(d.balance for d in Document.query.filter(Document.dtype == "purchase-invoice", Document.status.in_(["Posted", "Partial"])))
    if can("accounts"):
        D["cash"] = sum(a.balance for a in Account.query.filter_by(active=True))
        start = datetime.strptime(keys[0] + "-01", "%Y-%m-%d").date()
        inc, exp = defaultdict(float), defaultdict(float)
        for t in scope(Transaction.query.filter(Transaction.date >= start, Transaction.category != "Transfer"), Transaction):
            (inc if t.kind == "Income" else exp)[t.date.strftime("%Y-%m")] += t.amount
        D["inc_chart"], D["exp_chart"] = [round(inc[k], 2) for k in keys], [round(exp[k], 2) for k in keys]
        D["profit_month"] = D["inc_chart"][-1] - D["exp_chart"][-1]
    if can("crm"):
        D["open_leads"] = Lead.query.filter(Lead.status.notin_(["Won", "Lost"])).count()
        D["pipeline"] = sum(l.value or 0 for l in Lead.query.filter(Lead.status.notin_(["Won", "Lost"])))
        D["funnel"] = [(s, Lead.query.filter_by(status=s).count()) for s in ["New", "Contacted", "Qualified", "Proposal", "Won", "Lost"]]
        q = FollowUp.query.filter(FollowUp.status == "Pending", FollowUp.due_date <= today + timedelta(days=2))
        D["followups"] = q.order_by(FollowUp.due_date).limit(6).all()
    if can("inventory"):
        D["low_stock"] = sv.low_stock_list()
    if can("projects"):
        D["my_tasks"] = Task.query.filter(Task.assignee_id == u.id, Task.status != "Done").order_by(Task.due_date.is_(None), Task.due_date).limit(6).all()
        D["active_projects"] = Project.query.filter(Project.status == "Active").order_by(Project.deadline).limit(5).all()
    if can("ops"):
        q = Approval.query.filter_by(status="Pending")
        if not u.is_admin:
            q = q.filter_by(approver_role_id=u.role_id)
        D["approvals"] = q.count()
    emp = Employee.query.filter_by(user_id=u.id).first()
    D["emp"] = emp
    D["att_today"] = Attendance.query.filter_by(employee_id=emp.id, date=today).first() if emp else None
    D["labels"] = labels
    if can("hr"):
        D["headcount"] = Employee.query.filter_by(status="Active").count()
        D["present_today"] = Attendance.query.filter_by(date=today, status="Present").count()
        D["pending_leaves"] = LeaveRequest.query.filter_by(status="Pending").count()
    return render_template("dashboard.html", D=D)
