import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from .indexer import Indexer

DB_PATH = Path(os.environ.get("DOCS_DB", "docs.db"))

mcp = FastMCP("sap-docs-search")


@mcp.tool()
def search_docs(query: str, limit: int = 5) -> list[dict]:
    """Durchsucht die indexierte SAP-Dokumentation per Volltext (BM25).

    Args:
        query: Suchbegriffe, z. B. "Verprobellage anlegen" oder "FB70".
        limit: Maximale Anzahl Treffer (Standard 5).

    Returns:
        Liste von Treffern mit url, title, section, score und text.
    """
    indexer = Indexer(DB_PATH)
    try:
        return indexer.search(query, limit=limit)
    finally:
        indexer.close()


@mcp.tool()
def index_stats() -> dict:
    """Liefert die Anzahl der indexierten Chunks und den Pfad der Datenbank."""
    indexer = Indexer(DB_PATH)
    try:
        return {"db": str(DB_PATH), "chunks": indexer.count()}
    finally:
        indexer.close()


if __name__ == "__main__":
    mcp.run()
