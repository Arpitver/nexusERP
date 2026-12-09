"""Declarative CRUD resources for every module."""
from datetime import date, timedelta

from flask import url_for, flash

from .crud import F, Action, Resource, register
from .extensions import db
from .models import *
from .utils import next_number, cur, audit, active_branch_id, STATES, S

PRIORITY = ["Low", "Medium", "High", "Urgent"]


def active_users():
    return User.query.filter_by(active=True)


def uf(name="assigned_to_id", label="Assigned To", **kw):
    return F(name, label, "fk", model=User, query=active_users, label_attr="full_name", **kw)


def code_filler(model, prefix, width=4):
    def fn(obj, data, new):
        if new and not obj.code:
            obj.code = next_number(model, "code", prefix, width)
    return fn


# ═════════════════════ CRM ═════════════════════
register(Resource(
    "customers", "Customers", Customer, "crm", icon="bi-person-vcard", singular="Customer",
    subtitle="Your customer master — click a name to open the full 360° profile and history.",
    fields=[
        F("code", "Customer Code", placeholder="Auto-generated", col=4),
        F("name", "Contact / Customer Name", required=True, col=4),
        F("company", "Company", col=4),
        F("email", "Email", "email", col=4), F("phone", "Phone", "tel", col=4),
        F("gstin", "GSTIN", col=4),
        F("address", "Address", col=12),
        F("city", "City", col=4), F("state", "State", "select", choices=STATES, col=4),
        F("pincode", "Pincode", col=4),
        F("status", "Status", "select", choices=["Active", "Prospect", "Inactive"], default="Active", col=4),
        F("credit_limit", "Credit Limit", "money", default=0, col=4),
        uf(col=4),
        F("notes", "Notes", "textarea", col=12),
    ],
    columns=[("name", "Customer", None), ("code", "Code", None), ("company", "Company", None),
             ("phone", "Phone", None), ("city", "City", None), ("outstanding", "Outstanding", "money"),
             ("status", "Status", "badge")],
    search=["name", "company", "code", "email", "phone", "gstin"], filters=["status", "state"],
    order=Customer.name, row_link=lambda o: url_for("crm.profile", cid=o.id),
    before_save=code_filler(Customer, "CUS"),
))

register(Resource(
    "leads", "Leads", Lead, "crm", icon="bi-bullseye", singular="Lead",
    subtitle="Track prospects from first contact to won deal. Use the Pipeline view for a kanban board.",
    fields=[
        F("title", "Lead Title", required=True, placeholder="e.g. ERP rollout for Acme", col=8),
        F("value", "Expected Value", "money", default=0, col=4),
        F("name", "Contact Name", required=True, col=4), F("company", "Company", col=4),
        F("source", "Source", "select", choices=["Website", "Referral", "Cold Call", "Trade Show", "Social Media",
                                                  "Email Campaign", "Partner", "Other"], col=4),
        F("email", "Email", "email", col=4), F("phone", "Phone", "tel", col=4),
        F("status", "Stage", "select", choices=["New", "Contacted", "Qualified", "Proposal", "Won", "Lost"],
          default="New", col=4),
        uf("owner_id", "Owner", col=4),
        F("expected_close", "Expected Close", "date", col=4),
        F("customer_id", "Linked Customer", "fk", model=Customer, col=4),
        F("notes", "Notes", "textarea", col=12),
    ],
    columns=[("title", "Lead", None), ("name", "Contact", None), ("company", "Company", None),
             ("source", "Source", None), ("value", "Value", "money"), ("owner", "Owner", None),
             ("expected_close", "Close By", "date"), ("status", "Stage", "badge")],
    search=["title", "name", "company", "email"], filters=["status", "source", "owner_id"],
    header_buttons=[("Pipeline board", "crm.pipeline", "bi-kanban")],
    actions=[Action("Convert to customer", icon="bi-person-check", cls="btn-outline-success",
                    run=lambda o: __import__("nexus.views.crm", fromlist=["x"]).convert_lead(o),
                    cond=lambda o: not o.customer_id and o.status != "Lost",
                    confirm="Convert this lead into a customer?")],
))


def _fu_done(o):
    o.status = "Done"
    audit("update", "crm", "FollowUp", o.id, "marked done")
    flash("Follow-up marked as done.", "success")


register(Resource(
    "followups", "Follow-ups", FollowUp, "crm", icon="bi-alarm", singular="Follow-up",
    subtitle="Never miss a callback. Overdue items are highlighted on your dashboard.",
    fields=[
        F("subject", "Subject", required=True, col=8),
        F("kind", "Type", "select", choices=["Call", "Email", "Meeting", "Demo", "Visit", "WhatsApp"], default="Call", col=4),
        F("customer_id", "Customer", "fk", model=Customer, col=6),
        F("lead_id", "Lead", "fk", model=Lead, label_attr="title", col=6),
        F("due_date", "Due Date", "date", required=True, default=date.today, col=4),
        F("priority", "Priority", "select", choices=PRIORITY, default="Medium", col=4),
        uf(col=4),
        F("status", "Status", "select", choices=["Pending", "Done", "Cancelled"], default="Pending", col=4),
        F("notes", "Notes", "textarea", col=12),
    ],
    columns=[("subject", "Subject", None), ("kind", "Type", None), ("customer", "Customer", None),
             ("lead.title", "Lead", None), ("due_date", "Due", "date"), ("assigned_to", "Assigned To", None),
             ("priority", "Priority", "badge"), ("status", "Status", "badge")],
    search=["subject", "notes"], filters=["status", "kind", "assigned_to_id"],
    order=[FollowUp.status.desc(), FollowUp.due_date],
    actions=[Action("Done", icon="bi-check2-circle", cls="btn-outline-success", run=_fu_done,
                    cond=lambda o: o.status == "Pending")],
    before_save=lambda o, d, new: setattr(o, "assigned_to_id", o.assigned_to_id or (cur().id if cur() else None)),
))


def _comm_before(o, d, new):
    if new:
        o.user_id = cur().id
        from datetime import datetime
        o.when = o.when or datetime.now()


register(Resource(
    "communications", "Communications", Communication, "crm", icon="bi-chat-dots", singular="Communication",
    subtitle="A log of every call, email and meeting with customers and leads.",
    fields=[
        F("customer_id", "Customer", "fk", model=Customer, col=6),
        F("lead_id", "Lead", "fk", model=Lead, label_attr="title", col=6),
        F("channel", "Channel", "select", choices=["Email", "Call", "Meeting", "WhatsApp", "SMS", "Visit"], default="Email", col=4),
        F("direction", "Direction", "select", choices=["Outbound", "Inbound"], default="Outbound", col=4),
        F("subject", "Subject", required=True, col=4),
        F("message", "Message / Notes", "textarea", col=12),
    ],
    columns=[("when", "When", "datetime"), ("customer", "Customer", None), ("lead.title", "Lead", None),
             ("channel", "Channel", None), ("direction", "Direction", "badge"), ("subject", "Subject", None),
             ("user", "By", None)],
    search=["subject", "message"], filters=["channel", "customer_id"], order=Communication.when.desc(),
    before_save=_comm_before,
))

# ═════════════════════ Purchase ═════════════════════
register(Resource(
    "suppliers", "Suppliers", Supplier, "purchase", icon="bi-truck", singular="Supplier",
    subtitle="Vendor master. Open a supplier to see bills, payments and the running statement.",
    fields=[
        F("code", "Supplier Code", placeholder="Auto-generated", col=4),
        F("name", "Supplier Name", required=True, col=4), F("contact_person", "Contact Person", col=4),
        F("email", "Email", "email", col=4), F("phone", "Phone", "tel", col=4), F("gstin", "GSTIN", col=4),
        F("address", "Address", col=12),
        F("city", "City", col=4), F("state", "State", "select", choices=STATES, col=4),
        F("payment_terms", "Payment Terms", "select", choices=["Advance", "Net 7", "Net 15", "Net 30", "Net 45", "Net 60"],
          default="Net 30", col=4),
        F("status", "Status", "select", choices=["Active", "Inactive"], default="Active", col=4),
        F("notes", "Notes", "textarea", col=12),
    ],
    columns=[("name", "Supplier", None), ("code", "Code", None), ("contact_person", "Contact", None),
             ("phone", "Phone", None), ("city", "City", None), ("outstanding", "Payable", "money"),
             ("status", "Status", "badge")],
    search=["name", "code", "contact_person", "gstin", "phone"], filters=["status"], order=Supplier.name,
    row_link=lambda o: url_for("trade.supplier_profile", sid=o.id),
    before_save=code_filler(Supplier, "SUP"),
))

# ═════════════════════ Inventory ═════════════════════
UNITS = ["Nos", "Kg", "Gm", "Ltr", "Mtr", "Box", "Pcs", "Set", "Hrs", "Service"]
GST_RATES = [0, 5, 12, 18, 28]

register(Resource(
    "products", "Products", Product, "inventory", icon="bi-box-seam", singular="Product",
    subtitle="Items and services you buy and sell. Stock is computed live from stock movements.",
    fields=[
        F("sku", "SKU", required=True, col=4), F("name", "Product Name", required=True, col=8),
        F("category", "Category", col=4), F("unit", "Unit", "select", choices=UNITS, default="Nos", col=4),
        F("hsn", "HSN / SAC", col=4),
        F("purchase_price", "Purchase Price", "money", default=0, col=4),
        F("sale_price", "Sale Price", "money", default=0, col=4),
        F("gst_rate", "GST %", "select", choices=GST_RATES, default=18, col=4),
        F("reorder_level", "Reorder Level", "number", default=0, col=4,
          help="Low-stock alert triggers at or below this quantity"),
        F("reorder_qty", "Reorder Quantity", "number", default=0, col=4),
        F("track_stock", "Track stock (untick for services)", "bool", default=True, col=4),
        F("active", "Active", "bool", default=True, col=4),
        F("description", "Description", "textarea", col=12),
    ],
    columns=[("sku", "SKU", None), ("name", "Product", None), ("category", "Category", None),
             ("unit", "Unit", None), ("purchase_price", "Cost", "money"), ("sale_price", "Price", "money"),
             ("gst_rate", "GST", "pct"), ("stock", "Stock", "num"), ("is_low", "Low?", "bool")],
    search=["sku", "name", "category", "hsn"], filters=["category", "active"], order=Product.name,
))


register(Resource(
    "warehouses", "Warehouses", Warehouse, "inventory", icon="bi-building", singular="Warehouse",
    subtitle="Physical storage locations. Stock is tracked per warehouse.",
    fields=[
        F("code", "Code", placeholder="Auto-generated", col=4), F("name", "Warehouse Name", required=True, col=8),
        F("location", "Location / Address", col=12),
        F("branch_id", "Branch", "fk", model=Branch, col=4), F("manager", "Manager", col=4),
        F("active", "Active", "bool", default=True, col=4),
    ],
    columns=[("name", "Warehouse", None), ("code", "Code", None), ("location", "Location", None),
             ("branch", "Branch", None), ("manager", "Manager", None), ("active", "Active", "bool")],
    search=["name", "code", "location"], order=Warehouse.name,
    before_save=code_filler(Warehouse, "WH", 3),
))

# ═════════════════════ Accounting ═════════════════════
register(Resource(
    "accounts", "Cash & Bank Accounts", Account, "accounts", icon="bi-bank", singular="Account",
    subtitle="Cash drawers and bank accounts. Balances update automatically from every receipt and payment.",
    fields=[
        F("name", "Account Name", required=True, col=6),
        F("kind", "Type", "select", choices=["Bank", "Cash"], default="Bank", col=3),
        F("opening_balance", "Opening Balance", "money", default=0, col=3),
        F("bank_name", "Bank Name", col=4), F("account_no", "Account No.", col=4), F("ifsc", "IFSC", col=4),
        F("active", "Active", "bool", default=True, col=4),
    ],
    columns=[("name", "Account", None), ("kind", "Type", None), ("bank_name", "Bank", None),
             ("account_no", "Account No.", None), ("balance", "Balance", "money"), ("active", "Active", "bool")],
    search=["name", "bank_name"], order=Account.name,
    row_link=lambda o: url_for("accounting.ledger", aid=o.id),
    can_delete=lambda o: not Transaction.query.filter_by(account_id=o.id).first(),
))

INCOME_CATS = ["Service Income", "Interest Income", "Commission", "Rental Income", "Other Income", "Capital Introduced"]
EXPENSE_CATS = ["Rent", "Utilities", "Salaries", "Travel", "Marketing", "Office Supplies", "Software & IT",
                "Repairs & Maintenance", "Insurance", "Taxes & Fees", "Bank Charges", "Professional Fees",
                "Freight", "Miscellaneous"]


def _tx_before(o, d, new):
    if new:
        o.source = "manual"
        o.user_id = cur().id
        o.branch_id = active_branch_id() or (cur().branch_id if cur() else None)
    if (o.amount or 0) <= 0:
        raise ValueError("Amount must be greater than zero.")


register(Resource(
    "transactions", "Income & Expenses", Transaction, "accounts", icon="bi-arrow-left-right", singular="Entry",
    subtitle="Every money movement. Receipts, vendor payments and payroll appear here automatically; "
             "manual entries can be edited.",
    fields=[
        F("date", "Date", "date", required=True, default=date.today, col=4),
        F("kind", "Type", "select", choices=["Income", "Expense"], required=True, default="Expense", col=4),
        F("category", "Category", "select", choices=INCOME_CATS + EXPENSE_CATS, required=True, col=4),
        F("amount", "Amount", "money", required=True, col=4),
        F("account_id", "Cash / Bank Account", "fk", model=Account, required=True, col=4),
        F("party", "Paid To / Received From", col=4),
        F("description", "Description", col=12),
    ],
    columns=[("date", "Date", "date"), ("kind", "Type", "badge"), ("category", "Category", None),
             ("party", "Party", None), ("description", "Description", None), ("account", "Account", None),
             ("amount", "Amount", "money"), ("source", "Source", None)],
    search=["category", "party", "description"], filters=["kind", "category", "account_id", "source"],
    order=[Transaction.date.desc(), Transaction.id.desc()], scoped=True,
    can_edit=lambda o: o.source == "manual", can_delete=lambda o: o.source == "manual",
    before_save=_tx_before, new_label="Add Entry",
))

# ═════════════════════ HR ═════════════════════
DEPARTMENTS = ["Management", "Sales", "Purchase", "Operations", "Finance", "HR", "IT", "Warehouse", "Support"]

register(Resource(
    "employees", "Employees", Employee, "hr", icon="bi-person-badge", singular="Employee",
    subtitle="Employee master with salary structure. Click a name for the full profile.",
    fields=[
        F("code", "Employee ID", placeholder="Auto-generated", col=3),
        F("name", "Full Name", required=True, col=5),
        F("status", "Status", "select", choices=["Active", "On Leave", "Resigned", "Terminated"], default="Active", col=4),
        F("email", "Email", "email", col=4), F("phone", "Phone", "tel", col=4),
        F("gender", "Gender", "select", choices=["Male", "Female", "Other"], col=2),
        F("dob", "Date of Birth", "date", col=2),
        F("department", "Department", "select", choices=DEPARTMENTS, col=4),
        F("designation", "Designation", col=4), F("join_date", "Joining Date", "date", default=date.today, col=4),
        F("branch_id", "Branch", "fk", model=Branch, col=4),
        F("user_id", "Linked User Login", "fk", model=User, label_attr="full_name",
          help="Lets this employee punch in/out from their dashboard", col=4),
        F("pan", "PAN", col=4),
        F("address", "Address", col=12),
        F("bank_name", "Bank", col=6), F("bank_account", "Bank Account No.", col=6),
        F("basic", "Basic Salary (monthly)", "money", default=0, col=3),
        F("hra", "HRA", "money", default=0, col=3), F("allowances", "Other Allowances", "money", default=0, col=3),
        F("other_deductions", "Fixed Deductions", "money", default=0, col=3),
        F("tds_percent", "TDS %", "number", default=0, col=3),
        F("pf_enabled", "PF applicable", "bool", default=True, col=3),
    ],
    columns=[("name", "Employee", None), ("code", "ID", None), ("department", "Department", None),
             ("designation", "Designation", None), ("phone", "Phone", None), ("join_date", "Joined", "date"),
             ("gross", "Gross / month", "money"), ("status", "Status", "badge")],
    search=["name", "code", "department", "designation", "email"], filters=["department", "status", "branch_id"],
    order=Employee.name, row_link=lambda o: url_for("hr.profile", eid=o.id), scoped=True,
    before_save=code_filler(Employee, "EMP", 3),
))


def _leave_before(o, d, new):
    if o.to_date < o.from_date:
        raise ValueError("'To date' cannot be before 'From date'.")
    o.days = (o.to_date - o.from_date).days + 1


def leave_decide(o, status):
    from .views.hr import apply_leave_decision
    apply_leave_decision(o, status)


register(Resource(
    "leaves", "Leave Requests", LeaveRequest, "hr", icon="bi-calendar2-x", singular="Leave Request",
    subtitle="Apply for and approve leave. Approved leave is marked in attendance automatically.",
    fields=[
        F("employee_id", "Employee", "fk", model=Employee, required=True, col=6),
        F("leave_type", "Leave Type", "select", choices=["Casual", "Sick", "Earned", "Unpaid"], default="Casual", col=6),
        F("from_date", "From", "date", required=True, default=date.today, col=4),
        F("to_date", "To", "date", required=True, default=date.today, col=4),
        F("reason", "Reason", col=12),
    ],
    columns=[("employee", "Employee", None), ("leave_type", "Type", None), ("from_date", "From", "date"),
             ("to_date", "To", "date"), ("days", "Days", "num"), ("reason", "Reason", None),
             ("status", "Status", "badge"), ("decided_by", "Decided By", None)],
    search=["reason"], filters=["status", "leave_type", "employee_id"],
    can_edit=lambda o: o.status == "Pending", can_delete=lambda o: o.status == "Pending",
    before_save=_leave_before, new_label="Apply Leave",
    actions=[Action("Approve", icon="bi-check-lg", cls="btn-outline-success", perm_action="approve",
                    run=lambda o: leave_decide(o, "Approved"), cond=lambda o: o.status == "Pending"),
             Action("Reject", icon="bi-x-lg", cls="btn-outline-danger", perm_action="approve",
                    run=lambda o: leave_decide(o, "Rejected"), cond=lambda o: o.status == "Pending")],
))

# ═════════════════════ Projects ═════════════════════
register(Resource(
    "projects", "Projects", Project, "projects", icon="bi-kanban", singular="Project",
    subtitle="Open a project for its task board, team and progress log.",
    fields=[
        F("code", "Project Code", placeholder="Auto-generated", col=3),
        F("name", "Project Name", required=True, col=6),
        F("status", "Status", "select", choices=["Planning", "Active", "On Hold", "Completed", "Cancelled"],
          default="Planning", col=3),
        F("customer_id", "Client", "fk", model=Customer, col=4),
        uf("manager_id", "Project Manager", col=4),
        F("priority", "Priority", "select", choices=PRIORITY, default="Medium", col=4),
        F("start_date", "Start Date", "date", default=date.today, col=4),
        F("deadline", "Deadline", "date", col=4), F("budget", "Budget", "money", default=0, col=4),
        F("description", "Description", "textarea", col=12),
    ],
    columns=[("name", "Project", None), ("code", "Code", None), ("customer", "Client", None),
             ("manager", "Manager", None), ("deadline", "Deadline", "date"), ("progress", "Progress", "pct"),
             ("priority", "Priority", "badge"), ("status", "Status", "badge")],
    search=["name", "code", "description"], filters=["status", "priority", "manager_id"],
    order=Project.id.desc(), row_link=lambda o: url_for("projects.detail", pid=o.id),
    before_save=code_filler(Project, "PRJ", 3),
))


def _task_before(o, d, new):
    if o.status == "Done":
        o.progress = 100
    elif o.status == "To Do" and not o.progress:
        o.progress = 0
    o.progress = max(0, min(100, int(o.progress or 0)))


register(Resource(
    "tasks", "Tasks", Task, "projects", icon="bi-check2-square", singular="Task",
    subtitle="All tasks across projects. Open a task to log progress and hours.",
    fields=[
        F("project_id", "Project", "fk", model=Project, required=True, col=6),
        F("title", "Task Title", required=True, col=6),
        F("description", "Description", "textarea", col=12),
        uf("assignee_id", "Assigned To", col=4),
        F("priority", "Priority", "select", choices=PRIORITY, default="Medium", col=4),
        F("status", "Status", "select", choices=["To Do", "In Progress", "Review", "Done"], default="To Do", col=4),
        F("due_date", "Deadline", "date", col=3), F("est_hours", "Estimated Hours", "number", default=0, col=3),
        F("spent_hours", "Hours Spent", "number", default=0, col=3),
        F("progress", "Progress %", "int", default=0, col=3),
    ],
    columns=[("title", "Task", None), ("project", "Project", None), ("assignee", "Assignee", None),
             ("due_date", "Deadline", "date"), ("progress", "Progress", "pct"), ("priority", "Priority", "badge"),
             ("status", "Status", "badge")],
    search=["title", "description"], filters=["status", "priority", "assignee_id", "project_id"],
    order=[Task.due_date.is_(None), Task.due_date], row_link=lambda o: url_for("projects.task", tid=o.id),
    before_save=_task_before,
))

# ═════════════════════ Operations ═════════════════════
CATS = ["General", "Production", "Logistics", "Quality", "Maintenance", "Customer Support", "Admin", "Finance", "IT"]


def _op_before(o, d, new):
    if new:
        o.user_id = cur().id
        o.branch_id = o.branch_id or active_branch_id() or cur().branch_id


register(Resource(
    "daily-ops", "Daily Operations", DailyOperation, "ops", icon="bi-journal-check", singular="Operation Log",
    subtitle="Log what happened today — shipments, maintenance, escalations, shift notes.",
    fields=[
        F("date", "Date", "date", required=True, default=date.today, col=4),
        F("title", "Activity", required=True, col=8),
        F("category", "Category", "select", choices=CATS, default="General", col=4),
        F("branch_id", "Branch", "fk", model=Branch, col=4),
        F("status", "Status", "select", choices=["Planned", "In Progress", "Completed", "Blocked"], default="Completed", col=2),
        F("hours", "Hours", "number", default=0, col=2),
        F("details", "Details", "textarea", col=12),
    ],
    columns=[("date", "Date", "date"), ("title", "Activity", None), ("category", "Category", None),
             ("branch", "Branch", None), ("hours", "Hrs", "num"), ("user", "Logged By", None),
             ("status", "Status", "badge")],
    search=["title", "details"], filters=["category", "status", "branch_id"],
    order=[DailyOperation.date.desc(), DailyOperation.id.desc()], scoped=True, before_save=_op_before,
    new_label="Log Activity",
))


def _wa_before(o, d, new):
    if new:
        o.assigned_by_id = cur().id


def _wa_set(status):
    def run(o):
        o.status = status
        audit("update", "ops", "WorkAllocation", o.id, f"{o.title} → {status}")
        flash(f"Work item marked {status}.", "success")
    return run


register(Resource(
    "work-allocation", "Work Allocation", WorkAllocation, "ops", icon="bi-person-workspace", singular="Work Item",
    subtitle="Assign work to team members and follow it to completion.",
    fields=[
        F("title", "Work Item", required=True, col=8),
        F("priority", "Priority", "select", choices=PRIORITY, default="Medium", col=4),
        uf(required=True, label="Assign To", col=4),
        F("date", "Assigned On", "date", default=date.today, col=4), F("due_date", "Due Date", "date", col=4),
        F("status", "Status", "select", choices=["Assigned", "In Progress", "Completed", "Cancelled"], default="Assigned", col=4),
        F("details", "Instructions", "textarea", col=12),
    ],
    columns=[("title", "Work Item", None), ("assigned_to", "Assigned To", None), ("assigned_by", "By", None),
             ("due_date", "Due", "date"), ("priority", "Priority", "badge"), ("status", "Status", "badge")],
    search=["title", "details"], filters=["status", "priority", "assigned_to_id"],
    order=[WorkAllocation.status, WorkAllocation.due_date], before_save=_wa_before, new_label="Allocate Work",
    actions=[Action("Start", icon="bi-play-fill", run=_wa_set("In Progress"), cond=lambda o: o.status == "Assigned"),
             Action("Complete", icon="bi-check-lg", cls="btn-outline-success", run=_wa_set("Completed"),
                    cond=lambda o: o.status in ("Assigned", "In Progress"))],
))

register(Resource(
    "processes", "Process Templates", Process, "ops", icon="bi-diagram-3", singular="Process",
    subtitle="Define a business process as an ordered list of stages, then run and track instances of it.",
    fields=[
        F("name", "Process Name", required=True, col=6),
        F("active", "Active", "bool", default=True, col=6),
        F("stages", "Stages (comma separated, in order)", required=True, col=12,
          placeholder="Request, Review, Approval, Execution, Closure"),
        F("description", "Description", col=12),
    ],
    columns=[("name", "Process", None), ("stages", "Stages", None), ("description", "Description", None),
             ("active", "Active", "bool")],
    search=["name"], order=Process.name,
    header_buttons=[("Process tracker", "ops.processes", "bi-signpost-split")],
    can_delete=lambda o: not ProcessRun.query.filter_by(process_id=o.id).first(),
))


def _apr_before(o, d, new):
    if new:
        o.requested_by_id = cur().id
        o.entity_type = "manual"
        o.status = "Pending"


register(Resource(
    "approval-requests", "Approval Requests", Approval, "ops", icon="bi-patch-check", singular="Approval Request",
    subtitle="Raise a manual approval request (expense, discount, exception…) for a role to decide.",
    fields=[
        F("title", "Request", required=True, col=8), F("amount", "Amount", "money", default=0, col=4),
        F("approver_role_id", "Approver Role", "fk", model=Role, required=True, col=6),
        F("note", "Justification", "textarea", col=12),
    ],
    columns=[("title", "Request", None), ("amount", "Amount", "money"), ("requested_by", "Requested By", None),
             ("approver_role", "Approver", None), ("requested_at", "Requested", "datetime"), ("status", "Status", "badge")],
    search=["title"], filters=["status"], order=Approval.id.desc(), before_save=_apr_before,
    can_edit=lambda o: o.status == "Pending", can_delete=lambda o: o.status == "Pending",
    header_buttons=[("Approval inbox", "ops.approvals", "bi-inbox")], new_label="Request Approval",
))

# ═════════════════════ Admin ═════════════════════


def _user_before(o, d, new):
    pw = d.get("password")
    if pw:
        o.set_password(pw)
    elif new:
        raise ValueError("Password is required for new users.")


def _user_validate(o, d, new):
    if d.get("password") and len(d["password"]) < 6:
        return "Password must be at least 6 characters."


register(Resource(
    "users", "User Accounts", User, "admin", icon="bi-people-fill", singular="User",
    subtitle="People who can sign in. Assign a role to control what they can see and do.",
    fields=[
        F("username", "Username", required=True, col=4), F("full_name", "Full Name", required=True, col=4),
        F("password", "Password", "password", required=True, col=4,
          help="Leave blank when editing to keep the current password"),
        F("email", "Email", "email", col=4), F("phone", "Phone", "tel", col=4),
        F("role_id", "Role", "fk", model=Role, required=True, col=4),
        F("branch_id", "Branch", "fk", model=Branch, col=4,
          help="Non-admin users are restricted to this branch's data"),
        F("active", "Active", "bool", default=True, col=4),
    ],
    columns=[("full_name", "Name", None), ("username", "Username", None), ("role", "Role", None),
             ("branch", "Branch", None), ("email", "Email", None), ("last_login", "Last Login", "datetime"),
             ("active", "Active", "bool")],
    search=["username", "full_name", "email"], filters=["role_id", "active"], order=User.full_name,
    before_save=_user_before, validate=_user_validate,
    can_delete=lambda o: not AuditLog.query.filter_by(user_id=o.id).first() and o.id != cur().id,
))

register(Resource(
    "branches", "Branches", Branch, "admin", icon="bi-diagram-2", singular="Branch",
    subtitle="Offices and locations. Documents, transactions and employees are tagged with a branch.",
    fields=[
        F("code", "Code", required=True, col=3), F("name", "Branch Name", required=True, col=6),
        F("active", "Active", "bool", default=True, col=3),
        F("address", "Address", col=12), F("city", "City", col=4),
        F("state", "State", "select", choices=STATES, col=4), F("phone", "Phone", "tel", col=4),
        F("email", "Email", "email", col=6), F("manager", "Branch Manager", col=6),
    ],
    columns=[("name", "Branch", None), ("code", "Code", None), ("city", "City", None), ("state", "State", None),
             ("manager", "Manager", None), ("phone", "Phone", None), ("active", "Active", "bool")],
    search=["name", "code", "city"], order=Branch.name,
))

APPROVAL_TYPES = [("order", "Sales Order"), ("invoice", "Sales Invoice"), ("sales-return", "Sales Return"),
                  ("purchase-order", "Purchase Order"), ("purchase-invoice", "Purchase Invoice"),
                  ("purchase-return", "Purchase Return")]

register(Resource(
    "approval-rules", "Approval Settings", ApprovalRule, "admin", icon="bi-shield-check", singular="Approval Rule",
    subtitle="Documents at or above the amount need approval from the chosen role before they can be confirmed/posted.",
    fields=[
        F("name", "Rule Name", required=True, col=6),
        F("entity_type", "Applies To", "select", choices=APPROVAL_TYPES, required=True, col=6),
        F("min_amount", "Minimum Amount (₹)", "money", required=True, default=0, col=4),
        F("approver_role_id", "Approver Role", "fk", model=Role, required=True, col=4),
        F("active", "Active", "bool", default=True, col=4),
    ],
    columns=[("name", "Rule", None), ("entity_type", "Applies To", None), ("min_amount", "From Amount", "money"),
             ("approver_role", "Approver", None), ("active", "Active", "bool")],
    search=["name"], order=ApprovalRule.id,
))


def RESOURCES_FIXUPS():
    """Late-bound row links that need blueprints registered."""
    from .crud import RESOURCES
    RESOURCES["products"].row_link = lambda o: url_for("inventory.product", pid=o.id)
