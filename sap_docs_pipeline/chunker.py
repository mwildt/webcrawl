import re

from bs4 import BeautifulSoup

HEADING_TAGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4}


def html_to_sections(html: str) -> list[tuple[str, str]]:
    """Split cleaned HTML into (section_path, text) pairs along headings."""
    soup = BeautifulSoup(html, "html.parser")
    sections: list[tuple[str, str]] = []
    path: list[str] = []
    buf: list[str] = []

    def flush():
        text = re.sub(r"\n{3,}", "\n\n", "\n".join(buf)).strip()
        if text:
            sections.append((" > ".join(path), text))
        buf.clear()

    for el in soup.find_all(True):
        if el.name in HEADING_TAGS:
            level = HEADING_TAGS[el.name]
            flush()
            title = el.get_text(" ", strip=True)
            del path[level - 1:]
            path.append(title)
        elif el.name in ("p", "li", "td", "th", "pre", "blockquote"):
            text = el.get_text(" ", strip=True)
            if text:
                buf.append(text)
        elif el.name == "table":
            rows = [" | ".join(c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"]))
                    for tr in el.find_all("tr")]
            buf.append("\n".join(rows))
    flush()
    if not sections:
        text = soup.get_text("\n", strip=True)
        if text:
            sections.append(("", text))
    return sections


def chunk_text(text: str, max_words: int = 400, overlap_words: int = 40) -> list[str]:
    words = text.split()
    if len(words) <= max_words:
        return [text]
    chunks = []
    start = 0
    while start < len(words):
        end = min(start + max_words, len(words))
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start = end - overlap_words
    return chunks


def chunk_page(url: str, title: str, html: str) -> list[dict]:
    chunks = []
    for section_path, text in html_to_sections(html):
        for piece in chunk_text(text):
            chunks.append({
                "url": url,
                "title": title,
                "section": section_path,
                "text": piece,
            })
    return chunks
