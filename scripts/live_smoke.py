"""Exercise an anonymous visitor's own disposable workload on the published release."""
import os
import re
from playwright.sync_api import expect, sync_playwright

SITE="https://cloudrescue-deepak-ops.twintortoise2.chatgpt.site"

def check():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
        page=browser.new_page()
        page.set_default_timeout(20000)
        try:
            page.goto(SITE+"/#hosted",wait_until="domcontentloaded")
            page.locator("#host-start").click()
            expect(page.locator("#host-phase")).to_contain_text("revision 2",timeout=20000)
            page.locator("#host-fault").click()
            expect(page.locator("#host-trace")).to_contain_text("HTTP 503",timeout=20000)
            page.reload(wait_until="domcontentloaded")
            page.locator("#host-restore").click()
            expect(page.locator("#host-message")).to_contain_text("HTTP 200",timeout=20000)
            page.reload(wait_until="domcontentloaded")
            expect(page.locator("#host-phase")).to_contain_text("Restored",timeout=20000)
            assert "Failure detected" in page.locator("#host-trace").inner_text()
            assert "Snapshot checksum verified" in page.locator("#host-trace").inner_text()
            page.set_viewport_size({"width":390,"height":844})
            expect(page.locator("#host-phase")).to_have_text(re.compile("Restored"))
            button=page.locator("#host-start").bounding_box()
            assert button and 0 <= button["x"] < button["x"]+button["width"] <= 390
            print("Public visitor created revision 2, observed HTTP 503, restored revision 1 and reopened the saved incident.")
        finally:
            browser.close()

if __name__=="__main__":
    check()
