import calendar
from datetime import date, datetime, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort

from ..extensions import db
from ..models import Employee, Attendance, LeaveRequest, Payroll, Account
from .. import services as sv
from ..utils import perm, can, cur, audit, parse_date, Sf, S, csv_response, money, scope

bp = Blueprint("hr", __name__, url_prefix="/hr")

ATT_STATUS = ["Present", "Absent", "Half Day", "Leave", "Holiday"]
PAID_WEIGHT = {"Present": 1, "Half Day": 0.5, "Leave": 1, "Holiday": 1}


def _month_arg():
    m = request.args.get("month") or date.today().strftime("%Y-%m")
    try:
        datetime.strptime(m, "%Y-%m")
    except ValueError:
        m = date.today().strftime("%Y-%m")
    return m


def _month_days(m):
    y, mo = map(int, m.split("-"))
    return [date(y, mo, d) for d in range(1, calendar.monthrange(y, mo)[1] + 1)]


def apply_leave_decision(lr, status):
    if lr.status != "Pending":
        flash("This request has already been decided.", "warning")
        return
    lr.status, lr.decided_by_id, lr.decided_at = status, cur().id, datetime.now()
    if status == "Approved":
        d = lr.from_date
        while d <= lr.to_date:
            a = Attendance.query.filter_by(employee_id=lr.employee_id, date=d).first() or \
                Attendance(employee_id=lr.employee_id, date=d)
            unpaid = lr.leave_type == "Unpaid"
            a.status = "Absent" if unpaid else "Leave"
            a.note = f"{lr.leave_type} leave"
            db.session.add(a)
            d += timedelta(days=1)
    audit("approve" if status == "Approved" else "reject", "hr", "LeaveRequest", lr.id,
          f"{lr.employee.name}: {lr.from_date} → {lr.to_date}")
    flash(f"Leave {status.lower()} for {lr.employee.name}.", "success")


@bp.route("/employee/<int:eid>")
@perm("hr")
def profile(eid):
    e = db.session.get(Employee, eid) or abort(404)
    m = date.today().strftime("%Y-%m")
    att = Attendance.query.filter(Attendance.employee_id == eid, Attendance.date >= _month_days(m)[0]).all()
    counts = {s: sum(1 for a in att if a.status == s) for s in ATT_STATUS}
    leaves = LeaveRequest.query.filter_by(employee_id=eid).order_by(LeaveRequest.from_date.desc()).all()
    pays = Payroll.query.filter_by(employee_id=eid).order_by(Payroll.month.desc()).all()
    return render_template("hr/profile.html", e=e, counts=counts, leaves=leaves, pays=pays, bal=_leave_balance(e),
                           month=m)


@bp.route("/attendance", methods=["GET", "POST"])
@perm("hr")
def attendance():
    day = parse_date(request.values.get("date"), date.today())
    emps = scope(Employee.query.filter_by(status="Active"), Employee).order_by(Employee.name).all()
    if request.method == "POST":
        if not can("hr", "edit"):
            abort(403)
        n = 0
        for e in emps:
            st = request.form.get(f"status_{e.id}")
            if not st:
                continue
            a = Attendance.query.filter_by(employee_id=e.id, date=day) .first() or Attendance(employee_id=e.id, date=day)
            a.status = st
            a.check_in = request.form.get(f"in_{e.id}") or None
            a.check_out = request.form.get(f"out_{e.id}") or None
            db.session.add(a)
            n += 1
        audit("update", "hr", "Attendance", None, f"{day}: {n} records")
        db.session.commit()
        flash(f"Attendance saved for {day:%d %b %Y} ({n} employees).", "success")
        return redirect(url_for("hr.attendance", date=day.isoformat()))
    recs = {a.employee_id: a for a in Attendance.query.filter_by(date=day)}
    summary = {s: sum(1 for a in recs.values() if a.status == s) for s in ATT_STATUS}
    return render_template("hr/attendance.html", day=day, emps=emps, recs=recs, statuses=ATT_STATUS, summary=summary,
                           prev=day - timedelta(days=1), nxt=day + timedelta(days=1))


@bp.route("/attendance/monthly")
@perm("hr")
def attendance_monthly():
    m = _month_arg()
    days = _month_days(m)
    emps = scope(Employee.query.filter(Employee.status == "Active"), Employee).order_by(Employee.name).all()
    recs = {(a.employee_id, a.date): a.status for a in Attendance.query.filter(Attendance.date >= days[0], Attendance.date <= days[-1])}
    rows = []
    for e in emps:
        marks = [recs.get((e.id, d)) for d in days]
        paid = sum(PAID_WEIGHT.get(s, 0) for s in marks if s)
        rows.append(dict(e=e, marks=marks, present=marks.count("Present"), absent=marks.count("Absent"),
                         half=marks.count("Half Day"), leave=marks.count("Leave"), paid=paid))
    if request.args.get("export"):
        return csv_response(f"attendance_{m}.csv", ["Employee", "Present", "Absent", "Half Day", "Leave"],
                            [(r["e"].name, r["present"], r["absent"], r["half"], r["leave"]) for r in rows])
    return render_template("hr/attendance_monthly.html", month=m, days=days, rows=rows)


@bp.route("/punch", methods=["POST"])
def punch():
    e = Employee.query.filter_by(user_id=cur().id).first()
    if not e:
        flash("Your login is not linked to an employee profile (ask HR to link it).", "warning")
        return redirect(request.referrer or url_for("main.dashboard"))
    today = date.today()
    a = Attendance.query.filter_by(employee_id=e.id, date=today).first()
    t = datetime.now().strftime("%H:%M")
    if not a:
        db.session.add(Attendance(employee_id=e.id, date=today, status="Present", check_in=t))
        flash(f"Punched in at {t}. Have a great day!", "success")
    elif not a.check_out:
        a.check_out = t
        flash(f"Punched out at {t}. See you tomorrow!", "success")
    else:
        flash("You have already punched in and out today.", "info")
    db.session.commit()
    return redirect(request.referrer or url_for("main.dashboard"))


def _leave_balance(e):
    year = date.today().year
    allot = {"Casual": Sf("leave_casual", 12), "Sick": Sf("leave_sick", 10), "Earned": Sf("leave_earned", 15)}
    used = {k: 0.0 for k in allot}
    for l in LeaveRequest.query.filter(LeaveRequest.employee_id == e.id, LeaveRequest.status == "Approved"):
        if l.from_date.year == year and l.leave_type in used:
            used[l.leave_type] += l.days
    return {k: (allot[k], used[k], allot[k] - used[k]) for k in allot}


@bp.route("/leave-balance")
@perm("hr")
def leave_balance():
    emps = scope(Employee.query.filter_by(status="Active"), Employee).order_by(Employee.name).all()
    return render_template("hr/leave_balance.html", rows=[(e, _leave_balance(e)) for e in emps], year=date.today().year)


# ───────────────────────── Payroll ─────────────────────────
def compute_payroll(emp, month, existing=None):
    days = _month_days(month)
    working = [d for d in days if d.weekday() != 6]  # Sunday is the weekly off
    recs = {a.date: a.status for a in Attendance.query.filter(Attendance.employee_id == emp.id,
                                                             Attendance.date >= days[0], Attendance.date <= days[-1])}
    jd = emp.join_date or days[0]
    eligible = [d for d in working if d >= jd]
    if not recs:
        paid = float(len(eligible))
    else:
        paid = sum(PAID_WEIGHT.get(recs.get(d), 0) for d in eligible)
    wd = float(len(working)) or 1.0
    ratio = min(paid / wd, 1.0)
    p = existing or Payroll(employee_id=emp.id, month=month)
    p.working_days, p.paid_days, p.lop_days = wd, paid, max(wd - paid, 0)
    p.basic, p.hra, p.allowances = (round((emp.basic or 0) * ratio, 2), round((emp.hra or 0) * ratio, 2),
                                    round((emp.allowances or 0) * ratio, 2))
    p.bonus = p.bonus or 0
    p.other_deductions = emp.other_deductions or 0
    _totals(p, emp)
    return p


def _totals(p, emp):
    p.gross = round(p.basic + p.hra + p.allowances + (p.bonus or 0), 2)
    p.pf = round(p.basic * Sf("pf_percent", 12) / 100, 2) if emp.pf_enabled else 0
    p.prof_tax = Sf("prof_tax", 200) if p.gross >= 15000 else 0
    p.tds = round(p.gross * (emp.tds_percent or 0) / 100, 2)
    p.total_deductions = round(p.pf + p.prof_tax + p.tds + (p.other_deductions or 0), 2)
    p.net = round(max(p.gross - p.total_deductions, 0), 2)


@bp.route("/payroll")
@perm("hr")
def payroll():
    m = _month_arg()
    rows = Payroll.query.filter_by(month=m).join(Employee).order_by(Employee.name).all()
    pending_emps = Employee.query.filter(Employee.status == "Active").count() - len(rows)
    return render_template("hr/payroll.html", month=m, rows=rows, pending_emps=pending_emps,
                           gross=sum(r.gross for r in rows), net=sum(r.net for r in rows),
                           ded=sum(r.total_deductions for r in rows),
                           paid_n=sum(1 for r in rows if r.status == "Paid"),
                           accounts=Account.query.filter_by(active=True).all())


@bp.route("/payroll/generate", methods=["POST"])
@perm("hr", "create")
def payroll_generate():
    m = request.form.get("month")
    n = 0
    for e in Employee.query.filter_by(status="Active"):
        ex = Payroll.query.filter_by(employee_id=e.id, month=m).first()
        if ex and ex.status == "Paid":
            continue
        p = compute_payroll(e, m, ex)
        p.status = "Generated"
        db.session.add(p)
        n += 1
    audit("generate", "hr", "Payroll", None, f"{m}: {n} payslips")
    db.session.commit()
    flash(f"Payroll generated / recalculated for {n} employees ({m}).", "success")
    return redirect(url_for("hr.payroll", month=m))


@bp.route("/payroll/<int:pid>/adjust", methods=["POST"])
@perm("hr", "edit")
def payroll_adjust(pid):
    p = db.session.get(Payroll, pid) or abort(404)
    if p.status == "Paid":
        flash("Paid payslips cannot be changed.", "warning")
    else:
        p.bonus = float(request.form.get("bonus") or 0)
        p.other_deductions = float(request.form.get("other_deductions") or 0)
        _totals(p, p.employee)
        audit("update", "hr", "Payroll", pid, f"{p.employee.name} {p.month} adjusted")
        db.session.commit()
        flash("Payslip adjusted.", "success")
    return redirect(url_for("hr.payroll", month=p.month))


def _pay(p, account_id):
    sv.add_txn("Expense", "Salaries", p.net, account_id, p.employee.name,
               f"Salary {p.month} – {p.employee.code}", "payroll", p.id)
    p.status, p.paid_date, p.account_id = "Paid", date.today(), account_id


@bp.route("/payroll/pay", methods=["POST"])
@perm("hr", "edit")
def payroll_pay():
    account_id = request.form.get("account_id", type=int)
    if not account_id:
        flash("Select the account to pay salaries from.", "danger")
        return redirect(request.referrer or url_for("hr.payroll"))
    ids = request.form.getlist("ids") or []
    month = request.form.get("month")
    q = Payroll.query.filter(Payroll.status != "Paid")
    q = q.filter(Payroll.id.in_([int(i) for i in ids])) if ids else q.filter_by(month=month)
    n, total = 0, 0.0
    for p in q.all():
        _pay(p, account_id)
        n += 1
        total += p.net
    audit("pay", "hr", "Payroll", None, f"{month}: {n} paid {money(total)}")
    db.session.commit()
    flash(f"{n} salaries paid — {money(total)} debited.", "success" if n else "warning")
    return redirect(url_for("hr.payroll", month=month))


@bp.route("/payroll/<int:pid>/delete", methods=["POST"])
@perm("hr", "delete")
def payroll_delete(pid):
    p = db.session.get(Payroll, pid) or abort(404)
    if p.status == "Paid":
        flash("Paid payslips cannot be deleted.", "warning")
    else:
        db.session.delete(p)
        db.session.commit()
        flash("Payslip removed.", "success")
    return redirect(request.referrer or url_for("hr.payroll"))


@bp.route("/payslip/<int:pid>")
@perm("hr")
def payslip(pid):
    p = db.session.get(Payroll, pid) or abort(404)
    co = {k: S(k) for k in ("company_name", "company_address", "company_city", "company_phone")}
    return render_template("hr/payslip.html", p=p, co=co)


@bp.route("/salary-records")
@perm("hr")
def salary_records():
    q = Payroll.query.join(Employee)
    eid, year = request.args.get("employee", type=int), request.args.get("year") or str(date.today().year)
    if eid:
        q = q.filter(Payroll.employee_id == eid)
    if year != "all":
        q = q.filter(Payroll.month.like(f"{year}-%"))
    rows = q.order_by(Payroll.month.desc(), Employee.name).all()
    if request.args.get("export"):
        return csv_response("salary_records.csv", ["Month", "Employee", "Gross", "Deductions", "Net", "Status", "Paid on"],
                            [(r.month, r.employee.name, r.gross, r.total_deductions, r.net, r.status, r.paid_date) for r in rows])
    years = sorted({r[0][:4] for r in db.session.query(Payroll.month).distinct()} | {str(date.today().year)}, reverse=True)
    return render_template("hr/salary_records.html", rows=rows, emps=Employee.query.order_by(Employee.name).all(),
                           eid=eid, year=year, years=years, structure=Employee.query.filter_by(status="Active").order_by(Employee.name).all())
