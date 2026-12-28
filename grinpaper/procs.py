"""Long-running helpers started by grinpaper.

They outlive the app, so each one is recorded by PID and start time. That
keeps us from ever signalling a process that merely reused the PID."""

import contextlib
import os
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from . import jsonfile, paths, session


def _start_time(pid: int, name: str) -> int | None:
    """Return the start time of a live process called name, otherwise None."""
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as f:
            stat = f.read()
    except OSError:
        return None
    comm = stat[stat.index("(") + 1 : stat.rindex(")")]
    fields = stat[stat.rindex(")") + 2 :].split()
    if comm != name[:15] or fields[0] == "Z":
        return None
    return int(fields[19])


def _path() -> Path:
    return paths.runtime_dir() / "processes.json"


def _key(name: str) -> str:
    return f"{session.display_name()}/{name}"


def remember(name: str, pid: int) -> None:
    data = jsonfile.load(_path())
    data[_key(name)] = {"pid": pid, "start": _start_time(pid, name)}
    jsonfile.save(_path(), data)


def recorded_pid(name: str) -> int | None:
    """PID of the helper we started in this session, if it still runs."""
    entry = jsonfile.load(_path()).get(_key(name))
    if not entry or entry.get("start") is None:
        return None
    return entry["pid"] if _start_time(entry["pid"], name) == entry["start"] else None


def terminate(pid: int, name: str, timeout: float = 2) -> None:
    start = _start_time(pid, name)
    if start is None:
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            return
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            # Not our child if an earlier run of the app started it
            with contextlib.suppress(ChildProcessError):
                os.waitpid(pid, os.WNOHANG)
            if _start_time(pid, name) != start:
                return
            time.sleep(0.02)


class Helper:
    """A freshly spawned detached process whose stderr can be inspected."""

    def __init__(self, command: list[str]) -> None:
        self._log = tempfile.TemporaryFile()  # noqa: SIM115 - lives as long as the helper
        self._process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=self._log,
            start_new_session=True,
        )
        self.pid = self._process.pid

    def exited(self) -> bool:
        return self._process.poll() is not None

    def stderr(self) -> str:
        self._log.seek(0)
        return self._log.read().decode(errors="replace").strip()
