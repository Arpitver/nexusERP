import json
import os
from datetime import datetime

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_file, current_app

from ..extensions import db
from ..models import Role, User, AuditLog, Branch, Customer, Supplier, Product, Document, Employee, Transaction, Project
from ..utils import (perm, cur, audit, paginate, parse_date, csv_response, DEFAULT_SETTINGS, save_setting, STATES)

bp = Blueprint("admin", __name__, url_prefix="/admin")

MODULES = [("crm", "CRM"), ("sales", "Sales"), ("purchase", "Purchase"), ("inventory", "Inventory"),
           ("accounts", "Accounting & Finance"), ("hr", "HR & Employees"), ("projects", "Projects & Tasks"),
           ("ops", "Operations"), ("reports", "Reports & Analytics"), ("admin", "System Administration")]
ACTIONS = ["view", "create", "edit", "delete", "approve"]


@bp.route("/roles")
@perm("admin")
def roles():
    return render_template("admin/roles.html", roles=Role.query.order_by(Role.id).all(),
                           counts={r.id: User.query.filter_by(role_id=r.id).count() for r in Role.query.all()})


@bp.route("/roles/new", methods=["GET", "POST"])
@bp.route("/roles/<int:rid>", methods=["GET", "POST"])
@perm("admin", "edit")
def role_edit(rid=None):
    role = db.session.get(Role, rid) if rid else Role()
    if rid and not role:
        abort(404)
    if request.method == "POST":
        f = request.form
        if not f.get("name"):
            flash("Role name is required.", "danger")
        else:
            perms = {m: [a for a in ACTIONS if f.get(f"p_{m}_{a}")] for m, _ in MODULES}
            role.name, role.description = f["name"].strip(), f.get("description")
            role.is_admin = bool(f.get("is_admin"))
            role.permissions = json.dumps({m: a for m, a in perms.items() if a})
            db.session.add(role)
            try:
                db.session.flush()
                audit("update" if rid else "create", "admin", "Role", role.id, role.name)
                db.session.commit()
                flash(f"Role “{role.name}” saved.", "success")
                return redirect(url_for("admin.roles"))
            except Exception:
                db.session.rollback()
                flash("A role with that name already exists.", "danger")
    return render_template("admin/role_form.html", role=role, modules=MODULES, actions=ACTIONS, new=not rid)


@bp.route("/roles/<int:rid>/delete", methods=["POST"])
@perm("admin", "delete")
def role_delete(rid):
    r = db.session.get(Role, rid) or abort(404)
    if User.query.filter_by(role_id=rid).first():
        flash("Users are assigned to this role — reassign them first.", "warning")
    else:
        audit("delete", "admin", "Role", rid, r.name)
        db.session.delete(r)
        try:
            db.session.commit()
            flash("Role deleted.", "success")
        except Exception:
            db.session.rollback()
            flash("Role is referenced by approval rules — remove those first.", "danger")
    return redirect(url_for("admin.roles"))


@bp.route("/audit")
@perm("admin")
def audit_log():
    q = AuditLog.query
    f = request.args
    if f.get("user", type=int):
        q = q.filter(AuditLog.user_id == f.get("user", type=int))
    for k, col in (("module", AuditLog.module), ("action", AuditLog.action)):
        if f.get(k):
            q = q.filter(col == f[k])
    if f.get("q"):
        q = q.filter(AuditLog.detail.ilike(f"%{f['q']}%") | AuditLog.entity.ilike(f"%{f['q']}%"))
    d0, d1 = parse_date(f.get("from")), parse_date(f.get("to"))
    if d0:
        q = q.filter(AuditLog.ts >= datetime.combine(d0, datetime.min.time()))
    if d1:
        q = q.filter(AuditLog.ts <= datetime.combine(d1, datetime.max.time()))
    q = q.order_by(AuditLog.id.desc())
    if f.get("export"):
        return csv_response("audit_log.csv", ["Time", "User", "Action", "Module", "Entity", "ID", "Detail", "IP"],
                            [(a.ts, a.username, a.action, a.module, a.entity, a.entity_id, a.detail, a.ip) for a in q.limit(50000)])
    return render_template("admin/audit.html", page=paginate(q, 40), users=User.query.all(),
                           mods=[m[0] for m in db.session.query(AuditLog.module).distinct() if m[0]],
                           acts=[m[0] for m in db.session.query(AuditLog.action).distinct() if m[0]],
                           args={k: v for k, v in f.items() if k != "page"})


SETTING_GROUPS = [
    ("Company", [("company_name", "Company Name", "text"), ("company_address", "Address", "text"),
                 ("company_city", "City", "text"), ("company_state", "State", "state"),
                 ("company_gstin", "GSTIN", "text"), ("company_phone", "Phone", "text"), ("company_email", "Email", "text")]),
    ("Finance & Documents", [("currency_symbol", "Currency Symbol", "text"), ("default_credit_days", "Default Credit Days", "number"),
                             ("financial_year_start_month", "Financial Year Starts (month 1-12)", "number"),
                             ("invoice_terms", "Terms & Conditions (printed on documents)", "textarea")]),
    ("Inventory", [("allow_negative_stock", "Allow negative stock when invoicing", "bool")]),
    ("HR & Payroll", [("pf_percent", "Employee PF % of Basic", "number"), ("prof_tax", "Professional Tax / month (₹)", "number"),
                      ("leave_casual", "Casual leave / year", "number"), ("leave_sick", "Sick leave / year", "number"),
                      ("leave_earned", "Earned leave / year", "number")]),
]


@bp.route("/settings", methods=["GET", "POST"])
@perm("admin")
def settings_page():
    from ..utils import settings as get_settings
    if request.method == "POST":
        if not cur().can("admin", "edit"):
            abort(403)
        for _g, items in SETTING_GROUPS:
            for key, _l, kind in items:
                v = ("1" if request.form.get(key) else "0") if kind == "bool" else request.form.get(key, "")
                save_setting(key, v.strip())
        audit("update", "admin", "Settings", None, "System configuration updated")
        db.session.commit()
        flash("System configuration saved.", "success")
        return redirect(url_for("admin.settings_page"))
    dbp = current_app.config["DB_PATH"]
    info = dict(version="1.0", db_size=round(os.path.getsize(dbp) / 1024, 1) if os.path.exists(dbp) else 0,
                counts=[("Users", User.query.count()), ("Customers", Customer.query.count()), ("Suppliers", Supplier.query.count()),
                        ("Products", Product.query.count()), ("Documents", Document.query.count()),
                        ("Employees", Employee.query.count()), ("Transactions", Transaction.query.count()),
                        ("Projects", Project.query.count()), ("Audit entries", AuditLog.query.count())])
    return render_template("admin/settings.html", groups=SETTING_GROUPS, s=get_settings(), states=STATES, info=info)


@bp.route("/backup")
@perm("admin", "edit")
def backup():
    audit("backup", "admin", "Database", None, "Database downloaded")
    db.session.commit()
    return send_file(current_app.config["DB_PATH"], as_attachment=True,
                     download_name=f"nexuserp_backup_{datetime.now():%Y%m%d_%H%M}.db")
