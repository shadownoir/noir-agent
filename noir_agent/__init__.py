"""NoirAgent: an experimental LLM agent orchestration framework.

The package is split into:

* ``noir_agent.core``       - agent loop, tool registry, context pruning, watchdog, usage tracking
* ``noir_agent.providers``  - LLM provider abstraction (mock provider built in, Anthropic optional)
* ``noir_agent.demo``       - a fully simulated market used for demonstrations and tests
* ``noir_agent.web``        - a small authenticated Flask UI/API around the agent runner

Nothing in this package talks to a real exchange or moves real money.
"""

__version__ = "0.1.0"
__all__ = ["__version__"]
