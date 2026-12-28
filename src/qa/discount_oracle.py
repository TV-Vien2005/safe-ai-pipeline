"""Restricted Discount Test Oracle for generated ``calculate_discount`` code."""

from __future__ import annotations

import ast
import math
from typing import Any

from src.models import OracleCaseResult

_SAFE_BUILTINS = {
    "ValueError": ValueError,
    "bool": bool,
    "float": float,
    "int": int,
    "isinstance": isinstance,
    "max": max,
    "min": min,
    "round": round,
    "str": str,
}
_ALLOWED_NODES = {
    ast.Module,
    ast.FunctionDef,
    ast.arguments,
    ast.arg,
    ast.Return,
    ast.If,
    ast.Assign,
    ast.AnnAssign,
    ast.AugAssign,
    ast.Raise,
    ast.Expr,
    ast.Compare,
    ast.BoolOp,
    ast.BinOp,
    ast.UnaryOp,
    ast.IfExp,
    ast.Call,
    ast.Name,
    ast.Load,
    ast.Store,
    ast.Constant,
    ast.Set,
    ast.List,
    ast.Tuple,
    ast.Dict,
    ast.Attribute,
    ast.keyword,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.In,
    ast.NotIn,
    ast.Is,
    ast.IsNot,
    ast.And,
    ast.Or,
    ast.Not,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.USub,
    ast.UAdd,
    ast.BitOr,
}
_HOLIDAYS = ("01/01", "30/04", "01/05", "02/09")
_ORACLE_CASES: tuple[tuple[str, int, str, int | type[ValueError]], ...] = (
    ("negative value raises ValueError", -1, "01/02", ValueError),
    ("zero value", 0, "01/02", 0),
    ("below threshold, ordinary day", 999_999, "01/02", 0),
    ("below threshold, holiday", 999_999, "01/01", 0),
    ("first threshold", 1_000_000, "01/02", 50_000),
    ("round discount down to dong", 1_000_001, "01/02", 50_000),
    ("just below second threshold", 4_999_999, "01/02", 249_999),
    ("second threshold", 5_000_000, "01/02", 500_000),
    ("just below third threshold", 9_999_999, "01/02", 999_999),
    ("third threshold", 10_000_000, "01/02", 1_500_000),
    ("holiday bonus on 01/01", 1_000_000, "01/01", 100_000),
    ("holiday bonus on 30/04", 1_000_000, "30/04", 100_000),
    ("holiday bonus on 01/05", 1_000_000, "01/05", 100_000),
    ("holiday bonus on 02/09", 1_000_000, "02/09", 100_000),
    ("holiday cap at 18%", 10_000_000, "01/01", 1_800_000),
)


def _validate_candidate(tree: ast.Module) -> str | None:
    if len(list(ast.walk(tree))) > 256:
        return "Candidate exceeds the allowed syntax complexity."
    for node in ast.walk(tree):
        if type(node) not in _ALLOWED_NODES:
            return f"Unsupported Python syntax: {type(node).__name__}."
        if isinstance(node, ast.Attribute) and node.attr != "strip":
            return "Only the string .strip() method is allowed."
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            return "Dunder names are not allowed."
        if isinstance(node, ast.Constant):
            value = node.value
            if isinstance(value, int) and not isinstance(value, bool) and abs(value) > 10**12:
                return "Integer constants must be within 10^12."
            if isinstance(value, str) and len(value) > 256:
                return "String constants must be at most 256 characters."
            if isinstance(value, float) and not math.isfinite(value):
                return "Non-finite floating point constants are not allowed."

    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        return "Candidate must contain only calculate_discount(...)."
    function = tree.body[0]
    if function.name != "calculate_discount" or function.decorator_list:
        return "Candidate must define undecorated calculate_discount(...)."
    args = function.args
    if (
        len(args.args) != 2
        or [arg.arg for arg in args.args] != ["order_value", "order_date"]
        or len(args.defaults) != 1
        or not isinstance(args.defaults[0], ast.Constant)
        or args.defaults[0].value != "01/02"
        or args.vararg is not None
        or args.kwarg is not None
        or args.kwonlyargs
    ):
        return "Function signature must be calculate_discount(order_value, order_date='01/02')."

    allowed_names = set(_SAFE_BUILTINS) | {"order_value", "order_date"}
    local_names = {
        node.id
        for node in ast.walk(function)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }
    for node in ast.walk(function):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id not in allowed_names | local_names:
                return f"Name '{node.id}' is not allowed."
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id not in _SAFE_BUILTINS:
                return f"Call to '{node.func.id}' is not allowed."
            if isinstance(node.func, ast.Attribute):
                if node.func.attr != "strip":
                    return "Only the string .strip() method is allowed."
            elif not isinstance(node.func, ast.Name):
                return "Indirect function calls are not allowed."
    return None


def _rejected_result(message: str) -> list[OracleCaseResult]:
    return [
        OracleCaseResult(
            case_name="candidate rejected",
            order_value=None,
            order_date="",
            expected="restricted calculate_discount function",
            actual=None,
            passed=False,
            error=message,
        )
    ]


def run_discount_oracle(code_str: str) -> tuple[bool, list[OracleCaseResult]]:
    """Run all required boundaries using a small AST allowlist and builtins set."""
    try:
        tree = ast.parse(code_str)
    except SyntaxError as exc:
        return False, _rejected_result(f"Python syntax error at line {exc.lineno}: {exc.msg}")

    rejection = _validate_candidate(tree)
    if rejection:
        return False, _rejected_result(rejection)

    namespace: dict[str, Any] = {"__builtins__": _SAFE_BUILTINS}
    exec(compile(tree, "<discount-candidate>", "exec"), namespace, namespace)
    calculate_discount = namespace["calculate_discount"]

    results: list[OracleCaseResult] = []
    for case_name, order_value, order_date, expected in _ORACLE_CASES:
        actual: Any = None
        error = ""
        try:
            actual = calculate_discount(order_value, order_date)
            if expected is ValueError:
                passed = False
                error = "Expected ValueError, but the function returned."
            else:
                passed = type(actual) is int and actual == expected
                if not passed:
                    error = f"Expected integer {expected}; received {actual!r}."
        except Exception as exc:
            if expected is ValueError:
                passed = isinstance(exc, ValueError)
                if not passed:
                    error = f"Expected ValueError; received {type(exc).__name__}."
            else:
                passed = False
                error = f"Unexpected {type(exc).__name__}: {exc}"
            actual = f"{type(exc).__name__}: {exc}"

        results.append(
            OracleCaseResult(
                case_name=case_name,
                order_value=order_value,
                order_date=order_date,
                expected="ValueError" if expected is ValueError else expected,
                actual=actual,
                passed=passed,
                error=error,
            )
        )
    return all(result.passed for result in results), results
