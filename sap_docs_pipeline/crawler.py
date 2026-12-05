import hashlib
import json
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup

USER_AGENT = "sap-docs-pipeline/0.1 (+internal docs indexer)"
TIMEOUT = 30


def normalize_url(url: str, keep_fragment: bool = False) -> str:
    parts = urlsplit(url)
    fragment = parts.fragment if keep_fragment else ""
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, fragment))


def within_base(url: str, base_url: str) -> bool:
    """True if url is on the same origin AND within the base URL's path scope.

    Base ending in '/' (directory): every path below it qualifies.
    Base pointing at a page (e.g. /ref/spec): only that exact path qualifies
    (fragments/queries ignored here, handled by normalize_url).
    """
    a, b = urlsplit(url), urlsplit(base_url)
    if (a.scheme, a.netloc) != (b.scheme, b.netloc):
        return False
    bp = b.path or "/"
    if bp.endswith("/"):
        return a.path.startswith(bp)
    return a.path == bp


def discover_links(html: str, base_url: str, keep_fragments: bool = False) -> list[str]:
    """All http(s) links on the page within the base URL's scope, deduped.

    Fragments are stripped unless keep_fragments is set — with hash-routed
    SPAs the fragment is the route, so each fragment URL is a distinct page.
    """
    soup = BeautifulSoup(html, "html.parser")
    links = set()
    for a in soup.find_all("a", href=True):
        u = normalize_url(urljoin(base_url, a["href"]), keep_fragment=keep_fragments)
        if u.startswith(("http://", "https://")) and within_base(u, base_url):
            links.add(u)
    return sorted(links)


def fetch(url: str) -> str:
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or resp.encoding
    return resp.text


def render(url: str, browser=None) -> str:
    from playwright.sync_api import sync_playwright

    if browser is not None:
        page = browser.new_page()
        try:
            page.goto(url, wait_until="networkidle", timeout=60_000)
            page.wait_for_selector("body", timeout=30_000)
            return page.content()
        finally:
            page.close()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(url, wait_until="networkidle", timeout=60_000)
            page.wait_for_selector("body", timeout=30_000)
            return page.content()
        finally:
            browser.close()


def crawl(url: str, pages_dir: Path, use_playwright: bool = False, browser=None) -> Path:
    html = render(url, browser=browser) if use_playwright else fetch(url)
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


def crawl_discover(start_url: str, pages_dir: Path, depth: int,
                   use_playwright: bool = False, keep_fragments: bool = False) -> None:
    """BFS crawl: start URL, then links discovered on each page up to `depth` rounds.

    Only links within the base URL's scope (same origin + path) are followed.
    The queue is persisted in
    pages_dir/queue.json so an interrupted run can resume. With
    keep_fragments=True, hash-routed SPA URLs (#/route) count as distinct
    pages and should be crawled with use_playwright=True.
    """
    pages_dir.mkdir(parents=True, exist_ok=True)
    queue_path = pages_dir / "queue.json"
    crawled_path = pages_dir / "crawled.json"
    crawled = set(json.loads(crawled_path.read_text(encoding="utf-8"))) if crawled_path.exists() else {
        json.loads(p.read_text(encoding="utf-8"))["url"]
        for p in pages_dir.glob("*.json")
        if p.name not in (queue_path.name, crawled_path.name)
    }
    queue = json.loads(queue_path.read_text(encoding="utf-8")) if queue_path.exists() else []
    if start_url not in crawled and not any(e["url"] == start_url for e in queue):
        queue.append({"url": start_url, "depth": 0})
    browser = None
    pw = None
    if use_playwright:
        from playwright.sync_api import sync_playwright

        pw = sync_playwright().start()
        browser = pw.chromium.launch()
    try:
        while queue:
            entry = queue.pop(0)
            url, d = entry["url"], entry["depth"]
            if url in crawled:
                continue
            path = crawl(url, pages_dir, use_playwright=use_playwright, browser=browser)
            crawled.add(url)
            crawled_path.write_text(json.dumps(sorted(crawled), ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"crawled {url} -> {path.name} (depth {d})")
            if d < depth:
                for link in discover_links(path.read_text(encoding="utf-8"), start_url,
                                           keep_fragments=keep_fragments):
                    if link not in crawled and not any(e["url"] == link for e in queue):
                        queue.append({"url": link, "depth": d + 1})
            queue_path.write_text(json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        if browser is not None:
            browser.close()
        if pw is not None:
            pw.stop()
