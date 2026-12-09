"""Shared helpers: settings, audit log, permissions, numbering, formatting, CSV."""
import csv
import io
from datetime import date, datetime, timedelta
from functools import wraps

from flask import g, session, request, abort, flash, redirect, url_for, Response
from markupsafe import Markup, escape
from sqlalchemy import func

from .extensions import db
from .models import Setting, AuditLog

DEFAULT_SETTINGS = {
    "company_name": "Your Company Pvt Ltd",
    "company_address": "12, Business Park, Andheri East",
    "company_city": "Mumbai",
    "company_state": "Maharashtra",
    "company_gstin": "27AABCU9603R1ZX",
    "company_phone": "+91 22 4000 1234",
    "company_email": "accounts@yourcompany.com",
    "currency_symbol": "₹",
    "invoice_terms": "Payment due within the due date. Goods once sold will not be taken back without prior approval.",
    "allow_negative_stock": "0",
    "pf_percent": "12",
    "prof_tax": "200",
    "leave_casual": "12",
    "leave_sick": "10",
    "leave_earned": "15",
    "default_credit_days": "30",
    "financial_year_start_month": "4",
}

STATES = ["Andhra Pradesh", "Assam", "Bihar", "Chhattisgarh", "Delhi", "Goa", "Gujarat", "Haryana",
          "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra",
          "Odisha", "Punjab", "Rajasthan", "Tamil Nadu", "Telangana", "Uttar Pradesh",
          "Uttarakhand", "West Bengal", "Other"]


# ───────── settings ─────────
def settings():
    if "settings" not in g:
        d = dict(DEFAULT_SETTINGS)
        for s in Setting.query.all():
            d[s.key] = s.value
        g.settings = d
    return g.settings


def S(key, default=None):
    return settings().get(key, default)


def Sf(key, default=0.0):
    try:
        return float(S(key, default))
    except (TypeError, ValueError):
        return float(default)


def save_setting(key, value):
    s = db.session.get(Setting, key)
    if s:
        s.value = value
    else:
        db.session.add(Setting(key=key, value=value))
    g.pop("settings", None)


# ───────── auth & permissions ─────────
def cur():
    return getattr(g, "user", None)


def can(module, action="view"):
    u = cur()
    return bool(u and u.can(module, action))


def perm(module, action="view"):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if not can(module, action):
                abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


def audit(action, module="", entity="", entity_id=None, detail=""):
    u = cur()
    try:
        ip = request.remote_addr
    except RuntimeError:
        ip = None
    db.session.add(AuditLog(user_id=u.id if u else None, username=u.username if u else "system",
                            action=action, module=module, entity=entity, entity_id=entity_id,
                            detail=(detail or "")[:500], ip=ip))


# ───────── branch scope ─────────
def active_branch_id():
    u = cur()
    if not u:
        return None
    if not u.is_admin and u.branch_id:
        return u.branch_id
    b = session.get("branch")
    return int(b) if b and str(b).isdigit() else None


def scope(query, model):
    b = active_branch_id()
    if b and hasattr(model, "branch_id"):
        query = query.filter((model.branch_id == b) | (model.branch_id.is_(None)))
    return query


# ───────── numbering ─────────
def next_number(model, field, prefix, width=4, with_year=False):
    col = getattr(model, field)
    pre = f"{prefix}-{date.today().year}-" if with_year else f"{prefix}-"
    n = db.session.query(func.count(model.id)).filter(col.like(pre + "%")).scalar() + 1
    while True:
        num = f"{pre}{n:0{width}d}"
        if not db.session.query(model.id).filter(col == num).first():
            return num
        n += 1


# ───────── formatting ─────────
BADGES = {
    "success": ["Active", "Paid", "Done", "Completed", "Approved", "Won", "Present", "Accepted", "Delivered",
                "Received", "Posted", "Low", "Running", "Closed", "Income", "Inbound", "Good"],
    "warning": ["Pending", "Partial", "In Progress", "Review", "Medium", "On Hold", "Qualified", "Draft",
                "Half Day", "Generated", "Assigned", "Proposal", "Leave", "Planning"],
    "danger": ["Rejected", "Cancelled", "Lost", "Overdue", "Absent", "High", "Inactive", "Urgent", "Expense",
               "Critical", "Terminated"],
    "info": ["Sent", "Confirmed", "Ordered", "New", "Contacted", "Issued", "To Do", "Invoiced", "Converted",
             "Outbound", "Prospect", "Holiday", "Negotiation", "Normal"],
}
_BADGE_MAP = {w: c for c, ws in BADGES.items() for w in ws}


def badge(text):
    if text in (None, ""):
        return Markup('<span class="text-muted">—</span>')
    c = _BADGE_MAP.get(str(text), "secondary")
    return Markup(f'<span class="badge badge-soft bg-{c}-subtle text-{c}-emphasis">{escape(text)}</span>')


def money(v, sym=True):
    try:
        v = float(v or 0)
    except (TypeError, ValueError):
        return v
    neg = v < 0
    s = f"{abs(v):,.2f}"
    # Indian digit grouping
    whole, frac = s.split(".")
    whole = whole.replace(",", "")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts) + "," + tail
    out = f"{whole}.{frac}"
    out = ("-" if neg else "") + ((S("currency_symbol", "₹") + out) if sym else out)
    return out


def fmt_date(d, f="%d %b %Y"):
    if not d:
        return "—"
    return d.strftime(f)


def fmt_num(v, nd=2):
    if v is None:
        return "—"
    v = float(v)
    return f"{v:,.{nd}f}".rstrip("0").rstrip(".") if nd else f"{v:,.0f}"


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
         "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two(n):
    return _ONES[n] if n < 20 else (_TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else ""))


def _three(n):
    s = ""
    if n >= 100:
        s = _ONES[n // 100] + " Hundred"
        n %= 100
        if n:
            s += " "
    return s + (_two(n) if n else "")


def amount_in_words(v):
    v = round(float(v or 0), 2)
    rupees, paise = int(v), int(round((v - int(v)) * 100))
    if rupees == 0 and paise == 0:
        return "Zero Rupees Only"
    parts = []
    for div, name in ((10000000, "Crore"), (100000, "Lakh"), (1000, "Thousand")):
        if rupees >= div:
            parts.append(_three(rupees // div) + " " + name)
            rupees %= div
    if rupees:
        parts.append(_three(rupees))
    words = " ".join(parts) or "Zero"
    out = words + " Rupees"
    if paise:
        out += " and " + _two(paise) + " Paise"
    return out + " Only"


def resolve(obj, path):
    """Resolve dotted attribute path, calling callables; returns None on missing."""
    cur_ = obj
    for part in path.split("."):
        if cur_ is None:
            return None
        cur_ = getattr(cur_, part, None)
        if callable(cur_) and not isinstance(cur_, type):
            try:
                cur_ = cur_()
            except TypeError:
                pass
    return cur_


def render_value(val, fmt=None):
    if fmt == "badge":
        return badge(val)
    if fmt == "money":
        return Markup(f'<span class="text-nowrap">{escape(money(val))}</span>') if val is not None else "—"
    if fmt == "date":
        return fmt_date(val)
    if fmt == "datetime":
        return fmt_date(val, "%d %b %Y %H:%M")
    if fmt == "num":
        return fmt_num(val)
    if fmt == "pct":
        return f"{fmt_num(val)}%" if val is not None else "—"
    if fmt == "bool":
        return Markup('<i class="bi bi-check-circle-fill text-success"></i>') if val else \
            Markup('<i class="bi bi-dash-circle text-muted"></i>')
    if val in (None, ""):
        return Markup('<span class="text-muted">—</span>')
    return val


# ───────── pagination / dates / csv ─────────
class Page:
    def __init__(self, items, page, per, total):
        self.items, self.page, self.per, self.total = items, page, per, total
        self.pages = max(1, (total + per - 1) // per)

    def window(self):
        lo, hi = max(1, self.page - 2), min(self.pages, self.page + 2)
        return range(lo, hi + 1)


def paginate(query, per=25):
    page = max(1, request.args.get("page", 1, type=int))
    total = query.order_by(None).count()
    items = query.limit(per).offset((page - 1) * per).all()
    return Page(items, page, per, total)


def parse_date(s, default=None):
    if not s:
        return default
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        return default


def date_range(default="month"):
    """Return (from, to) from request args, with sensible defaults."""
    today = date.today()
    if default == "month":
        d0 = today.replace(day=1)
    elif default == "year":
        m = int(Sf("financial_year_start_month", 4))
        d0 = date(today.year if today.month >= m else today.year - 1, m, 1)
    elif default == "6m":
        d0 = (today.replace(day=1) - timedelta(days=150)).replace(day=1)
    else:
        d0 = today - timedelta(days=30)
    return parse_date(request.args.get("from"), d0), parse_date(request.args.get("to"), today)


def csv_response(filename, headers, rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for r in rows:
        w.writerow(["" if v is None else v for v in r])
    return Response("﻿" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


def month_labels(n=6):
    """Last n month keys (YYYY-MM) oldest→newest and display labels."""
    today = date.today().replace(day=1)
    keys = []
    y, m = today.year, today.month
    for _ in range(n):
        keys.append(f"{y}-{m:02d}")
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    keys.reverse()
    labels = [datetime.strptime(k, "%Y-%m").strftime("%b %y") for k in keys]
    return keys, labels


def flash_err(msg):
    flash(msg, "danger")


def same(a, b):
    """Loose equality for form <select> comparisons (18 == 18.0 == '18')."""
    if a is None or b is None:
        return a is None and b is None
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return str(a) == str(b)
