import hashlib
import re
from collections import Counter

from bs4 import BeautifulSoup

STATIC_TAGS = ("nav", "header", "footer", "aside", "script", "style", "noscript", "form")

MIN_BLOCK_CHARS = 40


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def block_signature(tag) -> str | None:
    text = normalize(tag.get_text(" ", strip=True))
    if len(text) < MIN_BLOCK_CHARS:
        return None
    return hashlib.sha1(f"{tag.name}|{text[:300]}".encode("utf-8")).hexdigest()


MAX_CONTENT_SHARE = 0.4


def find_boilerplate_signatures(pages_html: list[str], threshold: float = 0.8) -> set[str]:
    """Signatures of text blocks that recur on >= threshold of all pages.

    Blocks making up a large share of a page (the main content container)
    are never treated as boilerplate — otherwise near-duplicate pages
    (e.g. fragment variants of one page) would erase their own content.
    """
    n = len(pages_html)
    if n < 2:
        return set()
    counter: Counter[str] = Counter()
    for html in pages_html:
        soup = BeautifulSoup(html, "html.parser")
        page_text_len = len(normalize(soup.get_text(" ", strip=True)))
        if page_text_len == 0:
            continue
        for el in soup.find_all(True):
            text = normalize(el.get_text(" ", strip=True))
            if len(text) > MAX_CONTENT_SHARE * page_text_len:
                continue
            sig = block_signature(el)
            if sig:
                counter[sig] += 1
    return {sig for sig, count in counter.items() if count >= max(2, threshold * n)}


def _link_density(tag) -> float:
    text_len = len(tag.get_text(strip=True))
    if text_len == 0:
        return 1.0
    link_len = sum(len(a.get_text(strip=True)) for a in tag.find_all("a"))
    return link_len / text_len


def main_content(html: str) -> BeautifulSoup:
    """Return a soup reduced to the main content element (highest text, lowest link density)."""
    soup = BeautifulSoup(html, "html.parser")
    candidates = soup.find_all(["article", "main", "div", "section"])
    if not candidates:
        return soup
    best = max(
        candidates,
        key=lambda t: len(t.get_text(strip=True)) * (1.0 - _link_density(t)),
    )
    return BeautifulSoup(str(best), "html.parser")


def clean_html(html: str, boilerplate_sigs: set[str] | None = None) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for el in soup.find_all(STATIC_TAGS):
        el.decompose()
    if boilerplate_sigs:
        for el in soup.find_all(True):
            if block_signature(el) in boilerplate_sigs:
                el.decompose()
    return str(main_content(str(soup)))
