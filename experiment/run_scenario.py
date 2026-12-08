import argparse
import csv
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
BASE_URL = "http://localhost:8080"
NAMESPACES = {"M": "tms-mono", "A": "tms", "B": "tms"}


def run_k6(script, env_overrides, timeseries_path=None, ignore_thresholds=False):
    env = os.environ.copy()
    env["BASE_URL"] = BASE_URL
    env.update({k: str(v) for k, v in env_overrides.items()})
    command = ["k6", "run"]
    if ignore_thresholds:
        command.append("--no-thresholds")
    if timeseries_path is not None:
        command += ["--out", f"csv={timeseries_path}"]
    command.append(str(ROOT / "k6" / script))
    return subprocess.run(command, cwd=ROOT, env=env)


def sample_resources(namespace, path, stop_event, interval=5):
    with open(path, "w", newline="", encoding="ascii") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "pod", "container", "cpu_millicores", "memory_mi"])
        while not stop_event.is_set():
            timestamp = datetime.now().isoformat()
            try:
                output = subprocess.run(
                    ["kubectl", "top", "pods", "-n", namespace,
                     "--containers", "--no-headers"],
                    capture_output=True, text=True, timeout=15,
                )
            except subprocess.TimeoutExpired:
                stop_event.wait(interval)
                continue

            for line in output.stdout.splitlines():
                parts = line.split()
                if len(parts) >= 4:
                    cpu = parts[2].removesuffix("m")
                    memory = parts[3].removesuffix("Mi")
                    writer.writerow([timestamp, parts[0], parts[1], cpu, memory])
            handle.flush()
            stop_event.wait(interval)


def apply_chaos_later(manifest, delay, stop_event, marker_path):
    if stop_event.wait(delay):
        return
    applied_at = datetime.now().isoformat()
    print(f"\n>>> Poremecaj se uvodi u {applied_at}")
    subprocess.run(["kubectl", "apply", "-f", str(manifest)])
    with open(marker_path, "w", encoding="ascii") as handle:
        handle.write(f"chaos_applied_at,{applied_at}\n")
        handle.write(f"manifest,{Path(manifest).name}\n")
        handle.write(f"delay_seconds,{delay}\n")


def remove_chaos(manifest):
    subprocess.run(["kubectl", "delete", "-f", str(manifest),
                    "--ignore-not-found"], capture_output=True)


def warmup(rate, duration):
    print(f"Zagrevanje, {duration}, rezultat se odbacuje")
    run_k6("load.js", {
        "CONFIG": "warmup", "SCENARIO": "warmup",
        "RATE": rate, "DURATION": duration, "RUN_ID": "warmup",
    })
    discarded = RESULTS / "warmup-warmup-warmup.json"
    if discarded.exists():
        discarded.unlink()
    time.sleep(5)


def main():
    parser = argparse.ArgumentParser(description="Pokretanje jednog mernog scenarija")
    parser.add_argument("--config", required=True, choices=["M", "A", "B"])
    parser.add_argument("--scenario", default="scenario1")
    parser.add_argument("--script", default="load.js")
    parser.add_argument("--rate", type=int, default=15)
    parser.add_argument("--duration", default="3m")
    parser.add_argument("--run", type=int, default=1)
    parser.add_argument("--warmup-duration", default="90s")
    parser.add_argument("--skip-warmup", action="store_true")
    parser.add_argument("--chaos", default=None)
    parser.add_argument("--chaos-at", type=int, default=90)
    args = parser.parse_args()

    RESULTS.mkdir(exist_ok=True)
    namespace = NAMESPACES[args.config]
    run_id = f"{args.run}-{datetime.now():%Y%m%d-%H%M%S}"

    print(f"Konfiguracija {args.config}, imenski prostor {namespace}, "
          f"{args.scenario}, pokretanje {args.run}")

    if not args.skip_warmup:
        warmup(args.rate, args.warmup_duration)

    metrics_path = RESULTS / f"{args.config}-{args.scenario}-{run_id}-resources.csv"
    stop_event = threading.Event()
    sampler = threading.Thread(
        target=sample_resources, args=(namespace, metrics_path, stop_event), daemon=True
    )
    sampler.start()

    timeseries = RESULTS / f"{args.config}-{args.scenario}-{run_id}-timeseries.csv"

    chaos_manifest = None
    chaos_thread = None
    chaos_stop = threading.Event()
    if args.chaos:
        chaos_manifest = (ROOT / "chaos" / args.chaos
                          if not Path(args.chaos).is_absolute()
                          else Path(args.chaos))
        if not chaos_manifest.exists():
            raise SystemExit(f"Opis poremecaja nije pronadjen: {chaos_manifest}")
        remove_chaos(chaos_manifest)
        marker = RESULTS / f"{args.config}-{args.scenario}-{run_id}-chaos.csv"
        chaos_thread = threading.Thread(
            target=apply_chaos_later,
            args=(chaos_manifest, args.chaos_at, chaos_stop, marker),
            daemon=True,
        )
        chaos_thread.start()

    try:
        result = run_k6(args.script, {
            "CONFIG": args.config,
            "SCENARIO": args.scenario,
            "RATE": args.rate,
            "DURATION": args.duration,
            "RUN_ID": run_id,
        }, timeseries_path=timeseries,
            ignore_thresholds=bool(args.chaos))
    finally:
        stop_event.set()
        sampler.join(timeout=20)
        chaos_stop.set()
        if chaos_thread is not None:
            chaos_thread.join(timeout=10)
        if chaos_manifest is not None:
            remove_chaos(chaos_manifest)

    print(f"Rezultati: results/{args.config}-{args.scenario}-{run_id}.json")
    print(f"Metrike resursa: {metrics_path.name}")
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
