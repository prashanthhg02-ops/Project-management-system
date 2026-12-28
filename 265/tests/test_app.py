import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from app import create_app


class ProjectManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database = Path(self.temp_dir.name) / "test.db"
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test",
                "DATABASE": str(database),
            }
        )
        self.client = self.app.test_client()
        self.database = database

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_project(self, name="Website redesign"):
        return self.client.post(
            "/projects/new",
            data={"name": name, "status": "Active", "description": "Refresh the site"},
            follow_redirects=True,
        )

    def test_project_and_task_lifecycle_updates_dashboard(self):
        response = self.create_project()
        self.assertEqual(response.status_code, 200)
        with closing(sqlite3.connect(self.database)) as db:
            project_id = db.execute("SELECT id FROM projects").fetchone()[0]

        response = self.client.post(
            "/tasks/new",
            data={
                "title": "Draft homepage",
                "project_id": str(project_id),
                "status": "To do",
                "priority": "High",
                "due_date": "2026-12-31",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Draft homepage", response.data)
        with closing(sqlite3.connect(self.database)) as db:
            task_id = db.execute("SELECT id FROM tasks").fetchone()[0]

        response = self.client.post(
            f"/tasks/{task_id}/edit",
            data={
                "title": "Draft homepage",
                "project_id": str(project_id),
                "status": "Done",
                "priority": "Medium",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        dashboard = self.client.get("/")
        self.assertIn(b"Tasks completed", dashboard.data)
        self.assertIn(b">1</div>", dashboard.data)

        response = self.client.post(
            f"/projects/{project_id}/delete", follow_redirects=True
        )
        self.assertEqual(response.status_code, 200)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM projects").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 0)

    def test_invalid_project_and_task_inputs_are_rejected(self):
        response = self.client.post(
            "/projects/new", data={"name": "", "status": "Active"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Project name is required.", response.data)

        self.create_project()
        response = self.client.post(
            "/tasks/new",
            data={
                "title": "Orphan task",
                "project_id": "9999",
                "status": "To do",
                "priority": "Low",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Choose a valid project.", response.data)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
