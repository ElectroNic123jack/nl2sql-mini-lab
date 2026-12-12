import json
import subprocess
import sys
from pathlib import Path

import pytest

from nl2sql_lab.database import QueryError, init_database, query
from nl2sql_lab.evaluation import compare_rows, evaluate, load_cases
from nl2sql_lab.model import build_messages, extract_sql, generate_sql


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "orders.sqlite"
    init_database(path)
    return path


def test_reference_queries_match_independent_expected_answers(database):
    cases = load_cases()
    assert len(cases) == 10
    for case in cases:
        actual = query(database, case["sql"])
        assert compare_rows(actual.values.tolist(), case["expected"]), case["id"]


def test_refunds_and_multiline_orders_change_the_answer(database):
    assert query(database, "SELECT COUNT(*) FROM orders WHERE status='paid'").iat[0, 0] == 6
    assert query(database, "SELECT COUNT(*) FROM orders JOIN order_items USING(order_id) WHERE status='paid'").iat[0, 0] == 7
    sql = "SELECT SUM(quantity*unit_price_cents-refund_cents) FROM orders JOIN order_items USING(order_id) WHERE status='paid'"
    assert query(database, sql).iat[0, 0] == 790000


@pytest.mark.parametrize("sql", [
    "DELETE FROM orders", "DROP TABLE orders", "PRAGMA query_only=OFF",
    "SELECT 1; DELETE FROM orders", "ATTACH DATABASE ':memory:' AS other",
    "SELECT load_extension('anything')", "SELECT 1; SELECT 2",
])
def test_queries_cannot_write_or_execute_multiple_statements(database, sql):
    with pytest.raises(QueryError):
        query(database, sql)
    assert query(database, "SELECT COUNT(*) FROM orders").iat[0, 0] == 8


def test_init_does_not_overwrite_existing_work(database):
    with pytest.raises(FileExistsError):
        init_database(database)


def test_database_missing_is_not_silently_created(tmp_path):
    path = tmp_path / "missing.sqlite"
    with pytest.raises(FileNotFoundError):
        query(path, "SELECT 1")
    assert not path.exists()


def test_cte_and_empty_results_are_supported(database):
    assert query(database, "WITH x AS (SELECT 7 AS n) SELECT n FROM x").iat[0, 0] == 7
    assert query(database, "SELECT country FROM orders WHERE country='nowhere'").empty


def test_duplicate_rows_are_not_lost_by_the_comparator():
    assert compare_rows([[1], [2], [1]], [[2], [1], [1]])
    assert not compare_rows([[1], [2]], [[1], [2], [1]])
    assert not compare_rows([[1, 2]], [[2, 1]])


def test_query_result_size_is_bounded(database):
    with pytest.raises(QueryError, match="row limit"):
        query(database, "SELECT * FROM orders", max_rows=3)


def test_query_execution_time_is_bounded(database):
    sql = "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n WHERE x<1000000000) SELECT SUM(x) FROM n"
    with pytest.raises(QueryError):
        query(database, sql, timeout_seconds=0.01)


def test_evaluation_keeps_failed_and_missing_cases(database):
    predictions = {"q01": load_cases()[0]["sql"], "q02": "SELECT 780000", "q03": "SELECT absent FROM orders"}
    report = evaluate(database, predictions, source="manual_test")
    assert report["total"] == 10
    assert report["correct"] == 1
    assert report["accuracy"] == 0.1
    assert [r["status"] for r in report["results"][:4]] == ["correct", "wrong_result", "sql_error", "missing"]


def test_prompt_comparison_changes_business_context_only():
    base = build_messages("销售额是多少？", "schema")
    business = build_messages("销售额是多少？", "business")
    assert base[-1] == business[-1]
    assert "CREATE TABLE orders" in base[0][1]
    assert "refund_cents 是该条" not in base[0][1]
    assert "refund_cents 是该条" in business[0][1]


def test_generated_sql_code_fences_are_extracted():
    assert extract_sql("```sql\nSELECT 1;\n```") == "SELECT 1;"
    assert extract_sql(" SELECT 1 ") == "SELECT 1"


def test_missing_key_fails_before_loading_provider(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(ValueError, match="DEEPSEEK_API_KEY"):
        generate_sql("hello", "schema")


def test_cli_offline_workflow(database, tmp_path):
    destination = tmp_path / "report.json"
    result = subprocess.run([
        sys.executable, "-m", "nl2sql_lab", "--db", str(database),
        "verify-reference", "--report", str(destination)
    ], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(destination.read_text(encoding="utf-8"))
    assert report["source"] == "reference_sql_not_model_output"
    assert report["correct"] == report["total"] == 10


def test_cli_rejects_non_object_prediction_file_without_traceback(database, tmp_path):
    invalid = tmp_path / "invalid.json"
    invalid.write_text("[]", encoding="utf-8")
    result = subprocess.run([
        sys.executable, "-m", "nl2sql_lab", "--db", str(database),
        "evaluate-file", str(invalid)
    ], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 2
    assert "Traceback" not in result.stderr
    assert "Prediction file must contain" in result.stderr


def test_generation_errors_remain_in_evaluation_denominator(database):
    report = evaluate(database, {}, source="provider_stub", generation_errors={"q01": "connection failed"})
    assert report["total"] == 10
    assert report["results"][0]["status"] == "generation_error"
    assert report["status_counts"] == {"generation_error": 1, "missing": 9}


def test_deepseek_adapter_uses_real_langchain_configuration_without_network(monkeypatch):
    from langchain_core.messages import AIMessage
    from langchain_deepseek import ChatDeepSeek

    observed = {}

    def fake_invoke(self, messages, **_kwargs):
        observed["model"] = self.model_name
        observed["messages"] = messages
        return AIMessage(content="```sql\nSELECT 1\n```")

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only-placeholder")
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-flash")
    monkeypatch.setattr(ChatDeepSeek, "invoke", fake_invoke)
    assert generate_sql("hello", "business") == "SELECT 1"
    assert observed["model"] == "deepseek-flash"
    assert observed["messages"][-1] == ("human", "hello")


def test_provider_errors_do_not_expose_credentials(monkeypatch):
    from langchain_deepseek import ChatDeepSeek

    secret = "test-only-secret-value"

    def fake_invoke(self, messages, **_kwargs):
        raise RuntimeError("Server error echoing key: " + secret)

    monkeypatch.setenv("DEEPSEEK_API_KEY", secret)
    monkeypatch.setattr(ChatDeepSeek, "invoke", fake_invoke)
    with pytest.raises(ValueError) as error:
        generate_sql("hello", "schema")
    assert secret not in str(error.value)
    assert "RuntimeError" in str(error.value)


def test_cli_chinese_sql_error_is_utf8(database):
    result = subprocess.run([
        sys.executable, "-m", "nl2sql_lab", "--db", str(database),
        "query", "SELECT 不存在 FROM orders"
    ], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 2
    assert "不存在" in result.stderr
