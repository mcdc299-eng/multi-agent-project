"""Install and launch the local-only Execution Console. No model pulls or paid calls."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.request import ProxyHandler, build_opener


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"


def check_port(port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as exc:
            raise RuntimeError(f"Loopback port {port} is unavailable. Stop that server or choose another port.") from exc


def wait_ready(url: str, children: list[subprocess.Popen], timeout: int = 60) -> None:
    opener = build_opener(ProxyHandler({}))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if any(child.poll() is not None for child in children):
            raise RuntimeError("A server exited before startup completed. See its output above.")
        try:
            with opener.open(url, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for {url}.")


def cleanup(children: list[subprocess.Popen]) -> None:
    # Only stop processes started by this launcher, never Ollama or another server.
    for child in reversed(children):
        if child.poll() is None:
            try:
                child.terminate()
            except ProcessLookupError:
                pass
    for child in reversed(children):
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def _request_stop(signum: int, frame: object) -> None:
    raise KeyboardInterrupt


def main() -> int:
    signal.signal(signal.SIGTERM, _request_stop)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-port", type=int, default=8000)
    parser.add_argument("--ui-port", type=int, default=5173)
    parser.add_argument("--skip-install", action="store_true",
                        help="Reuse existing Python and npm dependencies; still rebuild the frontend.")
    args = parser.parse_args()
    if (not 1024 <= args.api_port <= 65535 or not 1024 <= args.ui_port <= 65535
            or args.api_port == args.ui_port):
        parser.error("Choose different ports between 1024 and 65535.")
    if sys.version_info < (3, 12):
        parser.error("Python 3.12 or newer is required.")
    node = shutil.which("node")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not node or not npm:
        parser.error("Install Node.js 22+ (includes npm) and add it to PATH.")
    version = subprocess.check_output([node, "--version"], text=True).strip()
    if int(version.lstrip("v").split(".")[0]) < 22:
        parser.error("Node.js 22 or newer is required.")
    children: list[subprocess.Popen] = []
    try:
        check_port(args.api_port)
        check_port(args.ui_port)
        api_origin = f"http://127.0.0.1:{args.api_port}"
        ui_origin = f"http://127.0.0.1:{args.ui_port}"
        python = BACKEND / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        env = os.environ.copy()
        # Explicit values also override backend/.env (dotenv does not override existing values).
        env.update({
            "ENABLE_REAL_PROVIDERS": "false",
            "OPENAI_API_KEY": "",
            "ANTHROPIC_API_KEY": "",
            "EXECUTION_CONSOLE_BACKEND_HOST": "127.0.0.1",
            "EXECUTION_CONSOLE_BACKEND_PORT": str(args.api_port),
            "EXECUTION_CONSOLE_CORS_ORIGINS": f"{ui_origin},http://localhost:{args.ui_port}",
            "EXECUTION_CONSOLE_AUTH_ENABLED": "false",
            "EXECUTION_CONSOLE_DB_PATH": str(BACKEND / "data" / "local-launch.db"),
            "VITE_EXECUTION_CONSOLE_API_BASE_URL": api_origin,
            "PYTHONUNBUFFERED": "1",
        })
        if not args.skip_install:
            if not python.is_file():
                subprocess.run([sys.executable, "-m", "venv", str(BACKEND / ".venv")], check=True)
            subprocess.run([str(python), "-m", "pip", "install", "-r", "requirements.txt"],
                           cwd=BACKEND, env=env, check=True)
            subprocess.run([npm, "ci"], cwd=FRONTEND, env=env, check=True)
        if not python.is_file() or not (FRONTEND / "node_modules/vite/bin/vite.js").is_file():
            raise RuntimeError("Missing dependencies. Launch without --skip-install first.")
        subprocess.run([npm, "run", "build"], cwd=FRONTEND, env=env, check=True)

        # Direct executables: no wrapper shell or orphan child on ordinary Ctrl+C.
        children.append(subprocess.Popen(
            [str(python), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
             "--port", str(args.api_port)], cwd=BACKEND, env=env))
        wait_ready(api_origin + "/health", children)
        children.append(subprocess.Popen(
            [node, "node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1",
             "--port", str(args.ui_port), "--strictPort"], cwd=FRONTEND, env=env))
        wait_ready(ui_origin, children)
        print(f"Ready: {ui_origin}\nAPI: {api_origin}/health\nHosted inference disabled. "
              "Select a mock demo or an already-running trusted local runtime. Ctrl+C stops this app.",
              flush=True)
        while all(child.poll() is None for child in children):
            time.sleep(0.5)
        raise RuntimeError("A server stopped unexpectedly.")
    except KeyboardInterrupt:
        print("\nStopping local app.", flush=True)
        return 0
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"Launch failed: {exc}", file=sys.stderr)
        return 1
    finally:
        cleanup(children)


if __name__ == "__main__":
    raise SystemExit(main())
