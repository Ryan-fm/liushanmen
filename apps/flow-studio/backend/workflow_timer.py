"""Durable wall clock for the local LangGraph monitor node."""
from contextlib import closing
from datetime import datetime, timezone
import fcntl
from pathlib import Path
import sqlite3
from threading import Event, Thread
import time


class WorkflowTimer:
    def __init__(self, directory: Path, tick, interval=1800):
        self.directory = directory
        self.tick = tick
        self.interval = interval
        self.stop_event = Event()
        self.thread = Thread(target=self.run, name="langgraph-monitor-clock", daemon=True)
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS monitor_clock
                       (id INTEGER PRIMARY KEY, due REAL, last_start REAL, last_end REAL, error TEXT)""")
            db.execute("INSERT OR IGNORE INTO monitor_clock(id,due) VALUES(1,?)", (time.time(),))

    def connect(self):
        return sqlite3.connect(self.directory / "watches.sqlite", timeout=15)

    def once(self):
        with (self.directory / "monitor-clock.lock").open("a") as leader:
            try:
                fcntl.flock(leader, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return 5
            with closing(self.connect()) as db:
                due, = db.execute("SELECT due FROM monitor_clock WHERE id=1").fetchone()
                start = time.time()
                if due > start:
                    return due - start
                with db:
                    db.execute("UPDATE monitor_clock SET last_start=?,last_end=NULL WHERE id=1", (start,))
                try:
                    result = self.tick()
                    error = result.get("error") or next((r["error"] for r in result.get("changes",[]) if r.get("error")), None)
                except Exception as exc:
                    error = "定时检查异常：" + type(exc).__name__
                end = time.time()
                with db:
                    db.execute("UPDATE monitor_clock SET last_end=?,due=?,error=? WHERE id=1",
                               (end, end + self.interval, error))
                return self.interval

    def run(self):
        while not self.stop_event.is_set():
            try:
                delay = self.once()
            except (OSError, sqlite3.Error):
                delay = 5
            self.stop_event.wait(min(delay, 60))

    def status(self):
        with closing(self.connect()) as db:
            due, started, ended, error = db.execute("SELECT due,last_start,last_end,error FROM monitor_clock WHERE id=1").fetchone()
        def stamp(value):
            return datetime.fromtimestamp(value, timezone.utc).isoformat() if value else None
        return {"interval_seconds":self.interval, "next_check":stamp(due) if not started or ended else None,
                "last_check":stamp(started), "running":bool(started and not ended), "error":error}
