import argparse
import json
from pathlib import Path

from .boilerplate import clean_html, find_boilerplate_signatures
from .chunker import chunk_page
from .crawler import crawl, crawl_discover
from .indexer import Indexer


def cmd_crawl(args) -> None:
    if args.discover:
        crawl_discover(args.url, Path(args.pages_dir), depth=args.depth,
                       use_playwright=args.render, keep_fragments=args.keep_fragments)
        return
    urls = [args.url]
    if args.sitemap:
        import xml.etree.ElementTree as ET
        import requests

        xml = requests.get(args.sitemap, timeout=30).text
        root = ET.fromstring(xml)
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        urls = [u.text for u in root.iter(f"{ns}loc")]
    for url in urls:
        path = crawl(url, Path(args.pages_dir), use_playwright=args.render)
        print(f"crawled {url} -> {path.name}")


def cmd_index(args) -> None:
    pages_dir = Path(args.pages_dir)
    metas = sorted(p for p in pages_dir.glob("*.json")
                   if p.name not in ("queue.json", "crawled.json"))
    htmls = [pages_dir / m["file"] for m in (json.loads(p.read_text()) for p in metas)]
    raw = [p.read_text(encoding="utf-8") for p in htmls]

    from bs4 import BeautifulSoup

    def text_key(html: str) -> str:
        import re

        return re.sub(r"\s+", " ", BeautifulSoup(html, "html.parser").get_text(" ", strip=True)).lower()

    unique_raw = list({text_key(h): h for h in raw}.values())
    boilerplate = find_boilerplate_signatures(unique_raw, threshold=args.threshold)
    print(f"detected {len(boilerplate)} recurring boilerplate signatures")

    indexer = Indexer(Path(args.db))
    total = 0
    for meta, html in zip((json.loads(p.read_text()) for p in metas), raw):
        from bs4 import BeautifulSoup

        title = BeautifulSoup(html, "html.parser").title
        title = title.get_text(strip=True) if title else ""
        cleaned = clean_html(html, boilerplate)
        chunks = chunk_page(meta["url"], title, cleaned)
        added = indexer.add_chunks(chunks)
        total += added
        print(f"{meta['url']}: {added} chunks")
    print(f"index total: {indexer.count()} chunks in {args.db}")
    indexer.close()


def cmd_search(args) -> None:
    indexer = Indexer(Path(args.db))
    for hit in indexer.search(args.query, limit=args.limit):
        print(f"[{hit['score']:.3f}] {hit['title']} — {hit['section']}\n  {hit['url']}\n  {hit['text'][:200]}...\n")
    indexer.close()


def cmd_serve(args) -> None:
    from .mcp_server import main as serve_main

    serve_main(transport=args.transport, host=args.host, port=args.port)


def main() -> None:
    ap = argparse.ArgumentParser(prog="sap-docs-pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("crawl", help="crawl one URL, a sitemap, or discover links")
    c.add_argument("--url")
    c.add_argument("--sitemap")
    c.add_argument("--discover", action="store_true",
                   help="follow same-origin links from --url recursively")
    c.add_argument("--depth", type=int, default=1,
                   help="with --discover: how many link-discovery rounds (default 1)")
    c.add_argument("--keep-fragments", action="store_true",
                   help="with --discover: treat #fragment URLs as distinct pages "
                        "(hash-routed SPAs; combine with --render)")
    c.add_argument("--pages-dir", default="pages")
    c.add_argument("--render", action="store_true", help="use Playwright for JS-rendered pages")
    c.set_defaults(fn=cmd_crawl)

    i = sub.add_parser("index", help="detect boilerplate, chunk and index crawled pages")
    i.add_argument("--pages-dir", default="pages")
    i.add_argument("--db", default="docs.db")
    i.add_argument("--threshold", type=float, default=0.8)
    i.set_defaults(fn=cmd_index)

    s = sub.add_parser("search", help="query the index")
    s.add_argument("query")
    s.add_argument("--db", default="docs.db")
    s.add_argument("--limit", type=int, default=5)
    s.set_defaults(fn=cmd_search)

    v = sub.add_parser("serve", help="run the MCP server")
    v.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    v.add_argument("--host", default="127.0.0.1")
    v.add_argument("--port", type=int, default=8000)
    v.set_defaults(fn=cmd_serve)

    args = ap.parse_args()
    if args.cmd == "crawl" and not (args.url or args.sitemap):
        ap.error("crawl needs --url or --sitemap")
    if args.cmd == "crawl" and args.discover and not args.url:
        ap.error("--discover needs --url as base")
    args.fn(args)


if __name__ == "__main__":
    main()
