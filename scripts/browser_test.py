"""Exercise the public console through Chromium and save a real screenshot."""
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(root/"public"))) as http:
    Thread(target=http.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
            page=browser.new_page(viewport={"width":1440,"height":980})
            page.goto("http://127.0.0.1:"+str(http.server_port)+"/")
            page.wait_for_function("document.getElementById('health').textContent === 'Healthy'")
            page.locator("#drill").click()
            page.wait_for_function("document.getElementById('notice').textContent.includes('Recovered and verified')")
            page.locator("#filter").select_option("Browser lab")
            assert page.locator("#rows tr").count()==1
            page.locator("#rows button").click()
            assert "Verified revision 1" in page.locator("#trace").inner_text()
            page.locator("#filter").select_option("")
            page.locator("#period").select_option("0")
            page.locator("#probe").click()
            page.wait_for_function("document.getElementById('success').textContent.includes('/ 2')")
            page.locator("#theme").click()
            assert page.locator("body.light").count()==1
            page.locator("#theme").click()
            (root/"docs").mkdir(exist_ok=True)
            page.screenshot(path=str(root/"docs"/"dashboard.png"),full_page=True)
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            browser.close()
    finally:
        http.shutdown()
