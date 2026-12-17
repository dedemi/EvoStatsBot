import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from threading import Event

from prometheus_client import Counter, Gauge, start_http_server

UTC = dt.timezone.utc
BACKUP_TAG = "evostats-postgres"
POLL_SECONDS = 300

attempts = Counter("evostats_backups_total", "Backup worker results", ["result"])
last_success = Gauge("evostats_last_backup_success_timestamp_seconds", "Unix time of the newest stored backup")
maintenance_errors = Counter("evostats_backup_maintenance_errors_total", "Failed restic retention runs")
for result in ("success", "failed"):
    attempts.labels(result)


def restic(*args: str, capture: bool = True) -> str:
    completed = subprocess.run(
        ["restic", "--retry-lock", "2m", *args],
        check=True, text=True, stdout=subprocess.PIPE if capture else None,
    )
    return completed.stdout or ""


def initialize_repository(repository: Path) -> None:
    if (repository / "config").is_file():
        return
    if repository.exists() and any(repository.iterdir()):
        raise RuntimeError("The restic repository has files but no config")
    restic("init", capture=False)


def latest_backup() -> dt.datetime | None:
    snapshots = json.loads(restic("snapshots", "--tag", BACKUP_TAG, "--json")) or []
    return max((dt.datetime.fromisoformat(item["time"]) for item in snapshots), default=None)


def last_scheduled_run(now: dt.datetime) -> dt.datetime:
    scheduled = now.replace(hour=1, minute=0, second=0, microsecond=0)
    return scheduled if scheduled <= now else scheduled - dt.timedelta(days=1)


def create_backup() -> tuple[str, dt.datetime]:
    probe = subprocess.run(
        ["psql", "-XAtw", "-c", "SELECT to_regclass('public.game_accounts') IS NOT NULL"],
        check=True, text=True, stdout=subprocess.PIPE,
    )
    if probe.stdout.strip() != "t":
        raise RuntimeError("EvoStats database has not been initialized yet")

    output = restic(
        "backup", "--json", "--tag", BACKUP_TAG, "--stdin-filename", "evostats.dump",
        "--stdin-from-command", "--", "pg_dump", "--no-password", "--format=custom", "--no-owner", "--no-acl",
    )
    for line in output.splitlines():
        event = json.loads(line)
        if event.get("message_type") == "summary" and "snapshot_id" in event:
            return event["snapshot_id"], dt.datetime.fromisoformat(event["backup_end"])
    raise RuntimeError("restic did not confirm a snapshot")


def run_backup(force: bool = False) -> None:
    repository = Path(os.environ["RESTIC_REPOSITORY"])
    with (repository.parent / ".evostats-backup.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        initialize_repository(repository)
        previous = latest_backup()
        if previous is not None:
            last_success.set(previous.timestamp())
            if not force and previous >= last_scheduled_run(dt.datetime.now(UTC)):
                return

        snapshot, finished = create_backup()
        last_success.set(finished.timestamp())
        attempts.labels("success").inc()
        print(f"Encrypted database backup completed: {snapshot}", flush=True)

        try:
            restic(
                "forget", "--tag", BACKUP_TAG, "--group-by", "tags",
                "--keep-daily", "14", "--keep-weekly", "8", "--keep-monthly", "12", "--prune",
                capture=False,
            )
        except subprocess.CalledProcessError:
            maintenance_errors.inc()
            print("The backup was created, but restic retention failed.", file=sys.stderr, flush=True)


def main() -> None:
    if sys.argv[1:] == ["--schedule"]:
        stopping = Event()
        signal.signal(signal.SIGTERM, lambda *_: stopping.set())
        signal.signal(signal.SIGINT, lambda *_: stopping.set())
        start_http_server(9100)
        while not stopping.is_set():
            try:
                run_backup()
            except (OSError, RuntimeError, subprocess.CalledProcessError, ValueError) as error:
                attempts.labels("failed").inc()
                print(f"Backup attempt failed: {error}", file=sys.stderr, flush=True)
            stopping.wait(POLL_SECONDS)
    elif not sys.argv[1:]:
        run_backup(force=True)
    else:
        sys.exit("Usage: python backup_job.py [--schedule]")


if __name__ == "__main__":
    main()
