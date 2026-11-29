"""Le serveur d'écoute ne doit pas s'exposer au LAN par accident.

`scripts/run-api.sh` est le lanceur du service systemd `weather-api` (et de
`make run`). Il doit donc lier la boucle locale sauf demande explicite.
On teste le script réel en plaçant un faux `uv` sur le PATH qui enregistre
ses arguments : aucune liaison réseau n'est créée pendant les tests.
"""

import os
import re
import subprocess
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = API_DIR.parent
RUN_API = ROOT_DIR / "scripts" / "run-api.sh"

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def launch(env_overrides: dict[str, str], tmp_path: Path) -> list[str]:
    """Exécute run-api.sh avec un faux `uv` ; retourne ses arguments."""
    args_file = tmp_path / "uv-args.txt"
    stub_dir = tmp_path / "bin"
    stub_dir.mkdir()
    stub = stub_dir / "uv"
    stub.write_text(f'#!/usr/bin/env bash\nprintf "%s\\n" "$@" > "{args_file}"\n')
    stub.chmod(0o755)

    env = {
        **os.environ,
        "PATH": f"{stub_dir}:/usr/bin:/bin",
        "HOME": str(tmp_path),
        "PORT": "8000",
    }
    env.pop("BIND_HOST", None)
    env.update(env_overrides)

    subprocess.run(
        ["/usr/bin/bash", str(RUN_API)], env=env, check=True, timeout=30
    )
    return args_file.read_text().split()


def host_of(args: list[str]) -> str:
    assert "--host" in args, f"--host absent : {args}"
    return args[args.index("--host") + 1]


def test_host_par_defaut_est_loopback(tmp_path):
    assert host_of(launch({}, tmp_path)) in LOOPBACK


def test_bind_host_explicite_est_honore(tmp_path):
    assert host_of(launch({"BIND_HOST": "192.168.1.50"}, tmp_path)) == "192.168.1.50"


def test_port_par_defaut_est_8000(tmp_path):
    env = {"PORT": ""}  # vide → le défaut du script s'applique
    args = launch(env, tmp_path)
    assert args[args.index("--port") + 1] == "8000"


@pytest.mark.parametrize(
    "relative",
    ["scripts/run-api.sh", "Makefile", "kiosk/kiosk.sh", "kiosk/install-kiosk.sh"],
)
def test_aucun_lanceur_ne_lie_0_0_0_0_en_dur(relative):
    """0.0.0.0 ne doit jamais être codé : seulement documenté (BIND_HOST=…)."""
    text = (ROOT_DIR / relative).read_text(encoding="utf-8")
    hard_linked = [
        line
        for line in text.splitlines()
        if re.search(r"--host\s+0\.0\.0\.0", line) or re.search(r'--host\s*=\s*"0\.0\.0\.0"', line)
    ]
    assert not hard_linked, f"{relative} lie 0.0.0.0 : {hard_linked}"
