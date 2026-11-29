"""Garde-fous du script d'installation kiosque (kiosk/install-kiosk.sh).

Deux bugs réels, attrapés sur un Raspberry Pi, sont encodés ici :

1. `corepack enable` crée ses shims à côté de SON binaire (/usr/bin sur
   Debian/Raspberry Pi OS). Lancé sous un utilisateur simple via `su`,
   il meurt : EACCES: permission denied, symlink '…' -> '/usr/bin/pnpm'.
2. `su` reconstruit PATH depuis /etc/login.defs : ~/.local/bin en est absent,
   alors que uv et pnpm s'y installent. `uv sync` échouait donc en
   « command not found » juste après une installation réussie.
"""

import re
import subprocess
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
SCRIPT = ROOT_DIR / "kiosk" / "install-kiosk.sh"
SOURCE = SCRIPT.read_text(encoding="utf-8")

# Ce que `su` impose quand /etc/login.defs ne dit rien de ~/.local/bin.
LOGIN_DEFS_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


def _extract_function(name: str) -> str:
    match = re.search(rf"^{name}\(\) \{{\n.*?^\}}$", SOURCE, re.MULTILINE | re.DOTALL)
    assert match, f"{name}() introuvable dans {SCRIPT.name}"
    return match.group(0)


def _extract_assignment(name: str) -> str:
    match = re.search(rf'^{name}="[^"]*"$', SOURCE, re.MULTILINE)
    assert match, f'{name}= introuvable dans {SCRIPT.name}'
    return match.group(0)


def test_bash_accepte_le_script():
    subprocess.run(["bash", "-n", str(SCRIPT)], check=True)


def _code_lines() -> list[str]:
    """Le script sans ses commentaires : un commentaire n'exécute rien."""
    return [
        line
        for line in SOURCE.splitlines()
        if not line.lstrip().startswith("#")
    ]


def test_corepack_ne_touche_jamais_usr_bin():
    """Tout `corepack enable` doit viser un répertoire où l'utilisateur écrit."""
    offenders = [
        line.strip()
        for line in _code_lines()
        if "corepack enable" in line and "--install-directory" not in line
    ]
    assert not offenders, f"corepack sans --install-directory : {offenders}"


@pytest.mark.parametrize("command", ["uv sync", "pnpm install", "pnpm build"])
def test_commandes_utilisateur_passent_par_as_user(command):
    """`su … -c "cd … && uv sync"` sans PATH ferait un « command not found »."""
    bare = [
        line.strip()
        for line in _code_lines()
        if command in line and 'su "$RUN_USER"' in line
    ]
    assert not bare, f"{command} invoqué hors as_user : {bare}"
    assert any(command in line and "as_user " in line for line in _code_lines()), (
        f"{command} n'est jamais appelé via as_user"
    )


def test_web_dist_evite_dinstaller_node():
    """Paquet livré avec web/dist compilé → le script ne doit rien installer."""
    dist_check = SOURCE.find("web/dist/index.html")
    pnpm_install = SOURCE.find("pnpm install")
    assert 0 <= dist_check < pnpm_install, (
        "la détection de web/dist doit précéder toute évocation de pnpm"
    )


def test_as_user_retrouve_local_bin_lorsque_su_reinitialise_path(tmp_path):
    """Test fonctionnel : `su` fake qui écrase PATH comme login.defs le fait."""
    marker = tmp_path / ".local" / "bin"
    marker.mkdir(parents=True)
    (marker / "meteo-marker").write_text("#!/bin/sh\necho ok\n")
    (marker / "meteo-marker").chmod(0o755)

    harness = f"""
set -uo pipefail
RUN_USER=unused
RUN_HOME="{tmp_path}"
{_extract_assignment("USER_PATH")}
{_extract_function("as_user")}

# `su` factice : ignore l'utilisateur et applique le PATH par défaut de
# /etc/login.defs, exactement ce que fait le vrai su sur le Raspberry Pi.
su() {{
  local cmd="$3"
  env -i HOME="$RUN_HOME" PATH="{LOGIN_DEFS_PATH}" bash -c "$cmd"
}}

# 1) sans le correctif, ~/.local/bin est invisible
if env -i HOME="$RUN_HOME" PATH="{LOGIN_DEFS_PATH}" bash -c 'command -v meteo-marker'; then
  echo "TEMOIN_FAUX : le PATH de su voit déjà ~/.local/bin" >&2
  exit 9
fi

# 2) avec as_user, le binaire installé dans ~/.local/bin est retrouvé
as_user 'command -v meteo-marker'
as_user 'echo $COREPACK_ENABLE_DOWNLOAD_PROMPT'
"""
    result = subprocess.run(
        ["bash", "-c", harness], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
    found = result.stdout.splitlines()
    assert found[0] == f"{marker}/meteo-marker"
    assert found[1] == "0", "corepack ne doit pas réclamer d'accord interactif"


def test_le_script_ne_se_tait_pas_sur_l_echec_de_pnpm():
    """Un échec doit expliquer comment s'en sortir, pas juste quitter 1."""
    assert "get.pnpm.io/install.sh" in SOURCE
    assert re.search(r"exit 1", SOURCE)
    assert "web/dist" in SOURCE  # l'alternative sans Node est proposée
