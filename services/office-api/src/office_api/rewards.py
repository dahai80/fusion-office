# Deterministic OOXML rule scorer (issue #91). Rule ids follow the OfficeRL
# naming (arXiv 2612.13448, Apache-2.0); semantics are implemented from the
# fusion-bench office task families — no upstream code was available to port.
# Pass/fail only, no partial credit; scorer faults (runtime_error,
# unsupported_rule) fail the rule and log loud, never pass silently.

from __future__ import annotations

import io
import logging
import math
import re
import zipfile
from datetime import date, datetime, timedelta

from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string, coordinate_to_tuple

logger = logging.getLogger("office_api.rewards")

RUNTIME_ERROR = "runtime_error"
UNSUPPORTED_RULE = "unsupported_rule"
NO_VALUE = "value_unavailable"

MAX_FORMULA_CELLS = 20000
MAX_RANGE_CELLS = 100000


class RuleError(Exception):
    pass


def _parse_ref(ref: str) -> tuple[int, int]:
    m = re.fullmatch(r"\$?([A-Za-z]{1,3})\$?(\d+)", ref.strip())
    if not m:
        raise RuleError(f"bad cell ref {ref!r}")
    return coordinate_to_tuple(f"{m.group(1)}{m.group(2)}")


def parse_range(spec: str, default_sheet: str | None = None) -> tuple[str, int, int, int, int]:
    text = spec.strip()
    sheet = default_sheet
    if "!" in text:
        sheet_part, text = text.rsplit("!", 1)
        sheet = sheet_part.strip("'")
    text = text.replace("$", "")
    if ":" in text:
        start, end = text.split(":", 1)
        r1, c1 = _parse_ref(start)
        r2, c2 = _parse_ref(end)
    else:
        (r1, c1) = _parse_ref(text)
        r2, c2 = r1, c1
    if r1 > r2:
        r1, r2 = r2, r1
    if c1 > c2:
        c1, c2 = c2, c1
    if (r2 - r1 + 1) * (c2 - c1 + 1) > MAX_RANGE_CELLS:
        raise RuleError(f"range {spec!r} over {MAX_RANGE_CELLS} cells")
    return sheet or "", r1, c1, r2, c2


_EPOCH = date(1899, 12, 30)


def _serial(value: date) -> float:
    return float((value - _EPOCH).days)


def _num(value: object) -> float | None:
    if isinstance(value, datetime):
        return _serial(value.date())
    if isinstance(value, date):
        return _serial(value)
    if value is None or isinstance(value, bool | str):
        if isinstance(value, str):
            try:
                return float(value.strip())
            except ValueError:
                return None
        return None
    if isinstance(value, (int, float)):
        f = float(value)
        return f if math.isfinite(f) else None
    return None


def _close(have: float | None, want: float, tol: float) -> bool:
    return have is not None and abs(have - want) <= tol + 1e-9


def _date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            pass
        try:
            return datetime.strptime(value.strip(), "%Y/%m/%d").date()
        except ValueError:
            return None
    if isinstance(value, (int, float)):
        try:
            return date(1899, 12, 30) + timedelta(days=int(value))
        except (ValueError, OverflowError):
            return None
    return None


def _parse_date_arg(args: dict, key: str) -> date:
    raw = args.get(key)
    parsed = _date(raw)
    if parsed is None:
        raise RuleError(f"{key}={raw!r} is not a date")
    return parsed


# Minimal deterministic formula evaluator: fills the gap when a candidate
# workbook has no cached values (files written by openpyxl and most tool
# output). Covers arithmetic, comparisons and the aggregate/text functions
# the answer rules inspect; anything else leaves the value unresolved and
# the rule fails with value_unavailable — logged loud, never guessed.
_EVAL_FUNCS = {
    "SUM": lambda vals: sum(vals),
    "AVERAGE": lambda vals: sum(vals) / len(vals) if vals else 0.0,
    "MIN": lambda vals: min(vals) if vals else 0.0,
    "MAX": lambda vals: max(vals) if vals else 0.0,
    "COUNT": lambda vals: float(len(vals)),
    "ROUND": lambda vals: float(round(vals[0], int(vals[1]) if len(vals) > 1 else 0)),
    "ABS": lambda vals: abs(vals[0]),
    "IF": lambda vals: vals[1] if vals[0] else (vals[2] if len(vals) > 2 else 0.0),
    "CONCAT": lambda vals: "".join(str(v) for v in vals),
    "UPPER": lambda vals: str(vals[0]).upper(),
    "LOWER": lambda vals: str(vals[0]).lower(),
    "LEN": lambda vals: float(len(str(vals[0]))),
}

_TOKEN = re.compile(
    r"(?P<func>[A-Za-z_][A-Za-z0-9_.]*)\s*(?=\()|(?P<cell>\$?[A-Za-z]{1,3}\$?\d+)"
    r"|(?P<num>-?\d+(?:\.\d+)?)|(?P<str>\"[^\"]*\")|(?P<op><>|>=|<=|[><+\-*/^(),:=])"
)


class _EvalContext:
    def __init__(
        self,
        values: dict[tuple[int, int], object],
        formulas: dict[tuple[int, int], str],
        owner: WorkbookView,
        sheet_key: str,
    ):
        self.values = values
        self.formulas = formulas
        self.owner = owner
        self.sheet_key = sheet_key

    def resolve(self, row: int, col: int) -> object:
        if (row, col) in self.values:
            return self.values[(row, col)]
        formula = self.formulas.get((row, col))
        if formula is None or self.owner._eval_budget <= 0:
            return None
        self.owner._eval_budget -= 1
        try:
            value = _eval_formula(formula[1:], self)
        except RuleError as error:
            logger.info(
                "rewards: formula at %s!%s unevaluable: %s", self.sheet_key, f"R{row}C{col}", error
            )
            self.owner.unevaluable.add((self.sheet_key, row, col))
            return None
        self.values[(row, col)] = value
        return value


def _eval_formula(formula: str, ctx: _EvalContext) -> object:
    tokens: list[tuple[str, str]] = []
    pos = 0
    while pos < len(formula):
        if formula[pos].isspace():
            pos += 1
            continue
        m = _TOKEN.match(formula, pos)
        if not m:
            raise RuleError(f"unparsable formula near {formula[pos : pos + 12]!r}")
        kind = m.lastgroup or "op"
        tokens.append((kind, m.group(kind)))
        pos = m.end()
    value, end = _eval_expr(tokens, 0, ctx, 0)
    if end != len(tokens):
        raise RuleError(f"trailing tokens in {formula!r}")
    return value


_PRECEDENCE: dict[str, int] = {
    "=": 1,
    "<>": 1,
    "<": 1,
    ">": 1,
    "<=": 1,
    ">=": 1,
    "+": 2,
    "-": 2,
    "*": 3,
    "/": 3,
    "^": 4,
}


def _eval_expr(
    tokens: list[tuple[str, str]], pos: int, ctx: _EvalContext, min_prec: int
) -> tuple[object, int]:
    left, pos = _eval_atom(tokens, pos, ctx)
    while pos < len(tokens):
        kind, text = tokens[pos]
        prec = _PRECEDENCE.get(text, 0)
        if kind != "op" or prec < max(min_prec, 1):
            break
        pos += 1
        right, pos = _eval_expr(tokens, pos, ctx, prec + 1)
        left = _apply_op(text, left, right)
    return left, pos


def _apply_op(op: str, left: object, right: object) -> object:
    if op in ("=", "<>", "<", ">", "<=", ">="):
        lnum, rnum = _num(left), _num(right)
        if lnum is not None and rnum is not None:
            cmp = (lnum > rnum) - (lnum < rnum)
        else:
            cmp = (str(left) > str(right)) - (str(left) < str(right))
        return {
            "=": cmp == 0,
            "<>": cmp != 0,
            "<": cmp < 0,
            ">": cmp > 0,
            "<=": cmp <= 0,
            ">=": cmp >= 0,
        }[op]
    lnum, rnum = _num(left), _num(right)
    if lnum is None or rnum is None:
        raise RuleError(f"arithmetic on non-numeric {left!r} {op} {right!r}")
    if op == "+":
        return lnum + rnum
    if op == "-":
        return lnum - rnum
    if op == "*":
        return lnum * rnum
    if op == "/":
        if rnum == 0:
            raise RuleError("division by zero")
        return lnum / rnum
    return lnum**rnum


def _eval_atom(tokens: list[tuple[str, str]], pos: int, ctx: _EvalContext) -> tuple[object, int]:
    if pos >= len(tokens):
        raise RuleError("unexpected end of formula")
    kind, text = tokens[pos]
    if kind == "op" and text == "(":
        value, pos = _eval_expr(tokens, pos + 1, ctx, 0)
        if pos >= len(tokens) or tokens[pos][1] != ")":
            raise RuleError("missing closing paren")
        return value, pos + 1
    if kind == "op" and text == "-":
        value, pos = _eval_atom(tokens, pos + 1, ctx)
        num = _num(value)
        if num is None:
            raise RuleError(f"unary minus on {value!r}")
        return -num, pos
    if kind == "num":
        return float(text), pos + 1
    if kind == "str":
        return text[1:-1], pos + 1
    if kind == "cell":
        row, col = _parse_ref(text)
        return ctx.resolve(row, col), pos + 1
    if kind == "func":
        name = text.upper()
        if pos + 1 >= len(tokens) or tokens[pos + 1][1] != "(":
            raise RuleError(f"function {name} without (")
        pos += 2
        args: list[object] = []
        if pos < len(tokens) and tokens[pos][1] == ")":
            return _call_func(name, args), pos + 1
        while True:
            if tokens[pos][0] == "cell" and pos + 1 < len(tokens) and tokens[pos + 1][1] == ":":
                if pos + 2 >= len(tokens) or tokens[pos + 2][0] != "cell":
                    raise RuleError("range end is not a cell ref")
                args.append(_range_numbers(tokens[pos][1], tokens[pos + 2][1], ctx))
                pos += 3
            else:
                value, pos = _eval_expr(tokens, pos, ctx, 0)
                args.append(value)
            if pos < len(tokens) and tokens[pos][1] == ",":
                pos += 1
                continue
            if pos < len(tokens) and tokens[pos][1] == ")":
                return _call_func(name, args), pos + 1
            raise RuleError(f"bad argument list in {name}()")
    raise RuleError(f"unexpected token {text!r}")


def _range_numbers(start_ref: str, end_ref: str, ctx: _EvalContext) -> list[float]:
    sheet, r1, c1, r2, c2 = parse_range(f"{start_ref}:{end_ref}")
    if sheet:
        raise RuleError("cross-sheet range in formula evaluation")
    out: list[float] = []
    for row in range(r1, r2 + 1):
        for col in range(c1, c2 + 1):
            num = _num(ctx.values.get((row, col)))
            if num is not None:
                out.append(num)
    return out


def _call_func(name: str, args: list[object]) -> object:
    if name in ("SUM", "AVERAGE", "MIN", "MAX", "COUNT"):
        vals: list[float] = []
        for arg in args:
            if isinstance(arg, list):
                vals.extend(float(v) for v in arg)
            elif (num := _num(arg)) is not None:
                vals.append(num)
        return _EVAL_FUNCS[name](vals)
    if name not in _EVAL_FUNCS:
        raise RuleError(f"unsupported function {name}")
    return _EVAL_FUNCS[name](args)


class WorkbookView:
    # Two reads over one candidate: computed values (cached, or mini-evaluated
    # from the formula when the producer wrote no cache) and raw formulas.
    def __init__(self, content: bytes):
        buf = io.BytesIO(content)
        self.wb_values = load_workbook(filename=buf, data_only=True, read_only=False)
        buf.seek(0)
        self.wb_formulas = load_workbook(filename=buf, data_only=False, read_only=False)
        self._evaluated: dict[str, dict[tuple[int, int], object]] = {}
        self._formulas: dict[str, dict[tuple[int, int], str]] = {}
        self.unevaluable: set[tuple[str, int, int]] = set()
        self._eval_budget = MAX_FORMULA_CELLS

    def sheet_names(self) -> list[str]:
        return list(self.wb_values.sheetnames)

    def _sheet(self, wb, name: str | None):
        if name:
            if name not in wb.sheetnames:
                raise RuleError(f"no sheet {name!r}")
            return wb[name]
        return wb[wb.sheetnames[0]]

    def value_at(self, sheet: str | None, row: int, col: int) -> object:
        key = sheet or ""
        values = self._evaluated.get(key)
        if values is None:
            values = self._scan(sheet)
        ctx = _EvalContext(values, self._formulas.setdefault(key, {}), self, key)
        return ctx.resolve(row, col)

    def _scan(self, sheet: str | None) -> dict[tuple[int, int], object]:
        key = sheet or ""
        if key in self._evaluated:
            return self._evaluated[key]
        ws_v = self._sheet(self.wb_values, sheet)
        ws_f = self._sheet(self.wb_formulas, sheet)
        values: dict[tuple[int, int], object] = {}
        formulas: dict[tuple[int, int], str] = {}
        for row in ws_v.iter_rows():
            for cell in row:
                if cell.value is not None:
                    values[(cell.row, cell.column)] = cell.value
        for row in ws_f.iter_rows():
            for cell in row:
                raw = cell.value
                if isinstance(raw, str) and raw.startswith("="):
                    formulas[(cell.row, cell.column)] = raw
        self._evaluated[key] = values
        self._formulas[key] = formulas
        return values

    def formula_at(self, sheet: str | None, row: int, col: int) -> str | None:
        ws = self._sheet(self.wb_formulas, sheet)
        raw = ws.cell(row=row, column=col).value
        if isinstance(raw, str) and raw.startswith("="):
            return raw
        return None


def _func_name(formula: str) -> str:
    m = re.match(r"=\s*([A-Za-z_][A-Za-z0-9_.]*)\s*\(", formula)
    return m.group(1).upper() if m else ""


def _func_args(formula: str) -> list[str]:
    depth = 0
    start = formula.find("(")
    if start < 0:
        return []
    parts: list[str] = []
    cur_start = start + 1
    for i in range(start, len(formula)):
        ch = formula[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                tail = formula[cur_start:i]
                if tail.strip() or parts:
                    parts.append(tail)
                break
        elif ch == "," and depth == 1:
            parts.append(formula[cur_start:i])
            cur_start = i + 1
    return parts


# --- rule helpers -----------------------------------------------------------


def _cell_value(view: WorkbookView, args: dict, key: str = "cell") -> object:
    sheet, row, col, _, _ = parse_range(str(args.get(key, "")))
    sheet_key = sheet or ""
    value = view.value_at(sheet or None, row, col)
    if (sheet_key, row, col) in view.unevaluable:
        # Scorer fault, not a wrong answer: fail loud with runtime_error (#91).
        raise RuleError(f"value at {args.get(key)!r} is unevaluable")
    return value


def _cell_number(view: WorkbookView, args: dict, key: str = "cell") -> float | None:
    return _num(_cell_value(view, args, key))


def _range_numbers_arg(view: WorkbookView, args: dict, key: str) -> list[float]:
    sheet, r1, c1, r2, c2 = parse_range(str(args.get(key, "")))
    out: list[float] = []
    for row in range(r1, r2 + 1):
        for col in range(c1, c2 + 1):
            num = _num(view.value_at(sheet or None, row, col))
            if num is not None:
                out.append(num)
    return out


def _require(args: dict, *keys: str) -> None:
    missing = [k for k in keys if k not in args]
    if missing:
        raise RuleError(f"missing args: {', '.join(missing)}")


def _tolerance(args: dict) -> float:
    raw = _num(args.get("tolerance"))
    return raw if raw is not None and raw >= 0 else 1e-6


def _cmp_ok(have: float | None, op: str, want: float) -> bool:
    if have is None:
        return False
    return {
        ">": have > want,
        "<": have < want,
        ">=": have >= want,
        "<=": have <= want,
        "==": abs(have - want) <= 1e-9,
    }[op]


# --- excel_answer_* rules ---------------------------------------------------


def r_aggregate(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "op", "range")
    vals = _range_numbers_arg(view, args, "range")
    if not vals:
        return False
    op = str(args["op"]).lower()
    funcs = {
        "sum": sum,
        "average": lambda v: sum(v) / len(v),
        "avg": lambda v: sum(v) / len(v),
        "min": min,
        "max": max,
        "count": len,
    }
    if op not in funcs:
        raise RuleError(f"unknown aggregate op {op!r}")
    return _close(_cell_number(view, args), funcs[op](vals), _tolerance(args))


def r_cell_value(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "value")
    want = args["value"]
    have = _cell_value(view, args)
    if isinstance(want, (int, float)) and not isinstance(want, bool):
        return _close(_num(have), float(want), _tolerance(args))
    return isinstance(have, str) and have.strip() == str(want).strip()


def r_percentage(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "part", "whole")
    have = _cell_number(view, args)
    whole = _num(args["whole"])
    part = _num(args["part"])
    if have is None or whole is None or part is None or whole == 0:
        return False
    want = part / whole
    # accept both 0.25 and 25 for a quarter: compare in fraction space
    have_frac = have / 100 if abs(have) > 1 else have
    return _close(have_frac, want, max(_tolerance(args), abs(want) * 1e-6))


def r_round(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "value", "digits")
    have = _cell_number(view, args)
    value = _num(args["value"])
    digits = _num(args["digits"])
    if have is None or value is None or digits is None:
        return False
    return _close(have, round(value, int(digits)), 1e-9)


def r_growth(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "base", "rate")
    have = _cell_number(view, args)
    base = _num(args["base"])
    rate = _num(args["rate"])
    if have is None or base is None or rate is None:
        return False
    return _close(have, base * (1 + rate), _tolerance(args))


def r_ratio(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "numerator", "denominator")
    have = _cell_number(view, args)
    den = _num(args["denominator"])
    num = _num(args["numerator"])
    if have is None or num is None or den is None or den == 0:
        return False
    return _close(have, num / den, _tolerance(args))


def r_count_if(view: WorkbookView, args: dict) -> bool:
    _require(args, "range", "op", "threshold", "count")
    vals = _range_numbers_arg(view, args, "range")
    threshold = _num(args["threshold"])
    if threshold is None:
        raise RuleError(f"threshold {args['threshold']!r} is not numeric")
    op = str(args["op"])
    if op not in (">", "<", ">=", "<=", "=="):
        raise RuleError(f"unknown comparison op {op!r}")
    want = _num(args["count"])
    return want is not None and _close(
        float(sum(1 for v in vals if _cmp_ok(v, op, threshold))), want, _tolerance(args)
    )


def r_sum_if(view: WorkbookView, args: dict) -> bool:
    _require(args, "range", "op", "threshold", "sum")
    vals = _range_numbers_arg(view, args, "range")
    threshold = _num(args["threshold"])
    if threshold is None:
        raise RuleError(f"threshold {args['threshold']!r} is not numeric")
    op = str(args["op"])
    if op not in (">", "<", ">=", "<=", "=="):
        raise RuleError(f"unknown comparison op {op!r}")
    want = _num(args["sum"])
    return want is not None and _close(
        sum(v for v in vals if _cmp_ok(v, op, threshold)), want, _tolerance(args)
    )


def _date_rule(part: str):
    def rule(view: WorkbookView, args: dict) -> bool:
        _require(args, "cell", "value" if part != "weekday" else "weekday")
        have = _date(_cell_value(view, args))
        if have is None:
            return False
        if part == "weekday":
            want = _num(args["weekday"])
            return want is not None and have.weekday() == int(want)  # Monday=0, Sunday=6
        want = _num(args["value"])
        return want is not None and getattr(have, part) == int(want)

    return rule


def r_date_add_days(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "date", "days")
    have = _date(_cell_value(view, args))
    start = _parse_date_arg(args, "date")
    days = _num(args["days"])
    if have is None or days is None:
        return False
    return have == start + timedelta(days=int(days))


def r_date_diff_days(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "start_date", "end_date")
    have = _cell_number(view, args)
    start = _parse_date_arg(args, "start_date")
    end = _parse_date_arg(args, "end_date")
    if have is None:
        return False
    return _close(have, float((end - start).days), _tolerance(args))


def r_vlookup(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "key", "key_range", "value_range")
    return _lookup(view, args, exact=True)


def r_hlookup(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "key", "key_range", "value_range")
    return _lookup(view, args, exact=True, horizontal=True)


def r_index(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "index", "value_range")
    have = _cell_value(view, args)
    index = _num(args["index"])
    sheet, r1, c1, r2, c2 = parse_range(str(args["value_range"]))
    if index is None or index < 1:
        return False
    cells = [(row, col) for row in range(r1, r2 + 1) for col in range(c1, c2 + 1)]
    if int(index) > len(cells):
        return False
    want = view.value_at(sheet or None, *cells[int(index) - 1])
    return _value_equal(have, want)


def _lookup(view: WorkbookView, args: dict, exact: bool, horizontal: bool = False) -> bool:
    have = _cell_value(view, args)
    key = args["key"]
    sheet_k, kr1, kc1, kr2, kc2 = parse_range(str(args["key_range"]))
    sheet_v, vr1, vc1, vr2, vc2 = parse_range(str(args["value_range"]))
    if horizontal:
        keys = [(kr1, c) for c in range(kc1, kc2 + 1)]
        vals = [(vr1, c) for c in range(vc1, vc2 + 1)]
    else:
        keys = [(r, kc1) for r in range(kr1, kr2 + 1)]
        vals = [(r, vc1) for r in range(vr1, vr2 + 1)]
    match = None
    for pos, (row, col) in enumerate(keys):
        got = view.value_at(sheet_k or None, row, col)
        if _value_equal(got, key):
            match = pos
            break
    if match is None or match >= len(vals):
        return False
    want = view.value_at(sheet_v or None, *vals[match])
    return _value_equal(have, want)


def _value_equal(have: object, want: object) -> bool:
    hnum, wnum = _num(have), _num(want)
    if hnum is not None and wnum is not None:
        return abs(hnum - wnum) <= 1e-9
    return (
        str(have or "").strip() == str(want or "").strip()
        if have is not None and want is not None
        else have == want
    )


def r_reconcile_sets(view: WorkbookView, args: dict) -> bool:
    _require(args, "range_a", "range_b")
    a = sorted(_range_numbers_arg(view, args, "range_a"))
    b = sorted(_range_numbers_arg(view, args, "range_b"))
    return a == b


def r_reconcile_sums(view: WorkbookView, args: dict) -> bool:
    _require(args, "range_a", "range_b")
    a = sum(_range_numbers_arg(view, args, "range_a"))
    b = sum(_range_numbers_arg(view, args, "range_b"))
    return _close(a, b, _tolerance(args))


def r_reconcile_diff(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "range_a", "range_b")
    a = sum(_range_numbers_arg(view, args, "range_a"))
    b = sum(_range_numbers_arg(view, args, "range_b"))
    return _close(_cell_number(view, args), a - b, _tolerance(args))


def r_row_calc(view: WorkbookView, args: dict) -> bool:
    _require(args, "row", "op", "col_from", "col_to", "cell")
    row = int(_num(args["row"]) or 0)
    c1 = column_index_from_string(str(args["col_from"]))
    c2 = column_index_from_string(str(args["col_to"]))
    sheet = str(args.get("sheet", "") or "") or None
    vals = [v for c in range(c1, c2 + 1) if (v := _num(view.value_at(sheet, row, c))) is not None]
    if not vals:
        return False
    op = str(args["op"]).lower()
    funcs = {
        "sum": sum,
        "average": lambda v: sum(v) / len(v),
        "avg": lambda v: sum(v) / len(v),
        "min": min,
        "max": max,
        "count": len,
    }
    if op not in funcs:
        raise RuleError(f"unknown row op {op!r}")
    return _close(_cell_number(view, args), funcs[op](vals), _tolerance(args))


def r_fill_down(view: WorkbookView, args: dict) -> bool:
    _require(args, "column", "from_row", "to_row")
    col = column_index_from_string(str(args["column"]))
    r1 = int(_num(args["from_row"]) or 0)
    r2 = int(_num(args["to_row"]) or 0)
    sheet = str(args.get("sheet", "") or "") or None
    if r1 < 1 or r2 < r1:
        raise RuleError("bad from_row/to_row")
    values = [view.value_at(sheet, r, col) for r in range(r1, r2 + 1)]
    if any(v is None for v in values):
        return False
    if "value" in args:
        return all(_value_equal(v, args["value"]) for v in values)
    first = values[0]
    return all(_value_equal(v, first) for v in values[1:])


def r_distinct(view: WorkbookView, args: dict) -> bool:
    _require(args, "range", "count")
    sheet, r1, c1, r2, c2 = parse_range(str(args["range"]))
    seen: list[object] = []
    for row in range(r1, r2 + 1):
        for col in range(c1, c2 + 1):
            v = view.value_at(sheet or None, row, col)
            if v is None:
                continue
            if not any(_value_equal(v, s) for s in seen):
                seen.append(v)
    want = _num(args["count"])
    return want is not None and len(seen) == int(want)


def r_text_concat(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "parts")
    have = _cell_value(view, args)
    parts = args["parts"]
    if not isinstance(parts, list):
        raise RuleError("parts must be a list")
    return str(have or "").strip() == "".join(str(p) for p in parts).strip()


def _text_rule(transform):
    def rule(view: WorkbookView, args: dict) -> bool:
        _require(args, "cell")
        have = _cell_value(view, args)
        return isinstance(have, str) and have == transform(have)

    return rule


def r_text_len(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "length")
    have = _cell_value(view, args)
    want = _num(args["length"])
    return want is not None and isinstance(have, str) and len(have) == int(want)


def r_text_contains(view: WorkbookView, args: dict) -> bool:
    _require(args, "cell", "text")
    have = _cell_value(view, args)
    return isinstance(have, str) and str(args["text"]) in have


# --- excel_cell_formula_* rules ---------------------------------------------


def _formula(view: WorkbookView, args: dict) -> str:
    _require(args, "cell")
    sheet, row, col, _, _ = parse_range(str(args["cell"]))
    formula = view.formula_at(sheet or None, row, col)
    if formula is None:
        raise RuleError(f"cell {args['cell']!r} holds no formula")
    return formula


def _strip_anchors(ref: str) -> str:
    return ref.replace("$", "").upper()


def r_formula_present(view: WorkbookView, args: dict) -> bool:
    return bool(_formula(view, args))


def r_formula_function(view: WorkbookView, args: dict) -> bool:
    _require(args, "function")
    formula = _formula(view, args)
    return (
        re.search(rf"\b{re.escape(str(args['function']).upper())}\s*\(", formula.upper())
        is not None
    )


def r_formula_outer_function(view: WorkbookView, args: dict) -> bool:
    _require(args, "function")
    outer = _func_name(_formula(view, args))
    return outer == str(args["function"]).upper()


def r_formula_nests(view: WorkbookView, args: dict) -> bool:
    _require(args, "depth")
    formula = _formula(view, args)
    depth = max_depth = 0
    for ch in formula:
        if ch == "(":
            depth += 1
            max_depth = max(max_depth, depth)
        elif ch == ")":
            depth -= 1
    want = _num(args["depth"])
    return want is not None and max_depth >= int(want)


def r_formula_nests_function(view: WorkbookView, args: dict) -> bool:
    _require(args, "function", "within")
    formula = _formula(view, args)
    inner = re.search(rf"\b{re.escape(str(args['function']).upper())}\s*\(", formula.upper())
    outer_name = _func_name(formula)
    return (
        inner is not None
        and outer_name == str(args["within"]).upper()
        and inner.start() > formula.find("(")
    )


def r_formula_reference(view: WorkbookView, args: dict) -> bool:
    _require(args, "target")
    formula = _strip_anchors(_formula(view, args))
    target = _strip_anchors(str(args["target"])).upper()
    # word-boundary match so B2 does not match B20
    return re.search(rf"(?<![A-Z0-9:]){re.escape(target)}(?![0-9])", formula) is not None


def r_formula_reference_anchoring(view: WorkbookView, args: dict) -> bool:
    _require(args, "target", "anchored")
    formula = _formula(view, args)
    target = _strip_anchors(str(args["target"])).upper()
    for m in re.finditer(r"(?<![A-Z0-9:])\$?[A-Z]{1,3}\$?\d+(?![0-9])", formula.upper()):
        if _strip_anchors(m.group(0)) != target:
            continue
        anchored = m.group(0).count("$") == 2
        if anchored == bool(args["anchored"]):
            return True
    return False


def r_formula_reference_sheet(view: WorkbookView, args: dict) -> bool:
    _require(args, "sheet")
    pattern = rf"'?{re.escape(str(args['sheet']))}'?!"
    return re.search(pattern, _formula(view, args)) is not None


def r_formula_no_literal(view: WorkbookView, args: dict) -> bool:
    formula = _formula(view, args)
    stripped = re.sub(r'"[^"]*"', "", formula)
    return re.search(r"(?<![A-Za-z0-9_.])\d+(\.\d+)?", stripped) is None


def r_formula_args_count(view: WorkbookView, args: dict) -> bool:
    _require(args, "function", "args")
    formula = _formula(view, args)
    if _func_name(formula) != str(args["function"]).upper():
        return False
    want = _num(args["args"])
    return want is not None and len(_func_args(formula)) == int(want)


RULES: dict[str, object] = {
    # 28 answer rules: value expectations over computed cell content
    "excel_answer_aggregate": r_aggregate,
    "excel_answer_cell_value": r_cell_value,
    "excel_answer_percentage": r_percentage,
    "excel_answer_round": r_round,
    "excel_answer_growth": r_growth,
    "excel_answer_ratio": r_ratio,
    "excel_answer_count_if": r_count_if,
    "excel_answer_sum_if": r_sum_if,
    "excel_answer_date_add_days": r_date_add_days,
    "excel_answer_date_diff_days": r_date_diff_days,
    "excel_answer_date_year": _date_rule("year"),
    "excel_answer_date_month": _date_rule("month"),
    "excel_answer_date_day": _date_rule("day"),
    "excel_answer_date_weekday": _date_rule("weekday"),
    "excel_answer_vlookup": r_vlookup,
    "excel_answer_hlookup": r_hlookup,
    "excel_answer_index": r_index,
    "excel_answer_reconcile_sets": r_reconcile_sets,
    "excel_answer_reconcile_sums": r_reconcile_sums,
    "excel_answer_reconcile_diff": r_reconcile_diff,
    "excel_answer_row_calc": r_row_calc,
    "excel_answer_fill_down": r_fill_down,
    "excel_answer_distinct": r_distinct,
    "excel_answer_text_concat": r_text_concat,
    "excel_answer_text_upper": _text_rule(str.upper),
    "excel_answer_text_lower": _text_rule(str.lower),
    "excel_answer_text_len": r_text_len,
    "excel_answer_text_contains": r_text_contains,
    # 10 formula rules: shape expectations over the formula string
    "excel_cell_formula_present": r_formula_present,
    "excel_cell_formula_function": r_formula_function,
    "excel_cell_formula_outer_function": r_formula_outer_function,
    "excel_cell_formula_nests": r_formula_nests,
    "excel_cell_formula_nests_function": r_formula_nests_function,
    "excel_cell_formula_reference": r_formula_reference,
    "excel_cell_formula_reference_anchoring": r_formula_reference_anchoring,
    "excel_cell_formula_reference_sheet": r_formula_reference_sheet,
    "excel_cell_formula_no_literal": r_formula_no_literal,
    "excel_cell_formula_args_count": r_formula_args_count,
}


def check_integrity(content: bytes) -> dict[str, bool]:
    # Whole-file check first (issue #91): unopenable = score 0.0, rules skipped.
    buf = io.BytesIO(content)
    if not zipfile.is_zipfile(buf):
        return {"opens": False, "repairable": False}
    try:
        WorkbookView(content)
        return {"opens": True, "repairable": False}
    except Exception as error:  # noqa: BLE001 - any load failure means repairable
        logger.warning("rewards: candidate workbook does not open cleanly: %s", error)
        return {"opens": False, "repairable": True}


def score_rules(content: bytes, rules: list[dict]) -> dict[str, object]:
    integrity = check_integrity(content)
    results: list[dict[str, object]] = []
    score = 0.0
    if integrity["opens"]:
        view = WorkbookView(content)
        all_pass = True
        for spec in rules:
            rule_id = str((spec or {}).get("id", ""))
            args = (spec or {}).get("args") or {}
            fn = RULES.get(rule_id)
            if fn is None:
                logger.warning(
                    "rewards: unsupported rule %r — fails the group, never silent", rule_id
                )
                results.append({"id": rule_id, "pass": False, "error_code": UNSUPPORTED_RULE})
                all_pass = False
                continue
            try:
                passed = bool(fn(view, dict(args)))
                results.append({"id": rule_id, "pass": passed, "error_code": None})
                all_pass = all_pass and passed
            except RuleError as error:
                logger.warning("rewards: rule %r runtime error: %s", rule_id, error)
                results.append({"id": rule_id, "pass": False, "error_code": RUNTIME_ERROR})
                all_pass = False
            except Exception:
                logger.exception("rewards: rule %r crashed", rule_id)
                results.append({"id": rule_id, "pass": False, "error_code": RUNTIME_ERROR})
                all_pass = False
        score = 1.0 if all_pass and rules else 0.0
        logger.info("rewards: scored %d rules, score=%.1f", len(rules), score)
    else:
        logger.warning(
            "rewards: integrity failed (opens=false, repairable=%s); score 0.0",
            integrity["repairable"],
        )
    return {"results": results, "integrity": integrity, "score": score}
