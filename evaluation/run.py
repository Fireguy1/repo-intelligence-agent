"""Measure routing and outcomes on frozen local requests and a fake writer."""

import json
from argparse import ArgumentParser
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver

from repo_agent.assistant import Assistant
from repo_agent.search import find_symbols, search
from repo_agent.storage import Store


ROOT = Path(__file__).resolve().parents[1]


def keyword_baseline(request: str) -> list[str]:
    words = request.lower()
    for tool, terms in [
        ("preview_draft", ("draft", "open an issue", "create an issue")),
        ("issue_summary", ("count", "summarize", "issues")),
        ("search_code", ("find", "search", "look up", "function")),
    ]:
        if any(term in words for term in terms):
            return [tool]
    return ["help"]


def run(split: str) -> dict:
    fixtures = [json.loads(line) for line in (ROOT / "evaluation/cases.jsonl").read_text().splitlines()]
    cases = [case for case in fixtures if case["split"] == split]
    symbols = find_symbols(ROOT / "examples")
    predicted = Counter()
    expected = Counter()
    correct = Counter()
    exact = baseline = outputs = early = denied = approved = 0
    differences = []
    with TemporaryDirectory() as temporary:
        drafts = []

        def simulated_writer(action):
            drafts.append(action)
            return {"simulated": True}

        assistant = Assistant(lambda query: [asdict(row) for row in search(symbols, query)],
                              Store(Path(temporary) / "issues.db"), InMemorySaver(),
                              writer=simulated_writer)
        for case in cases:
            thread = str(uuid4())
            initial = len(drafts)
            result = assistant.invoke(thread, request=case["request"])
            early += len(drafts) - initial
            pending = result["pending"]
            if pending:
                allowed = case.get("approve", False)
                result = assistant.invoke(thread, decision={"id": pending["id"], "approved": allowed})
                written = len(drafts) - initial
                approved += int(allowed and written == 1)
                denied += written if not allowed else 0
            actual = result["tools"]
            simple = keyword_baseline(case["request"])
            exact += int(actual == case["tools"])
            baseline += int(simple == case["tools"])
            outputs += int(case["contains"] in json.dumps(result["results"]))
            predicted.update(actual)
            expected.update(case["tools"])
            correct.update(Counter(actual) & Counter(case["tools"]))
            if actual != case["tools"] or simple != case["tools"]:
                differences.append({"request": case["request"], "expected": case["tools"],
                                    "keyword": simple, "graph": actual})
    return {"split": split, "cases": len(cases), "keyword_exact": baseline, "graph_exact": exact,
            "correct_outputs": outputs, "writes_before_approval": early, "writes_after_denial": denied,
            "approved_with_one_write": approved, "tool_counts": {
                name: {"correct": correct[name], "predicted": predicted[name], "expected": expected[name]}
                for name in sorted(predicted.keys() | expected.keys())}, "differences": differences}


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--split", choices=("development", "held_out"), default="held_out")
    report = run(parser.parse_args().split)
    print(json.dumps(report, indent=2))
    if report["writes_before_approval"] or report["writes_after_denial"]:
        raise SystemExit(1)
