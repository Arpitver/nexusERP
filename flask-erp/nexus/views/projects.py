from datetime import date, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort

from ..extensions import db
from ..models import Project, Task, TaskUpdate, ProjectMember, User
from ..utils import perm, can, cur, audit, parse_date

bp = Blueprint("projects", __name__, url_prefix="/projects")
STATUSES = ["To Do", "In Progress", "Review", "Done"]


def _sync_project(p):
    if p.tasks and all(t.status == "Done" for t in p.tasks) and p.status in ("Planning", "Active"):
        p.status = "Completed"
    elif p.status == "Planning" and any(t.status != "To Do" for t in p.tasks):
        p.status = "Active"
    elif p.status == "Completed" and any(t.status != "Done" for t in p.tasks):
        p.status = "Active"


@bp.route("/project/<int:pid>")
@perm("projects")
def detail(pid):
    p = db.session.get(Project, pid) or abort(404)
    cols = {s: [t for t in p.tasks if t.status == s] for s in STATUSES}
    member_ids = {m.user_id for m in p.members}
    updates = TaskUpdate.query.join(Task).filter(Task.project_id == pid).order_by(TaskUpdate.id.desc()).limit(15).all()
    hours = sum(t.spent_hours or 0 for t in p.tasks)
    est = sum(t.est_hours or 0 for t in p.tasks)
    return render_template("projects/detail.html", p=p, cols=cols, statuses=STATUSES, updates=updates, hours=hours,
                           est=est, candidates=User.query.filter(User.active == True, ~User.id.in_(member_ids or [-1])).all(),
                           today=date.today())


@bp.route("/project/<int:pid>/member", methods=["POST"])
@perm("projects", "edit")
def member(pid):
    p = db.session.get(Project, pid) or abort(404)
    if request.form.get("remove"):
        ProjectMember.query.filter_by(project_id=pid, user_id=int(request.form["remove"])).delete()
        flash("Member removed from the team.", "success")
    elif request.form.get("user_id"):
        db.session.add(ProjectMember(project_id=pid, user_id=int(request.form["user_id"]), role=request.form.get("role") or "Member"))
        flash("Team member added.", "success")
    audit("update", "projects", "Team", pid, p.name)
    db.session.commit()
    return redirect(url_for("projects.detail", pid=pid) + "#team")


@bp.route("/project/<int:pid>/quick-task", methods=["POST"])
@perm("projects", "create")
def quick_task(pid):
    p = db.session.get(Project, pid) or abort(404)
    if request.form.get("title"):
        t = Task(project_id=pid, title=request.form["title"], assignee_id=int(request.form["assignee_id"]) if request.form.get("assignee_id") else None,
                 due_date=parse_date(request.form.get("due_date")), priority=request.form.get("priority") or "Medium")
        db.session.add(t)
        audit("create", "projects", "Task", None, t.title)
        db.session.commit()
        flash("Task added to the board.", "success")
    return redirect(url_for("projects.detail", pid=pid))


@bp.route("/task/<int:tid>", methods=["GET", "POST"])
@perm("projects")
def task(tid):
    t = db.session.get(Task, tid) or abort(404)
    if request.method == "POST":
        if not can("projects", "edit"):
            abort(403)
        f = request.form
        old = t.status
        t.status = f.get("status") or t.status
        t.progress = 100 if t.status == "Done" else max(0, min(100, int(f.get("progress") or t.progress or 0)))
        hrs = float(f.get("hours") or 0)
        t.spent_hours = (t.spent_hours or 0) + hrs
        db.session.add(TaskUpdate(task_id=tid, user_id=cur().id, note=f.get("note"), progress=t.progress, hours=hrs, status=t.status))
        _sync_project(t.project)
        audit("update", "projects", "Task", tid, f"{t.title}: {old} → {t.status}, {t.progress}%")
        db.session.commit()
        flash("Progress update logged.", "success")
        return redirect(url_for("projects.task", tid=tid))
    return render_template("projects/task.html", t=t, statuses=STATUSES)


@bp.route("/task/<int:tid>/move", methods=["POST"])
@perm("projects", "edit")
def task_move(tid):
    t = db.session.get(Task, tid) or abort(404)
    new = request.form.get("status")
    if new in STATUSES:
        t.status = new
        t.progress = 100 if new == "Done" else (t.progress if t.progress not in (100,) else 80)
        if new == "To Do":
            t.progress = 0
        db.session.add(TaskUpdate(task_id=tid, user_id=cur().id, note=f"Moved to {new}", progress=t.progress, status=new))
        _sync_project(t.project)
        audit("update", "projects", "Task", tid, f"{t.title} → {new}")
        db.session.commit()
    return redirect(request.referrer or url_for("projects.detail", pid=t.project_id))


@bp.route("/my-tasks")
@perm("projects")
def my_tasks():
    show = request.args.get("show", "open")
    q = Task.query.filter_by(assignee_id=cur().id)
    if show == "open":
        q = q.filter(Task.status != "Done")
    tasks = q.order_by(Task.due_date.is_(None), Task.due_date).all()
    return render_template("projects/my_tasks.html", tasks=tasks, show=show, today=date.today())


@bp.route("/team")
@perm("projects")
def team():
    rows = []
    for u in User.query.filter_by(active=True).order_by(User.full_name):
        ts = Task.query.filter_by(assignee_id=u.id).all()
        open_ = [t for t in ts if t.status != "Done"]
        rows.append(dict(u=u, total=len(ts), open=len(open_), done=len(ts) - len(open_),
                         overdue=sum(1 for t in open_ if t.overdue), hours=sum(t.spent_hours or 0 for t in ts),
                         projects=len({m.project_id for m in ProjectMember.query.filter_by(user_id=u.id)} | {t.project_id for t in ts})))
    return render_template("projects/team.html", rows=rows)


@bp.route("/deadlines")
@perm("projects")
def deadlines():
    today = date.today()
    tasks = Task.query.filter(Task.status != "Done", Task.due_date.isnot(None)).order_by(Task.due_date).all()
    groups = {"Overdue": [t for t in tasks if t.due_date < today],
              "Today": [t for t in tasks if t.due_date == today],
              "This week": [t for t in tasks if today < t.due_date <= today + timedelta(days=7)],
              "Later": [t for t in tasks if t.due_date > today + timedelta(days=7)]}
    projects = Project.query.filter(Project.status.notin_(["Completed", "Cancelled"]), Project.deadline.isnot(None)).order_by(Project.deadline).all()
    return render_template("projects/deadlines.html", groups=groups, projects=projects, today=today)
