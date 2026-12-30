"""Run the repository browser and HTTP acceptance suites against disposable loopback servers.
Use the locked frontend build with BACKEND_URL=http://127.0.0.1:8015 and NEXT_TELEMETRY_DISABLED=1.
Outputs go to --out; no existing DB, email, cloud store, account or browser profile is used.
"""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--out", required=True, type=Path)
parser.add_argument("--only", choices=("both", "browser", "http", "v3", "v4"), default="both")
args = parser.parse_args()
out = args.out.resolve(); out.mkdir(exist_ok=True, parents=True)
api, web = "http://127.0.0.1:8015", "http://127.0.0.1:3015"
env = {k: v for k, v in os.environ.items() if not k.startswith(("SMTP_", "AWS_", "POSTGRES_", "VERCEL", "PLAYWRIGHT_CDP", "NEXT_PUBLIC_"))}
env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", DISABLE_JOBS="1", NEXT_TELEMETRY_DISABLED="1",
           BACKEND_URL=api, FRONTEND_ORIGIN=web, API_URL=api, PLAYWRIGHT_BASE_URL=web,
           PLAYWRIGHT_API_URL=web, AWS_EC2_METADATA_DISABLED="true")
hidden = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


@contextmanager
def disposable():
    tmp = tempfile.TemporaryDirectory()
    try:
        yield Path(tmp.name)
    finally:
        # SQLite and the OS file indexer may hold a just-closed DB briefly on Windows.
        for attempt in range(8):
            try:
                tmp.cleanup()
                break
            except OSError:
                if attempt == 7: raise
                time.sleep(.25 * (attempt + 1))


def run(cmd, log, check=True):
    destination = (Path(env["EMAIL_OUT_DIR"]).parent if log.endswith(".local") else out) / log
    with destination.open("wb") as f:
        p = subprocess.run(cmd, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT,
                           timeout=360, creationflags=hidden)
    if check: p.check_returncode()
    return p.returncode


def wait(url, process):
    for _ in range(80):
        if process.poll() is not None: raise RuntimeError("Local process exited before readiness")
        try:
            with urlopen(url, timeout=1) as response:
                if response.status == 200: return
        except OSError: time.sleep(.25)
    raise RuntimeError("Local readiness timed out")


def start_servers(temp, *, browser, test_file="frontend/tests/language.test.cjs", log_name="browser.log"):
    # Refuse any occupied port. Never attach to or stop the user's running services.
    if browser:
        api_port = 8015  # baked into the local production-frontend build
    else:
        # Use a different ephemeral port; Windows can retain the browser suite's socket in TIME_WAIT.
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); api_port = s.getsockname()[1]
    local_api = f"http://127.0.0.1:{api_port}"
    env.update(API_URL=local_api, PLAYWRIGHT_API_URL=local_api, BACKEND_URL=local_api)
    for port in ([api_port, 3015] if browser else [api_port]):
        with socket.socket() as s: s.bind(("127.0.0.1", port))
    env["DATABASE_URL"] = "sqlite:///" + (temp / "fixture.db").as_posix()
    env["EMAIL_OUT_DIR"] = str(temp / "outbox")
    run([sys.executable, "-m", "app.demo_data"], ("seed-browser.local" if browser else "seed-uat.local"))
    run([sys.executable, "-c", "from app.jobs.monthly_email import run_monthly; run_monthly(send=False)"], "mail-dryrun.local")
    family = []
    try:
        shutdown_code = (
            "import sys,threading,uvicorn;"
            "cfg=uvicorn.Config('app.main:app',host='127.0.0.1',port=int(sys.argv[1]),access_log=False);"
            "cfg.load();server=uvicorn.Server(cfg);"
            "threading.Thread(target=lambda:(sys.stdin.buffer.readline(),setattr(server,'should_exit',True)),daemon=True).start();"
            "server.run()"
        )
        for cmd, url in [([sys.executable, "-c", shutdown_code, str(api_port)], local_api+"/health"),
                         *([([shutil.which("node"), "frontend/node_modules/next/dist/bin/next", "start", "frontend",
                              "--hostname", "127.0.0.1", "-p", "3015"], web+"/login")] if browser else [])]:
            p = subprocess.Popen(cmd, cwd=ROOT, env=env, stdin=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 creationflags=hidden)
            family.append(p); wait(url, p)
        if browser:
            return run([shutil.which("node"), test_file], log_name, check=False)
        env["UAT_REPORT_PATH"] = str(out / "uat.md")
        return run([sys.executable, "scripts/run_uat.py"], "http-uat.log", check=False)
    finally:
        for i in reversed(range(len(family))):
            p = family[i]
            if p.poll() is None and i == 0:
                p.stdin.close()  # EOF triggers Uvicorn's graceful shutdown, including venv launchers.
                try: p.wait(timeout=12)
                except subprocess.TimeoutExpired: pass
            if p.poll() is None:
                p.terminate()
                try: p.wait(timeout=8)
                except subprocess.TimeoutExpired: p.kill(); p.wait()


with disposable() as b, disposable() as u:
    if args.only == "v3":
        browser_ret = start_servers(Path(b), browser=True, test_file="frontend/tests/v3_ui.test.cjs", log_name="v3-ui.log")
        uat_ret = None
    elif args.only == "v4":
        browser_ret = start_servers(Path(b), browser=True, test_file="frontend/tests/v4_e2e.test.cjs", log_name="v4-e2e.log")
        uat_ret = None
    else:
        browser_ret = start_servers(Path(b), browser=True) if args.only != "http" else None
        uat_ret = start_servers(Path(u), browser=False) if args.only != "browser" else None
    print(f"Browser exit={browser_ret}; HTTP UAT exit={uat_ret}")
sys.exit(int(bool(browser_ret or uat_ret)))
