"""NexusERP data models (SQLAlchemy)."""
import json
from datetime import datetime, date

from sqlalchemy import func
from werkzeug.security import generate_password_hash, check_password_hash

from .extensions import db


def now():
    return datetime.now()


# ───────────────────────── System ─────────────────────────
class Branch(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    address = db.Column(db.String(255))
    city = db.Column(db.String(80))
    state = db.Column(db.String(80))
    phone = db.Column(db.String(40))
    email = db.Column(db.String(120))
    manager = db.Column(db.String(120))
    active = db.Column(db.Boolean, default=True)

    def __str__(self):
        return self.name


class Role(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)
    description = db.Column(db.String(255))
    is_admin = db.Column(db.Boolean, default=False)
    permissions = db.Column(db.Text, default="{}")

    @property
    def perms(self):
        try:
            return json.loads(self.permissions or "{}")
        except ValueError:
            return {}

    def can(self, module, action="view"):
        if self.is_admin:
            return True
        return action in self.perms.get(module, [])

    def __str__(self):
        return self.name


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(60), unique=True, nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120))
    phone = db.Column(db.String(40))
    password_hash = db.Column(db.String(255), nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey("role.id"))
    branch_id = db.Column(db.Integer, db.ForeignKey("branch.id"))
    active = db.Column(db.Boolean, default=True)
    last_login = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=now)
    role = db.relationship("Role")
    branch = db.relationship("Branch")

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    def can(self, module, action="view"):
        return bool(self.role and self.role.can(module, action))

    @property
    def is_admin(self):
        return bool(self.role and self.role.is_admin)

    @property
    def initials(self):
        parts = (self.full_name or self.username).split()
        return "".join(p[0] for p in parts[:2]).upper()

    def __str__(self):
        return self.full_name or self.username


class Setting(db.Model):
    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text)


class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ts = db.Column(db.DateTime, default=now, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    username = db.Column(db.String(60))
    action = db.Column(db.String(40))
    module = db.Column(db.String(40))
    entity = db.Column(db.String(60))
    entity_id = db.Column(db.Integer)
    detail = db.Column(db.String(500))
    ip = db.Column(db.String(45))
    user = db.relationship("User")


class ApprovalRule(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    entity_type = db.Column(db.String(40), nullable=False)
    min_amount = db.Column(db.Float, default=0)
    approver_role_id = db.Column(db.Integer, db.ForeignKey("role.id"))
    active = db.Column(db.Boolean, default=True)
    approver_role = db.relationship("Role")


class Approval(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    entity_type = db.Column(db.String(40))
    entity_id = db.Column(db.Integer)
    amount = db.Column(db.Float, default=0)
    requested_by_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    approver_role_id = db.Column(db.Integer, db.ForeignKey("role.id"))
    status = db.Column(db.String(20), default="Pending")
    note = db.Column(db.String(500))
    remarks = db.Column(db.String(500))
    decided_by_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    requested_at = db.Column(db.DateTime, default=now)
    decided_at = db.Column(db.DateTime)
    requested_by = db.relationship("User", foreign_keys=[requested_by_id])
    decided_by = db.relationship("User", foreign_keys=[decided_by_id])
    approver_role = db.relationship("Role")


# ───────────────────────── CRM ─────────────────────────
class Customer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True)
    name = db.Column(db.String(160), nullable=False)
    company = db.Column(db.String(160))
    email = db.Column(db.String(120))
    phone = db.Column(db.String(40))
    address = db.Column(db.String(255))
    city = db.Column(db.String(80))
    state = db.Column(db.String(80))
    pincode = db.Column(db.String(12))
    gstin = db.Column(db.String(20))
    status = db.Column(db.String(20), default="Active")
    credit_limit = db.Column(db.Float, default=0)
    assigned_to_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=now)
    assigned_to = db.relationship("User")

    @property
    def outstanding(self):
        return outstanding_for("customer", self.id)

    def __str__(self):
        return self.name


class Lead(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    company = db.Column(db.String(160))
    email = db.Column(db.String(120))
    phone = db.Column(db.String(40))
    source = db.Column(db.String(40))
    status = db.Column(db.String(20), default="New")
    value = db.Column(db.Float, default=0)
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    customer_id = db.Column(db.Integer, db.ForeignKey("customer.id"))
    expected_close = db.Column(db.Date)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=now)
    owner = db.relationship("User")
    customer = db.relationship("Customer")


class FollowUp(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    subject = db.Column(db.String(200), nullable=False)
    kind = db.Column(db.String(20), default="Call")
    customer_id = db.Column(db.Integer, db.ForeignKey("customer.id"))
    lead_id = db.Column(db.Integer, db.ForeignKey("lead.id"))
    due_date = db.Column(db.Date, default=date.today)
    assigned_to_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    status = db.Column(db.String(20), default="Pending")
    priority = db.Column(db.String(20), default="Medium")
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=now)
    customer = db.relationship("Customer")
    lead = db.relationship("Lead")
    assigned_to = db.relationship("User")

    @property
    def overdue(self):
        return self.status == "Pending" and self.due_date and self.due_date < date.today()


class Communication(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customer.id"))
    lead_id = db.Column(db.Integer, db.ForeignKey("lead.id"))
    channel = db.Column(db.String(20), default="Email")
    direction = db.Column(db.String(10), default="Outbound")
    subject = db.Column(db.String(200))
    message = db.Column(db.Text)
    when = db.Column(db.DateTime, default=now)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    customer = db.relationship("Customer")
    lead = db.relationship("Lead")
    user = db.relationship("User")


# ───────────────────────── Purchase parties ─────────────────────────
class Supplier(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True)
    name = db.Column(db.String(160), nullable=False)
    contact_person = db.Column(db.String(120))
    email = db.Column(db.String(120))
    phone = db.Column(db.String(40))
    address = db.Column(db.String(255))
    city = db.Column(db.String(80))
    state = db.Column(db.String(80))
    gstin = db.Column(db.String(20))
    payment_terms = db.Column(db.String(80), default="Net 30")
    status = db.Column(db.String(20), default="Active")
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=now)

    @property
    def outstanding(self):
        return outstanding_for("supplier", self.id)

    def __str__(self):
        return self.name


# ───────────────────────── Inventory ─────────────────────────
class Warehouse(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True)
    name = db.Column(db.String(120), nullable=False)
    location = db.Column(db.String(200))
    branch_id = db.Column(db.Integer, db.ForeignKey("branch.id"))
    manager = db.Column(db.String(120))
    active = db.Column(db.Boolean, default=True)
    branch = db.relationship("Branch")

    def __str__(self):
        return self.name


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(40), unique=True, nullable=False)
    name = db.Column(db.String(160), nullable=False)
    category = db.Column(db.String(80))
    unit = db.Column(db.String(20), default="Nos")
    hsn = db.Column(db.String(20))
    purchase_price = db.Column(db.Float, default=0)
    sale_price = db.Column(db.Float, default=0)
    gst_rate = db.Column(db.Float, default=18)
    reorder_level = db.Column(db.Float, default=0)
    reorder_qty = db.Column(db.Float, default=0)
    track_stock = db.Column(db.Boolean, default=True)
    active = db.Column(db.Boolean, default=True)
    description = db.Column(db.Text)

    @property
    def stock(self):
        v = db.session.query(func.coalesce(func.sum(StockMovement.qty), 0)).filter(
            StockMovement.product_id == self.id).scalar()
        return round(v or 0, 3)

    @property
    def is_low(self):
        return bool(self.track_stock and self.active and self.stock <= (self.reorder_level or 0))

    def stock_in(self, wh_id):
        v = db.session.query(func.coalesce(func.sum(StockMovement.qty), 0)).filter(
            StockMovement.product_id == self.id, StockMovement.warehouse_id == wh_id).scalar()
        return round(v or 0, 3)

    @property
    def label(self):
        return f"{self.sku} · {self.name}"

    def __str__(self):
        return self.name


class StockMovement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.DateTime, default=now, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouse.id"), nullable=False)
    qty = db.Column(db.Float, nullable=False)
    kind = db.Column(db.String(30))
    ref = db.Column(db.String(60))
    doc_id = db.Column(db.Integer)
    unit_cost = db.Column(db.Float, default=0)
    note = db.Column(db.String(255))
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    product = db.relationship("Product")
    warehouse = db.relationship("Warehouse")
    user = db.relationship("User")


class StockTransfer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    number = db.Column(db.String(30), unique=True)
    date = db.Column(db.Date, default=date.today)
    from_wh_id = db.Column(db.Integer, db.ForeignKey("warehouse.id"), nullable=False)
    to_wh_id = db.Column(db.Integer, db.ForeignKey("warehouse.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    qty = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default="Completed")
    note = db.Column(db.String(255))
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    from_wh = db.relationship("Warehouse", foreign_keys=[from_wh_id])
    to_wh = db.relationship("Warehouse", foreign_keys=[to_wh_id])
    product = db.relationship("Product")
    user = db.relationship("User")


# ───────────────────────── Sales & Purchase documents ─────────────────────────
class Document(db.Model):
    """One table for quotation, order, invoice, returns (sales + purchase)."""
    id = db.Column(db.Integer, primary_key=True)
    dtype = db.Column(db.String(20), nullable=False, index=True)
    number = db.Column(db.String(30), unique=True, nullable=False)
    date = db.Column(db.Date, default=date.today, index=True)
    due_date = db.Column(db.Date)
    customer_id = db.Column(db.Integer, db.ForeignKey("customer.id"))
    supplier_id = db.Column(db.Integer, db.ForeignKey("supplier.id"))
    warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouse.id"))
    ref_id = db.Column(db.Integer, db.ForeignKey("document.id"))
    status = db.Column(db.String(20), default="Draft")
    approval_status = db.Column(db.String(20))
    subtotal = db.Column(db.Float, default=0)
    tax_total = db.Column(db.Float, default=0)
    cgst = db.Column(db.Float, default=0)
    sgst = db.Column(db.Float, default=0)
    igst = db.Column(db.Float, default=0)
    total = db.Column(db.Float, default=0)
    paid = db.Column(db.Float, default=0)
    credited = db.Column(db.Float, default=0)
    reason = db.Column(db.String(255))
    notes = db.Column(db.Text)
    branch_id = db.Column(db.Integer, db.ForeignKey("branch.id"))
    created_by_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=now)
    customer = db.relationship("Customer")
    supplier = db.relationship("Supplier")
    warehouse = db.relationship("Warehouse")
    ref = db.relationship("Document", remote_side=[id])
    branch = db.relationship("Branch")
    created_by = db.relationship("User")
    lines = db.relationship("DocLine", backref="doc", cascade="all, delete-orphan",
                            order_by="DocLine.id")

    @property
    def party(self):
        return self.customer or self.supplier

    @property
    def party_kind(self):
        return "customer" if self.customer_id else "supplier"

    @property
    def balance(self):
        return round((self.total or 0) - (self.paid or 0) - (self.credited or 0), 2)

    @property
    def overdue(self):
        return (self.status in ("Issued", "Posted", "Partial") and self.due_date
                and self.due_date < date.today() and self.balance > 0.005)

    def recalc(self, company_state=None):
        sub = tax = 0.0
        for ln in self.lines:
            ln.compute()
            sub += ln.taxable
            tax += ln.tax_amount
        self.subtotal = round(sub, 2)
        self.tax_total = round(tax, 2)
        self.total = round(sub + tax, 2)
        party_state = (self.party.state if self.party else None) or ""
        intra = (not company_state) or (not party_state) or \
            party_state.strip().lower() == company_state.strip().lower()
        if intra:
            self.cgst = self.sgst = round(self.tax_total / 2, 2)
            self.igst = 0
        else:
            self.cgst = self.sgst = 0
            self.igst = self.tax_total


class DocLine(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    doc_id = db.Column(db.Integer, db.ForeignKey("document.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"))
    description = db.Column(db.String(255))
    qty = db.Column(db.Float, default=1)
    unit_price = db.Column(db.Float, default=0)
    discount_pct = db.Column(db.Float, default=0)
    tax_rate = db.Column(db.Float, default=0)
    taxable = db.Column(db.Float, default=0)
    tax_amount = db.Column(db.Float, default=0)
    total = db.Column(db.Float, default=0)
    product = db.relationship("Product")

    def compute(self):
        base = (self.qty or 0) * (self.unit_price or 0)
        self.taxable = round(base * (1 - (self.discount_pct or 0) / 100.0), 2)
        self.tax_amount = round(self.taxable * (self.tax_rate or 0) / 100.0, 2)
        self.total = round(self.taxable + self.tax_amount, 2)


class Payment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    number = db.Column(db.String(30), unique=True)
    kind = db.Column(db.String(10), nullable=False)  # receipt | payment
    doc_id = db.Column(db.Integer, db.ForeignKey("document.id"))
    customer_id = db.Column(db.Integer, db.ForeignKey("customer.id"))
    supplier_id = db.Column(db.Integer, db.ForeignKey("supplier.id"))
    date = db.Column(db.Date, default=date.today)
    amount = db.Column(db.Float, nullable=False)
    method = db.Column(db.String(30), default="Bank Transfer")
    account_id = db.Column(db.Integer, db.ForeignKey("account.id"))
    reference = db.Column(db.String(80))
    notes = db.Column(db.String(255))
    created_by_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    doc = db.relationship("Document")
    customer = db.relationship("Customer")
    supplier = db.relationship("Supplier")
    account = db.relationship("Account")
    created_by = db.relationship("User")

    @property
    def party(self):
        return self.customer or self.supplier


# ───────────────────────── Accounting ─────────────────────────
class Account(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    kind = db.Column(db.String(10), default="Bank")  # Cash | Bank
    bank_name = db.Column(db.String(120))
    account_no = db.Column(db.String(40))
    ifsc = db.Column(db.String(20))
    opening_balance = db.Column(db.Float, default=0)
    active = db.Column(db.Boolean, default=True)

    @property
    def balance(self):
        inc = db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
            Transaction.account_id == self.id, Transaction.kind == "Income").scalar()
        exp = db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
            Transaction.account_id == self.id, Transaction.kind == "Expense").scalar()
        return round((self.opening_balance or 0) + inc - exp, 2)

    def __str__(self):
        return self.name


class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, default=date.today, index=True)
    kind = db.Column(db.String(10), nullable=False)  # Income | Expense
    category = db.Column(db.String(60))
    amount = db.Column(db.Float, nullable=False)
    account_id = db.Column(db.Integer, db.ForeignKey("account.id"))
    party = db.Column(db.String(120))
    description = db.Column(db.String(255))
    source = db.Column(db.String(20), default="manual")
    ref_id = db.Column(db.Integer)
    branch_id = db.Column(db.Integer, db.ForeignKey("branch.id"))
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    account = db.relationship("Account")
    branch = db.relationship("Branch")
    user = db.relationship("User")


# ───────────────────────── HR ─────────────────────────
class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120))
    phone = db.Column(db.String(40))
    gender = db.Column(db.String(10))
    dob = db.Column(db.Date)
    department = db.Column(db.String(80))
    designation = db.Column(db.String(80))
    join_date = db.Column(db.Date, default=date.today)
    status = db.Column(db.String(20), default="Active")
    branch_id = db.Column(db.Integer, db.ForeignKey("branch.id"))
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    address = db.Column(db.String(255))
    pan = db.Column(db.String(20))
    bank_account = db.Column(db.String(40))
    bank_name = db.Column(db.String(80))
    basic = db.Column(db.Float, default=0)
    hra = db.Column(db.Float, default=0)
    allowances = db.Column(db.Float, default=0)
    other_deductions = db.Column(db.Float, default=0)
    tds_percent = db.Column(db.Float, default=0)
    pf_enabled = db.Column(db.Boolean, default=True)
    branch = db.relationship("Branch")
    user = db.relationship("User")

    @property
    def gross(self):
        return (self.basic or 0) + (self.hra or 0) + (self.allowances or 0)

    def __str__(self):
        return self.name


class Attendance(db.Model):
    __table_args__ = (db.UniqueConstraint("employee_id", "date"),)
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    date = db.Column(db.Date, nullable=False, index=True)
    status = db.Column(db.String(20), default="Present")
    check_in = db.Column(db.String(8))
    check_out = db.Column(db.String(8))
    note = db.Column(db.String(200))
    employee = db.relationship("Employee")


class LeaveRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    leave_type = db.Column(db.String(20), default="Casual")
    from_date = db.Column(db.Date, nullable=False)
    to_date = db.Column(db.Date, nullable=False)
    days = db.Column(db.Float, default=1)
    reason = db.Column(db.String(300))
    status = db.Column(db.String(20), default="Pending")
    decided_by_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    decided_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=now)
    employee = db.relationship("Employee")
    decided_by = db.relationship("User")


class Payroll(db.Model):
    __table_args__ = (db.UniqueConstraint("employee_id", "month"),)
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    month = db.Column(db.String(7), nullable=False, index=True)  # YYYY-MM
    working_days = db.Column(db.Float, default=0)
    paid_days = db.Column(db.Float, default=0)
    lop_days = db.Column(db.Float, default=0)
    basic = db.Column(db.Float, default=0)
    hra = db.Column(db.Float, default=0)
    allowances = db.Column(db.Float, default=0)
    bonus = db.Column(db.Float, default=0)
    gross = db.Column(db.Float, default=0)
    pf = db.Column(db.Float, default=0)
    prof_tax = db.Column(db.Float, default=0)
    tds = db.Column(db.Float, default=0)
    other_deductions = db.Column(db.Float, default=0)
    total_deductions = db.Column(db.Float, default=0)
    net = db.Column(db.Float, default=0)
    status = db.Column(db.String(20), default="Generated")
    paid_date = db.Column(db.Date)
    account_id = db.Column(db.Integer, db.ForeignKey("account.id"))
    employee = db.relationship("Employee")
    account = db.relationship("Account")


# ───────────────────────── Projects ─────────────────────────
class Project(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True)
    name = db.Column(db.String(160), nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("customer.id"))
    manager_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    start_date = db.Column(db.Date, default=date.today)
    deadline = db.Column(db.Date)
    status = db.Column(db.String(20), default="Planning")
    priority = db.Column(db.String(20), default="Medium")
    budget = db.Column(db.Float, default=0)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=now)
    customer = db.relationship("Customer")
    manager = db.relationship("User")
    tasks = db.relationship("Task", backref="project", cascade="all, delete-orphan")
    members = db.relationship("ProjectMember", backref="project", cascade="all, delete-orphan")

    @property
    def progress(self):
        if not self.tasks:
            return 0
        return round(sum(t.progress or 0 for t in self.tasks) / len(self.tasks))

    @property
    def overdue(self):
        return self.status not in ("Completed", "Cancelled") and self.deadline and self.deadline < date.today()

    def __str__(self):
        return self.name


class ProjectMember(db.Model):
    __table_args__ = (db.UniqueConstraint("project_id", "user_id"),)
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    role = db.Column(db.String(60), default="Member")
    user = db.relationship("User")


class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    assignee_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    priority = db.Column(db.String(20), default="Medium")
    status = db.Column(db.String(20), default="To Do")
    due_date = db.Column(db.Date)
    est_hours = db.Column(db.Float, default=0)
    spent_hours = db.Column(db.Float, default=0)
    progress = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=now)
    assignee = db.relationship("User")
    updates = db.relationship("TaskUpdate", backref="task", cascade="all, delete-orphan",
                              order_by="TaskUpdate.id.desc()")

    @property
    def overdue(self):
        return self.status != "Done" and self.due_date and self.due_date < date.today()


class TaskUpdate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    note = db.Column(db.String(500))
    progress = db.Column(db.Integer)
    hours = db.Column(db.Float, default=0)
    status = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=now)
    user = db.relationship("User")


# ───────────────────────── Operations ─────────────────────────
class DailyOperation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, default=date.today, index=True)
    title = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(40), default="General")
    branch_id = db.Column(db.Integer, db.ForeignKey("branch.id"))
    status = db.Column(db.String(20), default="Completed")
    hours = db.Column(db.Float, default=0)
    details = db.Column(db.Text)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    branch = db.relationship("Branch")
    user = db.relationship("User")


class WorkAllocation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    details = db.Column(db.Text)
    assigned_to_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    assigned_by_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    date = db.Column(db.Date, default=date.today)
    due_date = db.Column(db.Date)
    priority = db.Column(db.String(20), default="Medium")
    status = db.Column(db.String(20), default="Assigned")
    assigned_to = db.relationship("User", foreign_keys=[assigned_to_id])
    assigned_by = db.relationship("User", foreign_keys=[assigned_by_id])

    @property
    def overdue(self):
        return self.status not in ("Completed", "Cancelled") and self.due_date and self.due_date < date.today()


class Process(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(255))
    stages = db.Column(db.String(500), nullable=False)  # comma separated
    active = db.Column(db.Boolean, default=True)

    @property
    def stage_list(self):
        return [s.strip() for s in (self.stages or "").split(",") if s.strip()]

    def __str__(self):
        return self.name


class ProcessRun(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    process_id = db.Column(db.Integer, db.ForeignKey("process.id"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    reference = db.Column(db.String(80))
    stage_index = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), default="Running")
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    started_at = db.Column(db.DateTime, default=now)
    completed_at = db.Column(db.DateTime)
    process = db.relationship("Process")
    owner = db.relationship("User")
    logs = db.relationship("ProcessLog", backref="run", cascade="all, delete-orphan",
                           order_by="ProcessLog.id.desc()")

    @property
    def stage(self):
        st = self.process.stage_list
        return st[min(self.stage_index, len(st) - 1)] if st else ""

    @property
    def percent(self):
        n = len(self.process.stage_list) or 1
        if self.status == "Completed":
            return 100
        return int(self.stage_index * 100 / n)


class ProcessLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    run_id = db.Column(db.Integer, db.ForeignKey("process_run.id"), nullable=False)
    stage = db.Column(db.String(80))
    note = db.Column(db.String(300))
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    ts = db.Column(db.DateTime, default=now)
    user = db.relationship("User")


class SavedReport(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    dataset = db.Column(db.String(40), nullable=False)
    config = db.Column(db.Text)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=now)
    user = db.relationship("User")


# ───────────────────────── helpers ─────────────────────────
def outstanding_for(kind, pid):
    """Outstanding balance of a customer (receivable) or supplier (payable)."""
    inv = "invoice" if kind == "customer" else "purchase-invoice"
    col = Document.customer_id if kind == "customer" else Document.supplier_id
    rows = Document.query.filter(Document.dtype == inv, col == pid,
                                 Document.status.in_(["Issued", "Posted", "Partial"])).all()
    return round(sum(d.balance for d in rows), 2)
