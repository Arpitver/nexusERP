from datetime import date, datetime, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort

from ..extensions import db
from ..models import (DailyOperation, WorkAllocation, Process, ProcessRun, ProcessLog, Approval, AuditLog, User,
                      Document)
from ..utils import perm, can, cur, audit, paginate, parse_date, csv_response

bp = Blueprint("ops", __name__, url_prefix="/ops")


@bp.route("/overview")
@perm("ops")
def overview():
    today = date.today()
    return render_template("ops/overview.html",
                           todays=DailyOperation.query.filter_by(date=today).order_by(DailyOperation.id.desc()).all(),
                           work=WorkAllocation.query.filter(WorkAllocation.status.in_(["Assigned", "In Progress"])).order_by(WorkAllocation.due_date).limit(8).all(),
                           runs=ProcessRun.query.filter_by(status="Running").order_by(ProcessRun.started_at.desc()).limit(6).all(),
                           pending=_pending_for_me().limit(6).all(),
                           activity=AuditLog.query.order_by(AuditLog.id.desc()).limit(10).all(),
                           stats=dict(ops=DailyOperation.query.filter_by(date=today).count(),
                                      open_work=WorkAllocation.query.filter(WorkAllocation.status.in_(["Assigned", "In Progress"])).count(),
                                      overdue=sum(1 for w in WorkAllocation.query.filter(WorkAllocation.status.in_(["Assigned", "In Progress"])) if w.overdue),
                                      running=ProcessRun.query.filter_by(status="Running").count()))


# ───────── Process tracking ─────────
@bp.route("/processes")
@perm("ops")
def processes():
    status = request.args.get("status", "Running")
    q = ProcessRun.query
    if status != "all":
        q = q.filter_by(status=status)
    return render_template("ops/processes.html", runs=q.order_by(ProcessRun.id.desc()).all(), status=status,
                           procs=Process.query.filter_by(active=True).all(), users=User.query.filter_by(active=True).all())


@bp.route("/processes/start", methods=["POST"])
@perm("ops", "create")
def process_start():
    p = db.session.get(Process, int(request.form.get("process_id") or 0))
    if not p or not request.form.get("title"):
        flash("Choose a process and give the run a title.", "danger")
        return redirect(url_for("ops.processes"))
    r = ProcessRun(process_id=p.id, title=request.form["title"], reference=request.form.get("reference"),
                   owner_id=int(request.form["owner_id"]) if request.form.get("owner_id") else cur().id)
    db.session.add(r)
    db.session.flush()
    db.session.add(ProcessLog(run_id=r.id, stage=r.stage, note="Process started", user_id=cur().id))
    audit("create", "ops", "ProcessRun", r.id, f"{p.name}: {r.title}")
    db.session.commit()
    flash(f"'{r.title}' started at stage “{r.stage}”.", "success")
    return redirect(url_for("ops.process_run", rid=r.id))


@bp.route("/process-run/<int:rid>")
@perm("ops")
def process_run(rid):
    r = db.session.get(ProcessRun, rid) or abort(404)
    return render_template("ops/process_run.html", r=r)


@bp.route("/process-run/<int:rid>/<action>", methods=["POST"])
@perm("ops", "edit")
def process_action(rid, action):
    r = db.session.get(ProcessRun, rid) or abort(404)
    note = request.form.get("note") or ""
    stages = r.process.stage_list
    if r.status != "Running":
        flash("This run is already closed.", "warning")
    elif action == "advance":
        done_stage = r.stage
        if r.stage_index >= len(stages) - 1:
            r.status, r.completed_at = "Completed", datetime.now()
            db.session.add(ProcessLog(run_id=rid, stage=done_stage, note=note or "Final stage completed — process closed", user_id=cur().id))
            flash("Process completed.", "success")
        else:
            r.stage_index += 1
            db.session.add(ProcessLog(run_id=rid, stage=done_stage, note=note or f"Moved on to “{r.stage}”", user_id=cur().id))
            flash(f"Moved to “{r.stage}”.", "success")
    elif action == "back" and r.stage_index > 0:
        r.stage_index -= 1
        db.session.add(ProcessLog(run_id=rid, stage=r.stage, note=note or "Sent back to previous stage", user_id=cur().id))
    elif action == "cancel":
        r.status = "Cancelled"
        db.session.add(ProcessLog(run_id=rid, stage=r.stage, note=note or "Cancelled", user_id=cur().id))
    audit("update", "ops", "ProcessRun", rid, f"{r.title}: {action}")
    db.session.commit()
    return redirect(request.referrer or url_for("ops.process_run", rid=rid))


# ───────── Approvals ─────────
def _pending_for_me():
    q = Approval.query.filter_by(status="Pending")
    u = cur()
    if not u.is_admin:
        q = q.filter(Approval.approver_role_id == u.role_id)
    return q.order_by(Approval.requested_at)


@bp.route("/approvals")
@perm("ops")
def approvals():
    tab = request.args.get("tab", "inbox")
    if tab == "inbox":
        q = _pending_for_me()
    elif tab == "mine":
        q = Approval.query.filter_by(requested_by_id=cur().id).order_by(Approval.id.desc())
    else:
        q = Approval.query.order_by(Approval.id.desc())
    counts = dict(inbox=_pending_for_me().count(), mine=Approval.query.filter_by(requested_by_id=cur().id).count(),
                  all=Approval.query.count())
    return render_template("ops/approvals.html", rows=q.limit(100).all(), tab=tab, counts=counts)


@bp.route("/approvals/<int:aid>/decide", methods=["POST"])
@perm("ops", "approve")
def approval_decide(aid):
    a = db.session.get(Approval, aid) or abort(404)
    u = cur()
    if a.status != "Pending":
        flash("Already decided.", "warning")
    elif not (u.is_admin or u.role_id == a.approver_role_id):
        flash("This request is assigned to another approver role.", "danger")
    else:
        decision = "Approved" if request.form.get("decision") == "approve" else "Rejected"
        a.status, a.decided_by_id, a.decided_at, a.remarks = decision, u.id, datetime.now(), request.form.get("remarks")
        if a.entity_type and a.entity_type != "manual":
            doc = db.session.get(Document, a.entity_id)
            if doc:
                doc.approval_status = decision
        audit("approve" if decision == "Approved" else "reject", "ops", "Approval", aid, a.title)
        db.session.commit()
        flash(f"Request {decision.lower()}.", "success" if decision == "Approved" else "warning")
    return redirect(request.referrer or url_for("ops.approvals"))


# ───────── Activity records ─────────
@bp.route("/activity")
@perm("ops")
def activity():
    q = AuditLog.query.filter(AuditLog.action != "login")
    u, mod = request.args.get("user", type=int), request.args.get("module")
    if u:
        q = q.filter(AuditLog.user_id == u)
    if mod:
        q = q.filter(AuditLog.module == mod)
    d0, d1 = parse_date(request.args.get("from")), parse_date(request.args.get("to"))
    if d0:
        q = q.filter(AuditLog.ts >= datetime.combine(d0, datetime.min.time()))
    if d1:
        q = q.filter(AuditLog.ts <= datetime.combine(d1, datetime.max.time()))
    mods = [m[0] for m in db.session.query(AuditLog.module).distinct() if m[0]]
    return render_template("ops/activity.html", page=paginate(q.order_by(AuditLog.id.desc()), 30), users=User.query.all(),
                           mods=mods, args={k: v for k, v in request.args.items() if k != "page"})
