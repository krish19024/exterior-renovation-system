"""The backend on Modal (https://modal.com), inside its free monthly credit. The website itself runs on Vercel.

From the repository root:  modal deploy deploy/modal/facade_api.py

Modal stops the container when nobody uses the app, so the data is kept on a volume. Photos are written there directly.
SQLite needs a real disk for its locks, so the database runs on the container's own disk and is copied to the volume.
"""

import os
import shutil
import sqlite3
import threading
from pathlib import Path

import modal

VOLUME = Path("/data")
LIVE, KEPT = Path("/tmp/facade/renovation.db"), VOLUME / "renovation.db"
SECONDS_BETWEEN_COPIES = 15

backend = Path(__file__).resolve().parent.parent.parent / "backend"
image = modal.Image.debian_slim(python_version="3.12")
if modal.is_local():  # inside the container the image is already built
    image = (
        image.pip_install_from_requirements(
            str(backend / "requirements.lock"), extra_options="--require-hashes --only-binary=:all:"
        )
        .env(
            {
                "PYTHONPATH": "/srv/backend",
                "PYTHONUNBUFFERED": "1",
                "DATABASE_URL": f"sqlite:///{LIVE.as_posix()}",
                "STORAGE_DIR": VOLUME.as_posix(),
                "COOKIE_SECURE": "true",
                "GUEST_DAYS": "30",
                "API_DOCS": "false",
                "IMAGE_PROVIDER": "none",
                "ASSISTANT_PROVIDER": "local",
            }
        )
        # Only the program. No .env, database, photo or report leaves this computer
        .add_local_dir(backend / "app", "/srv/backend/app", copy=True, ignore=["**/__pycache__", "**/*.pyc"])
        .run_commands("cd /srv/backend && python -m app.scripts.download_models")
    )

app = modal.App("facade-planner")
volume = modal.Volume.from_name("facade-planner-data", create_if_missing=True)


def copy_database(source: Path, target: Path) -> None:
    """A complete copy, also while the app is writing. The old copy stays until the new one is finished."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    partial.unlink(missing_ok=True)
    a, b = sqlite3.connect(source, timeout=30), sqlite3.connect(partial)
    try:
        a.backup(b)
        b.execute("PRAGMA journal_mode=DELETE")  # everything in one file
    finally:
        b.close()
        a.close()
    os.replace(partial, target)


def version(database: Path) -> tuple:
    """Changes whenever something is written."""
    files = (database, database.with_name(database.name + "-wal"))
    return tuple((f.stat().st_mtime_ns, f.stat().st_size) for f in files if f.exists())


class Keeper:
    """Copies the database to the volume when it has changed."""

    def __init__(self, live: Path, kept: Path):
        self.live, self.kept, self.done = live, kept, None
        self._lock, self._stop = threading.Lock(), threading.Event()

    def restore(self) -> None:
        self.live.parent.mkdir(parents=True, exist_ok=True)
        if self.kept.exists():
            shutil.copyfile(self.kept, self.live)

    def save(self) -> None:
        with self._lock:
            now = version(self.live)
            if now and now != self.done:
                copy_database(self.live, self.kept)
                self.done = now

    def run(self, seconds: float) -> None:
        while not self._stop.wait(seconds):
            try:
                self.save()
            except (OSError, sqlite3.Error) as e:  # the next round tries again
                print(f"Could not copy the database: {type(e).__name__}")

    def close(self) -> None:
        self._stop.set()
        self.save()


@app.cls(
    image=image,
    volumes={VOLUME.as_posix(): volume},
    cpu=(0.25, 4),  # cores: reserved, and the most it may use while the AI works
    memory=(1024, 6144),  # MB: reserved, and the most it may take
    max_containers=1,  # the limits and the database live in one process
    scaledown_window=900,
    timeout=600,
)
@modal.concurrent(max_inputs=40)
class Api:
    @modal.enter()
    def start(self):
        self.keeper = Keeper(LIVE, KEPT)
        self.keeper.restore()
        threading.Thread(target=self.keeper.run, args=(SECONDS_BETWEEN_COPIES,), daemon=True).start()

    @modal.asgi_app(label="facade-planner-api")
    def web(self):
        from app.main import app as api

        return api

    @modal.exit()
    def stop(self):
        self.keeper.close()
        volume.commit()
