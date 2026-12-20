"""Translate output selections into the ordered generation stages."""

from core.agent import FLOW


def selected_stages(stage: str, run_all: bool, outputs: list[str]) -> list[str]:
    if not run_all:
        return [stage]
    if not outputs:
        raise ValueError("Chọn ít nhất một đầu ra.")
    tasks = list(FLOW) if set(outputs) - {"Test Plan"} else ["requirements"]
    for title, table in (("Test Data", "test_data"), ("Test Plan", "test_plans")):
        if title in outputs:
            tasks.append(table)
    return tasks
