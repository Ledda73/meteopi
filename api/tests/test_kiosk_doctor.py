"""Garde-fous du diagnostic kiosque (kiosk/doctor.sh).

Le symptôme remonté sur le terrain est ambigu : Chromium affiche
« 127.0.0.1 a refusé de se connecter » ET `systemctl --user status
weather-kiosk` répond « inactive (dead) ». Ces deux faits n'ont pas la même
cause, et doctor.sh doit les nommer séparément — sinon on redémarre les deux
services au hasard et la panne revient.

Les tests bouchonnent systemctl / journalctl / ss / curl / pgrep / xrandr pour
rejouer des états de machine, et vérifient que le verdict tombe juste.
"""

import os
import stat
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DOCTOR = ROOT_DIR / "kiosk" / "doctor.sh"

# Les unités systemd que doctor.sh lit : surchargeables par variable
# d'environnement, ce qui permet de tester sans root ni systemd.
API_UNIT_TEXT = """\
[Unit]
Description=MétéoPi — API météo (uvicorn + frontend)
[Service]
User=pi
ExecStart=/home/pi/meteopi/scripts/run-api.sh
"""

KIOSK_UNIT_TEXT = """\
[Unit]
Description=MétéoPi — kiosque Chromium (écran tactile)
After=graphical-session.target
[Service]
ExecStart=/home/pi/meteopi/kiosk/kiosk.sh
Restart=always
[Install]
WantedBy=default.target
"""

STUBS = {
    "systemctl": """\
#!/usr/bin/env bash
. "$STUB_ENV"
a="$*"
case "$a" in
  *is-system-running*)                 echo running ;;
  *"is-active weather-api"*)           echo "$API_ACTIVE"; [ "$API_ACTIVE" = active ] || exit 3 ;;
  *"is-active weather-kiosk"*)         echo "$KIOSK_STATE"; [ "$KIOSK_STATE" = active ] || exit 3 ;;
  *graphical-session.target*)          echo "$GRAPHICAL_TARGET" ;;
  *"is-enabled weather-api"*)          echo "$API_ENABLED" ;;
  *"is-enabled weather-kiosk"*)        echo "$KIOSK_ENABLED" ;;
  *NRestarts*)                         echo 0 ;;
  *ActiveState*)                       printf '%s\\nrunning\\n' "$API_ACTIVE" ;;
  *SubState*)                          printf '%s\\nempty\\nexited\\n0\\n0\\n' "$KIOSK_SUB" ;;
  *ExecMainCode*)                      printf 'exited\\n0\\nsuccess\\n' ;;
  *MainPID*)                           echo "$CHROME_MAINPID" ;;
  *Result*)                            echo success ;;
  *)                                   echo "" ;;
esac
""",
    "loginctl": """\
#!/usr/bin/env bash
. "$STUB_ENV"
echo "Linger=$LINGER"
""",
    "journalctl": """\
#!/usr/bin/env bash
echo "nov 29 15:04:07 pi systemd[1]: Started MétéoPi."
""",
    "ss": """\
#!/usr/bin/env bash
. "$STUB_ENV"
[ -n "$LISTEN_LINE" ] || exit 0
echo "State Local Address:Port"
echo "$LISTEN_LINE"
""",
    "curl": """\
#!/usr/bin/env bash
. "$STUB_ENV"
a="$*"
case "$a" in
  *api/health*) [ "${a#*-o}" != "$a" ] && { echo -n "$HEALTH_CODE"; exit 0; }
                echo '{"status":"ok","provider":"open-meteo"}'; exit 0 ;;
esac
printf '%s' "$ROOT_BODY"
""",
    "pgrep": """\
#!/usr/bin/env bash
. "$STUB_ENV"
[ -n "$CHROME_PID" ] || exit 1
echo "$CHROME_PID"
""",
    "getent": """\
#!/usr/bin/env bash
. "$STUB_ENV"
echo "x:$(id -un):1000:1000::${USER_HOME}:/bin/bash"
""",
    # xrandr bouchonné : « --query » renvoie l'état de dalle du scénario, où la
    # rotation EN COURS est le premier mot entre parenthèses, comme sur le vrai
    # Pi. Sans bouchon, la rotation serait seulement « invisible » : un test
    # vert ne prouverait rien.
    "xrandr": """\
#!/usr/bin/env bash
. "$STUB_ENV"
[ "${1-}" = "--query" ] || exit 0
[ -n "$XRANDR_ETAT" ] && cat "$XRANDR_ETAT"
""",
}

HEALTHY = {
    "API_ACTIVE": "active",
    "API_ENABLED": "enabled",
    "KIOSK_STATE": "active",
    "KIOSK_SUB": "running",
    "KIOSK_ENABLED": "enabled",
    "GRAPHICAL_TARGET": "active",
    "LINGER": "yes",
    "LISTEN_LINE": "LISTEN  127.0.0.1:8000  0.0.0.0/0",
    "HEALTH_CODE": "200",
    "ROOT_BODY": "<!doctype html><html><body>ok",
    "CHROME_PID": "4242",
    "CHROME_MAINPID": "4242",
}


def make_env(tmp_path: Path, kiosk_unit_text: str = KIOSK_UNIT_TEXT, *,
             xrandr_etat: str | None = None, env_text: str | None = None,
             **overrides) -> tuple[Path, Path]:
    """Fabrique le PATH bouchonné + le faux home, et rend tout cela sourçable."""
    scenario = {**HEALTHY, **overrides}
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    for name, body in STUBS.items():
        stub = bin_dir / name
        stub.write_text(body, encoding="utf-8")
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)

    # X présent mais aucune dalle indiquée : le cas « xrandr ne voit rien », ni
    # plantage, ni rotation inventée.
    scenario["XRANDR_ETAT"] = ""
    if xrandr_etat is not None:
        etat = tmp_path / "xrandr_etat"
        etat.write_text(xrandr_etat, encoding="utf-8")
        scenario["XRANDR_ETAT"] = str(etat)

    # Le .env du dépôt est absent dans les tests ; run_doctor pointe toujours
    # ENV_FILE sur « tmp_path/env », créé seulement quand un scénario en veut un.
    if env_text is not None:
        (tmp_path / "env").write_text(env_text, encoding="utf-8")

    stub_env = tmp_path / "scenario.sh"
    stub_env.write_text(
        "".join(f'{k}="{v}"\n' for k, v in scenario.items()) + f'USER_HOME="{tmp_path}/home"\n',
        encoding="utf-8",
    )

    home = tmp_path / "home"
    unit_dir = home / ".config" / "systemd" / "user"
    unit_dir.mkdir(parents=True, exist_ok=True)
    (unit_dir / "weather-kiosk.service").write_text(kiosk_unit_text, encoding="utf-8")
    (tmp_path / "weather-api.service").write_text(API_UNIT_TEXT, encoding="utf-8")
    return bin_dir, stub_env


def run_doctor(tmp_path: Path, kiosk_unit_text: str = KIOSK_UNIT_TEXT, *,
               xrandr_etat: str | None = None, env_text: str | None = None,
               **overrides) -> str:
    bin_dir, stub_env = make_env(tmp_path, kiosk_unit_text=kiosk_unit_text,
                                 xrandr_etat=xrandr_etat, env_text=env_text, **overrides)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "STUB_ENV": str(stub_env),
        "API_UNIT": str(tmp_path / "weather-api.service"),
        "KIOSK_UNIT": str(tmp_path / "home" / ".config" / "systemd" / "user" / "weather-kiosk.service"),
        # Jamais le vrai .env du dépôt : la suite ne doit dépendre ni de la
        # machine qui la lance, ni d'un réglage ajouté hier soir sur le Pi.
        "ENV_FILE": str(tmp_path / "env"),
        # Pas de session graphique dans un conteneur : on la bouchonne.
        "XDG_SESSION_TYPE": "x11",
        "DISPLAY": ":0",
    }
    result = subprocess.run(
        ["bash", str(DOCTOR)], env=env, capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_boucle_saine_ne_signale_rien(tmp_path):
    sortie = run_doctor(tmp_path)
    assert "KO 0" in sortie, sortie
    assert "Rien de bloquant" in sortie


def test_api_morte_est_nommee_comme_cause_de_la_page_d_erreur(tmp_path):
    """Le cas n°1 : plus rien n'écoute → la page d'erreur de Chromium est vraie."""
    sortie = run_doctor(
        tmp_path,
        API_ACTIVE="failed",
        KIOSK_STATE="active",
        KIOSK_SUB="running",
        LISTEN_LINE="",
        HEALTH_CODE="000",
        ROOT_BODY="",
    )
    assert "rien n'écoute sur le port 8000" in sortie
    assert "/api/health injoignable" in sortie
    assert "203/EXEC" in sortie  # les codes d'erreur sont expliqués, pas juste affichés


def test_kiosque_muet_alors_que_l_api_va_bien(tmp_path):
    """Le cas n°2 : l'API se porte bien, mais plus personne ne recharge l'écran."""
    sortie = run_doctor(tmp_path, KIOSK_STATE="inactive", KIOSK_SUB="dead", CHROME_PID="")
    assert "weather-kiosk : inactive" in sortie
    assert "personne ne recharge la page" in sortie
    assert "rien n'écoute" not in sortie  # l'API, elle, n'est pas mise en cause


def test_chromium_orphelin_d_un_service_muet(tmp_path):
    """Service « dead » + Chromium à l'écran : le navigateur tourne hors systemd."""
    sortie = run_doctor(tmp_path, KIOSK_STATE="inactive", KIOSK_SUB="dead", CHROME_MAINPID="0")
    assert "ORPHELIN" in sortie


def test_cible_graphique_jamais_atteinte(tmp_path):
    """WantedBy=graphical-session.target : cible absente ⇒ aucun kiosque au boot."""
    sortie = run_doctor(tmp_path, GRAPHICAL_TARGET="inactive", KIOSK_STATE="inactive")
    assert "graphical-session.target" in sortie
    assert "PartOf propage l'arrêt" in sortie


def test_le_journal_du_kiosque_est_un_journal_utilisateur(tmp_path):
    """Le piège qui fait croire que « les logs sont vides »."""
    sortie = run_doctor(tmp_path, KIOSK_STATE="inactive")
    assert "journalctl --user -u weather-kiosk" in sortie
    assert "No entries" in sortie


def test_unite_non_substallee_est_relevee(tmp_path):
    """Un sed d'installation raté laisse __INSTALL_DIR__ dans l'unité posée."""
    casse = KIOSK_UNIT_TEXT.replace("/home/pi/meteopi", "__INSTALL_DIR__")
    sortie = run_doctor(tmp_path, kiosk_unit_text=casse)
    assert "__INSTALL_DIR__" in sortie


def test_le_script_ne_casse_pas_sans_systemd(tmp_path):
    """Sur une machine sans systemd, doctor.sh doit quand même rendre un rapport."""
    vide = tmp_path / "vide"
    vide.mkdir()
    env = {**os.environ, "PATH": f"{vide}{os.pathsep}{os.environ['PATH']}",
           "API_UNIT": str(tmp_path / "absent.service")}
    result = subprocess.run(
        ["bash", str(DOCTOR)], env=env, capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0
    assert "Verdict" in result.stdout


def test_port_invalide_dans_env_est_signale_sans_fausser_le_rapport(tmp_path):
    """PORT=800o — le « o » au lieu du « 0 » — rendait faux chaque contrôle de
    port, l'un après l'autre, sans que .env soit jamais mis en cause. Le
    diagnostic doit replier sur 8000, le dire, et finir son rapport."""
    env_fichier = tmp_path / ".env"
    env_fichier.write_text("PORT=800o\nBIND_HOST=127.0.0.1\n", encoding="utf-8")
    bin_dir, stub_env = make_env(tmp_path)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "STUB_ENV": str(stub_env),
        "API_UNIT": str(tmp_path / "weather-api.service"),
        "KIOSK_UNIT": str(tmp_path / "home" / ".config" / "systemd" / "user" / "weather-kiosk.service"),
        "ENV_FILE": str(env_fichier),
        "XDG_SESSION_TYPE": "x11",
        "DISPLAY": ":0",
    }
    result = subprocess.run(
        ["bash", str(DOCTOR)], env=env, capture_output=True, text=True, timeout=60
    )
    assert "n'est pas un port" in result.stdout
    assert "800o" in result.stdout
    assert "Écoute sur le port 8000" in result.stdout  # contrôles faits sur une valeur sûre
    assert "integer expression" not in result.stdout + result.stderr
    assert "Verdict" in result.stdout


# ── La rotation de l'écran, lue sans rien toucher ────────────────────────────
# La dalle de ce kiosque se pose à l'envers : « normal » est chez nous un écran
# tête en bas. Ce réglage a vécu hors du dépôt (raspi-config / config.txt) et il
# s'est effacé sans laisser de trace ; le diagnostic doit donc le montrer, sinon
# le « pourquoi l'écran est à l'envers ? » retombe sur l'humain.

DALLE_DROITE = """Screen 0: minimum 320 x 200, current 800 x 480, maximum 7680 x 7680
HDMI-1 connected primary 800x480+0+0 (normal left inverted right x axis y axis) 154mm x 86mm
DVI-0 disconnected (normal left inverted right x axis y axis)
"""

DALLE_TOURNEE = """Screen 0: minimum 320 x 200, current 480 x 800, maximum 7680 x 7680
HDMI-1 connected primary 480x800+0+0 (inverted right normal left x axis y axis) 154mm x 86mm
"""


def test_dalle_remise_droite_est_signalee_et_reparee(tmp_path):
    """Le diagnostic ne se contente pas du constat : il donne la commande exacte
    et, si X refuse (panneau DSI), la solution firmware — sinon on cherche une
    heure dans raspi-config ce que deux lignes résolvent."""
    sortie = run_doctor(tmp_path, xrandr_etat=DALLE_DROITE)
    assert "à l'envers du souhaité" in sortie, sortie
    assert "HDMI-1 en normal" in sortie, "la sortie fautive et son sens actuel"
    assert "xrandr --output HDMI-1 --rotate inverted" in sortie
    assert "display_hdmi_rotate=2" in sortie
    assert "KO 0" in sortie, "un écran mal tourné gêne, il ne bloque pas le rapport"


def test_dalle_deja_a_lenvers_du_bon_sens_ne_signale_rien(tmp_path):
    sortie = run_doctor(tmp_path, xrandr_etat=DALLE_TOURNEE)
    assert "écran dans le sens demandé" in sortie, sortie
    assert "à l'envers du souhaité" not in sortie
    assert "KO 0" in sortie


def test_le_sens_demande_par_env_est_celui_verifie(tmp_path):
    """Avec METEOPI_ECRAN_ROTATION=none dans .env, c'est « droit » qu'il faut
    attendre : sinon le doctor crie sur un écran voulu normal."""
    sortie = run_doctor(tmp_path, xrandr_etat=DALLE_TOURNEE,
                        env_text="METEOPI_ECRAN_ROTATION=none\n")
    assert "le kiosque veut « normal »" in sortie, sortie
    assert "xrandr --output HDMI-1 --rotate normal" in sortie

    sortie = run_doctor(tmp_path, xrandr_etat=DALLE_DROITE,
                        env_text="METEOPI_ECRAN_ROTATION=none\n")
    assert "écran dans le sens demandé" in sortie


def test_reglage_inconnu_ne_fait_pas_planter_le_diagnostic(tmp_path):
    """Un .env tapé de mémoire. Le doctor replie sur le défaut du dépôt, comme
    kiosk.sh, et le rapport doit finir — un diagnostic qui meurt n'en est pas un."""
    for valeur in ("gauche", "180", "inverted "):
        sortie = run_doctor(tmp_path / valeur.replace(" ", "_"),
                            xrandr_etat=DALLE_TOURNEE,
                            env_text=f"METEOPI_ECRAN_ROTATION={valeur}\n")
        assert "Verdict" in sortie
        assert "écran dans le sens demandé" in sortie, f"{valeur} devait replier sur inverted"
