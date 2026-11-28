"""Audit de layout du dashboard à 800×480 : débordements, zones tactiles, rendu."""
import json
import sys

from playwright.sync_api import sync_playwright

URL = "http://localhost:8000"
W, H = 800, 480
MIN_TAP = 40  # px, cible tactile minimale

report = []


def check(name: str, ok: bool, detail: str = "") -> None:
    report.append({"check": name, "ok": ok, "detail": detail})


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": W, "height": H})
    page.goto(URL, wait_until="networkidle")
    page.wait_for_function(
        "document.getElementById('temp').textContent !== '--°'", timeout=15000
    )
    page.wait_for_timeout(600)

    # 1. Pas de scroll : tout tient dans 800×480.
    dims = page.evaluate(
        "({sw: document.body.scrollWidth, sh: document.body.scrollHeight})"
    )
    check("pas de scroll horizontal", dims["sw"] <= W, f"scrollWidth={dims['sw']}")
    check("pas de scroll vertical", dims["sh"] <= H, f"scrollHeight={dims['sh']}")

    # 2. Chaque section visible est dans le viewport.
    boxes = page.evaluate(
        """() => {
      const ids = ['place','clock','date','refresh','now-icon','temp','now-label','feels',
                   'm-wind-val','m-hum-val','m-pres-val','m-uv-val','m-prec-val','m-sun-val',
                   'chart','days'];
      return Object.fromEntries(ids.map(id => {
        const r = document.getElementById(id).getBoundingClientRect();
        return [id, {x: r.x, y: r.y, w: r.width, h: r.height, bottom: r.bottom, right: r.right}];
      }));
    }"""
    )
    out_of_view = {k: v for k, v in boxes.items() if v["bottom"] > H + 0.5 or v["right"] > W + 0.5 or v["x"] < -0.5 or v["y"] < -0.5}
    check("toutes les sections dans l'écran", not out_of_view, json.dumps(out_of_view))

    # 3. Le graphique a une courbe et des libellés.
    chart = page.evaluate(
        """() => ({
      line: document.querySelectorAll('#chart .tline').length,
      bars: document.querySelectorAll('#chart .bar').length,
      labels: document.querySelectorAll('#chart .lbl').length,
      ext: document.querySelectorAll('#chart .ext').length,
    })"""
    )
    check("courbe tracée", chart["line"] == 1, str(chart))
    check("libellés d'heures présents", chart["labels"] >= 6, str(chart["labels"]))

    # 4. Jours : 6 boutons, zones tactiles >= 40 px, un seul sélectionné.
    days = page.evaluate(
        """() => [...document.querySelectorAll('.day')].map(b => {
      const r = b.getBoundingClientRect();
      return {w: r.width, h: r.height, sel: b.classList.contains('sel')};
    })"""
    )
    check("6 boutons de jours", len(days) == 6, str(len(days)))
    small = [d for d in days if d["h"] < MIN_TAP or d["w"] < MIN_TAP]
    check("zones tactiles >= 40 px", not small, json.dumps(days))
    check("un jour sélectionné", sum(d["sel"] for d in days) == 1)

    # 5. Interaction : toucher le 3e jour change la sélection et la courbe.
    before = page.evaluate("document.querySelector('.day.sel').dataset.date")
    page.click(".day:nth-child(3)")
    page.wait_for_timeout(300)
    after = page.evaluate("document.querySelector('.day.sel').dataset.date")
    check("toucher un jour change la sélection", before != after, f"{before} → {after}")

    # 6. L'horloge tourne.
    t1 = page.text_content("#clock")
    page.wait_for_timeout(1100)
    check("horloge qui tourne", page.text_content("#clock") != t1)

    # 7. Bandeau d'erreur caché en fonctionnement normal.
    banner_hidden = page.evaluate("document.getElementById('banner').classList.contains('hidden')")
    check("bandeau discret si tout va bien", banner_hidden)

    # Capture finale sur le jour sélectionné par défaut (aujourd'hui).
    page.click(".day:nth-child(1)")
    page.wait_for_timeout(300)
    page.screenshot(path="/workspaces/Dev/meteopi/docs/screenshot-800x480.png")
    browser.close()

fails = [r for r in report if not r["ok"]]
for r in report:
    print(("  ✔ " if r["ok"] else "  ✘ ") + r["check"] + (f" — {r['detail']}" if r["detail"] and not r["ok"] else ""))
print(f"\n{len(report) - len(fails)}/{len(report)} contrôles OK")
sys.exit(1 if fails else 0)
