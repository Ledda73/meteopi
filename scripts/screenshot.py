"""Capture d'écran du dashboard à la résolution cible 800×480 (validation CSS)."""
from playwright.sync_api import sync_playwright

URL = "http://localhost:8000"
OUT = "/workspaces/Dev/meteopi/docs/screenshot-800x480.png"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 800, "height": 480}, device_scale_factor=1)
    page.goto(URL, wait_until="networkidle")
    # On attend que les données météo soient rendues (temp != "--°") et le clock lancé.
    page.wait_for_function(
        "document.getElementById('temp').textContent !== '--°'", timeout=15000
    )
    page.wait_for_timeout(800)
    page.screenshot(path=OUT)
    print("temp:", page.text_content("#temp"))
    print("label:", page.text_content("#now-label"))
    print("jours:", page.eval_on_selector_all(".day .d", "els => els.map(e => e.textContent)"))
    print("chart pts:", page.eval_on_selector_all("#chart .tline", "els => els.length"))
    browser.close()
print("OK ->", OUT)
