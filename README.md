# sap-docs-pipeline

Crawlt Dokumentationsseiten, entfernt automatisch wiederkehrende Inhalte
(Menüs, Header, Footer), chunked den Hauptinhalt und baut einen lokalen
SQLite/FTS5-Suchindex.

## Nutzung

```bash
pip install -r requirements.txt

# 1. Seite(n) crawlen (einmalig oder als Cronjob)
python -m sap_docs_pipeline crawl --url https://doku.local/seite --pages-dir pages
# für JavaScript-gerenderte Seiten:
python -m sap_docs_pipeline crawl --url https://doku.local/seite --render
# oder ganze Sitemap:
python -m sap_docs_pipeline crawl --sitemap https://doku.local/sitemap.xml
# oder rekursiv alle Links von einer Startseite — nur innerhalb der Basis-URL
# (gleiche Origin UND Pfad-Scope: Basis https://x/ref/spec => nur /ref/spec,
#  Basis https://x/docs/ => alles unter /docs/):
python -m sap_docs_pipeline crawl --url https://go.dev/ref/spec --discover --depth 2
# Achtung: --keep-fragments auf seiten mit TOC-Ankern erzeugt eine URL pro Anker
# (bei Nicht-SPA-Seiten ohne --keep-fragments crawlen, Fragment wird gestrippt)
# --depth = Anzahl Rekursionsrunden (Default 1): 0 = nur Startseite,
# 1 = Startseite + deren Links, 2 = zusätzlich Links der Links usw.
# Die Queue liegt in pages/queue.json, unterbrochene Läufe werden fortgesetzt.
# Hash-Routing (SPA): Fragment-URLs als eigene Seiten crawlen + rendern:
python -m sap_docs_pipeline crawl --url https://doku.local/app --discover --depth 2 --keep-fragments --render
# ohne --keep-fragments wird das Fragment abgeschnitten (Anker = dieselbe Seite)

# 2. Index bauen (erkennt wiederkehrende Blöcke über alle gecrawlten Seiten)
python -m sap_docs_pipeline index --pages-dir pages --db docs.db

# 3. Suchen
python -m sap_docs_pipeline search --db docs.db "Verprobellage anlegen" --limit 5
```

## Docker

Image bauen (enthält Pipeline, MCP-Server und Playwright/Chromium für `--render`):

```bash
docker build -t ghcr.io/mwildt/webcrawl:latest .
```

Wird automatisch bei Push auf `main` gebaut und nach GHCR publiziert
(`.github/workflows/docker-build.yml`, Tags: `latest` + kurzer SHA).

```bash
# MCP-Server (stdio) mit gemountetem Daten-Verzeichnis:
docker run --rm -i -v "$PWD/data:/data" -e DOCS_DB=/data/docs.db ghcr.io/mwildt/webcrawl:latest

# Pipeline-Kommandos im Container:
docker run --rm -v "$PWD/data:/data" ghcr.io/mwildt/webcrawl:latest \
  crawl --url https://doku.local/ --discover --depth 2 --pages-dir /data/pages
docker run --rm -v "$PWD/data:/data" ghcr.io/mwildt/webcrawl:latest \
  index --pages-dir /data/pages --db /data/docs.db
```

## MCP-Server

`mcp_server.py` stellt den Index als MCP-Server (stdio) bereit mit den Tools
`search_docs(query, limit)` und `index_stats()`. Datenbank-Pfad über die
Umgebungsvariable `DOCS_DB` (Standard: `docs.db`).

```bash
DOCS_DB=/pfad/zu/docs.db python -m sap_docs_pipeline.mcp_server
```

Client-Konfiguration (z. B. Claude Desktop / MCP-Clients):

```json
{
  "mcpServers": {
    "sap-docs": {
      "command": "python",
      "args": ["-m", "sap_docs_pipeline", "serve"],
      "env": { "DOCS_DB": "/pfad/zu/docs.db" }
    }
  }
}
```

### Per URL (Streamable HTTP)

Statt stdio kann der Server als HTTP-Endpoint laufen — der Agent bindet ihn
dann per URL ein:

```bash
# lokal:
DOCS_DB=/pfad/zu/docs.db python -m sap_docs_pipeline serve --transport streamable-http --port 8000
# im Container:
docker run --rm -p 8000:8000 -v "$PWD/data:/data" \
  -e DOCS_DB=/data/docs.db ghcr.io/mwildt/webcrawl:latest \
  serve --transport streamable-http --host 0.0.0.0 --port 8000
```

```json
{
  "mcpServers": {
    "sap-docs": { "url": "http://dein-host:8000/mcp" }
  }
}
```

Env-Alternativen: `MCP_TRANSPORT`, `MCP_HOST`, `MCP_PORT`.

## Wie die Boilerplate-Erkennung funktioniert

Beim Indexieren werden alle Textblöcke aller gecrawlten Seiten hashed.
Blöcke, die auf >= 80 % der Seiten vorkommen (Menüs, Footer, Banner),
werden als Boilerplate markiert und entfernt — zusammen mit den
klassischen Tags `nav/header/footer/aside`. Danach wird der
Hauptinhalt über das Element mit der höchsten Textdichte bei niedrigster
Linkdichte extrahiert.

## Chunking

Der bereinigte Inhalt wird an den Überschriften (h1–h4) in Abschnitte
geteilt, jeder Abschnitt mit ~400 Wörtern und 40 Wörtern Überlappung in
Chunks geschnitten. Jeder Chunk trägt `url`, `title` und den
Überschriften-Pfad als Metadaten.
