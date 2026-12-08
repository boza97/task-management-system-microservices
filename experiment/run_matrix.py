import argparse
import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002


class PowerStatus(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_byte),
        ("BatteryFlag", ctypes.c_byte),
        ("BatteryLifePercent", ctypes.c_byte),
        ("SystemStatusFlag", ctypes.c_byte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


def require_ac_power():
    if os.name != "nt":
        return
    status = PowerStatus()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        print("Upozorenje: stanje napajanja nije moglo biti procitano")
        return
    if status.ACLineStatus != 1:
        raise SystemExit(
            "Masina radi na bateriji. Merenje je prekinuto jer se na bateriji "
            "procesor prigusuje, pa rezultati ne bi bili uporedivi sa ostalima. "
            "Prikljuci napajanje pa pokreni ponovo."
        )


def wait_for_cluster(timeout=300):
    print("Provera da li je Kubernetes spreman")
    deadline = time.time() + timeout
    while time.time() < deadline:
        result = subprocess.run(["kubectl", "get", "--raw", "/readyz"],
                                capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.strip() == "ok":
            print("Kubernetes je spreman")
            return
        time.sleep(5)
    raise SystemExit("Kubernetes nije postao spreman u zadatom roku")


def keep_awake(enabled):
    if os.name != "nt":
        return
    flags = ES_CONTINUOUS
    if enabled:
        flags |= ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
    result = ctypes.windll.kernel32.SetThreadExecutionState(flags)
    if enabled and result == 0:
        print("Upozorenje: sprecavanje spavanja nije prihvaceno")


def step(command, env=None):
    print(f"\n> {' '.join(str(c) for c in command)}")
    result = subprocess.run([str(c) for c in command], cwd=ROOT, env=env)
    if result.returncode != 0:
        raise SystemExit(f"Korak nije uspeo: {' '.join(str(c) for c in command)}")


def main():
    parser = argparse.ArgumentParser(
        description="Pokretanje scenarija u vise ponavljanja, konfiguracije naizmenicno")
    parser.add_argument("--scenario", default="scenario1")
    parser.add_argument("--script", default="load.js")
    parser.add_argument("--rate", type=int, default=15)
    parser.add_argument("--duration", default="3m")
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--configs", default="M,A,B")
    parser.add_argument("--cooldown", type=int, default=60)
    parser.add_argument("--chaos", default=None)
    parser.add_argument("--chaos-at", type=int, default=90)
    parser.add_argument("--scale", default="")
    args = parser.parse_args()

    configs = [c.strip() for c in args.configs.split(",") if c.strip()]
    env = os.environ.copy()
    env["BASE_URL"] = "http://localhost:8080"

    require_ac_power()
    wait_for_cluster()
    keep_awake(True)
    print("Spavanje sistema je onemoguceno za vreme trajanja merenja")

    started = time.time()
    try:
        run_all(args, configs, env)
    finally:
        keep_awake(False)
        print("Spavanje sistema je vraceno na uobicajeno")

    minutes = (time.time() - started) / 60
    print(f"\nZavrseno, trajalo {minutes:.0f} minuta")


def run_all(args, configs, env):
    for run in range(1, args.repetitions + 1):
        for config in configs:
            print(f"\n{'=' * 64}")
            print(f"Ponavljanje {run} od {args.repetitions}, konfiguracija "
                  f"{config}, {args.scenario}")
            print(f"{'=' * 64}")

            step([sys.executable, "switch_config.py", "--config", config,
                  "--apps-down"])
            reset_command = [sys.executable, "reset_state.py", "--config", config]
            if args.scale:
                reset_command += ["--scale", args.scale]
            step(reset_command)
            step(["k6", "run", ROOT / "k6" / "prepare.js"], env=env)
            command = [
                sys.executable, "run_scenario.py",
                "--config", config,
                "--scenario", args.scenario,
                "--script", args.script,
                "--rate", str(args.rate),
                "--duration", args.duration,
                "--run", str(run),
            ]
            if args.chaos:
                command += ["--chaos", args.chaos,
                            "--chaos-at", str(args.chaos_at)]
            step(command, env=env)

            if args.cooldown > 0:
                print(f"\nPauza za hladjenje, {args.cooldown} sekundi")
                time.sleep(args.cooldown)


if __name__ == "__main__":
    main()
