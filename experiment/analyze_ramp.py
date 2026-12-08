import argparse
import csv
import statistics
from collections import defaultdict
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"


def stage_breakdown(path, rates, stage_seconds, transition_seconds=0):
    block = stage_seconds + transition_seconds
    durations = defaultdict(list)
    ok = defaultdict(int)
    failed = defaultdict(int)
    start = None

    with open(path, newline="") as handle:
        for row in csv.DictReader(handle):
            if row["metric_name"] != "http_req_duration":
                continue
            timestamp = int(row["timestamp"])
            if start is None:
                start = timestamp
            elapsed = timestamp - start
            stage = elapsed // block
            if stage >= len(rates):
                continue
            if elapsed % block < transition_seconds:
                continue
            durations[stage].append(float(row["metric_value"]))
            if row.get("status", "").startswith("2"):
                ok[stage] += 1
            else:
                failed[stage] += 1

    rows = []
    for stage, rate in enumerate(rates):
        values = sorted(durations.get(stage, []))
        if not values:
            continue
        total = ok[stage] + failed[stage]
        rows.append({
            "offered": rate,
            "served": ok[stage] / stage_seconds,
            "median": values[len(values) // 2],
            "p95": values[int(len(values) * 0.95)],
            "errors": 100 * failed[stage] / total if total else 0.0,
        })
    return rows


def capacity(rows, error_limit=1.0, latency_limit=200.0):
    best = 0
    for row in rows:
        if row["errors"] <= error_limit and row["p95"] <= latency_limit:
            best = row["offered"]
        else:
            break
    return best


def main():
    parser = argparse.ArgumentParser(
        description="Obrada rezultata scenarija postepenog povecanja")
    parser.add_argument("--scenario", default="scenario2")
    parser.add_argument("--rates", default="25,50,75,100,150,200,300,400,600,800,1000")
    parser.add_argument("--stage-seconds", type=int, default=30)
    parser.add_argument("--transition-seconds", type=int, default=2)
    args = parser.parse_args()

    rates = [int(r) for r in args.rates.split(",")]
    summary_path = RESULTS / f"{args.scenario}-sazetak.csv"
    summary = open(summary_path, "w", newline="", encoding="ascii")
    writer = csv.writer(summary)
    writer.writerow(["konfiguracija", "ponudjeno", "obradjeno_po_s",
                     "medijana_ms", "p95_ms", "greske_procenat"])

    for config in ["M", "A", "B"]:
        files = sorted(RESULTS.glob(f"{config}-{args.scenario}-*-timeseries.csv"))
        if not files:
            continue

        print(f"\n=== Konfiguracija {config}, {len(files)} ponavljanja ===")
        per_run = [stage_breakdown(f, rates, args.stage_seconds,
                                   args.transition_seconds) for f in files]

        print(f"{'ponudjeno':>10}{'obradjeno/s':>13}{'medijana':>11}"
              f"{'p95':>10}{'greske %':>10}")
        for index, rate in enumerate(rates):
            values = [run[index] for run in per_run if index < len(run)]
            if not values:
                continue
            served = statistics.median(v["served"] for v in values)
            median = statistics.median(v["median"] for v in values)
            p95 = statistics.median(v["p95"] for v in values)
            errors = statistics.median(v["errors"] for v in values)
            print(f"{rate:>10}{served:>13.1f}{median:>11.1f}"
                  f"{p95:>10.1f}{errors:>10.1f}")
            writer.writerow([config, rate, round(served, 1), round(median, 1),
                             round(p95, 1), round(errors, 2)])

        caps = [capacity(run) for run in per_run]
        print(f"Kapacitet po ponavljanjima: {caps}, medijana "
              f"{statistics.median(caps):.0f} zahteva u sekundi")

    summary.close()
    print(f"\nSazetak upisan u {summary_path.name}, "
          f"fajlovi -timeseries.csv se posle ovoga mogu obrisati")


if __name__ == "__main__":
    main()
