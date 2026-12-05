import hashlib
import json
from pathlib import Path

import requests

USER_AGENT = "sap-docs-pipeline/0.1 (+internal docs indexer)"
TIMEOUT = 30


def fetch(url: str) -> str:
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or resp.encoding
    return resp.text


def render(url: str) -> str:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(url, wait_until="networkidle", timeout=60_000)
            page.wait_for_selector("body", timeout=30_000)
            return page.content()
        finally:
            browser.close()


def crawl(url: str, pages_dir: Path, use_playwright: bool = False) -> Path:
    html = render(url) if use_playwright else fetch(url)
    digest = hashlib.sha256(html.encode("utf-8")).hexdigest()
    pages_dir.mkdir(parents=True, exist_ok=True)
    out = pages_dir / f"{digest}.html"
    if not out.exists():
        out.write_text(html, encoding="utf-8")
    meta_path = pages_dir / f"{digest}.json"
    meta = {"url": url, "sha256": digest, "file": out.name}
    if not meta_path.exists():
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return out
