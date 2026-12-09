#!/usr/bin/env python3
"""NexusERP launcher.  Usage:  python run.py [--port 5000] [--host 127.0.0.1] [--clean] [--no-browser]"""
import argparse
import os
import threading
import webbrowser

from nexus import create_app
from nexus.seed import seed_core, seed_demo
from nexus.extensions import db


def main():
    ap = argparse.ArgumentParser(description="NexusERP – business management suite")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--clean", action="store_true", help="first run only: start with an empty database (no demo data)")
    ap.add_argument("--reset", action="store_true", help="delete the existing database and start again")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()

    app = create_app()
    if a.reset:
        db_path = app.config["DB_PATH"]
        with app.app_context():
            db.session.remove()
            db.engine.dispose()
        if os.path.exists(db_path):
            os.remove(db_path)
        app = create_app()
    with app.app_context():
        fresh = not db.session.execute(db.text("select count(*) from user")).scalar()
        seed_core(app)
        if fresh and not a.clean:
            print("• First run – loading demo data (use --clean to skip) …")
            seed_demo(app)
    url = f"http://{'localhost' if a.host in ('0.0.0.0', '127.0.0.1') else a.host}:{a.port}"
    print(f"\n  NexusERP is running →  {url}\n  Login: admin / admin123   (change it under Profile)\n")
    if not a.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    app.run(host=a.host, port=a.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
