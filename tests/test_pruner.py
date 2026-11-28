import copy

from noir_agent.core.pruner import estimate_tokens, prune_messages, validate_pairs


def conversation(turns: int, payload: int = 400):
    messages = [{"role": "user", "content": [{"type": "text", "text": "the original task"}]}]
    for i in range(turns):
        messages.append({"role": "assistant", "content": [{"type": "text", "text": f"step {i}"}, {"type": "tool_use", "id": f"c{i}", "name": "ping", "input": {}}]})
        messages.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"c{i}", "content": "r" * payload}]})
    messages.append({"role": "assistant", "content": [{"type": "text", "text": "final answer"}]})
    return messages


def test_under_budget_is_unchanged_and_input_is_never_mutated():
    messages = conversation(2, payload=20)
    original = copy.deepcopy(messages)
    assert prune_messages(messages, 100_000) == messages
    assert messages == original


def test_old_tool_results_are_truncated_first():
    messages = conversation(8, payload=2000)
    budget = estimate_tokens(messages) - 600
    pruned = prune_messages(messages, budget, keep_last=4, tool_result_chars=100)
    assert len(pruned) == len(messages)  # nothing dropped yet
    assert estimate_tokens(pruned) <= budget
    assert "pruned" in pruned[2]["content"][0]["content"]
    assert len(pruned[-2]["content"][0]["content"]) == 2000  # recent results untouched


def test_dropping_keeps_pairs_the_task_and_the_most_recent_messages():
    messages = conversation(12, payload=500)
    pruned = prune_messages(messages, 400, keep_last=4)
    assert estimate_tokens(pruned) < estimate_tokens(messages)
    assert validate_pairs(pruned)
    assert pruned[0]["content"][0]["text"] == "the original task"
    assert "context pruned" in pruned[0]["content"][-1]["text"]
    assert pruned[-1] == messages[-1]
    assert pruned[1]["role"] == "assistant"  # history never starts with an orphaned tool_result
    roles = [m["role"] for m in pruned]
    assert all(a != b for a, b in zip(roles, roles[1:]))  # roles still alternate


def test_validate_pairs_detects_orphans():
    messages = conversation(2)
    assert validate_pairs(messages)
    assert not validate_pairs([messages[0], messages[2]])  # tool_result without its tool_use


def test_tiny_conversations_are_left_alone():
    messages = conversation(0)
    assert prune_messages(messages, 1) == messages
