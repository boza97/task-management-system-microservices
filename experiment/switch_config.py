import argparse
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
K8S = REPO / "k8s"
MONOLITH_MANIFEST = REPO.parent / "task-management-system" / "k8s" / "monolith.yaml"

MICRO_APPS = [
    "user-service", "project-service", "task-service",
    "notification-service", "audit-service", "api-gateway",
]
MONO_APPS = ["monolith", "monolith-db"]


def kubectl(args, check=True):
    print(f"  kubectl {' '.join(args)}")
    return subprocess.run(["kubectl"] + args, check=check)


def namespace_exists(name):
    result = subprocess.run(
        ["kubectl", "get", "namespace", name],
        capture_output=True, text=True,
    )
    return result.returncode == 0


def delete_service(namespace, service):
    if namespace_exists(namespace):
        kubectl(["-n", namespace, "delete", "service", service,
                 "--ignore-not-found"], check=False)


def scale_down(namespace, apps):
    if not namespace_exists(namespace):
        return
    for app in apps:
        kubectl(["-n", namespace, "scale", f"deployment/{app}",
                 "--replicas=0"], check=False)
    for app in apps:
        kubectl(["-n", namespace, "wait", "--for=delete", "pod",
                 "-l", f"app={app}", "--timeout=180s"], check=False)


def wait_ready(namespace, apps):
    for app in apps:
        kubectl(["-n", namespace, "rollout", "status", f"deployment/{app}",
                 "--timeout=300s"])


def to_monolith(apps_down):
    print("Prelazak na konfiguraciju M")
    scale_down("tms", MICRO_APPS)
    delete_service("tms", "api-gateway")
    kubectl(["apply", "-f", str(MONOLITH_MANIFEST)])
    kubectl(["-n", "tms-mono", "scale", "deployment/monolith-db", "--replicas=1"])
    wait_ready("tms-mono", ["monolith-db"])

    if apps_down:
        kubectl(["-n", "tms-mono", "scale", "deployment/monolith", "--replicas=0"])
        return
    kubectl(["-n", "tms-mono", "scale", "deployment/monolith", "--replicas=1"])
    wait_ready("tms-mono", ["monolith"])


def to_microservices(with_dapr, apps_down):
    label = "B" if with_dapr else "A"
    print(f"Prelazak na konfiguraciju {label}")
    scale_down("tms-mono", MONO_APPS)
    delete_service("tms-mono", "monolith")

    kubectl(["apply", "-f", str(K8S / "base" / "00-namespace.yaml")])
    kubectl(["apply", "-f", str(K8S / "base" / "databases.yaml")])
    kubectl(["apply", "-f", str(K8S / "base" / "kafka.yaml")])

    if with_dapr:
        kubectl(["apply", "-f", str(K8S / "dapr" / "components.yaml")])
        kubectl(["apply", "-f", str(K8S / "dapr" / "apps.yaml")])
    else:
        kubectl(["apply", "-f", str(K8S / "plain" / "apps.yaml")])

    replicas = "0" if apps_down else "1"
    for app in MICRO_APPS:
        kubectl(["-n", "tms", "scale", f"deployment/{app}",
                 f"--replicas={replicas}"], check=False)
    if not apps_down:
        wait_ready("tms", MICRO_APPS)


def main():
    parser = argparse.ArgumentParser(
        description="Prelazak izmedju merenih konfiguracija")
    parser.add_argument("--config", required=True, choices=["M", "A", "B"])
    parser.add_argument("--apps-down", action="store_true")
    args = parser.parse_args()

    if args.config == "M":
        to_monolith(args.apps_down)
    else:
        to_microservices(with_dapr=(args.config == "B"),
                         apps_down=args.apps_down)

    if not args.apps_down:
        print("Cekanje da se sistem smiri")
        time.sleep(15)
    print(f"Konfiguracija {args.config} je aktivna")


if __name__ == "__main__":
    main()
