import csv
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from agent import ConversationLogger, InventoryAgent


class FakeFunction:
    def __init__(self, name: str, arguments: dict) -> None:
        self.name = name
        self.arguments = json.dumps(arguments)


class FakeToolCall:
    def __init__(self, identifier: str, name: str, arguments: dict) -> None:
        self.id = identifier
        self.function = FakeFunction(name, arguments)

    def model_dump(self) -> dict:
        return {
            "id": self.id,
            "type": "function",
            "function": {"name": self.function.name, "arguments": self.function.arguments},
        }


def completion(content: str | None = None, calls: list[FakeToolCall] | None = None):
    message = SimpleNamespace(content=content, tool_calls=calls or [])
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def test_agent_executes_multistep_loop_and_appends_complete_log(tmp_path: Path) -> None:
    llm = Mock()
    llm.chat.completions.create.side_effect = [
        completion(calls=[FakeToolCall("one", "add_product", {"name": "Tea", "quantity": 4, "unit": "kg"})]),
        completion(calls=[FakeToolCall("two", "list_low_stock", {"threshold": 10})]),
        completion("Tea was added and is currently low in stock."),
    ]
    tools = Mock()
    tools.call.side_effect = [
        {"id": 4, "name": "Tea", "quantity": 4, "unit": "kg"},
        [{"id": 4, "name": "Tea", "quantity": 4, "unit": "kg"}],
    ]
    log_path = tmp_path / "conversation_log.csv"
    agent = InventoryAgent(llm, tools, ConversationLogger(log_path), "test-model")
    assert "low" in agent.run("Add 4 kg of tea, then tell me if it is low.")

    second_logger = ConversationLogger(log_path)
    second_logger.append("user", "Second session")
    with log_path.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    assert [row["actor"] for row in rows] == ["user", "agent", "tool", "agent", "tool", "agent", "user"]
    assert set(rows[0]) == {"actor", "message", "tool_call", "timestamp"}
    assert [call.args[0] for call in tools.call.call_args_list] == ["add_product", "list_low_stock"]
