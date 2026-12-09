from __future__ import annotations

import io
import zipfile
from datetime import date

from fastapi.testclient import TestClient
from openpyxl import Workbook

from office_api.rewards import score_rules


def xlsx_bytes(build) -> bytes:
    wb = Workbook()
    build(wb)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def simple() -> bytes:
    def build(wb: Workbook) -> None:
        ws = wb.active
        ws.title = "Data"
        ws["A1"] = "item"
        ws["B1"] = "amount"
        for i, (name, amount) in enumerate([("a", 10), ("b", 20), ("c", 30)], start=2):
            ws[f"A{i}"] = name
            ws[f"B{i}"] = amount
        ws["B5"] = "=SUM(B2:B4)"
        ws["B6"] = "=SUM(B2:B4)*2"

    return xlsx_bytes(build)


def rule(rule_id: str, **args) -> dict:
    return {"id": rule_id, "args": args}


def test_all_rules_pass_scores_one() -> None:
    result = score_rules(
        simple(),
        [
            rule("excel_answer_aggregate", cell="B5", op="sum", range="B2:B4"),
            rule("excel_cell_formula_function", cell="B5", function="SUM"),
        ],
    )
    assert result["score"] == 1.0
    assert result["integrity"] == {"opens": True, "repairable": False}
    assert all(r["pass"] for r in result["results"])


def test_single_failure_scores_zero_with_result_detail() -> None:
    result = score_rules(
        simple(),
        [
            rule("excel_answer_aggregate", cell="B5", op="sum", range="B2:B4"),
            rule("excel_answer_cell_value", cell="B5", value=999),
        ],
    )
    assert result["score"] == 0.0
    assert [r["pass"] for r in result["results"]] == [True, False]


def test_unopenable_file_scores_zero_and_skips_rules() -> None:
    result = score_rules(b"not a workbook at all", [rule("excel_cell_formula_present", cell="B5")])
    assert result["score"] == 0.0
    assert result["integrity"] == {"opens": False, "repairable": False}
    assert result["results"] == []


def test_valid_zip_without_workbook_is_repairable_not_open() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.txt", "not an ooxml package")
    result = score_rules(buf.getvalue(), [rule("excel_cell_formula_present", cell="B5")])
    assert result["integrity"]["opens"] is False
    assert result["integrity"]["repairable"] is True
    assert result["score"] == 0.0


def test_unsupported_rule_fails_loud() -> None:
    result = score_rules(simple(), [rule("excel_answer_nope", cell="B5")])
    assert result["score"] == 0.0
    assert result["results"] == [
        {"id": "excel_answer_nope", "pass": False, "error_code": "unsupported_rule"}
    ]


def test_runtime_error_rule_fails_loud() -> None:
    result = score_rules(
        simple(), [rule("excel_answer_aggregate", cell="B5", op="median", range="B2:B4")]
    )
    assert result["score"] == 0.0
    assert result["results"][0]["error_code"] == "runtime_error"


def test_empty_rule_list_scores_zero() -> None:
    assert score_rules(simple(), [])["score"] == 0.0


def test_mini_evaluator_sums_uncached_formula() -> None:
    # openpyxl writes no cached value: the evaluator must fill the gap.
    result = score_rules(simple(), [rule("excel_answer_cell_value", cell="B5", value=60)])
    assert result["results"][0]["pass"] is True


def test_mini_evaluator_arithmetic_and_references() -> None:
    result = score_rules(
        simple(),
        [
            rule("excel_answer_cell_value", cell="B6", value=120),
            rule("excel_cell_formula_reference", cell="B6", target="B2:B4"),
        ],
    )
    assert result["score"] == 1.0


def test_answer_numeric_family() -> None:
    def build(wb: Workbook) -> None:
        ws = wb.active
        ws["B2"] = 10
        ws["B3"] = 20
        ws["B4"] = 30
        ws["B5"] = "=SUM(B2:B4)"
        ws["C1"] = "=B5/240"

    content = xlsx_bytes(build)
    checks = [
        (rule("excel_answer_percentage", cell="C1", part=60, whole=240), True),
        (rule("excel_answer_percentage", cell="C1", part=1, whole=4), True),
        (rule("excel_answer_round", cell="B5", value=59.96, digits=0), True),
        (rule("excel_answer_growth", cell="B5", base=40, rate=0.5), True),
        (rule("excel_answer_ratio", cell="B5", numerator=180, denominator=3), True),
        (rule("excel_answer_count_if", range="B2:B4", op=">=", threshold=20, count=2), True),
        (rule("excel_answer_sum_if", range="B2:B4", op=">", threshold=15, sum=50), True),
        (rule("excel_answer_aggregate", cell="B5", op="average", range="B2:B4"), False),
        (rule("excel_answer_aggregate", cell="B5", op="max", range="B2:B4"), False),
    ]
    result = score_rules(content, [c[0] for c in checks])
    assert [r["pass"] for r in result["results"]] == [c[1] for c in checks]


def test_answer_date_family() -> None:
    def build(wb: Workbook) -> None:
        ws = wb.active
        ws["A1"] = date(2026, 12, 7)
        ws["A2"] = date(2026, 1, 31)
        ws["A3"] = "=A1+30"
        ws["A4"] = "=A1-A2"

    content = xlsx_bytes(build)
    checks = [
        rule("excel_answer_date_year", cell="A1", value=2026),
        rule("excel_answer_date_month", cell="A1", value=12),
        rule("excel_answer_date_day", cell="A1", value=7),
        rule("excel_answer_date_weekday", cell="A2", weekday=5),
        rule("excel_answer_date_add_days", cell="A3", date="2026-12-07", days=30),
        rule(
            "excel_answer_date_diff_days", cell="A4", start_date="2026-01-31", end_date="2026-12-07"
        ),
        rule("excel_answer_date_month", cell="A3", value=2),
    ]
    result = score_rules(content, checks)
    assert [r["pass"] for r in result["results"]] == [True, True, True, True, True, True, False]


def _set(ws, ref: str, value) -> None:
    ws[ref] = value


def test_answer_lookup_family() -> None:
    def build(wb: Workbook) -> None:
        ws = wb.active
        ws["A2"] = "a"
        ws["A3"] = "b"
        ws["A4"] = "c"
        ws["B2"] = 10
        ws["B3"] = 20
        ws["B4"] = 30
        ws["C1"] = "=B4"

    content = xlsx_bytes(build)
    checks = [
        rule("excel_answer_vlookup", cell="C1", key="c", key_range="A2:A4", value_range="B2:B4"),
        rule("excel_answer_vlookup", cell="C1", key="b", key_range="A2:A4", value_range="B2:B4"),
        rule("excel_answer_index", cell="C1", index=3, value_range="B2:B4"),
        rule("excel_answer_index", cell="C1", index=1, value_range="B2:B4"),
    ]
    result = score_rules(content, checks)
    assert [r["pass"] for r in result["results"]] == [True, False, True, False]


def test_answer_hlookup_family() -> None:
    def build(wb: Workbook) -> None:
        ws = wb.active
        ws["A1"] = "q1"
        ws["B1"] = "q2"
        ws["A2"] = 100
        ws["B2"] = 200
        ws["A4"] = "=B2"

    checks = [
        rule("excel_answer_hlookup", cell="A4", key="q2", key_range="A1:B1", value_range="A2:B2"),
        rule("excel_answer_hlookup", cell="A4", key="q1", key_range="A1:B1", value_range="A2:B2"),
    ]
    result = score_rules(xlsx_bytes(build), checks)
    assert [r["pass"] for r in result["results"]] == [True, False]


def test_answer_reconcile_family() -> None:
    def build(wb: Workbook) -> None:
        ws = wb.active
        ws["B2"] = 10
        ws["B3"] = 20
        ws["B4"] = 30
        ws["B5"] = "=SUM(B2:B4)"
        ws["D1"] = "=B5-SUM(B2:B4)"

    checks = [
        rule("excel_answer_reconcile_sums", range_a="B2:B4", range_b="B2:B4"),
        rule("excel_answer_reconcile_sets", range_a="B2:B4", range_b="B2:B3"),
        rule("excel_answer_reconcile_diff", cell="D1", range_a="B2:B4", range_b="B2:B4"),
        rule("excel_answer_reconcile_diff", cell="D1", range_a="B2:B4", range_b="B2:B3"),
    ]
    result = score_rules(xlsx_bytes(build), checks)
    assert [r["pass"] for r in result["results"]] == [True, False, True, False]


def test_answer_row_fill_distinct() -> None:
    def _fill_rows(wb: Workbook) -> None:
        ws = wb.active
        for r, v in [(1, 5), (2, 5), (3, 5)]:
            ws[f"A{r}"] = v
        ws["C1"] = 3
        ws["C2"] = 4
        ws["C3"] = 5
        ws["D1"] = "=SUM(A1:C1)"
        ws["D3"] = "=SUM(A3:C3)"

    content = xlsx_bytes(_fill_rows)

    checks = [
        rule("excel_answer_fill_down", column="A", from_row=1, to_row=3),
        rule("excel_answer_fill_down", column="C", from_row=1, to_row=3, value=5),
        rule("excel_answer_row_calc", row=1, op="sum", col_from="A", col_to="C", cell="D1"),
        rule("excel_answer_row_calc", row=3, op="sum", col_from="A", col_to="C", cell="D3"),
        rule("excel_answer_distinct", range="A1:A3", count=1),
        rule("excel_answer_distinct", range="C1:C3", count=3),
    ]
    result = score_rules(content, checks)
    assert [r["pass"] for r in result["results"]] == [True, False, True, True, True, True]


def test_answer_text_family() -> None:
    def _fill_text(wb: Workbook) -> None:
        ws = wb.active
        ws["A1"] = "Fusion Office"
        ws["A2"] = "fusion office"
        ws["A3"] = "FUSION OFFICE"
        ws["A4"] = 13
        ws["A5"] = "report contains summary"

    content = xlsx_bytes(_fill_text)

    checks = [
        rule("excel_answer_text_upper", cell="A3"),
        rule("excel_answer_text_upper", cell="A1"),
        rule("excel_answer_text_lower", cell="A2"),
        rule("excel_answer_text_lower", cell="A1"),
        rule("excel_answer_text_len", cell="A1", length=13),
        rule("excel_answer_text_len", cell="A4", length=2),
        rule("excel_answer_text_contains", cell="A5", text="summary"),
        rule("excel_answer_text_contains", cell="A5", text="missing"),
        rule("excel_answer_text_concat", cell="A1", parts=["Fusion", " ", "Office"]),
        rule("excel_answer_text_concat", cell="A1", parts=["Fusion"]),
    ]
    result = score_rules(content, checks)
    assert [r["pass"] for r in result["results"]] == [
        True,
        False,
        True,
        False,
        True,
        False,
        True,
        False,
        True,
        False,
    ]


def test_formula_family() -> None:
    def _fill_formulas(wb: Workbook) -> None:
        ws = wb.active
        ws["A1"] = 1
        ws["A2"] = 2
        ws["B1"] = "=SUM(A1:A2)"
        ws["B2"] = "=IF(SUM(A1:A2)>2,MAX(A1:A2),0)"
        ws["B3"] = "=$A$1+A2"
        ws["B4"] = "=Sheet2!A1+1"
        ws["B5"] = "=A1+A2"
        ws["B6"] = "=SUM(A1,A2)"
        ws["B7"] = "plain"
        ws2 = wb.create_sheet("Sheet2")
        ws2["A1"] = 10

    content = xlsx_bytes(_fill_formulas)
    checks = [
        rule("excel_cell_formula_present", cell="B1"),
        rule("excel_cell_formula_present", cell="B7"),
        rule("excel_cell_formula_function", cell="B2", function="MAX"),
        rule("excel_cell_formula_function", cell="B7", function="MAX"),
        rule("excel_cell_formula_outer_function", cell="B2", function="IF"),
        rule("excel_cell_formula_outer_function", cell="B2", function="SUM"),
        rule("excel_cell_formula_nests", cell="B2", depth=2),
        rule("excel_cell_formula_nests", cell="B1", depth=2),
        rule("excel_cell_formula_nests_function", cell="B2", function="SUM", within="IF"),
        rule("excel_cell_formula_reference", cell="B1", target="A1:A2"),
        rule("excel_cell_formula_reference", cell="B1", target="A1"),
        rule("excel_cell_formula_reference_anchoring", cell="B3", target="A1", anchored=True),
        rule("excel_cell_formula_reference_anchoring", cell="B3", target="A2", anchored=False),
        rule("excel_cell_formula_reference_anchoring", cell="B3", target="A2", anchored=True),
        rule("excel_cell_formula_reference_sheet", cell="B4", sheet="Sheet2"),
        rule("excel_cell_formula_reference_sheet", cell="B5", sheet="Sheet2"),
        rule("excel_cell_formula_no_literal", cell="B5"),
        rule("excel_cell_formula_no_literal", cell="B4"),
        rule("excel_cell_formula_args_count", cell="B6", function="SUM", args=2),
        rule("excel_cell_formula_args_count", cell="B6", function="SUM", args=3),
    ]
    result = score_rules(content, checks)
    expected = [
        True,
        False,
        True,
        False,
        True,
        False,
        True,
        False,
        True,
        True,
        True,
        True,
        True,
        False,
        True,
        False,
        True,
        False,
        True,
        False,
    ]
    assert [r["pass"] for r in result["results"]] == expected


def test_value_unavailable_is_runtime_error_not_silent_pass() -> None:
    # A formula the mini-evaluator cannot resolve leaves the value unknown;
    # the rule must fail loudly, never guess.
    content = xlsx_bytes(lambda wb: _set(wb.active, "A1", "=FORECAST.ETS(A2,A3,A4)"))
    result = score_rules(content, [rule("excel_answer_cell_value", cell="A1", value=1)])
    assert result["results"][0]["pass"] is False
    assert result["results"][0]["error_code"] == "runtime_error"


def test_endpoint_rewards_check_roundtrip(client: TestClient) -> None:
    response = client.post(
        "/v1/rewards/check",
        files={
            "file": (
                "candidate.xlsx",
                simple(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={
            "fmt": "xlsx",
            "rules": '[{"id": "excel_answer_aggregate", "args": {"cell": "B5", "op": "sum", "range": "B2:B4"}}]',
            "base_sha256": "ab" * 32,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["score"] == 1.0
    assert body["integrity"]["opens"] is True
    assert body["results"][0]["pass"] is True
    assert body["base_sha256"] == "ab" * 32


def test_endpoint_rejects_other_formats(client: TestClient) -> None:
    response = client.post(
        "/v1/rewards/check",
        files={"file": ("candidate.xlsx", simple(), "application/octet-stream")},
        data={"fmt": "docx", "rules": "[]"},
    )
    assert response.status_code == 422


def test_endpoint_rejects_bad_rules_payload(client: TestClient) -> None:
    for rules in ["not json", '{"id": "x"}', "[1]"]:
        response = client.post(
            "/v1/rewards/check",
            files={"file": ("candidate.xlsx", simple(), "application/octet-stream")},
            data={"fmt": "xlsx", "rules": rules},
        )
        assert response.status_code == 422


def test_endpoint_rejects_empty_file(client: TestClient) -> None:
    response = client.post(
        "/v1/rewards/check",
        files={"file": ("candidate.xlsx", b"", "application/octet-stream")},
        data={"fmt": "xlsx", "rules": "[]"},
    )
    assert response.status_code == 422


def test_rule_count_matches_issue_91_scope() -> None:
    from office_api.rewards import RULES

    answer = [r for r in RULES if r.startswith("excel_answer_")]
    formula = [r for r in RULES if r.startswith("excel_cell_formula_")]
    assert len(answer) == 28
    assert len(formula) == 10
