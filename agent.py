"""Hand-written Observe → Think → Act → Update inventory agent loop."""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

import httpx
from dotenv import load_dotenv
from openai import OpenAI


ROOT = Path(__file__).resolve().parent
LOG_FILE = Path(os.getenv("CONVERSATION_LOG", ROOT / "conversation_log.csv"))

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_inventory",
            "description": "List every inventory product with its current quantity and unit.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_product",
            "description": "Register a new product that is not already in the catalog.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "quantity": {"type": "number", "minimum": 0},
                    "unit": {"type": "string"},
                },
                "required": ["name", "quantity", "unit"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_stock",
            "description": "Apply a stock delta to an existing product: positive for deliveries, negative for sales or consumption.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "minimum": 1},
                    "delta": {"type": "number"},
                },
                "required": ["product_id", "delta"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_low_stock",
            "description": "List products below a configurable low-stock threshold.",
            "parameters": {
                "type": "object",
                "properties": {"threshold": {"type": "number", "exclusiveMinimum": 0}},
                "additionalProperties": False,
            },
        },
    },
]


class ChatClient(Protocol):
    class Chat(Protocol):
        class Completions(Protocol):
            def create(self, **kwargs: Any) -> Any: ...

        completions: Completions

    chat: Chat


class ConversationLogger:
    fields = ("actor", "message", "tool_call", "timestamp")

    def __init__(self, path: Path = LOG_FILE) -> None:
        self.path = path

    def append(self, actor: str, message: str, tool_call: str = "") -> None:
        exists = self.path.exists()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", newline="", encoding="utf-8") as destination:
            writer = csv.DictWriter(destination, fieldnames=self.fields)
            if not exists:
                writer.writeheader()
            writer.writerow({
                "actor": actor,
                "message": message,
                "tool_call": tool_call,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })


class InventoryTools:
    def __init__(self, base_url: str, client: httpx.Client | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.client = client or httpx.Client(timeout=10)

    def call(self, name: str, arguments: dict[str, Any]) -> Any:
        if name == "list_inventory":
            response = self.client.get(f"{self.base_url}/inventory")
        elif name == "add_product":
            response = self.client.post(f"{self.base_url}/inventory", json=arguments)
        elif name == "update_stock":
            product_id = int(arguments["product_id"])
            response = self.client.patch(
                f"{self.base_url}/inventory/{product_id}", json={"delta": arguments["delta"]}
            )
        elif name == "list_low_stock":
            response = self.client.get(
                f"{self.base_url}/inventory/alerts", params={"threshold": arguments.get("threshold", 10)}
            )
        else:
            raise ValueError(f"Unknown tool: {name}")
        response.raise_for_status()
        return response.json()


class InventoryAgent:
    def __init__(self, llm: ChatClient, tools: InventoryTools, logger: ConversationLogger, model: str) -> None:
        self.llm = llm
        self.tools = tools
        self.logger = logger
        self.model = model
        self.history: list[dict[str, Any]] = [{
            "role": "system",
            "content": (
                "You are Carla's inventory assistant. Use tools for every stock fact or mutation. "
                "Never claim an update succeeded until the tool result confirms it. Be concise."
            ),
        }]

    def run(self, user_message: str) -> str:
        self.logger.append("user", user_message)
        self.history.append({"role": "user", "content": user_message})
        for _step in range(10):
            completion = self.llm.chat.completions.create(
                model=self.model,
                messages=self.history,
                tools=TOOLS,
                tool_choice="auto",
            )
            message = completion.choices[0].message
            tool_calls = list(message.tool_calls or [])
            assistant_payload: dict[str, Any] = {"role": "assistant", "content": message.content or ""}
            if tool_calls:
                assistant_payload["tool_calls"] = [tool.model_dump() for tool in tool_calls]
            self.history.append(assistant_payload)

            if not tool_calls:
                final = message.content or "I could not produce a response."
                self.logger.append("agent", final)
                return final

            for tool_call in tool_calls:
                name = tool_call.function.name
                arguments = json.loads(tool_call.function.arguments or "{}")
                self.logger.append("agent", json.dumps(arguments, ensure_ascii=False), name)
                try:
                    result = self.tools.call(name, arguments)
                    rendered = json.dumps(result, ensure_ascii=False)
                except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
                    rendered = json.dumps({"error": str(exc)}, ensure_ascii=False)
                self.logger.append("tool", rendered, name)
                self.history.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": rendered,
                })
        raise RuntimeError("Agent exceeded the 10-step safety limit.")


def main() -> None:
    load_dotenv()
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise SystemExit("Set GROQ_API_KEY in the ignored .env file before starting the agent.")
    llm = OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1")
    agent = InventoryAgent(
        llm,
        InventoryTools(os.getenv("INVENTORY_API_URL", "http://127.0.0.1:8000")),
        ConversationLogger(),
        os.getenv("GROQ_MODEL", "llama-3.1-8b-instant"),
    )
    print("Inventory agent ready. Type 'exit' to stop.")
    while True:
        user_message = input("Carla> ").strip()
        if user_message.casefold() in {"exit", "quit"}:
            break
        if user_message:
            print(f"Agent> {agent.run(user_message)}")


if __name__ == "__main__":
    main()
