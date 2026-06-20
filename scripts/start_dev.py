from __future__ import annotations

import json
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path


BACKEND_PORT = 8000
FRONTEND_PORT = 5173


def root_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def pid_file() -> Path:
    return root_dir() / "scripts" / ".paperhand-dev.json"


def port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.35)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def paperhand_backend_ready() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{BACKEND_PORT}/health", timeout=1.5) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.URLError):
        return False
    return payload.get("status") == "ok" and payload.get("service") == "paperhand"


def wait_for_backend(process: subprocess.Popen | None, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if paperhand_backend_ready():
            return
        if process is not None and process.poll() is not None:
            raise RuntimeError(f"backend exited early with code {process.returncode}; see server\\uvicorn.err.log")
        time.sleep(0.25)
    raise RuntimeError("backend did not become healthy; see server\\uvicorn.err.log")


def python_exe(root: Path) -> Path:
    venv_python = root / "server" / ".venv" / "Scripts" / "python.exe"
    return venv_python if venv_python.exists() else Path("python")


def start_backend(root: Path) -> subprocess.Popen | None:
    if port_open(BACKEND_PORT):
        if paperhand_backend_ready():
            print(f"backend already running on http://127.0.0.1:{BACKEND_PORT}")
            return None
        raise RuntimeError(
            f"port {BACKEND_PORT} is already in use, but it is not the PaperHand backend. "
            "Run stop.bat, close the process using that port, then start again."
        )
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
    out = (root / "server" / "uvicorn.log").open("ab", buffering=0)
    err = (root / "server" / "uvicorn.err.log").open("ab", buffering=0)
    process = subprocess.Popen(
        [
            str(python_exe(root)),
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(BACKEND_PORT),
        ],
        cwd=root / "server",
        stdin=subprocess.DEVNULL,
        stdout=out,
        stderr=err,
        creationflags=flags,
        close_fds=False,
    )
    wait_for_backend(process)
    return process


def start_frontend(root: Path) -> subprocess.Popen | None:
    if port_open(FRONTEND_PORT):
        print(f"frontend already running on http://127.0.0.1:{FRONTEND_PORT}")
        return None
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
    out = (root / "client" / "vite.log").open("ab", buffering=0)
    err = (root / "client" / "vite.err.log").open("ab", buffering=0)
    return subprocess.Popen(
        ["cmd.exe", "/c", "npm.cmd", "run", "dev", "--", "--host", "127.0.0.1"],
        cwd=root / "client",
        stdin=subprocess.DEVNULL,
        stdout=out,
        stderr=err,
        creationflags=flags,
        close_fds=False,
    )


def main() -> None:
    root = root_dir()
    backend = start_backend(root)
    frontend = start_frontend(root)
    state = {
        "backend_pid": backend.pid if backend else None,
        "frontend_pid": frontend.pid if frontend else None,
        "backend_port": BACKEND_PORT,
        "frontend_port": FRONTEND_PORT,
    }
    pid_file().write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    if backend:
        print(f"backend_pid={backend.pid}")
    if frontend:
        print(f"frontend_pid={frontend.pid}")
    print(f"open http://127.0.0.1:{FRONTEND_PORT}")
    print("logs: server\\uvicorn.log, client\\vite.log")


if __name__ == "__main__":
    main()
