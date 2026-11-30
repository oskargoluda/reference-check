# reference-check

## Demo

![Application Demo](docs/demo.gif)

## Run with Docker

Requirements: Docker Desktop and LM Studio.

1. In LM Studio load a model and start the server (Developer tab, port 1234).
2. In this folder run:

```bash
docker compose up --build
```

3. Open http://localhost:5000

This starts the frontend, the backend and the SearXNG web search. LM Studio is the only part that
runs outside Docker; the backend reaches it at `host.docker.internal:1234`. To use another address
or model, copy `.env.example` to `.env` and set `LLM_BASE_URL` / `LLM_MODEL`.

On Linux, enable "Serve on Local Network" in LM Studio so the containers can reach it.
