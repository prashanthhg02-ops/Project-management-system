# ProjectHub

A lightweight project and task manager built with Flask and SQLite.

## Run locally

1. Create and activate a Python virtual environment.
2. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Start the app:

   ```powershell
   python app.py
   ```

4. Open http://127.0.0.1:5000.

The SQLite database is created automatically at `instance/project_manager.db`.
Set the `SECRET_KEY` environment variable before deploying outside local
development. The built-in Flask server is intended for development only.

## Features

- Dashboard with project and task summaries
- Create, edit, and delete projects
- Track project status, description, and dates
- Create, edit, and delete project tasks
- Track task status, priority, and due date
- SQLite foreign-key cascade when deleting a project
