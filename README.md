# Reference Check

Check whether the references in a scientific paper actually exist.

Drop a PDF into the browser. Reference Check finds the bibliography, splits it into individual
references, and looks each one up in scholarly databases: Crossref, OpenAlex, arXiv and ORCID.
A reference that no database finds can also be searched on the web by a **local LLM**. The LLM
runs on your machine in LM Studio.

The tool helps reviewers, editors and authors catch invented, mistyped or hallucinated citations,
such as a real-looking DOI that points to a different paper.

![Application Demo](docs/demo.gif)

## Features

- **Reference extraction from PDF.** It finds the "References" / "Bibliography" section, or reads
  the footnotes when a paper has none. It handles numbered and author-year lists and recognises
  common citation styles: APA, Harvard, MNRAS, AAS/A&A/ApJ, Chicago, MLA, IEEE, ACM, Vancouver,
  Nature/APS and others. DOI, arXiv id, URL, authors, year, title and journal are parsed out of
  each entry.
- **Existence check in four sources**, queried in order:
  1. **Crossref** recovers the title and DOI that the other sources search by.
  2. **OpenAlex** looks the work up by DOI, or by title when there is no DOI.
  3. **arXiv** finds preprints.
  4. **ORCID** finds the work in researchers' profiles.

  A record counts as found only when it matches the reference. If the first author of the
  reference is missing from the record's authors, you get a warning: a real DOI with different
  authors is a common sign of a fabricated citation.
- **LLM web search fallback.** A reference found in at most one source can be passed to a local
  LLM. The LLM searches the web through a local [SearXNG](https://github.com/searxng/searxng)
  instance and returns a verdict. The verdict is not trusted blindly: "found" stands only when the
  LLM cites a URL that a search really returned.
- **Choice of checks.** You pick which sources to use, and whether to run the source check, the
  LLM check, or both. Results appear reference by reference, with a summary of found / not found /
  uncertain.
- **Debug view** at `/debug`. It shows parsed fields, every HTTP exchange with each source, and
  the full LLM log.

## Privacy

- **The uploaded PDF never leaves your machine.** It is processed in memory and not stored.
- **Only short reference data is sent out.** Titles, DOIs, arXiv ids and author names go to the
  public scholarly APIs (Crossref, OpenAlex, arXiv, ORCID).
- **The LLM runs locally in LM Studio.** Its web searches go through your own SearXNG container
  to public search engines.

## Run with Docker

Requirements: [Docker Desktop](https://www.docker.com/products/docker-desktop/) and
[LM Studio](https://lmstudio.ai/). LM Studio is needed only for the LLM web search; the source
check works without it.

1. In LM Studio, load a model and start the server (Developer tab, port 1234). The LLM check uses
   tool calling, so pick a model that supports it, for example a recent Qwen model.
2. In this folder run:

   ```bash
   docker compose up --build
   ```

3. Open http://localhost:5000

This starts three containers: the frontend, the backend and the SearXNG web search. LM Studio is
the only part that runs outside Docker; the backend reaches it at `host.docker.internal:1234`.

On Linux, enable "Serve on Local Network" in LM Studio so the containers can reach it.

## Configuration

Copy `.env.example` to `.env` and uncomment what you need. Everything is optional. The most
useful settings:

| Variable | Purpose |
|---|---|
| `LLM_BASE_URL`, `LLM_MODEL` | Another LM Studio address, or a specific model. When `LLM_MODEL` is empty, the backend uses the model loaded in LM Studio. |
| `CONTACT_EMAIL` | Sent to Crossref and OpenAlex, which then serve you from their faster "polite pool". |
| `OPENALEX_API_KEY` | A free key from [openalex.org](https://openalex.org/settings/api). It raises the small anonymous daily budget tenfold. |
| `ORCID_CLIENT_ID`, `ORCID_CLIENT_SECRET` | Free public API credentials from [orcid.org](https://orcid.org/developer-tools). They raise the ORCID quota. ORCID also works without them. |
| `LLM_CHECK_MAX_FOUND_SOURCES` | Ask the LLM when a reference was found in at most this many sources (default 1). |
| `LOG_LEVEL` | `DEBUG` also logs every search result that the LLM sees. |

All variables, with their defaults, are listed in [.env.example](.env.example).

## Run without Docker (development)

Requirements: Python 3.11+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env

docker compose up -d searxng                                         # web search, http://localhost:8888
uvicorn backend.main:app --reload --reload-dir backend --port 8000   # backend
flask --app frontend run --debug --port 5000                         # frontend, http://localhost:5000
```

Run the quality checks:

```bash
ruff check . && ruff format --check .
mypy backend frontend
pytest
```

The tests do not use the network or a real LLM.

## How it works

Reference Check has two processes. The **Flask frontend** (port 5000) renders the pages and
forwards requests to the backend. The **FastAPI backend** (port 8000) runs all the logic. Its
endpoints are:

- `POST /references/extract`: PDF to a list of parsed references.
- `POST /references/verify`: one reference to a found / not found result for each source.
- `POST /references/llm-check`: one reference to an LLM web-search verdict, with its log.

Architecture, layering and coding conventions are described in [AGENTS.md](AGENTS.md).

## Status and limitations

- **Heuristic extraction.** References are extracted from the PDF text with heuristics, not with
  an LLM. Unusual layouts or citation styles can be split or parsed imperfectly.
- **"Not found" means the reference needs a closer look.** It does not prove the reference is
  fake: books, reports, theses and web pages are often missing from scholarly databases.
- **Planned:** Semantic Scholar as another source, and a **relevance check**, which would test
  whether the cited work actually supports the claim it is cited for.
- **Local use only.** The app has no authentication, and the bundled SearXNG has no rate limiter.
  Do not expose it to the internet.

## License

[MIT](LICENSE) © 2026 Oskar Goluda, Oliwier Goluda
