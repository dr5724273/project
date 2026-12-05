"""Exercise an anonymous visitor's own disposable workload on the published release."""
import os
from playwright.sync_api import sync_playwright

SITE="https://cloudrescue-deepak-ops.twintortoise2.chatgpt.site"

def check():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
        page=browser.new_page()
        page.set_default_timeout(20000)
        try:
            page.goto(SITE+"/#hosted",wait_until="domcontentloaded")
            page.locator("#host-start").click()
            page.wait_for_function("document.querySelector('#host-phase')?.textContent.includes('revision 2')")
            page.locator("#host-fault").click()
            page.wait_for_function("document.querySelector('#host-trace')?.textContent.includes('HTTP 503')")
            page.reload(wait_until="domcontentloaded")
            page.locator("#host-restore").click()
            page.wait_for_function("document.querySelector('#host-message')?.textContent.includes('HTTP 200')")
            page.reload(wait_until="domcontentloaded")
            page.wait_for_function("document.querySelector('#host-phase')?.textContent.includes('Restored')")
            assert "Failure detected" in page.locator("#host-trace").inner_text()
            assert "Snapshot checksum verified" in page.locator("#host-trace").inner_text()
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            print("Public visitor created revision 2, observed HTTP 503, restored revision 1 and reopened the saved incident.")
        finally:
            browser.close()

if __name__=="__main__":
    check()
