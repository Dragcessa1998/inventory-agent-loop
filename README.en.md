![Carla’s Inventory Agent](docs/portfolio/cover.png)

[Español](README.md) · **English**

![Python · FastAPI · Groq · CSV](docs/portfolio/stack.svg)

## One request, two inventory operations

> Add 4 kg of tea and tell me which products have less than 10 in stock.

The [agent](agent.py) sends the request to Groq, executes a tool and feeds its result back to the model before choosing the next action. The [API](api/app.py) handles all four CSV operations.

| Operation | Route |
|---|---|
| List | `GET /inventory` |
| Add | `POST /inventory` |
| Adjust | `PATCH /inventory/{product_id}` |
| Check stock | `GET /inventory/alerts?threshold=10` |

## Reproduce the example without a key

With Python 3.10+ and uv, start the API. To preserve the seed data, copy [products.csv](products.csv) and set `PRODUCTS_FILE` to that copy before starting the server.

~~~bash
uv sync --locked
uv run pytest -q
uv run uvicorn api.app:app --reload
~~~

In [Swagger UI](http://127.0.0.1:8000/docs), POST `{"name":"Tea","quantity":4,"unit":"kg"}` and request alerts with threshold 10. The local run on seed data returned **Arabica coffee (8 kg)** and **Tea (4 kg)**. Each product is compared in its own unit.

## Chat with Groq

In a second terminal, copy [.env.example](.env.example) to `.env`, set `GROQ_API_KEY` and run `uv run python agent.py`. Session history lives in memory. `conversation_log.csv` records actor, message, tool call and timestamp. Keep keys and logs out of Git.

The [agent test](tests/test_agent.py) mocks Groq and checks the call sequence and log. The [API tests](tests/test_api.py) cover inventory separately.
