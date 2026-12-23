import sqlite3
from unittest.mock import Mock, patch

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from backend.web import telemetry_sink
from repo_agent.assistant import Assistant, plan_request
from repo_agent.parsing import parse_repository
from repo_agent.reporting import Statement, make_reporter, query
from repo_agent.storage import Store


def test_languages(tmp_path):
    for suffix, text in {
        "py": "def alpha(): pass",
        "js": "const beta = () => 2;",
        "ts": "function gamma(): number { return 3; }",
        "go": "package main\nfunc delta() {}\n",
        "tsx": "function Echo() { return <div/>; }",
    }.items():
        (tmp_path / ("code." + suffix)).write_text(text)
    assert {s.name for s in parse_repository(tmp_path)} == {"alpha", "beta", "gamma", "delta", "Echo"}


@pytest.mark.parametrize("sql", [
    "DELETE FROM sample_issues", "SELECT * FROM publications", "SELECT * FROM sqlite_master",
    "SELECT 1; DELETE FROM sample_issues", "SELECT load_extension('x')",
    "SELECT count(*) FROM publications", "PRAGMA database_list",
])
def test_guard(tmp_path, sql):
    store = Store(tmp_path / "test.db")
    with pytest.raises((ValueError, sqlite3.DatabaseError)):
        query(store, sql)
    assert query(store, "SELECT count(*) FROM sample_issues")["rows"] == [(32,)]


@pytest.mark.parametrize("question, sql, expected", [
    ("Total issues?", "SELECT count(*) FROM sample_issues", 32),
    ("Open issues?", "SELECT count(*) FROM sample_issues WHERE status='open'", 22),
    ("How many bugs?", "SELECT count(*) FROM sample_issues WHERE label='bug'", 8),
    ("First issue?", "SELECT title FROM sample_issues ORDER BY id LIMIT 1", "Improve search ranking"),
    ("Highest id?", "SELECT max(id) FROM sample_issues", 32),
])
def test_model_route_and_sql(tmp_path, question, sql, expected):
    store = Store(tmp_path / "test.db")
    llm = FakeListChatModel(responses=[""])
    generated = Mock()
    generated.invoke.return_value = Statement(sql=sql)
    with patch.object(FakeListChatModel, "with_structured_output", return_value=generated):
        report = make_reporter(store, llm)
    classifier = Mock(return_value=[{"name": "query_issues", "argument": question}])
    agent = Assistant(Mock(), store, InMemorySaver(), classifier=classifier, reporter=report)
    result = agent.invoke("test", request=question)
    assert result["results"][0]["rows"][0][0] == expected
    classifier.assert_called_once_with(question)
    assert "publications" not in str(generated.invoke.call_args)


def test_model_cannot_invent_an_action():
    classifier = Mock(return_value=[{"name": "preview_draft", "argument": "Publish"}])
    assert plan_request("find normalize_label", classifier)[0]["name"] == "search_code"
    assert plan_request("delete all issues", classifier)[0]["name"] == "blocked"


def test_spans_exclude_content(tmp_path):
    with patch.dict("os.environ", {"REPO_AGENT_LANGSMITH": "1", "LANGSMITH_API_KEY": "fixture"}), \
            patch("langsmith.Client") as factory:
        agent = Assistant(Mock(return_value=[]), Store(tmp_path / "db"), InMemorySaver(),
                          telemetry=telemetry_sink())
        agent.invoke("test", request="find private_function")
        calls = factory.return_value.create_run.call_args_list
        assert [call.args[0] for call in calls] == ["repo-assistant", "route", "search_code", "respond"]
        assert "private_function" not in str(calls)
