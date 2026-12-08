import argparse
import csv
import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"


def read_marker(path):
    values = {}
    with open(path, encoding="ascii") as handle:
        for row in csv.reader(handle):
            if len(row) == 2:
                values[row[0]] = row[1]
    return values


def bucket_series(timeseries, chaos_epoch, bucket=5):
    durations = defaultdict(list)
    ok = defaultdict(int)
    failed = defaultdict(int)

    with open(timeseries, newline="") as handle:
        for row in csv.DictReader(handle):
            if row["metric_name"] != "http_req_duration":
                continue
            offset = int(row["timestamp"]) - chaos_epoch
            index = offset // bucket if offset >= 0 else -((-offset + bucket - 1) // bucket)
            durations[index].append(float(row["metric_value"]))
            if row.get("status", "").startswith("2"):
                ok[index] += 1
            else:
                failed[index] += 1

    series = {}
    for index, values in durations.items():
        values.sort()
        total = ok[index] + failed[index]
        series[index] = {
            "served": ok[index] / bucket,
            "median": values[len(values) // 2],
            "p95": values[int(len(values) * 0.95)],
            "errors": 100 * failed[index] / total if total else 0.0,
        }
    return series


def endpoint_of(url):
    if "task-statuses" in url:
        return "statuses"
    if "projects/my" in url:
        return "projects"
    if "/tasks/project/" in url:
        return "tasks"
    if url.endswith("/api/tasks"):
        return "create_task"
    return "ostalo"


def endpoint_breakdown(timeseries, chaos_epoch, window):
    agg = defaultdict(lambda: {"ok": 0, "failed": 0, "values": []})
    with open(timeseries, newline="") as handle:
        for row in csv.DictReader(handle):
            if row["metric_name"] != "http_req_duration":
                continue
            offset = int(row["timestamp"]) - chaos_epoch
            if not 0 <= offset < window:
                continue
            entry = agg[endpoint_of(row.get("url", ""))]
            if row.get("status", "").startswith("2"):
                entry["ok"] += 1
            else:
                entry["failed"] += 1
            entry["values"].append(float(row["metric_value"]))
    return agg


def recovery_seconds(series, bucket=5, limit=1.0):
    disrupted = [i for i, v in sorted(series.items())
                 if i >= 0 and v["errors"] > limit]
    if not disrupted:
        return 0
    last = max(disrupted)
    return (last + 1) * bucket


def main():
    parser = argparse.ArgumentParser(
        description="Obrada scenarija sa kontrolisanim poremecajem")
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--bucket", type=int, default=5)
    parser.add_argument("--window", type=int, default=180)
    parser.add_argument("--outage-window", type=int, default=40)
    args = parser.parse_args()

    course_path = RESULTS / f"{args.scenario}-tok.csv"
    endpoint_path = RESULTS / f"{args.scenario}-po-tackama.csv"
    course = csv.writer(open(course_path, "w", newline="", encoding="ascii"))
    course.writerow(["konfiguracija", "sekundi_od_otkaza", "obradjeno_po_s",
                     "medijana_ms", "p95_ms", "greske_procenat"])
    endpoints = csv.writer(open(endpoint_path, "w", newline="", encoding="ascii"))
    endpoints.writerow(["konfiguracija", "krajnja_tacka", "uspesnih",
                        "neuspesnih", "greske_procenat", "medijana_ms", "p95_ms"])

    for config in ["A", "K", "B"]:
        markers = sorted(RESULTS.glob(f"{config}-{args.scenario}-*-chaos.csv"))
        if not markers:
            continue

        print(f"\n=== Konfiguracija {config}, {len(markers)} ponavljanja ===")
        runs = []
        pooled = defaultdict(lambda: {"ok": 0, "failed": 0, "values": []})
        for marker in markers:
            values = read_marker(marker)
            chaos_epoch = int(datetime.fromisoformat(
                values["chaos_applied_at"]).timestamp())
            timeseries = Path(str(marker).replace("-chaos.csv", "-timeseries.csv"))
            if not timeseries.exists():
                continue
            runs.append(bucket_series(timeseries, chaos_epoch, args.bucket))
            for name, entry in endpoint_breakdown(
                    timeseries, chaos_epoch, args.outage_window).items():
                pooled[name]["ok"] += entry["ok"]
                pooled[name]["failed"] += entry["failed"]
                pooled[name]["values"].extend(entry["values"])

        if not runs:
            continue

        span = args.window // args.bucket
        print(f"{'sekundi':>9}{'obradjeno/s':>13}{'medijana':>11}"
              f"{'p95':>10}{'greske %':>10}")
        for index in range(-span // 2, span + 1):
            values = [run[index] for run in runs if index in run]
            if not values:
                continue
            served = statistics.median(v["served"] for v in values)
            median = statistics.median(v["median"] for v in values)
            p95 = statistics.median(v["p95"] for v in values)
            errors = statistics.median(v["errors"] for v in values)
            print(f"{index * args.bucket:>9}{served:>13.1f}{median:>11.1f}"
                  f"{p95:>10.1f}{errors:>10.1f}")
            course.writerow([config, index * args.bucket, round(served, 1),
                             round(median, 1), round(p95, 1), round(errors, 2)])

        print(f"\nPo krajnjim tackama, prvih {args.outage_window} sekundi "
              f"posle uvodjenja poremecaja")
        print(f"{'tacka':14}{'uspesnih':>10}{'neuspesnih':>12}"
              f"{'greske %':>10}{'medijana':>11}{'p95':>10}")
        for name in sorted(pooled):
            entry = pooled[name]
            values = sorted(entry["values"])
            if not values:
                continue
            total = entry["ok"] + entry["failed"]
            errors = 100 * entry["failed"] / total if total else 0.0
            median = values[len(values) // 2]
            p95 = values[int(len(values) * 0.95)]
            print(f"{name:14}{entry['ok']:>10}{entry['failed']:>12}"
                  f"{errors:>10.1f}{median:>11.1f}{p95:>10.1f}")
            endpoints.writerow([config, name, entry["ok"], entry["failed"],
                                round(errors, 2), round(median, 1), round(p95, 1)])

        recoveries = [recovery_seconds(run, args.bucket) for run in runs]
        print(f"\nVreme oporavka po ponavljanjima: {recoveries}, "
              f"medijana {statistics.median(recoveries):.0f} sekundi")


    print(f"\nSazeci upisani u {course_path.name} i {endpoint_path.name}, "
          f"fajlovi -timeseries.csv se posle ovoga mogu obrisati")


if __name__ == "__main__":
    main()
