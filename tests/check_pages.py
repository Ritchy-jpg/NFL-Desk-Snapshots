"""Read-only production smoke test, no cookies, credentials or account."""

import os
import re
import shutil
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


def check(url, head):
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if not chrome:
        raise RuntimeError("Chrome missing")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome)
        for route, tab, ids in (
            ("intel", "7", ("igame", "ilevel", "itopic", "ibrief")),
            ("early", "8", ("egame", "emode", "ekind", "elist")),
        ):
            page = browser.new_page(viewport={"width": 390, "height": 844})
            errors = []
            page.on("pageerror", lambda error: errors.append(error))
            response = page.goto(url + "#" + route, timeout=30000)
            if (
                not response.ok
                or page.locator("nav button.active").get_attribute("data-tab") != tab
            ):
                raise RuntimeError("missing live tab " + route)
            for name in ids:
                page.locator("#" + name).wait_for(state="visible", timeout=5000)
            if (
                errors
                or page.evaluate("document.documentElement.scrollWidth") > 390
                or head not in page.content()
            ):
                raise RuntimeError("layout or data error for " + route)
            print(f"::notice title=Pages::{route} rendered on cycle {head[:16]}")
            page.close()
        browser.close()


if __name__ == "__main__":
    url = "https://ritchy-jpg.github.io/NFL-Desk-Snapshots/?check=" + str(
        int(os.environ["GITHUB_RUN_ID"])
    )
    with urlopen(url, timeout=15) as response:
        page = response.read(32_000_001)
    if len(page) > 32_000_000:
        raise ValueError("unexpected page size")
    heads = [
        re.search(
            rb'"head":"([a-f0-9]{64})"', page.split(marker, 1)[1].split(end, 1)[0]
        )[1]
        for marker, end in (
            (b"const d=", b";\nconst $="),
            (b"/*INTEL:START*/", b"/*INTEL:END*/"),
            (b"/*EARLY:START*/", b"/*EARLY:END*/"),
        )
    ]
    if len(set(heads)) != 1:
        raise ValueError("inconsistent deployed journals")
    check(url, heads[0].decode())
