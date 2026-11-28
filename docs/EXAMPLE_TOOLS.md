# Example tool definitions

Tools are plain Python callables plus a strict JSON schema. These examples come from `noir_agent/demo/tools.py` and `tests/helpers.py`.

## A read-only tool

```python
from noir_agent.core.tools import Tool, ToolRegistry

registry = ToolRegistry()
registry.register(
    Tool(
        name="get_ticker",
        description="Latest simulated price and 24h change for one asset.",
        input_schema={
            "type": "object",
            "properties": {"symbol": {"type": "string", "enum": ["ALFA", "BRVO", "CHRL"]}},
            "required": ["symbol"],
        },
        handler=lambda args: market.ticker(args["symbol"]),
    )
)
```

`additionalProperties` defaults to `false`, so `{"symbol": "ALFA", "leverage": 20}` is rejected before the handler runs.

## A tool that changes state

```python
registry.register(
    Tool(
        name="place_paper_order",
        description="Place a SIMULATED spot market order in the paper portfolio.",
        input_schema={
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "enum": symbols},
                "side": {"type": "string", "enum": ["buy", "sell"]},
                "quantity": {"type": "number", "exclusiveMinimum": 0, "maximum": 100000},
            },
            "required": ["symbol", "side", "quantity"],
        },
        handler=lambda a: market.place_order(a["symbol"], a["side"], float(a["quantity"])),
        permission="simulated_write",
    )
)
```

An agent only runs tools whose permission is in its `allowed_permissions` (default: `read` and `simulated_write`). Start a run with `allowed_permissions=("read",)` and this tool is refused in code, whatever the model asks for.

## Reporting errors to the model

```python
from noir_agent.core.tools import ToolError

def handler(args):
    if args["quantity"] * price > 1000:
        raise ToolError("order too large")   # shown to the model
    ...                                       # any other exception is hidden: the model sees "tool failed"
```

## Using the registry with an agent

```python
from noir_agent.core.agent import Agent, AgentLimits
from noir_agent.providers.mock import MockProvider

agent = Agent(MockProvider(), registry, "You are a careful analyst.", AgentLimits(max_iterations=5))
```

Run it through `AgentRunner` (background, watchdog, cancel) as in `noir_agent/factory.py`, or call `agent.run(task, state, token, tracker)` directly as the tests do.

## Rules for new tools

1. Keep schemas strict: enums, ranges, `maxLength`, `required`.
2. Never put secrets or credentials in a tool result: results go back to the model and into the UI timeline.
3. Enforce your own safety rules inside the handler (limits, allow-lists). Do not rely on the prompt.
4. Treat any text the tool fetches from outside as untrusted. It is wrapped for the model, but your code must not execute or evaluate it.
5. Keep handlers fast or give the tool a `timeout`; a slow handler is abandoned after the timeout.
