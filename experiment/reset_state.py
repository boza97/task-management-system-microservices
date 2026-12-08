import argparse
import subprocess
import time
import urllib.error
import urllib.request

LAYOUT = {
    "M": {
        "namespace": "tms-mono",
        "databases": [("monolith-db", "task_management")],
        "apps": ["monolith"],
    },
    "A": {
        "namespace": "tms",
        "databases": [
            ("user-db", "user_db"),
            ("project-db", "project_db"),
            ("task-db", "task_db"),
            ("notification-db", "notification_db"),
            ("audit-db", "audit_db"),
        ],
        "apps": [
            "user-service", "project-service", "task-service",
            "notification-service", "audit-service", "api-gateway",
        ],
    },
}
LAYOUT["B"] = LAYOUT["A"]


def wait_for_endpoint(url="http://localhost:8080/api/task-statuses",
                      timeout=180):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                response.read()
                return True
        except urllib.error.HTTPError:
            return True
        except Exception:
            time.sleep(3)
    raise SystemExit("Adresa nije odgovorila u zadatom roku")


def kubectl(args, check=True, capture=False):
    return subprocess.run(
        ["kubectl"] + args, check=check, text=True,
        capture_output=capture,
    )


def pod_name(namespace, app):
    result = kubectl(
        ["-n", namespace, "get", "pods", "-l", f"app={app}",
         "-o", "jsonpath={.items[0].metadata.name}"],
        capture=True,
    )
    name = result.stdout.strip()
    if not name:
        raise RuntimeError(f"Pod za {app} nije pronadjen u {namespace}")
    return name


def wipe_schema(namespace, db_app, db_name):
    pod = pod_name(namespace, db_app)
    statement = "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
    kubectl(["-n", namespace, "exec", pod, "--",
             "psql", "-U", "postgres", "-d", db_name, "-c", statement])
    print(f"  {db_app} ispraznjen")


def parse_scale(value):
    replicas = {}
    if not value:
        return replicas
    for item in value.split(","):
        name, count = item.split("=")
        replicas[name.strip()] = int(count)
    return replicas


def restart_apps(namespace, apps, replicas=None):
    replicas = replicas or {}
    for app in apps:
        kubectl(["-n", namespace, "scale", f"deployment/{app}", "--replicas=0"])
    for app in apps:
        kubectl(["-n", namespace, "wait", "--for=delete", "pod",
                 "-l", f"app={app}", "--timeout=180s"], check=False)

    for app in apps:
        count = replicas.get(app, 1)
        kubectl(["-n", namespace, "scale", f"deployment/{app}",
                 f"--replicas={count}"])
    for app in apps:
        kubectl(["-n", namespace, "rollout", "status", f"deployment/{app}",
                 "--timeout=300s"])


def main():
    parser = argparse.ArgumentParser(
        description="Vracanje baza u pocetno stanje pre merenja")
    parser.add_argument("--config", required=True, choices=["M", "A", "B"])
    parser.add_argument("--scale", default="")
    args = parser.parse_args()

    layout = LAYOUT[args.config]
    namespace = layout["namespace"]
    replicas = parse_scale(args.scale)

    print(f"Praznjenje baza u imenskom prostoru {namespace}")
    for db_app, db_name in layout["databases"]:
        wipe_schema(namespace, db_app, db_name)

    print("Ponovno pokretanje aplikacija, Liquibase gradi semu iznova")
    if replicas:
        print(f"Broj replika: {replicas}")
    restart_apps(namespace, layout["apps"], replicas)

    print("Cekanje da adresa odgovori")
    wait_for_endpoint()
    time.sleep(10)
    print("Pocetno stanje vraceno, pokreni k6 run k6/prepare.js")


if __name__ == "__main__":
    main()
