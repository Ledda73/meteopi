"""Garde-fous du lanceur de kiosque (kiosk/kiosk.sh) et de son unité systemd.

Panne remontée sur le terrain : le kiosque tourne « un moment », puis l'écran
affiche « 127.0.0.1 a refusé de se connecter » et l'unité se retrouve
`inactive (dead)` — avec des « logs vides », parce que `journalctl -u` (journal
système) ne montre jamais un service utilisateur.

Ce que ces tests verrouillent :

1. Une unité `Restart=always` qui finit `inactive (dead)` n'a pas crashé :
   quelqu'un l'a arrêtée. Le coupable était `PartOf=graphical-session.target`.
2. Chromium ne recharge jamais une page tout seul : sans API, kiosk.sh doit
   viser offline.html (qui se recharge), et non le dashboard mort.
3. La mort de Chromium doit être ÉCRITE : code, signal, durée de la session.
   Sans cela, « au bout d'un moment ça replante » reste indécidable.
4. Une valeur non entière dans le backoff tuait bash (erreur arithmétique =
   fatale en non interactif) : le kiosque mourait là, code 1, sans un mot.
5. Le backoff ne doit pas rendre le kiosque sourd au SIGTERM : sinon systemd
   (TimeoutStopSec=20) tue à l'électricité et le journal reste muet.
"""

import os
import stat
import subprocess
import time
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
KIOSK_SH = ROOT_DIR / "kiosk" / "kiosk.sh"
UNIT_SRC = (ROOT_DIR / "kiosk" / "weather-kiosk.service").read_text(encoding="utf-8")

# Faux Chromium : note les arguments reçus, puis rend le code demandé.
STUB_CHROMIUM = """\
#!/usr/bin/env bash
. "$STUB_ENV"
n=$(( $(cat "$STUB_DIR/n") + 1 ))
echo "$n" > "$STUB_DIR/n"
printf '%s\\n' "$@" > "$STUB_DIR/args.$n"
exit "$CHROME_CODE"
"""


def run_kiosk(tmp_path: Path, *, api_up: bool, chrome_code: int = 0, wait_for: str = "",
                wait_flag: str = ""):
    """Lance kiosk.sh avec un faux Chromium, attend `wait_for` dans le log, stoppe.

    kiosk.sh est une boucle infinie : on l'arrête par SIGTERM, exactement ce
    que fait `systemctl --user stop` — ce qui teste au passage le message
    qui distingue un arrêt d'un crash.
    """
    stub_dir = tmp_path / "stub"
    stub_dir.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    (home / ".meteopi-kiosk").mkdir()
    (home / ".meteopi-kiosk" / "keepme").write_text("profil", encoding="utf-8")

    (tmp_path / "n").write_text("0", encoding="utf-8")
    (tmp_path / "scenario.sh").write_text(f'CHROME_CODE="{chrome_code}"\n', encoding="utf-8")
    chromium = stub_dir / "chromium"
    chromium.write_text(STUB_CHROMIUM, encoding="utf-8")
    chromium.chmod(chromium.stat().st_mode | stat.S_IEXEC)
    curl = stub_dir / "curl"
    curl.write_text("#!/usr/bin/env bash\nexit 0\n" if api_up
                    else "#!/usr/bin/env bash\nexit 7\n", encoding="utf-8")
    curl.chmod(curl.stat().st_mode | stat.S_IEXEC)

    env = {
        **os.environ,
        "PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(home),
        "STUB_DIR": str(tmp_path),
        "STUB_ENV": str(tmp_path / "scenario.sh"),
        "METEOPI_LOG_DIR": str(tmp_path / "state"),
        "METEOPI_PAUSE_MIN": "0",   # boucle autrement éternelle (entiers : voir le test « non entier »)
        "METEOPI_PAUSE_MAX": "1",
        "DISPLAY": ":0",
    }
    log_file = tmp_path / "state" / "kiosk.log"
    proc = subprocess.Popen(
        ["bash", str(KIOSK_SH)], env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 15
    log = ""
    try:
        while time.time() < deadline:
            if log_file.exists():
                log = log_file.read_text(encoding="utf-8")
            if wait_for and wait_for not in log:
                time.sleep(0.05); continue
            if wait_flag and not any(
                wait_flag in p.read_text(encoding="utf-8") for p in tmp_path.glob("args.*")
            ):
                time.sleep(0.05); continue
            if not wait_for and not wait_flag and "Chromium démarre" in log:
                break
            break
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:  # pragma: no cover
            proc.kill()

    if log_file.exists():
        log = log_file.read_text(encoding="utf-8")
    launches = [
        p.read_text(encoding="utf-8").splitlines()
        for p in sorted(tmp_path.glob("args.*"), key=lambda p: int(p.suffix[1:]))
    ]
    return {"log": log, "launches": launches, "home": home}


# ── harnais « environnement hostile » ────────────────────────────────────────
# Contrairement à run_kiosk, ce harnais repart d'un compteur à zéro : le test
# des valeurs non entières réutilisait les « args.N » du scénario précédent et
# comptait comme relances des lancements déjà faits. Un test qui passe sans
# rien vérifier ne verrouille rien — c'est exactement comment la panne est
# revenue. Ici, stderr est aussi capturé : une erreur arithmétique doit être
# visible, pas noyée dans DEVNULL.

def kiosk_hote(tmp_path: Path, env_sur: dict, *, chrome_code: int = 0, api_up: bool = True):
    d = tmp_path / "hote"
    stub, home = d / "stub", d / "home"
    stub.mkdir(parents=True)
    home.mkdir()
    (d / "n").write_text("0", encoding="utf-8")
    (d / "scenario.sh").write_text(f'CHROME_CODE="{chrome_code}"\n', encoding="utf-8")

    chromium = stub / "chromium"
    chromium.write_text(STUB_CHROMIUM, encoding="utf-8")
    chromium.chmod(chromium.stat().st_mode | stat.S_IEXEC)
    curl = stub / "curl"
    curl.write_text("#!/usr/bin/env bash\nexit 0\n" if api_up
                    else "#!/usr/bin/env bash\nexit 7\n", encoding="utf-8")
    curl.chmod(curl.stat().st_mode | stat.S_IEXEC)

    env = {
        **os.environ,
        "PATH": f"{stub}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(home),
        "STUB_DIR": str(d),
        "STUB_ENV": str(d / "scenario.sh"),
        "METEOPI_LOG_DIR": str(d / "state"),
        "DISPLAY": ":0",
        **env_sur,
    }
    stderr_file = d / "stderr.log"
    proc = subprocess.Popen(
        ["bash", str(KIOSK_SH)], env=env,
        stdout=subprocess.DEVNULL, stderr=open(stderr_file, "w", encoding="utf-8"),
        start_new_session=True,   # notre SIGTERM doit viser le kiosque, pas la salle
    )
    return {"proc": proc, "dir": d, "log_file": d / "state" / "kiosk.log",
            "stderr_file": stderr_file}


def journal(r) -> str:
    return r["log_file"].read_text(encoding="utf-8") if r["log_file"].exists() else ""


def attends_kiosque(r, motif: str, *, deadline_s: float = 12.0) -> str:
    """Le journal jusqu'à voir `motif`. Si le kiosque meurt avant, échec immédiat
    avec journal + stderr : c'est la panne cherchée, elle doit être citée."""
    fin = time.monotonic() + deadline_s
    while time.monotonic() < fin:
        log = journal(r)
        if motif in log:
            return log
        code = r["proc"].poll()
        if code is not None:
            pytest.fail(f"le kiosque est mort (code {code}) avant « {motif} »\n"
                        f"— journal —\n{log}\n— stderr —\n"
                        f"{r['stderr_file'].read_text(encoding='utf-8')}")
        time.sleep(0.05)
    pytest.fail(f"« {motif} » jamais paru après {deadline_s} s\n— journal —\n{journal(r)}")


def stop_kiosque(r, *, timeout_s: float = 5.0):
    """SIGTERM, comme « systemctl --user stop ». Renvoie (code, latence en s) :
    la latence est la mesure qui dit si systemd aurait le temps de demander."""
    r["proc"].terminate()
    t0 = time.monotonic()
    try:
        rc = r["proc"].wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        r["proc"].kill()
        r["proc"].wait(timeout=timeout_s)
        rc = None
    latence = time.monotonic() - t0
    if r["proc"].poll() is None:  # pragma: no cover
        r["proc"].kill()
    return rc, latence


def nettoie(r):
    if r["proc"].poll() is None:
        r["proc"].kill()
        try:
            r["proc"].wait(timeout=5)
        except subprocess.TimeoutExpired:  # pragma: no cover
            pass


# ── 1. L'unité ne doit plus pouvoir être stoppée par la session graphique ────

def test_unite_ne_depend_plus_de_la_session_graphique():
    """PartOf propageait l'arrêt de graphical-session.target → « inactive (dead) »,
    et Restart=always ne peut rien contre un arrêt demandé."""
    assert "PartOf=graphical-session.target" not in UNIT_SRC
    assert "WantedBy=default.target" in UNIT_SRC
    assert "After=graphical-session.target" in UNIT_SRC  # l'ordre reste propre


def test_unite_ne_peut_plus_etre_verrouillee_en_failed():
    """Quelques départs trop rapides ne doivent pas verrouiller le kiosque."""
    assert "StartLimitIntervalSec=0" in UNIT_SRC


def test_unite_survit_a_une_tuerie_oom():
    """Sans OOMPolicy=continue, un enfant tué par l'OOM killer arrêtait l'unité."""
    assert "OOMPolicy=continue" in UNIT_SRC


def test_l_unite_dit_ou_lire_les_logs():
    """`journalctl -u weather-kiosk` répond « No entries » : c'est un --user."""
    assert "journalctl --user -u weather-kiosk" in UNIT_SRC


# ── 2. Jamais d'écran figé sur une page morte ───────────────────────────────

def test_api_vive_le_kiosque_navigue_sur_le_dashboard(tmp_path):
    r = run_kiosk(tmp_path, api_up=True, wait_for="Chromium démarre")
    assert r["launches"], "Chromium n'a jamais été lancé"
    assert r["launches"][0][-1] == "http://127.0.0.1:8000/"
    assert "--kiosk" in r["launches"][0]


def test_api_morte_le_kiosque_navigue_sur_la_page_de_repli(tmp_path):
    """Le cœur du correctif : une page qui se recharge elle-même, pas une page
    d'erreur Chromium que plus personne ne quitte."""
    r = run_kiosk(tmp_path, api_up=False, wait_for="API injoignable")
    cible = r["launches"][0][-1]
    assert "offline.html" in cible
    assert "u=http%3A%2F%2F127.0.0.1%3A8000%2F" in cible
    assert "API injoignable" in r["log"]


def test_la_page_de_repli_existe_et_se_recharge():
    page = (ROOT_DIR / "kiosk" / "offline.html").read_text(encoding="utf-8")
    assert "api/health" in page
    assert "location.replace" in page


# ── 3. Chaque mort de Chromium laisse une trace lisible ─────────────────────

def test_signal_9_est_nomme_avec_sa_cause_probable(tmp_path):
    r = run_kiosk(tmp_path, api_up=True, chrome_code=137, wait_for="signal 9")
    assert "signal 9" in r["log"]
    assert "soupçon d'OOM" in r["log"]


def test_sortie_codee_est_ecrite(tmp_path):
    r = run_kiosk(tmp_path, api_up=True, chrome_code=3, wait_for="code 3")
    assert "Chromium sorti avec le code 3" in r["log"]


def test_arret_par_systemd_ne_ressemble_pas_a_un_crash(tmp_path):
    """Prochaine fois que l'unité passe en « dead », le log doit le dire."""
    r = run_kiosk(tmp_path, api_up=True, wait_for="Chromium démarre")
    assert "arrêt demandé par systemd" in r["log"]


def test_crashe_loop_reinitialise_le_profil_et_desactive_le_gpu(tmp_path):
    """Trois morts coup sur coup : profil et GPU soupçonnés, on assainit."""
    r = run_kiosk(tmp_path, api_up=True, chrome_code=137, wait_for="profil supprimé",
                  wait_flag="--disable-gpu")
    assert not (r["home"] / ".meteopi-kiosk").exists()
    assert any("--disable-gpu" in args for args in r["launches"][1:])


def test_valeurs_non_entieres_ne_tuent_pas_le_kiosque(tmp_path):
    """Regle attrapee en testant : une valeur non entiere dans $(( )) est une
    erreur arithmetique FATALE pour bash non interactif. Le kiosque mourrait
    sans rien ecrire, juste apres son premier lancement de Chromium.

    Tous les reglages sont passes en pourri : flottant, texte, negative,
    notation scientifique. Le test Echoue si le kiosque meurt, s'il se tait sur
    ce qu'il a corrige, ou si bash crache une erreur arithmetique sur stderr."""
    r = kiosk_hote(tmp_path, {
        "METEOPI_PAUSE_MIN": "0.5",
        "METEOPI_PAUSE_MAX": "zéro",
        "METEOPI_CRASH_AFTER": "20s",
        "METEOPI_CRASH_STREAK": "-1",
        "METEOPI_LOG_MAX_BYTES": "1e6",
    })
    try:
        # « pause=$((pause * 2)) » s'execute juste apres le premier lancement :
        # c'est la que le script s'arretait, code 1, sans un mot.
        log = attends_kiosque(r, "nouvelle tentative dans")
        assert "pas un entier" in log, "les valeurs rejetées doivent être annoncées"
        for fautif in ("0.5", "zéro", "20s", "-1", "1e6"):
            assert fautif in log, f"{fautif} aurait dû être nommé dans le journal"

        # et surtout : le kiosque relance, avec des pauses redevenues entières
        fin = time.monotonic() + 12
        vus = 0
        while time.monotonic() < fin:
            vus = len(list(r["dir"].glob("args.*")))
            if vus >= 2:
                break
            time.sleep(0.1)
        assert vus >= 2, "le kiosque est mort au premier lancement"
        assert "dans 6 s" in journal(r), "le backoff doit être en secondes entières"
    finally:
        stop_kiosque(r)
        nettoie(r)

    stderr = r["stderr_file"].read_text(encoding="utf-8")
    assert "arithmetic" not in stderr.lower(), f"erreur arithmétique : {stderr}"
    assert "syntax error" not in stderr.lower(), f"erreur de syntaxe : {stderr}"


def test_reglages_hors_limites_sont_bases_et_dits(tmp_path):
    """« METEOPI_PAUSE_MAX=99999999999999999999 » ne doit ni déborder la
    comparaison ni faire patienter un siècle : on borne, et on le dit."""
    r = kiosk_hote(tmp_path, {
        "METEOPI_PAUSE_MIN": "99999999999999999999",   # 20 chiffres : « [ -gt » déborde
        "METEOPI_PAUSE_MAX": "0",
        "METEOPI_CRASH_STREAK": "0",
    })
    try:
        log = attends_kiosque(r, "nouvelle tentative dans")
        assert "hors limites" in log, "le rejet doit être nommé"
        assert "au-dessus de" in log, "PAUSE_MIN > PAUSE_MAX doit être signalé"
        # Les deux sont bornés à 3600 puis rendus cohérents : la valeur est
        # extrême mais entière, et le script est toujours vivant pour en parler.
        assert "dans 3600 s" in log
        assert r["proc"].poll() is None
    finally:
        stop_kiosque(r)
        nettoie(r)


def test_dash_url_invalide_est_dite_et_repliee(tmp_path):
    """Un DASH_URL sans schéma (virgule ou guillemet de trop dans .env) envoyait
    le kiosque sur offline.html pour l'éternité, sans un mot d'explication."""
    r = kiosk_hote(tmp_path, {"DASH_URL": "127.0.0.1:8000/"})
    try:
        log = attends_kiosque(r, "démarrage du kiosque")
        assert "n'est pas une URL" in log
        assert "cible : http://127.0.0.1:8000/" in log
    finally:
        stop_kiosque(r)
        nettoie(r)


def test_arret_pendant_le_backoff_ne_wait_pas_la_fin_du_sleep(tmp_path):
    """Le piege de « sleep 30 » en avant-plan : bash est sourd au SIGTERM
    jusqu'a la fin du sleep. systemd (TimeoutStopSec=20) finit par tuer a
    l'electricite — et le journal ne dit toujours pas pourquoi l'unite est
    « inactive (dead) ». L'arret doit donc etre servi en secondes, pas en
    minutes, meme avec un backoff de deux minutes en cours."""
    r = kiosk_hote(tmp_path, {"METEOPI_PAUSE_MIN": "60", "METEOPI_PAUSE_MAX": "120"})
    try:
        log = attends_kiosque(r, "nouvelle tentative dans")
        assert "dans 120 s" in log, "le backoff doit être en cours, et long"
        rc, latence = stop_kiosque(r)
        assert latence < 2.0, f"SIGTERM servi après {latence:.1f} s : systemd tuerait avant"
        assert rc == 0, "un arrêt demandé doit finir en code 0, pas en crash"
        assert "arrêt demandé par systemd" in journal(r)
    finally:
        nettoie(r)


def test_le_fichier_de_log_tourne_sans_grossir_sans_limite(tmp_path):
    """Un kiosque tourne des mois : au-delà du seuil, l'ancien log devient .log.1."""
    etat = tmp_path / "state"
    etat.mkdir()
    (etat / "kiosk.log").write_text("x" * 5000, encoding="utf-8")
    (tmp_path / "n").write_text("0", encoding="utf-8")
    env_kiosk = {
        **os.environ,
        "PATH": f"{tmp_path / 'stub'}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(tmp_path / "home"), "STUB_DIR": str(tmp_path),
        "STUB_ENV": str(tmp_path / "scenario.sh"), "METEOPI_LOG_DIR": str(etat),
        "METEOPI_LOG_MAX_BYTES": "200", "METEOPI_PAUSE_MIN": "0",
        "METEOPI_PAUSE_MAX": "1", "DISPLAY": ":0",
    }
    # Le stub n'existe pas encore dans ce scénario : on arrête dès le log tourné.
    proc = subprocess.Popen(["bash", str(KIOSK_SH)], env=env_kiosk,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 10
    try:
        while time.time() < deadline:
            if (etat / "kiosk.log.1").exists():
                break
            time.sleep(0.05)
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    assert (etat / "kiosk.log.1").exists()
    assert len((etat / "kiosk.log").read_text(encoding="utf-8")) < 5000
