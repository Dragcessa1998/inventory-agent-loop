# Carla's Inventory Agent

A CSV-backed FastAPI and a hand-written Observe → Think → Act → Update agent loop. No agent framework is used. The LLM receives four typed tools, every mutation goes through the API, full session history stays in memory, and every user/agent/tool event is appended to `conversation_log.csv`.

```bash
uv sync
cp .env.example .env       # add GROQ_API_KEY locally; never commit it

# Terminal 1
uv run uvicorn api.app:app --reload

# Terminal 2
uv run python agent.py

# Verification
uv run pytest -q
```

Example multi-step request: `Add 4 kg of tea and then tell me which products are below 10.` The agent first registers the product, injects the API result into its history, calls the alerts tool, and only then answers Carla.
