import argparse
import csv
import ctypes
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
NAMESPACES = {"M": "tms-mono", "A": "tms", "B": "tms"}

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002


def keep_awake(enabled):
    if os.name != "nt":
        return
    flags = ES_CONTINUOUS
    if enabled:
        flags |= ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
    ctypes.windll.kernel32.SetThreadExecutionState(flags)


def step(command, env=None):
    print(f"\n> {' '.join(str(c) for c in command)}")
    result = subprocess.run([str(c) for c in command], cwd=ROOT, env=env)
    if result.returncode != 0:
        raise SystemExit(f"Korak nije uspeo: {' '.join(str(c) for c in command)}")


def sample(namespace, path, seconds, interval=5):
    deadline = time.time() + seconds
    with open(path, "w", newline="", encoding="ascii") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "pod", "container",
                         "cpu_millicores", "memory_mi"])
        while time.time() < deadline:
            timestamp = datetime.now().isoformat()
            output = subprocess.run(
                ["kubectl", "top", "pods", "-n", namespace,
                 "--containers", "--no-headers"],
                capture_output=True, text=True, timeout=20,
            )
            for line in output.stdout.splitlines():
                parts = line.split()
                if len(parts) >= 4:
                    writer.writerow([timestamp, parts[0], parts[1],
                                     parts[2].removesuffix("m"),
                                     parts[3].removesuffix("Mi")])
            handle.flush()
            time.sleep(interval)


def main():
    parser = argparse.ArgumentParser(
        description="Merenje potrosnje resursa u mirovanju")
    parser.add_argument("--configs", default="M,A,B")
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--seconds", type=int, default=120)
    parser.add_argument("--settle", type=int, default=120)
    args = parser.parse_args()

    configs = [c.strip() for c in args.configs.split(",") if c.strip()]
    env = os.environ.copy()
    env["BASE_URL"] = "http://localhost:8080"
    RESULTS.mkdir(exist_ok=True)

    keep_awake(True)
    try:
        for run in range(1, args.repetitions + 1):
            for config in configs:
                print(f"\n{'=' * 64}")
                print(f"Mirovanje, ponavljanje {run}, konfiguracija {config}")
                print(f"{'=' * 64}")

                step([sys.executable, "switch_config.py",
                      "--config", config, "--apps-down"])
                step([sys.executable, "reset_state.py", "--config", config])
                step(["k6", "run", ROOT / "k6" / "prepare.js"], env=env)

                print(f"Smirivanje sistema, {args.settle} sekundi")
                time.sleep(args.settle)

                run_id = f"{run}-{datetime.now():%Y%m%d-%H%M%S}"
                path = RESULTS / f"{config}-scenario6-{run_id}-mirovanje.csv"
                print(f"Uzorkovanje u mirovanju, {args.seconds} sekundi")
                sample(NAMESPACES[config], path, args.seconds)
                print(f"Upisano u {path.name}")
    finally:
        keep_awake(False)

    print("\nZavrseno merenje u mirovanju")


if __name__ == "__main__":
    main()
