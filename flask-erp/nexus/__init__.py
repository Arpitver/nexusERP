"""NexusERP – a complete business management suite built with Flask."""
import os
import secrets
from datetime import timedelta

from flask import Flask, g, session, request, redirect, url_for, abort, render_template
from markupsafe import Markup

from .extensions import db
from . import utils

# sidebar: (key, title, icon, [(label, endpoint, kwargs, icon)])
NAV = [
    ("crm", "CRM", "bi-people", [
        ("Customers", "crud.list_view", {"key": "customers"}),
        ("Leads", "crud.list_view", {"key": "leads"}),
        ("Pipeline", "crm.pipeline", {}),
        ("Follow-ups", "crud.list_view", {"key": "followups"}),
        ("Communications", "crud.list_view", {"key": "communications"})]),
    ("sales", "Sales", "bi-graph-up-arrow", [
        ("Quotations", "trade.doc_list", {"dtype": "quotation"}),
        ("Sales Orders", "trade.doc_list", {"dtype": "order"}),
        ("Invoices", "trade.doc_list", {"dtype": "invoice"}),
        ("Sales Returns", "trade.doc_list", {"dtype": "sales-return"}),
        ("Payments Received", "trade.payments", {"kind": "receipt"})]),
    ("purchase", "Purchase", "bi-bag", [
        ("Suppliers", "crud.list_view", {"key": "suppliers"}),
        ("Purchase Orders", "trade.doc_list", {"dtype": "purchase-order"}),
        ("Purchase Invoices", "trade.doc_list", {"dtype": "purchase-invoice"}),
        ("Purchase Returns", "trade.doc_list", {"dtype": "purchase-return"}),
        ("Vendor Payments", "trade.payments", {"kind": "payment"})]),
    ("inventory", "Inventory", "bi-boxes", [
        ("Products", "crud.list_view", {"key": "products"}),
        ("Stock Levels", "inventory.stock", {}),
        ("Stock Movements", "inventory.movements", {}),
        ("Warehouses", "crud.list_view", {"key": "warehouses"}),
        ("Stock Transfers", "inventory.transfers", {}),
        ("Low-stock Alerts", "inventory.low_stock", {})]),
    ("accounts", "Accounting", "bi-cash-stack", [
        ("Income & Expenses", "crud.list_view", {"key": "transactions"}),
        ("Cash & Bank", "accounting.cash_bank", {}),
        ("Receivables", "accounting.outstanding", {"kind": "receivable"}),
        ("Payables", "accounting.outstanding", {"kind": "payable"}),
        ("Profit & Loss", "accounting.pnl", {}),
        ("GST Reports", "accounting.gst", {})]),
    ("hr", "HR & Payroll", "bi-person-badge", [
        ("Employees", "crud.list_view", {"key": "employees"}),
        ("Attendance", "hr.attendance", {}),
        ("Leave Requests", "crud.list_view", {"key": "leaves"}),
        ("Leave Balance", "hr.leave_balance", {}),
        ("Payroll", "hr.payroll", {}),
        ("Salary Records", "hr.salary_records", {})]),
    ("projects", "Projects", "bi-kanban", [
        ("Projects", "crud.list_view", {"key": "projects"}),
        ("All Tasks", "crud.list_view", {"key": "tasks"}),
        ("My Tasks", "projects.my_tasks", {}),
        ("Deadlines", "projects.deadlines", {}),
        ("Team Workload", "projects.team", {})]),
    ("ops", "Operations", "bi-gear-wide-connected", [
        ("Overview", "ops.overview", {}),
        ("Daily Operations", "crud.list_view", {"key": "daily-ops"}),
        ("Work Allocation", "crud.list_view", {"key": "work-allocation"}),
        ("Process Tracking", "ops.processes", {}),
        ("Approvals", "ops.approvals", {}),
        ("Activity Records", "ops.activity", {})]),
    ("reports", "Reports", "bi-bar-chart-line", [
        ("Report Center", "reports.index", {}),
        ("Sales", "reports.sales", {}), ("Purchase", "reports.purchase", {}),
        ("Financial", "reports.financial", {}), ("Performance", "reports.performance", {}),
        ("Custom Builder", "reports.custom", {})]),
    ("admin", "Administration", "bi-shield-lock", [
        ("Users", "crud.list_view", {"key": "users"}),
        ("Roles & Permissions", "admin.roles", {}),
        ("Branches", "crud.list_view", {"key": "branches"}),
        ("Approval Settings", "crud.list_view", {"key": "approval-rules"}),
        ("Audit Logs", "admin.audit_log", {}),
        ("System Configuration", "admin.settings_page", {})]),
]


def create_app(db_path=None):
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    inst = os.path.join(base, "instance")
    os.makedirs(inst, exist_ok=True)
    db_path = db_path or os.path.join(inst, "nexuserp.db")
    app = Flask(__name__, instance_path=inst)
    key_file = os.path.join(inst, "secret.key")
    if not os.path.exists(key_file):
        with open(key_file, "w") as f:
            f.write(secrets.token_hex(32))
    app.config.update(SECRET_KEY=open(key_file).read().strip(), SQLALCHEMY_DATABASE_URI=f"sqlite:///{db_path}",
                      DB_PATH=db_path, SQLALCHEMY_TRACK_MODIFICATIONS=False, PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=8 * 1024 * 1024)
    db.init_app(app)

    from .crud import bp as crud_bp
    from . import resources  # noqa: F401  (registers resources)
    from .views import main, crm, trade, inventory, accounting, hr, projects, ops, reports, admin
    for m in (main, crm, trade, inventory, accounting, hr, projects, ops, reports, admin):
        app.register_blueprint(m.bp)
    app.register_blueprint(crud_bp)
    resources.RESOURCES_FIXUPS()

    # ───────── jinja ─────────
    app.jinja_env.filters.update(money=utils.money, dt=utils.fmt_date, num=utils.fmt_num, badge=utils.badge,
                                 words=utils.amount_in_words)
    app.jinja_env.globals.update(can=utils.can, S=utils.S, same=utils.same, badge=utils.badge, money=utils.money,
                                 fmt_date=utils.fmt_date, fmt_num=utils.fmt_num, STATES=utils.STATES)

    def csrf_token():
        if "_csrf" not in session:
            session["_csrf"] = secrets.token_hex(16)
        return session["_csrf"]

    app.jinja_env.globals["csrf_field"] = lambda: Markup(f'<input type="hidden" name="_csrf" value="{csrf_token()}">')
    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def gate():
        g.user = None
        uid = session.get("uid")
        if uid:
            from .models import User
            u = db.session.get(User, uid)
            if u and u.active:
                g.user = u
            else:
                session.clear()
        if request.endpoint in ("static", None):
            return
        if request.method == "POST" and request.endpoint != "main.login":
            tk = session.get("_csrf")
            if not tk or not secrets.compare_digest(request.form.get("_csrf", ""), tk):
                abort(400, "Security token expired — please go back, refresh the page and try again.")
        if request.endpoint != "main.login" and not g.user:
            return redirect(url_for("main.login", next=request.full_path.rstrip("?") if request.method == "GET" else None))

    @app.context_processor
    def inject():
        u = g.get("user")
        if not u:
            return {}
        nav = []
        for key, title, icon, items in NAV:
            if u.can(key, "view"):
                nav.append(dict(key=key, title=title, icon=icon, items=[(l, e, kw) for l, e, kw in items]))
        from .models import FollowUp, Approval, Branch
        from datetime import date
        from . import services as sv
        alerts = {}
        if u.can("inventory"):
            alerts["low_stock"] = len(sv.low_stock_list())
        if u.can("crm"):
            alerts["followups"] = FollowUp.query.filter(FollowUp.status == "Pending", FollowUp.due_date <= date.today()).count()
        if u.can("ops"):
            q = Approval.query.filter_by(status="Pending")
            alerts["approvals"] = (q if u.is_admin else q.filter_by(approver_role_id=u.role_id)).count()
        alerts["total"] = sum(alerts.values())
        return dict(me=u, nav=nav, alerts=alerts, branches=Branch.query.filter_by(active=True).all(),
                    cur_branch=utils.active_branch_id(), path=request.path)

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("error.html", code=403, title="Access denied",
                               msg="Your role does not have permission to open this page. Ask an administrator to update your role."), 403

    @app.errorhandler(404)
    def notfound(e):
        return render_template("error.html", code=404, title="Page not found", msg="The page or record you asked for doesn't exist."), 404

    @app.errorhandler(400)
    def badreq(e):
        return render_template("error.html", code=400, title="Request problem", msg=getattr(e, "description", "Bad request")), 400

    @app.after_request
    def headers(r):
        r.headers.setdefault("X-Content-Type-Options", "nosniff")
        r.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        return r

    with app.app_context():
        db.create_all()
    return app
