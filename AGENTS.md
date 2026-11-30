# AGENTS.md

Rules and context for AI agents (and humans) working on this repository.
Read this file before making changes. If a rule here conflicts with a request, ask before deviating.

## 1. Project

**Reference Check** lets a user upload a scientific paper (PDF). The app extracts the references,
looks each one up on the internet with the help of a **local LLM**, and reports for each reference:

1. **Existence**: does the cited work really exist (not hallucinated, not a fabricated DOI)?
2. **Relevance**: does the cited work actually support the claim it is cited for in the paper?

### Pipeline

```
User uploads PDF
  -> Flask frontend sends it to the backend
  -> backend: extract text from PDF
  -> backend: extract references + the sentences that cite them (LLM)
  -> for each reference:
       - look it up: Crossref, OpenAlex, arXiv, ORCID, Semantic Scholar (web search as fallback)
       - LLM compares the found record (title, abstract) with the citing sentence
       - result: exists / not found / ambiguous, and relevant / not relevant / unknown
  -> backend returns a report
  -> Flask frontend renders it
```

### Key design constraint

The local LLM has **no internet access**. The application does the searching (HTTP clients) and gives
the results to the LLM as context. The LLM only reasons over data we hand it. Never ask the LLM to
"know" whether a paper exists, always verify against a real source.

## 2. Stack

| Part | Technology |
|---|---|
| Language | Python 3.11+ |
| Backend | FastAPI + Uvicorn, Pydantic v2, pydantic-settings |
| Frontend | Flask (server-rendered Jinja templates) |
| HTTP client | httpx (async in backend) |
| PDF parsing | pypdf |
| Local LLM | LM Studio (OpenAI-compatible server, default `http://localhost:1234/v1`) |
| Reference sources | Crossref, OpenAlex, arXiv, ORCID, Semantic Scholar, general web search (fallback) |
| Web search | SearXNG in Docker (`docker-compose.yml`), the LLM's search tool |
| Tests | pytest, pytest-asyncio, respx (mocks httpx) |
| Quality | ruff (lint + format), mypy |

Dependencies: `requirements.txt` (runtime) and `requirements-dev.txt` (tooling).
Versions are pinned. Every new dependency must be added there with a pinned version.

## 3. Architecture

Two separate processes in one repository:

- **backend** (FastAPI, port 8000): all logic, the only part that talks to the LLM and external APIs.
- **frontend** (Flask, port 5000): UI only. Talks to the backend **exclusively** through
  `frontend/services/backend_client.py`. It must not import anything from `backend/`.

The backend is layered. Dependencies point **downwards only**:

```
api (routes)  ->  services  ->  clients (interfaces + implementations)
      \              |
       +-----> schemas (Pydantic DTOs), core (config, exceptions)
```

| Layer | Folder | Responsibility | Must NOT |
|---|---|---|---|
| API | `backend/api/` | HTTP: routing, validation, status codes, DI wiring | contain business logic |
| Schemas | `backend/schemas/` | Pydantic request/response/domain models | contain behaviour beyond validation |
| Services | `backend/services/` | Business logic and orchestration | import FastAPI, or concrete clients (use interfaces) |
| Clients | `backend/clients/` | Adapters to LLM and external APIs | contain business decisions |
| Core | `backend/core/` | Settings, shared exceptions | import from other backend layers |
| Prompts | `backend/prompts/` | LLM prompts as text files | be inlined as long strings in code |

Clients are defined as interfaces (`typing.Protocol`) in `base.py` files, with one file per
implementation. Services depend on the interface, so sources and LLM can be swapped or mocked in tests.
Wiring (creating concrete clients and injecting them) happens in one place: `backend/api/deps.py`.

## 4. Repository layout

Run everything from the repository root. `backend` and `frontend` are Python packages,
so imports are absolute: `from backend.services.check_service import CheckService`.

```
reference-check/
├── AGENTS.md
├── README.md
├── requirements.txt
├── requirements-dev.txt
├── docker-compose.yml           # local SearXNG (web search for the LLM check)
├── backend/
│   ├── main.py                  # create_app(), router registration
│   ├── core/                    # config.py (Settings), exceptions.py
│   ├── api/
│   │   ├── deps.py              # dependency injection / composition root
│   │   └── routes/              # one file per resource (references.py, verification.py)
│   ├── schemas/                 # document.py, reference.py, verification.py (later check.py)
│   ├── services/                # document_parser, reference_extractor, mnras_parser,
│   │                            # style_parsers, author_parsing, source_parsing,
│   │                            # citation_fields, footnote_extractor,
│   │                            # reference_extraction_service (PDF -> references);
│   │                            # reference_matcher, reference_verification_service
│   │                            # (reference -> found / not found per source);
│   │                            # llm_reference_check_service (LLM searches the web);
│   │                            # planned: check_service
│   ├── clients/
│   │   ├── llm/                 # base.py (interface), lmstudio.py
│   │   ├── sources/             # base.py (interface), http.py (shared rate-limited GET),
│   │   │                        # identifiers.py (ORCID iD helpers),
│   │   │                        # crossref.py, openalex.py, arxiv.py, orcid.py; planned:
│   │   │                        # semantic_scholar.py
│   │   └── web_search/          # base.py (interface), searxng.py: the LLM's search tool
│   └── prompts/                 # *.txt / *.md prompt templates
├── frontend/
│   ├── __init__.py              # create_app() Flask factory
│   ├── config.py
│   ├── routes/                  # Flask blueprints
│   ├── services/                # backend_client.py
│   ├── templates/               # Jinja templates (base.html + pages)
│   └── static/                  # css/, js/
└── tests/
    ├── backend/                 # mirrors backend/ structure
    └── frontend/
```

Implemented so far: uploading a PDF and listing its references
(`POST /references/extract` on the backend, upload page on the frontend). Extraction is heuristic
only (no LLM):
- `document_parser.py` returns the text and, per page, its lines with font size and height
  (from pypdf's `visitor_text`; the pieces it reports concatenate exactly to the page text).
- `reference_extractor.py` finds the last "References"/"Bibliography"/... heading ("Notes",
  "Endnotes", "Przypisy", ... only when there is none) and splits the section: numbered `[1]`,
  `1.`, author-year (surname first, initials first, Vancouver) or blank-line paragraphs.
  MNRAS-style lists are parsed by `mnras_parser.py` (with per-entry and list-level issues); every
  other entry by `style_parsers.py`, which recognises APA, Harvard, AAS/A&A/ApJ, Chicago (both
  systems), MLA, IEEE, ACM/CVPR, Vancouver/AMA/PLOS and APS/AIP/Nature. It reads identifiers first
  (`citation_fields.py`: DOI, arXiv id, URL, year, repairs of extraction damage such as detached
  accents), then the author list (`author_parsing.py`, accepted only when every part is a name) and
  the year, then splits title from source (`source_parsing.py`: journal, volume, issue, pages,
  proceedings venue). Unrecognised parts stay empty; type `unparsed` keeps whatever was found.
  `web` is a work with a URL and no journal.
- Without a references section, `footnote_extractor.py` reads the footnotes: per page the block
  of lines at the bottom set smaller than the body text above it (figure captions and headings in
  between are skipped, page numbers ignored), split by consecutive footnote numbers. "Ibid.",
  short notes, comments and repeats are left out and counted in the list-level issues.
- `reference_matcher.py` also matches an entry that could not be parsed when its raw text holds
  the record's first author, volume and first page.
Existence check of a single reference in Crossref, OpenAlex, arXiv and ORCID: `POST /references/verify`. After the
upload the page lists the references and `frontend/static/js/verify.js` checks them one by one
through the Flask proxy `POST /verify`, because the sources are rate limited (arXiv: one request
per 3 seconds, Crossref public pool: one per second).
Sources are queried **in order**, and a record that passed the matcher enriches the reference for
the later sources: Crossref (first) recovers the title of MNRAS-style references, which have none;
OpenAlex (second) looks the work up by DOI (an arXiv id is turned into its DataCite DOI
`10.48550/arXiv.<id>`) or searches by title, never by the raw citation; arXiv (last, the slowest)
can only search by title or arXiv id; ORCID (last) needs the DOI Crossref recovered, or a title.
ORCID is a registry of researchers: a work "exists" there when somebody holds it in their profile.
`OrcidSource` searches `doi-self:"<doi>"` (or `work-titles:"<title>"` without a DOI; that search is
unranked, so for a very common title the first `ORCID_MAX_RESULTS` profiles may not hold the work),
then reads `/{orcid}/works` and `/{orcid}/work/{put-code}` of the profiles found (title, contributors,
journal, date). The public API answers **anonymously** (12 requests/s, 25k reads/day per IP);
`ORCID_CLIENT_ID` + `ORCID_CLIENT_SECRET` (both, free public API credentials) make the backend fetch
a `/read-public` token once (it lives about 20 years) and raise the quota to 100k/day. The token
request is not recorded in the exchanges returned to the frontend; the `/works` listing is not
cached and its stored body is truncated, because it is large.
Records carry `author_orcids` (ORCID iDs from Crossref `author[].ORCID`, OpenAlex
`authorships[].author.orcid`, and the profiles found in ORCID), shown as links by `verify.js`.
After a match the service also sets `SourceCheck.warnings` when the reference's first author is not
among the record's authors (`author_mismatch` in `reference_matcher.py`, all sources): a real DOI
with other authors is a sign of an invented citation. It is a warning only; the status stays FOUND.
OpenAlex works without a key, but the anonymous daily budget is small (about $0.10, shared per IP;
a title search costs $0.001, a DOI lookup is free) and the search is then rejected with HTTP 429.
A free key in `OPENALEX_API_KEY` raises it tenfold; it is sent as `api_key` and masked in the
exchange returned to the frontend.
A checklist above the buttons ("Check with") picks the sources and whether the LLM may be used; all
are ticked by default. Crossref is ticked and disabled: it recovers the title and DOI the other
sources search by, so the backend always adds it. The browser sends the choice as repeated
`?source=<name>` on the Flask `POST /verify`, which forwards it to `POST /references/verify`
(omitted: all sources; an unknown name: 422). A source left out has no entry in the result and
does not count towards `needs_llm_check`. The source names the page offers are `SOURCES` in
`frontend/routes/pages.py`: keep it in step with `_get_sources()`. Unticking "LLM web search"
stops "Check references" from falling back to the LLM and disables "Check references LLM".
The choice is locked while a run is going.
Both checks start from buttons above the list (`frontend/static/js/checks.js`; `verify.js` and
`llm_check.js` only run and render one reference). One run at a time, one reference at a time;
"Stop" aborts the request in flight in the browser and starts no further reference (the backend
still finishes the abandoned request). "Check references" runs the source check above and, when
the backend sets `needs_llm_check` (found in at most `LLM_CHECK_MAX_FOUND_SOURCES` sources,
default 1), the LLM check for that reference too; the rule lives in
`ReferenceVerificationService`, not in the frontend. "Check references LLM" runs only the LLM check
(Flask proxy `POST /llm-check`, backend `POST /references/llm-check`), in which the local LLM
searches the web for each reference.
The LLM gets a `web_search` tool (OpenAI tool calling through LM Studio); the backend runs the
searches with a local SearXNG instance (`docker-compose.yml`, no key; it forwards queries to
Google, Bing, Brave, ...) and returns the results to the LLM, which ends with a JSON verdict
(`prompts/llm_reference_search.md`).
The verdict is not trusted on its own: `found` only stands when the LLM cites a URL that a search
actually returned (title and URL are then taken from that result), `not_found` only after at least
one successful search; otherwise the result is `unknown`. Every step (reasoning, searches with
their results, answer, problems) is returned in `steps` and shown as the "LLM log", and written to
the backend log (`LOG_LEVEL`, DEBUG adds each search result).
Rejected search options: DuckDuckGo directly (no API, answers automated queries with a captcha)
and the Brave Search API (no free plan since February 2026, card required).
Not implemented yet: Semantic Scholar and the LLM relevance check.

Adding a source: implement `ReferenceSource` (`clients/sources/base.py`) in its own file and append
it in `_get_sources()` in `backend/api/deps.py` (mind the order). Services and frontend need no
change; a source only returns candidate records, `services/reference_matcher.py` decides which
one is the cited work.
Every Python package directory needs an `__init__.py`.
When you add a file, put it in the folder that matches its responsibility (section 3).
Do not create new top-level folders without asking.

## 5. Running locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

# Terminal 1: LM Studio -> load a model -> Developer tab -> Start Server
# Web search for the LLM check (Docker Desktop must be running):
docker compose up -d searxng                                         # http://localhost:8888
# Terminal 2: backend
uvicorn backend.main:app --reload --reload-dir backend --port 8000   # watch only backend/, not .venv
# Terminal 3: frontend
flask --app frontend run --debug --port 5000
```

Quality checks (run before finishing any task):

```bash
ruff check . && ruff format --check .
mypy backend frontend
pytest
```

## 6. Coding rules

### General
- Code, comments, identifiers, commit messages and docs are in **English**.
- Follow PEP 8 naming: `snake_case` for functions, variables, modules; `PascalCase` for classes;
  `UPPER_SNAKE_CASE` for constants. Private members start with `_`.
- **Type hints everywhere**: all function parameters and return types. `mypy --strict` must pass.
  Do not use `Any` unless unavoidable, and explain why in a comment.
- Prefer small functions and single-responsibility modules. If a file grows past ~300 lines, split it.
- Use `pathlib.Path` for paths, `logging` (not `print`) for diagnostics, f-strings for formatting.
- Imports at the top of the file, sorted by ruff. No wildcard imports.
- No comments: names of variables, constants and small functions carry the intent instead.
  Docstrings stay. Tool directives (`# type: ignore[...]`, `# noqa`) are not comments.
- No dead code or speculative features. Implement what the task needs.

### Backend
- Route handlers are thin: validate input, call one service, return a schema.
- Use `async def` for anything that does I/O (HTTP, LLM calls). Use `httpx.AsyncClient`, never `requests`.
  Do not call blocking code inside `async def` (PDF parsing with pypdf is blocking: run it with
  `asyncio.to_thread`).
- Use Pydantic models for all data crossing a boundary (API, LLM output, external API responses).
  Never pass raw `dict` between layers.
- Inject dependencies via FastAPI `Depends` and constructor arguments. No global mutable state,
  no creating clients inside services.
- Configuration comes only from `backend/core/config.py` (pydantic-settings, env vars / `.env`).
  No hard-coded URLs, keys, or model names in code.
- Define domain exceptions in `core/exceptions.py`; services raise them, the API layer maps them to
  HTTP responses. Do not raise `HTTPException` outside `api/`.
- Do not swallow exceptions (`except: pass`). Catch specific exceptions only.
- Per-reference failures (one source down, LLM returned garbage) must not abort the whole check:
  record the failure in that reference's result and continue.

### LLM usage
- Prompts live in `backend/prompts/` as files, not inline in code.
- Ask the LLM for **structured JSON** and validate it with a Pydantic model. Treat LLM output as
  untrusted input: handle malformed JSON with a bounded retry, then fall back to an `unknown` verdict.
- Keep temperature low (0 to 0.2) for extraction and judging.
- The LLM judges only the evidence we provide (retrieved record + citing sentence). Prompts must
  tell it to answer `unknown` when the evidence is insufficient, never to guess.
- Never trust the LLM for existence. A reference "exists" only if a real source returned a matching record.

### External APIs
- Set explicit timeouts on every request; handle rate limits (HTTP 429) with backoff.
- Send `CONTACT_EMAIL` to Crossref/OpenAlex (polite pool). ORCID has no polite pool; its optional
  credentials never appear in a returned exchange.
- Cache or deduplicate identical lookups within one check.
- Source clients return our own schemas, not raw API payloads.

### Frontend
- Flask app factory pattern (`create_app()`), blueprints per feature.
- No business logic and no direct calls to external APIs or the LLM. Only call the backend via
  `backend_client.py`.
- Templates extend `base.html`. Keep Jinja logic minimal. Escape output (Jinja autoescape stays on).
- Static assets go in `frontend/static/`, no inline CSS/JS in templates.
- The upload form is a drop zone (`js/dropzone.js`) without a submit button: a PDF dropped or
  chosen by click is uploaded at once (PDF only in the browser, the backend still validates).
  The author list of a found record is cut at an author boundary after 1000 characters
  (`AUTHORS_PREVIEW_LIMIT` in `js/verify.js`), its ORCID iDs after `ORCID_PREVIEW_COUNT` (5);
  "…" expands either.
- `base.html` loads `js/history.js`, which turns the page shown after the upload POST into a GET
  history entry: a refresh shows the empty upload form instead of asking to resubmit the file.
- Look: black and white with pastel accents (sage found, rose not found, sand uncertain, lavender
  activity), all colours as tokens on `:root` in `css/style.css`.
- Two pages with the same content: `/` (`index.html`) and `/debug` (`debug.html`, which extends
  `index.html` and sets `debug_mode`; `base.html` then puts the class `debug` on `<html>`, shows
  "Reference Check: Debug mode" and turns the bug button into the way back to `/`). Each page posts
  the upload to itself. On those two pages `js/mode_switch.js` makes the bug button switch modes
  without a reload: it toggles the `debug` class and changes the address with
  `history.pushState` (back/forward switch back), so the uploaded paper and its results stay;
  nothing is stored in the browser. Elsewhere (the 404 page) the button is a plain link. The scripts render every result twice: the short rows (class
  `normal-only`) for `/` show per source ✓ and the found title as a link, ✕, or – (the message is
  the row's tooltip); the detailed boxes (class `debug-only`) for `/debug` show "Found in
  Crossref", the title link, authors, date, journal, DOI, ORCID, author-mismatch warnings, each
  HTTP exchange with its status code and the LLM log, plus the parsed type, fields and
  per-reference issues. CSS shows one set or the other by the `debug` class. `verify.js` exposes
  the row helpers as `window.referenceCheck.ui` for `llm_check.js`.
- While `/verify` runs, every selected source of the current reference shows a spinner; they
  resolve together, because the backend checks all sources in one request. The LLM check is its
  own request and has its own spinner row.
- The report above the list (`checks.js`) counts checked / found / not found / uncertain and shows
  the elapsed time, then "Done in m:ss" or "Stopped after m:ss". A reference is found when any
  source or the LLM found it, not found when none did and at least one answered `not_found`, and
  uncertain otherwise. A run clears earlier results; a stopped reference is not counted.

### Security and privacy
- Uploaded papers may be unpublished research: process in memory or a temp file, delete after the
  check, never log paper content, never send it to external services.
  (Only short reference strings, such as titles, DOIs and authors, are sent to scholarly APIs.)
- Validate uploads: PDF only (check content type and magic bytes), size limit from settings.
- Secrets only in `.env` (git-ignored). Provide `.env.example` with placeholder values.
  Never commit real keys.

### Tests
- Mirror the source structure under `tests/`. File names: `test_<module>.py`.
- Test names describe behaviour: `test_returns_not_found_when_crossref_has_no_match`.
- Unit tests must not hit the network or a real LLM: mock httpx with `respx`, fake the `LlmClient`
  and `ReferenceSource` interfaces.
- Every new service function and route gets at least a happy-path and a failure-path test.

### Git
- Small, focused commits. Message in imperative mood: `Add Crossref client`.
- Do not commit `.env`, `.venv`, `__pycache__`, uploaded files, or generated reports.

## 7. For agents: how to work here

- Understand the layer you are in (section 3) before writing code. Do not cross layer boundaries.
- Make the smallest change that solves the task. Do not refactor unrelated code or add unrequested features.
- Match the style of surrounding code. Check existing files first.
- Ask when requirements are unclear instead of guessing, especially for architecture decisions.
- Finish by running the quality checks from section 5 and report honestly what passed or failed.
- Update this file when you change architecture, structure, or conventions.

 `uvicorn backend.main:app --reload`
 python -m venv .venv
 source .venv/bin/activate
 python -m pip install requests