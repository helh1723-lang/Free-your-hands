from __future__ import annotations

import json
import subprocess
from pathlib import Path


PORTS = [8000, 5173]


def root_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def pid_file() -> Path:
    return root_dir() / "scripts" / ".paperhand-dev.json"


def kill_pid(pid: int) -> bool:
    if pid <= 0:
        return False
    result = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True)
    return result.returncode == 0


def pids_on_port(port: int) -> set[int]:
    result = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True)
    pids: set[int] = set()
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) < 5:
            continue
        local_address, state, pid_text = parts[1], parts[3], parts[-1]
        if state.upper() != "LISTENING" or not local_address.endswith(f":{port}"):
            continue
        try:
            pids.add(int(pid_text))
        except ValueError:
            continue
    return pids


def main() -> None:
    killed: set[int] = set()
    state_path = pid_file()
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            state = {}
        for key in ["backend_pid", "frontend_pid"]:
            pid = state.get(key)
            if isinstance(pid, int) and kill_pid(pid):
                killed.add(pid)
                print(f"stopped {key}={pid}")
        state_path.unlink(missing_ok=True)

    for port in PORTS:
        for pid in pids_on_port(port):
            if pid in killed:
                continue
            if kill_pid(pid):
                killed.add(pid)
                print(f"stopped process on port {port}: pid={pid}")

    if not killed:
        print("no PaperHand dev process was running")
    else:
        print("PaperHand dev servers stopped")


if __name__ == "__main__":
    main()
