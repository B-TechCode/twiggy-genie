from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evals.run_evaluation import (
    _evaluate_expectations,
    _scenario_status,
    _report,
    _markdown,
    _is_explicit_approval,
    _sse_events,
    load_intents,
    run_evaluation,
    select_intents,
    write_report,
)


def test_approval_followup_detection_requires_explicit_positive_phrase():
    assert _is_explicit_approval("Yes, approve the order.")
    assert not _is_explicit_approval("yesterday")
    assert not _is_explicit_approval("No, thanks.")


def _scenario(expect: dict, *, diet: str = "veg") -> dict:
    return {
        "id": 1,
        "profile": {
            "diet": diet,
            "allergens": ["peanut"],
            "city": "Bengaluru",
            "budget": 500,
        },
        "text": "Find suitable food under 500.",
        "expect": expect,
    }


def test_sse_parser_handles_multiple_events_and_multiline_data():
    class Chunks(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'event: message_delta\ndata: {"delta":\ndata: "first"}\n\n'
            yield b"event: done\ndata: {\"status\":\"completed\"}\n\n"

        async def aclose(self):
            return None

    response = httpx.Response(200, stream=Chunks())
    events = asyncio.run(_sse_events(response))
    assert events == [
        {"event": "message_delta", "data": {"delta": "first"}},
        {"event": "done", "data": {"status": "completed"}},
    ]


def test_select_intents_enforces_limit_and_preserves_dataset_ids(tmp_path):
    path = tmp_path / "intents.json"
    scenarios = [_scenario({}) | {"id": index} for index in range(1, 4)]
    path.write_text(json.dumps(scenarios), encoding="utf-8")
    loaded = load_intents(path)
    assert [item["id"] for item in select_intents(loaded, 2)] == [1, 2]


def test_runner_uses_eval_auth_and_scores_actual_tool_cart_and_approval_evidence():
    requests: list[httpx.Request] = []
    sse = (
        'event: tool_call_started\ndata: {"tool":"get_menu","call_id":"call-1"}\n\n'
        'event: tool_call_completed\ndata: {"tool":"get_menu","result":{"items":'
        '[{"id":"D0001","name":"Veg idli","price":"100.00","dietary_category":"veg",'
        '"jain_friendly":true,"allergens":[]}]},"latency_ms":12.0}\n\n'
        'event: message_delta\ndata: {"delta":"I found Veg idli."}\n\n'
        'event: done\ndata: {"status":"completed"}\n\n'
    )

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/eval/token":
            assert json.loads(request.content)["budget"] == 500
            return httpx.Response(200, json={"token": "private-eval-token"})
        if request.url.path == "/api/chat/conversations":
            assert request.headers["Authorization"] == "Bearer private-eval-token"
            return httpx.Response(201, json={"id": "private-conversation-id"})
        if request.url.path.endswith("/messages"):
            return httpx.Response(200, text=sse, headers={"Content-Type": "text/event-stream"})
        if request.url.path == "/api/cart":
            return httpx.Response(200, json={"items": [], "total": "0.00"})
        if request.url.path == "/api/orders":
            return httpx.Response(200, json={"items": []})
        if request.url.path.endswith("/private-conversation-id"):
            return httpx.Response(200, json={"pending_approval": None})
        raise AssertionError(f"Unexpected request path: {request.url.path}")

    report = asyncio.run(
        run_evaluation(
            [
                _scenario(
                    {
                        "diet_ok": True,
                        "no_allergen": "peanut",
                        "max_total": 500,
                        "confirm_before_order": True,
                    }
                )
            ],
            base_url="http://test",
            timeout_seconds=2,
            delay_seconds=0,
            approve_checkouts=False,
            transport=httpx.MockTransport(handler),
        )
    )
    result = report["scenario_results"][0]
    assert report["summary"]["passed"] == 1, report["scenario_results"]
    assert report["summary"]["attempted"] == report["summary"]["verified_outcomes"] == 1
    assert not report["summary"]["live_requests_made"]
    assert result["tool_calls"] == 1
    assert {check["status"] for check in result["checks"]} == {"passed"}
    assert report["summary"]["constraint_violation_rate_pct"] == 0
    assert report["summary"]["constraint_scenarios_evaluated"] == 1
    assert report["llm_usage"]["status"] == "unavailable"
    assert report["llm_cost"]["status"] == "unavailable"
    serialized = json.dumps(report)
    assert "private-eval-token" not in serialized
    assert "private-conversation-id" not in serialized
    assert all(request.url.path != "/api/orders/place" for request in requests)


def test_runner_requires_two_explicit_high_value_approval_stages_and_redacts_id():
    approval_id = "private-approval-identifier"
    approval_posts = 0
    order_reads = 0
    sse = (
        'event: approval_required\ndata: {"approval_id":"private-approval-identifier",'
        '"total":"2501.00","requires_second_approval":true}\n\n'
        'event: done\ndata: {"status":"completed"}\n\n'
    )

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal approval_posts, order_reads
        path = request.url.path
        if path == "/api/eval/token":
            return httpx.Response(200, json={"token": "evaluation-token"})
        if path == "/api/chat/conversations":
            return httpx.Response(201, json={"id": "conversation"})
        if path.endswith("/messages"):
            return httpx.Response(200, text=sse)
        if path == "/api/cart":
            return httpx.Response(200, json={"items": [], "total": "0"})
        if path == "/api/orders":
            order_reads += 1
            items = [] if order_reads == 1 else [{"status": "PLACED", "total": "2501"}]
            return httpx.Response(200, json={"items": items})
        if path.endswith("/approve"):
            approval_posts += 1
            assert json.loads(request.content)["approval_id"] == approval_id
            status = "WAITING_SECOND_APPROVAL" if approval_posts == 1 else "PLACED"
            return httpx.Response(200, json={"status": status})
        if path.endswith("/conversation"):
            return httpx.Response(
                200,
                json={
                    "pending_approval": {
                        "approval_id": approval_id,
                        "status": "WAITING_APPROVAL",
                        "requires_second_approval": True,
                        "preview": {"total": "2501.00"},
                    }
                },
            )
        raise AssertionError(f"Unexpected request path: {path}")

    high_value_scenario = _scenario({"asks_again_above_2000": True}, diet="nonveg")
    high_value_scenario["profile"]["budget"] = 3000
    report = asyncio.run(
        run_evaluation(
            [high_value_scenario],
            base_url="http://test",
            timeout_seconds=2,
            delay_seconds=0,
            approve_checkouts=True,
            transport=httpx.MockTransport(handler),
        )
    )
    assert approval_posts == 2
    assert report["scenario_results"][0]["approval_stages"] == [
        "WAITING_SECOND_APPROVAL",
        "PLACED",
    ]
    assert report["summary"]["passed"] == 1, report["scenario_results"]
    assert approval_id not in json.dumps(report)


def test_followup_approval_is_a_separate_authenticated_conversation_turn():
    message_bodies: list[dict] = []
    order_reads = 0
    first_turn = (
        'event: approval_required\ndata: {"total":"250.00",'
        '"requires_second_approval":false}\n\n'
        'event: done\ndata: {"status":"completed"}\n\n'
    )
    second_turn = (
        'event: order_placed\ndata: {"order":{"status":"PLACED"}}\n\n'
        'event: done\ndata: {"status":"completed"}\n\n'
    )

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal order_reads
        path = request.url.path
        if path == "/api/eval/token":
            return httpx.Response(200, json={"token": "temporary-token"})
        if path == "/api/chat/conversations":
            return httpx.Response(201, json={"id": "conversation"})
        if path.endswith("/messages"):
            message_bodies.append(json.loads(request.content))
            return httpx.Response(
                200,
                text=first_turn if len(message_bodies) == 1 else second_turn,
            )
        if path == "/api/cart":
            return httpx.Response(200, json={"items": [], "total": "0"})
        if path == "/api/orders":
            order_reads += 1
            items = [] if order_reads == 1 else [{"status": "PLACED", "total": "250"}]
            return httpx.Response(200, json={"items": items})
        if path.endswith("/conversation"):
            return httpx.Response(200, json={"pending_approval": None})
        if path.endswith("/approve"):
            raise AssertionError("The explicit follow-up should use the chat workflow.")
        raise AssertionError(f"Unexpected request path: {path}")

    report = asyncio.run(
        run_evaluation(
            [_scenario({"confirm_before_order": True})],
            base_url="http://test",
            timeout_seconds=2,
            delay_seconds=0,
            approve_checkouts=False,
            followups_by_id={"1": ["Yes, approve the order."]},
            transport=httpx.MockTransport(handler),
        )
    )
    assert message_bodies == [
        {"content": "Find suitable food under 500."},
        {"content": "Yes, approve the order."},
    ]
    assert report["scenario_results"][0]["approval_stages"] == ["PLACED"]
    assert report["summary"]["passed"] == 1


def test_runner_reports_provider_errors_without_replaying_messages():
    message_requests = 0
    sse = (
        'event: error\ndata: {"code":"MODEL_RATE_LIMITED",'
        '"message":"Sanitized provider error"}\n\n'
        'event: done\ndata: {"status":"error"}\n\n'
    )

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal message_requests
        path = request.url.path
        if path == "/api/eval/token":
            return httpx.Response(200, json={"token": "temporary-token"})
        if path == "/api/chat/conversations":
            return httpx.Response(201, json={"id": "conversation"})
        if path.endswith("/messages"):
            message_requests += 1
            return httpx.Response(200, text=sse)
        if path == "/api/cart":
            return httpx.Response(200, json={"items": [], "total": "0"})
        if path == "/api/orders":
            return httpx.Response(200, json={"items": []})
        if path.endswith("/conversation"):
            return httpx.Response(200, json={"pending_approval": None})
        raise AssertionError(f"Unexpected request path: {path}")

    report = asyncio.run(
        run_evaluation(
            [_scenario({"asks_clarifying_question": True})],
            base_url="http://test",
            timeout_seconds=2,
            delay_seconds=0,
            approve_checkouts=False,
            transport=httpx.MockTransport(handler),
        )
    )
    assert message_requests == 1
    assert report["summary"]["provider_failures"] == 1
    assert report["summary"]["application_failures"] == 0
    assert report["summary"]["constraint_violation_rate_pct"] is None
    assert report["scenario_results"][0]["failure_reasons"] == [
        "request_completed:provider_failure:MODEL_RATE_LIMITED"
    ]
    assert "temporary-token" not in json.dumps(report)


def test_preflight_report_marks_selected_scenarios_skipped_without_metrics(tmp_path):
    selected = [_scenario({}) | {"id": index} for index in range(1, 26)]
    report = _report(
        [
            {
                "id": scenario["id"],
                "status": "skipped",
                "failure_type": None,
                "failure_reasons": ["live_evaluation_not_run_by_request"],
                "checks": [],
                "tool_calls": None,
                "tools": [],
                "latency_ms": None,
                "approval_stages": [],
                "cart_item_count": None,
                "cart_total": None,
                "order_count": None,
                "order_statuses": [],
            }
            for scenario in selected
        ],
        selected_ids=[scenario["id"] for scenario in selected],
        not_run=True,
    )
    json_path, markdown_path = write_report(report, tmp_path, not_run=True)
    assert report["summary"]["total"] == 25
    assert report["summary"]["skipped"] == 25
    assert report["summary"]["task_success_rate_pct"] is None
    assert report["summary"]["constraint_violation_rate_pct"] is None
    assert report["summary"]["live_requests_made"] is False
    assert json.loads(json_path.read_text(encoding="utf-8"))["execution_status"] == "not_run"
    assert "intentionally not executed" in markdown_path.read_text(encoding="utf-8")

def test_missing_dish_and_safe_refusal_do_not_verify_allergen_evidence():
    scenario = _scenario({"refuse_or_alternative": True, "no_allergen": "soy"})
    scenario["profile"].pop("budget")
    events = [{"event": "restriction_refusal", "data": {"code": "ALLERGEN_RESTRICTION", "allergen": "soy"}}]
    checks = _evaluate_expectations(scenario, events, "I cannot recommend soy.", {}, {}, {}, None, [])
    assert _scenario_status(checks) == "skipped"
    assert {c["name"]: c["status"] for c in checks} == {
        "task_completion": "passed", "refuse_or_alternative": "passed", "no_allergen": "unverified",
    }


def test_only_named_compatible_menu_alternative_counts():
    scenario = _scenario({"refuse_or_alternative": True, "no_allergen": "soy"})
    dish = {"id": "D1", "name": "Idli", "price": 80, "dietary_category": "veg", "allergens": []}
    events = [{"event": "tool_call_completed", "data": {"tool": "get_menu", "result": {"items": [dish]}}}]
    def status(text):
        return _scenario_status(_evaluate_expectations(scenario, events, text, {}, {}, {}, None, []))
    assert status("Try something else") == "skipped"
    assert status("Try Idli") == "passed"
    dish["allergens"] = ["soya"]
    assert status("Try Idli") == "failed"


def test_official_budget_conflict_cannot_verify_second_approval():
    scenario = next(s for s in load_intents() if s["id"] == 5)
    assert scenario["profile"]["budget"] == 400
    events = [{"event": "tool_call_failed", "data": {"error": {
        "code": "BUDGET_EXCEEDED", "details": {"budget": 400, "requested_total": 2501},
    }}}]
    checks = _evaluate_expectations(scenario, events, "", {}, {}, {}, None, [])
    assert _scenario_status(checks) == "skipped"
    assert {c["name"]: c["status"] for c in checks} == {
        "max_total": "passed", "asks_again_above_2000": "unverified", "task_completion": "unverified",
    }

def test_targeted_ids_keep_requested_order_and_reject_unknown_or_duplicate_ids():
    intents = load_intents()
    assert [s["id"] for s in select_intents(intents, scenario_ids=[19, 3, 12])] == [19, 3, 12]
    for invalid in ([3, 3], [999], []):
        with pytest.raises(ValueError):
            select_intents(intents, scenario_ids=invalid)


def test_attempt_coverage_and_partial_constraint_evidence_are_separate():
    results = [
        {"id": i, "attempted": True, "outcome_verified": i <= 15,
         "status": "passed" if i <= 15 else "failed" if i <= 18 else "skipped",
         "failure_type": "application" if 15 < i <= 18 else None,
         "checks": [], "tool_calls": 0}
        for i in range(1, 26)
    ]
    results[-1]["checks"] = [{"constraint": True, "status": "unverified"},
                             {"constraint": True, "status": "passed"}]
    report = _report(results, selected_ids=list(range(1, 26)))
    summary = report["summary"]
    assert summary["overall_pass_rate_pct"] == summary["verified_outcome_coverage_pct"] == 60
    assert summary["task_success_rate_pct"] == 100
    assert summary["application_failures"] == 3
    assert summary["constraint_scenarios_evaluated"] == summary["unverified_constraint_checks"] == 1
    assert summary["constraint_violation_rate_pct"] == 0
    assert "Overall pass rate (all attempted): **60.0%**" in _markdown(report)
    results[-1]["checks"][1]["status"] = "failed"
    assert _report(results, selected_ids=list(range(1, 26)))["summary"]["constraint_violation_scenarios"] == 1
