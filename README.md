![Carla’s Inventory Agent](docs/portfolio/cover.png)

**Español** · [English](README.en.md)

![Python · FastAPI · Groq · CSV](docs/portfolio/stack.svg)

## Una petición, dos operaciones de inventario

> Añade 4 kg de té y dime qué productos tienen menos de 10 unidades de stock.

El [agente](agent.py) envía la petición a Groq, ejecuta una herramienta y devuelve el resultado al modelo antes de elegir la siguiente acción. La [API](api/app.py) gestiona las cuatro operaciones sobre el CSV.

| Operación | Ruta |
|---|---|
| Consultar | `GET /inventory` |
| Registrar | `POST /inventory` |
| Ajustar | `PATCH /inventory/{product_id}` |
| Ver alertas | `GET /inventory/alerts?threshold=10` |

## Prueba reproducible sin clave

Con Python 3.10+ y uv, inicia la API. Para conservar los datos, copia [products.csv](products.csv) y apunta la variable `PRODUCTS_FILE` a esa copia antes de iniciar el servidor.

~~~bash
uv sync --locked
uv run pytest -q
uv run uvicorn api.app:app --reload
~~~

En [Swagger UI](http://127.0.0.1:8000/docs), ejecuta POST con `{"name":"Tea","quantity":4,"unit":"kg"}` y consulta las alertas con umbral 10. En la prueba local con los datos iniciales aparecieron **Arabica coffee (8 kg)** y **Tea (4 kg)**. Cada producto se compara en su propia unidad.

## Conversación con Groq

En otra terminal, copia [.env.example](.env.example) a `.env`, define `GROQ_API_KEY` y ejecuta `uv run python agent.py`. El historial de sesión vive en memoria. `conversation_log.csv` registra actor, mensaje, herramienta y hora. Mantén claves y registros fuera de Git.

La [prueba del agente](tests/test_agent.py) simula Groq y comprueba la secuencia de llamadas y el registro. Las [pruebas de API](tests/test_api.py) cubren el inventario por separado.
