import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"

ENDPOINTS = [
    ("ep_statuses", "statuses"),
    ("ep_projects", "projects"),
    ("ep_tasks", "tasks"),
    ("ep_create_task", "create_task"),
]


def main():
    parser = argparse.ArgumentParser(
        description="Obrada scenarija sa stalnim opterecenjem")
    parser.add_argument("--scenario", default="scenario1")
    args = parser.parse_args()

    out_path = RESULTS / f"{args.scenario}-sazetak.csv"
    with open(out_path, "w", newline="", encoding="ascii") as handle:
        writer = csv.writer(handle)
        writer.writerow(["konfiguracija", "krajnja_tacka", "medijana_ms", "p95_ms",
                         "p99_ms", "zahteva_po_s", "greske_procenat", "ponavljanja"])

        for config in ["M", "A", "B"]:
            files = sorted(RESULTS.glob(f"{config}-{args.scenario}-*.json"))
            if not files:
                continue

            values = defaultdict(list)
            rates = []
            failures = []
            for path in files:
                metrics = json.loads(path.read_text())["metrics"]
                rates.append(metrics["http_reqs"]["values"]["rate"])
                failures.append(metrics["http_req_failed"]["values"]["rate"] * 100)
                for key, _ in ENDPOINTS:
                    if key in metrics:
                        for stat in ("med", "p(95)", "p(99)"):
                            values[(key, stat)].append(metrics[key]["values"][stat])

            print(f"\n=== Konfiguracija {config}, {len(files)} ponavljanja, "
                  f"{statistics.median(rates):.1f} zahteva/s, "
                  f"greske {statistics.median(failures):.2f}% ===")
            print(f"{'tacka':14}{'medijana':>10}{'p95':>10}{'p99':>10}")
            for key, label in ENDPOINTS:
                if (key, "med") not in values:
                    continue
                med = statistics.median(values[(key, "med")])
                p95 = statistics.median(values[(key, "p(95)")])
                p99 = statistics.median(values[(key, "p(99)")])
                print(f"{label:14}{med:>10.1f}{p95:>10.1f}{p99:>10.1f}")
                writer.writerow([config, label, round(med, 1), round(p95, 1),
                                 round(p99, 1), round(statistics.median(rates), 1),
                                 round(statistics.median(failures), 2), len(files)])

    print(f"\nSazetak upisan u {out_path.name}")


if __name__ == "__main__":
    main()
