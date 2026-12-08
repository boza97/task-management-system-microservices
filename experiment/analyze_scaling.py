import argparse
import csv
import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"

WATCHED = [
    ("task-service", "task-service"),
    ("task-service", "daprd"),
    ("api-gateway", "api-gateway"),
    ("user-service", "user-service"),
    ("project-service", "project-service"),
]


def first_timestamp(timeseries):
    with open(timeseries, newline="") as handle:
        for row in csv.DictReader(handle):
            if row["metric_name"] == "http_req_duration":
                return int(row["timestamp"])
    return None


def per_stage_cpu(resources, start, block, transition, stages):
    samples = defaultdict(list)
    pods_by_deployment = defaultdict(set)
    with open(resources, newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        deployment = row["pod"].rsplit("-", 2)[0]
        pods_by_deployment[deployment].add(row["pod"])

    replica_index = {}
    for deployment, pods in pods_by_deployment.items():
        for index, pod in enumerate(sorted(pods), start=1):
            replica_index[pod] = index

    for row in rows:
        elapsed = datetime.fromisoformat(row["timestamp"]).timestamp() - start
        if elapsed < 0:
            continue
        stage = int(elapsed // block)
        if stage >= stages or elapsed % block < transition:
            continue
        deployment = row["pod"].rsplit("-", 2)[0]
        key = (deployment, row["container"], replica_index[row["pod"]])
        samples[(stage, key)].append(int(row["cpu_millicores"]))

    return {k: statistics.mean(v) for k, v in samples.items()}, replica_index


def main():
    parser = argparse.ArgumentParser(
        description="Zauzece procesora po replikama kroz stepenice opterecenja")
    parser.add_argument("--scenario", default="scenario7")
    parser.add_argument("--rates", default="50,100,150,200,250,300,350,400,500,600")
    parser.add_argument("--stage-seconds", type=int, default=30)
    parser.add_argument("--transition-seconds", type=int, default=2)
    args = parser.parse_args()

    rates = [int(r) for r in args.rates.split(",")]
    block = args.stage_seconds + args.transition_seconds

    out_path = RESULTS / f"{args.scenario}-po-replikama.csv"
    out = open(out_path, "w", newline="", encoding="ascii")
    writer = csv.writer(out)
    writer.writerow(["konfiguracija", "ponudjeno", "servis", "kontejner",
                     "replika", "cpu_milicori"])

    for config in ["A", "B"]:
        runs = sorted(RESULTS.glob(f"{config}-{args.scenario}-*-resources.csv"))
        if not runs:
            continue

        merged = defaultdict(list)
        replicas_seen = defaultdict(set)
        for resources in runs:
            timeseries = Path(str(resources).replace("-resources.csv", "-timeseries.csv"))
            start = first_timestamp(timeseries) if timeseries.exists() else None
            if start is None:
                continue
            values, index = per_stage_cpu(resources, start, block,
                                          args.transition_seconds, len(rates))
            for key, value in values.items():
                merged[key].append(value)
            for pod, number in index.items():
                replicas_seen[pod.rsplit("-", 2)[0]].add(number)

        columns = []
        for deployment, container in WATCHED:
            for number in sorted(replicas_seen.get(deployment, {1})):
                columns.append((deployment, container, number))
        columns = [c for c in columns
                   if any((s, c) in merged for s in range(len(rates)))]

        print(f"\n=== Konfiguracija {config}, {len(runs)} ponavljanja, "
              f"procesor u milicorima ===")
        header = f"{'ponudjeno':>10}"
        for deployment, container, number in columns:
            label = deployment.replace("-service", "")
            if container == "daprd":
                label += "/dapr"
            if len(replicas_seen.get(deployment, {1})) > 1:
                label += f"#{number}"
            header += f"{label:>16}"
        print(header)
        for stage, rate in enumerate(rates):
            line = f"{rate:>10}"
            for column in columns:
                values = merged.get((stage, column))
                if values:
                    value = statistics.median(values)
                    line += f"{value:>16.0f}"
                    writer.writerow([config, rate, column[0], column[1],
                                     column[2], round(value)])
                else:
                    line += f"{'-':>16}"
            print(line)

    out.close()
    print(f"\nSazetak upisan u {out_path.name}")


if __name__ == "__main__":
    main()
