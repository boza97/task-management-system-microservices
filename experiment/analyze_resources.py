import argparse
import csv
import statistics
from collections import defaultdict
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"

INFRASTRUCTURE = {"postgres", "kafka"}
SIDECAR = "daprd"


def kind_of(container):
    if container == SIDECAR:
        return "dapr"
    if container in INFRASTRUCTURE:
        return "infrastruktura"
    return "aplikacije"


def summarize(path):
    per_container = defaultdict(lambda: {"cpu": [], "memory": []})
    with open(path, newline="") as handle:
        for row in csv.DictReader(handle):
            key = (row["pod"].rsplit("-", 2)[0], row["container"])
            per_container[key]["cpu"].append(int(row["cpu_millicores"]))
            per_container[key]["memory"].append(int(row["memory_mi"]))

    totals = defaultdict(lambda: {"cpu": 0.0, "memory": 0.0})
    for (_, container), values in per_container.items():
        if not values["cpu"]:
            continue
        kind = kind_of(container)
        totals[kind]["cpu"] += statistics.mean(values["cpu"])
        totals[kind]["memory"] += statistics.mean(values["memory"])
    return totals


def collect(pattern):
    runs = defaultdict(list)
    for path in sorted(RESULTS.glob(pattern)):
        config = path.name.split("-")[0]
        runs[config].append(summarize(path))
    return runs


def aggregate(runs, kinds):
    output = {}
    for config, totals in runs.items():
        row = {}
        for kind in kinds:
            row[f"{kind}_cpu"] = statistics.median(
                t[kind]["cpu"] for t in totals)
            row[f"{kind}_mem"] = statistics.median(
                t[kind]["memory"] for t in totals)
        row["ukupno_cpu"] = sum(row[f"{k}_cpu"] for k in kinds)
        row["ukupno_mem"] = sum(row[f"{k}_mem"] for k in kinds)
        output[config] = row
    return output


def main():
    parser = argparse.ArgumentParser(
        description="Obrada potrosnje resursa u mirovanju i pod opterecenjem")
    parser.add_argument("--load-scenario", default="scenario1")
    args = parser.parse_args()

    kinds = ["aplikacije", "dapr", "infrastruktura"]
    idle = aggregate(collect("*-scenario6-*-mirovanje.csv"), kinds)
    load = aggregate(collect(f"*-{args.load_scenario}-*-resources.csv"), kinds)

    out_path = RESULTS / "scenario6-sazetak.csv"
    with open(out_path, "w", newline="", encoding="ascii") as handle:
        writer = csv.writer(handle)
        writer.writerow(["konfiguracija", "stanje", "aplikacije_cpu",
                         "dapr_cpu", "infrastruktura_cpu", "ukupno_cpu",
                         "aplikacije_mem", "dapr_mem", "infrastruktura_mem",
                         "ukupno_mem"])

        for label, data in (("mirovanje", idle), ("opterecenje", load)):
            print(f"\n=== {label} ===")
            print(f"{'konf':6}{'aplik cpu':>11}{'dapr cpu':>10}"
                  f"{'infra cpu':>11}{'ukupno cpu':>12}"
                  f"{'aplik mem':>11}{'dapr mem':>10}"
                  f"{'infra mem':>11}{'ukupno mem':>12}")
            for config in ["M", "A", "B"]:
                if config not in data:
                    continue
                row = data[config]
                print(f"{config:6}"
                      f"{row['aplikacije_cpu']:>11.0f}{row['dapr_cpu']:>10.0f}"
                      f"{row['infrastruktura_cpu']:>11.0f}{row['ukupno_cpu']:>12.0f}"
                      f"{row['aplikacije_mem']:>11.0f}{row['dapr_mem']:>10.0f}"
                      f"{row['infrastruktura_mem']:>11.0f}{row['ukupno_mem']:>12.0f}")
                writer.writerow([
                    config, label,
                    round(row["aplikacije_cpu"]), round(row["dapr_cpu"]),
                    round(row["infrastruktura_cpu"]), round(row["ukupno_cpu"]),
                    round(row["aplikacije_mem"]), round(row["dapr_mem"]),
                    round(row["infrastruktura_mem"]), round(row["ukupno_mem"]),
                ])

    print(f"\nSazetak upisan u {out_path.name}")


if __name__ == "__main__":
    main()
