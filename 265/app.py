import os
import sqlite3
from pathlib import Path

from flask import Flask, abort, current_app, flash, g, redirect, render_template, request, url_for


PROJECT_STATUSES = ("Planned", "Active", "On hold", "Completed")
TASK_STATUSES = ("To do", "In progress", "Done")
TASK_PRIORITIES = ("Low", "Medium", "High")


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-key-change-me"),
        DATABASE=os.path.join(app.instance_path, "project_manager.db"),
    )
    if test_config:
        app.config.update(test_config)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    init_db(app)

    @app.teardown_appcontext
    def close_db(_error=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.route("/")
    def dashboard():
        db = get_db()
        stats = {
            "projects": db.execute("SELECT COUNT(*) FROM projects").fetchone()[0],
            "active_projects": db.execute(
                "SELECT COUNT(*) FROM projects WHERE status = 'Active'"
            ).fetchone()[0],
            "open_tasks": db.execute(
                "SELECT COUNT(*) FROM tasks WHERE status != 'Done'"
            ).fetchone()[0],
            "completed_tasks": db.execute(
                "SELECT COUNT(*) FROM tasks WHERE status = 'Done'"
            ).fetchone()[0],
        }
        tasks = db.execute(
            """SELECT tasks.*, projects.name AS project_name
               FROM tasks JOIN projects ON projects.id = tasks.project_id
               WHERE tasks.status != 'Done'
               ORDER BY tasks.due_date IS NULL, tasks.due_date, tasks.id DESC
               LIMIT 8"""
        ).fetchall()
        projects = db.execute(
            """SELECT projects.*,
                      COUNT(tasks.id) AS task_count,
                      SUM(CASE WHEN tasks.status = 'Done' THEN 1 ELSE 0 END) AS done_count
               FROM projects LEFT JOIN tasks ON tasks.project_id = projects.id
               GROUP BY projects.id
               ORDER BY projects.updated_at DESC, projects.id DESC
               LIMIT 5"""
        ).fetchall()
        return render_template("dashboard.html", stats=stats, tasks=tasks, projects=projects)

    @app.route("/projects")
    def projects():
        rows = get_db().execute(
            """SELECT projects.*,
                      COUNT(tasks.id) AS task_count,
                      SUM(CASE WHEN tasks.status = 'Done' THEN 1 ELSE 0 END) AS done_count
               FROM projects LEFT JOIN tasks ON tasks.project_id = projects.id
               GROUP BY projects.id
               ORDER BY projects.updated_at DESC, projects.id DESC"""
        ).fetchall()
        return render_template("projects.html", projects=rows)

    @app.route("/projects/new", methods=("GET", "POST"))
    def project_new():
        if request.method == "POST":
            values, error = project_values()
            if error:
                flash(error, "error")
            else:
                db = get_db()
                db.execute(
                    """INSERT INTO projects (name, description, status, start_date, due_date)
                       VALUES (?, ?, ?, ?, ?)""",
                    values,
                )
                db.commit()
                flash("Project created.", "success")
                return redirect(url_for("projects"))
        return render_template("project_form.html", project=None, statuses=PROJECT_STATUSES)

    @app.route("/projects/<int:project_id>")
    def project_detail(project_id):
        project = get_project(project_id)
        tasks = get_db().execute(
            "SELECT * FROM tasks WHERE project_id = ? ORDER BY due_date IS NULL, due_date, id DESC",
            (project_id,),
        ).fetchall()
        return render_template("project_detail.html", project=project, tasks=tasks)

    @app.route("/projects/<int:project_id>/edit", methods=("GET", "POST"))
    def project_edit(project_id):
        project = get_project(project_id)
        if request.method == "POST":
            values, error = project_values()
            if error:
                flash(error, "error")
            else:
                db = get_db()
                db.execute(
                    """UPDATE projects
                       SET name = ?, description = ?, status = ?, start_date = ?, due_date = ?,
                           updated_at = CURRENT_TIMESTAMP
                       WHERE id = ?""",
                    (*values, project_id),
                )
                db.commit()
                flash("Project updated.", "success")
                return redirect(url_for("project_detail", project_id=project_id))
        return render_template("project_form.html", project=project, statuses=PROJECT_STATUSES)

    @app.post("/projects/<int:project_id>/delete")
    def project_delete(project_id):
        get_project(project_id)
        db = get_db()
        db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        db.commit()
        flash("Project and its tasks deleted.", "success")
        return redirect(url_for("projects"))

    @app.route("/tasks/new", methods=("GET", "POST"))
    def task_new():
        projects_list = get_db().execute("SELECT id, name FROM projects ORDER BY name").fetchall()
        if request.method == "POST":
            values, error = task_values()
            if error:
                flash(error, "error")
            else:
                db = get_db()
                if not db.execute("SELECT 1 FROM projects WHERE id = ?", (values[1],)).fetchone():
                    flash("Choose a valid project.", "error")
                else:
                    db.execute(
                        """INSERT INTO tasks (title, project_id, description, status, priority, due_date)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        values,
                    )
                    db.commit()
                    flash("Task created.", "success")
                    return redirect(url_for("project_detail", project_id=values[1]))
        return render_template(
            "task_form.html",
            task=None,
            projects=projects_list,
            statuses=TASK_STATUSES,
            priorities=TASK_PRIORITIES,
            selected_project=request.args.get("project_id", type=int),
        )

    @app.route("/tasks/<int:task_id>/edit", methods=("GET", "POST"))
    def task_edit(task_id):
        task = get_task(task_id)
        projects_list = get_db().execute("SELECT id, name FROM projects ORDER BY name").fetchall()
        if request.method == "POST":
            values, error = task_values()
            if error:
                flash(error, "error")
            elif not get_db().execute(
                "SELECT 1 FROM projects WHERE id = ?", (values[1],)
            ).fetchone():
                flash("Choose a valid project.", "error")
            else:
                db = get_db()
                db.execute(
                    """UPDATE tasks
                       SET title = ?, project_id = ?, description = ?, status = ?, priority = ?,
                           due_date = ?, updated_at = CURRENT_TIMESTAMP
                       WHERE id = ?""",
                    (*values, task_id),
                )
                db.commit()
                flash("Task updated.", "success")
                return redirect(url_for("project_detail", project_id=values[1]))
        return render_template(
            "task_form.html",
            task=task,
            projects=projects_list,
            statuses=TASK_STATUSES,
            priorities=TASK_PRIORITIES,
            selected_project=task["project_id"],
        )

    @app.post("/tasks/<int:task_id>/delete")
    def task_delete(task_id):
        task = get_task(task_id)
        project_id = task["project_id"]
        db = get_db()
        db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        db.commit()
        flash("Task deleted.", "success")
        return redirect(url_for("project_detail", project_id=project_id))

    return app


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def init_db(app):
    db = sqlite3.connect(app.config["DATABASE"])
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(
            """CREATE TABLE IF NOT EXISTS projects (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   name TEXT NOT NULL,
                   description TEXT NOT NULL DEFAULT '',
                   status TEXT NOT NULL CHECK (status IN ('Planned', 'Active', 'On hold', 'Completed')),
                   start_date TEXT,
                   due_date TEXT,
                   created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                   updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
               );
               CREATE TABLE IF NOT EXISTS tasks (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                   title TEXT NOT NULL,
                   description TEXT NOT NULL DEFAULT '',
                   status TEXT NOT NULL CHECK (status IN ('To do', 'In progress', 'Done')),
                   priority TEXT NOT NULL CHECK (priority IN ('Low', 'Medium', 'High')),
                   due_date TEXT,
                   created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                   updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
               );"""
        )
    finally:
        db.close()


def get_project(project_id):
    project = get_db().execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if project is None:
        abort(404)
    return project


def get_task(task_id):
    task = get_db().execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if task is None:
        abort(404)
    return task


def project_values():
    name = request.form.get("name", "").strip()
    status = request.form.get("status", "")
    if not name:
        return None, "Project name is required."
    if status not in PROJECT_STATUSES:
        return None, "Choose a valid project status."
    return (
        name,
        request.form.get("description", "").strip(),
        status,
        request.form.get("start_date") or None,
        request.form.get("due_date") or None,
    ), None


def task_values():
    title = request.form.get("title", "").strip()
    try:
        project_id = int(request.form.get("project_id", ""))
    except ValueError:
        return None, "Choose a valid project."
    status = request.form.get("status", "")
    priority = request.form.get("priority", "")
    if not title:
        return None, "Task title is required."
    if status not in TASK_STATUSES or priority not in TASK_PRIORITIES:
        return None, "Choose a valid task status and priority."
    return (
        title,
        project_id,
        request.form.get("description", "").strip(),
        status,
        priority,
        request.form.get("due_date") or None,
    ), None


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
