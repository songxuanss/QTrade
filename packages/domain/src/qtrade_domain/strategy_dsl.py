"""Tier-1 strategy formula DSL: parse, validate and compile to the runner contract.

The language is deliberately small and causal: series (close/open/high/low/
volume), a whitelist of indicators, arithmetic/comparison/logic, cross
operators, one buy rule and one sell rule per program, plus optional typed
parameters that become the version's parameter schema. Programs compile to
the same `qtrade.Strategy` source the isolated runner already executes, so
versioning, static validation, sandboxing and reporting are unchanged.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, NoReturn

from qtrade_domain.ports import ErrorCode, PortError

MAX_PROGRAM_CHARS = 4096
MAX_STATEMENTS = 32
SERIES = {"close", "open", "high", "low", "volume"}
INDICATORS = {
    "MA": 2,
    "EMA": 2,
    "RSI": 2,
    "BOLL_UP": 3,
    "BOLL_MID": 3,
    "BOLL_LOW": 3,
    "REF": 2,
    "CROSS_ABOVE": 2,
    "CROSS_BELOW": 2,
}
_TOKEN = re.compile(
    r"\s*(?:(?P<num>\d+(?:\.\d+)?)|(?P<name>[A-Za-z_][A-Za-z0-9_]*)" 
    r"|(?P<op><=|>=|==|!=|\.\.|[+\-*/()<>=\[\],]))"
)


class DslError(PortError):
    pass


@dataclass(frozen=True, slots=True)
class Node:
    kind: str
    value: Any = None
    children: tuple[Node, ...] = ()


@dataclass(frozen=True, slots=True)
class Param:
    name: str
    type: str
    default: float | int
    minimum: float | int
    maximum: float | int
    title: str


def _fail(message: str) -> NoReturn:
    raise DslError(ErrorCode.INVALID_INPUT, f"strategy dsl: {message}")


class _Lexer:
    def __init__(self, text: str):
        self.tokens: list[tuple[str, str]] = []
        pos = 0
        while pos < len(text):
            match = _TOKEN.match(text, pos)
            if match is None:
                if text[pos:].strip() == "":
                    break
                _fail(f"unexpected character {text[pos]!r}")
            pos = match.end()
            if match.group("num") is not None:
                self.tokens.append(("num", match.group("num")))
            elif match.group("name") is not None:
                self.tokens.append(("name", match.group("name")))
            else:
                self.tokens.append(("op", match.group("op")))

    def peek(self) -> tuple[str, str] | None:
        return self.tokens[0] if self.tokens else None

    def next(self) -> tuple[str, str]:
        if not self.tokens:
            _fail("unexpected end of program")
        return self.tokens.pop(0)

    def expect(self, kind: str, value: str | None = None) -> tuple[str, str]:
        token = self.next()
        if token[0] != kind or (value is not None and token[1] != value):
            _fail(f"expected {value or kind} but found {token[1]!r}")
        return token


def _parse_expr(lexer: _Lexer, declared: set[str]) -> Node:
    return _parse_or(lexer, declared)


def _parse_or(lexer: _Lexer, declared: set[str]) -> Node:
    node = _parse_and(lexer, declared)
    while lexer.peek() == ("name", "or"):
        lexer.next()
        node = Node("or", None, (node, _parse_and(lexer, declared)))
    return node


def _parse_and(lexer: _Lexer, declared: set[str]) -> Node:
    node = _parse_not(lexer, declared)
    while lexer.peek() == ("name", "and"):
        lexer.next()
        node = Node("and", None, (node, _parse_not(lexer, declared)))
    return node


def _parse_not(lexer: _Lexer, declared: set[str]) -> Node:
    if lexer.peek() == ("name", "not"):
        lexer.next()
        return Node("not", None, (_parse_not(lexer, declared),))
    return _parse_comparison(lexer, declared)


def _parse_comparison(lexer: _Lexer, declared: set[str]) -> Node:
    left = _parse_add(lexer, declared)
    token = lexer.peek()
    if token and token[0] == "op" and token[1] in {"<", ">", "<=", ">=", "==", "!="}:
        lexer.next()
        return Node("cmp", token[1], (left, _parse_add(lexer, declared)))
    return left


def _parse_add(lexer: _Lexer, declared: set[str]) -> Node:
    node = _parse_mul(lexer, declared)
    token = lexer.peek()
    while token and token[0] == "op" and token[1] in {"+", "-"}:
        op = lexer.next()[1]
        token = lexer.peek()
        node = Node("bin", op, (node, _parse_mul(lexer, declared)))
    return node


def _parse_mul(lexer: _Lexer, declared: set[str]) -> Node:
    node = _parse_unary(lexer, declared)
    token = lexer.peek()
    while token and token[0] == "op" and token[1] in {"*", "/"}:
        op = lexer.next()[1]
        token = lexer.peek()
        node = Node("bin", op, (node, _parse_unary(lexer, declared)))
    return node


def _parse_unary(lexer: _Lexer, declared: set[str]) -> Node:
    token = lexer.peek()
    if token and token[0] == "op" and token[1] in {"+", "-"}:
        lexer.next()
        return Node("unary", token[1], (_parse_unary(lexer, declared),))
    return _parse_primary(lexer, declared)


def _parse_primary(lexer: _Lexer, declared: set[str]) -> Node:
    token = lexer.next()
    if token[0] == "num":
        return Node("num", float(token[1]))
    if token[0] == "op" and token[1] == "(":
        node = _parse_expr(lexer, declared)
        lexer.expect("op", ")")
        return node
    if token[0] == "name":
        name = token[1]
        if lexer.peek() == ("op", "("):
            lexer.next()
            args: list[Node] = []
            if lexer.peek() != ("op", ")"):
                args.append(_parse_expr(lexer, declared))
                while lexer.peek() == ("op", ","):
                    lexer.next()
                    args.append(_parse_expr(lexer, declared))
            lexer.expect("op", ")")
            if name not in INDICATORS:
                _fail(f"unknown indicator {name}")
            if INDICATORS[name] != len(args):
                _fail(f"{name} expects {INDICATORS[name]} arguments")
            if name in {"MA", "EMA", "RSI", "REF", "BOLL_UP", "BOLL_MID", "BOLL_LOW"}:
                if args[0].kind != "series":
                    _fail(f"{name} first argument must be a price/volume series")
            return Node("call", name, tuple(args))
        if name in SERIES:
            return Node("series", name)
        if name in declared:
            return Node("ref", name)
        if name in {"and", "or", "not", "true", "false"}:
            return Node("bool", name == "true")
        _fail(f"unknown name {name}")
    _fail(f"unexpected token {token[1]!r}")


@dataclass(frozen=True, slots=True)
class Program:
    params: tuple[Param, ...]
    assigns: tuple[tuple[str, Node], ...]
    buy: Node | None
    sell: Node | None
    position: float


def parse(source: str) -> Program:
    if not isinstance(source, str) or not source.strip():
        _fail("program is required")
    if len(source) > MAX_PROGRAM_CHARS:
        _fail("program exceeds 4096 characters")
    if '"""' in source or "\\" in source:
        _fail("program may not contain triple quotes or backslashes")
    lines = [
        line.split("#", 1)[0].strip()
        for line in source.splitlines()
        if line.split("#", 1)[0].strip()
    ]
    if len(lines) > MAX_STATEMENTS:
        _fail("program exceeds 32 statements")
    params: list[Param] = []
    assigns: list[tuple[str, Node]] = []
    buy: Node | None = None
    sell: Node | None = None
    position: float | None = None
    declared: set[str] = set()
    for line in lines:
        lexer = _Lexer(line)
        head = lexer.peek()
        if head == ("name", "param"):
            lexer.next()
            name = lexer.expect("name")[1]
            lexer.expect("op", "=")
            default = float(lexer.expect("num")[1])
            minimum, maximum = -1e12, 1e12
            if lexer.peek() == ("op", "["):
                lexer.next()
                minimum = float(lexer.expect("num")[1])
                lexer.expect("op", "..")
                maximum = float(lexer.expect("num")[1])
                lexer.expect("op", "]")
            kind = "integer" if float(default).is_integer() and minimum.is_integer() else "number"
            if any(p.name == name for p in params):
                _fail(f"duplicate parameter {name}")
            params.append(Param(name, kind, default, minimum, maximum, name))
            declared.add(name)
            continue
        if head == ("name", "buy") or head == ("name", "sell"):
            which = lexer.next()[1]
            if lexer.peek() != ("name", "when"):
                _fail("rules use the form: buy when <condition>")
            lexer.next()
            condition = _parse_expr(lexer, declared)
            if which == "buy":
                if buy is not None:
                    _fail("only one buy rule is allowed")
                buy = condition
            else:
                if sell is not None:
                    _fail("only one sell rule is allowed")
                sell = condition
            continue
        if head == ("name", "position"):
            lexer.next()
            lexer.expect("op", "=")
            position = float(lexer.expect("num")[1])
            continue
        name = lexer.expect("name")[1]
        lexer.expect("op", "=")
        node = _parse_expr(lexer, declared)
        if name in SERIES or name in INDICATORS or name in declared:
            _fail(f"cannot redeclare {name}")
        assigns.append((name, node))
        declared.add(name)
    if buy is None or sell is None:
        _fail("program needs both a buy and a sell rule")
    if position is None or position <= 0:
        _fail("program needs a positive position target")
    return Program(tuple(params), tuple(assigns), buy, sell, position)


def schema_for(program: Program) -> str:
    properties: dict[str, object] = {
        p.name: {
            "type": p.type,
            "title": p.title,
            "default": int(p.default) if p.type == "integer" else p.default,
            "minimum": int(p.minimum) if p.type == "integer" else p.minimum,
            "maximum": int(p.maximum) if p.type == "integer" else p.maximum,
        }
        for p in program.params
    }
    for name, default, minimum, maximum, kind in (
        ("position_value", program.position, 1000, 100000000, "number"),
        ("lot_size", 100, 1, 1000, "integer"),
    ):
        properties.setdefault(
            name,
            {
                "type": kind,
                "title": name,
                "default": default,
                "minimum": minimum,
                "maximum": maximum,
            },
        )
    return json.dumps(
        {"type": "object", "required": [], "properties": properties, "additionalProperties": False},
        ensure_ascii=False,
        sort_keys=True,
    )


_HELPERS = '''
def _mean(values):
    return sum(values) / len(values)


def _ma(values, n):
    n = int(n)
    if n < 1 or len(values) < n:
        return None
    return _mean(values[-n:])


def _ema(values, n):
    n = int(n)
    if n < 1 or len(values) < n:
        return None
    alpha = 2.0 / (n + 1)
    result = _mean(values[:n])
    for value in values[n:]:
        result = alpha * value + (1 - alpha) * result
    return result


def _rsi(values, n):
    n = int(n)
    if n < 1 or len(values) < n + 1:
        return None
    gains, losses = [], []
    for previous, current in zip(values[-n - 1:-1], values[-n:]):
        change = current - previous
        gains.append(max(change, 0.0))
        losses.append(max(-change, 0.0))
    average_gain = _mean(gains)
    average_loss = _mean(losses)
    if average_loss == 0:
        return 100.0 if average_gain > 0 else None
    ratio = average_gain / average_loss
    return 100.0 - (100.0 / (1.0 + ratio))


def _std(values):
    if not values:
        return 0.0
    average = _mean(values)
    return (sum((value - average) ** 2 for value in values) / len(values)) ** 0.5


def _boll(values, n, k):
    n = int(n)
    if n < 1 or len(values) < n:
        return None, None, None
    window = values[-n:]
    middle = _mean(window)
    band = float(k) * _std(window)
    return middle + band, middle, middle - band


def _ref(values, n):
    n = int(n)
    if n < 0 or len(values) < n + 1:
        return None
    return values[-1 - n]


def _cross(prev_a, now_a, prev_b, now_b):
    if None in (prev_a, now_a, prev_b, now_b):
        return False
    return prev_a <= prev_b and now_a > now_b


def _cross_below(prev_a, now_a, prev_b, now_b):
    if None in (prev_a, now_a, prev_b, now_b):
        return False
    return prev_a >= prev_b and now_a < now_b


def _arith(left, right, op):
    if left is None or right is None:
        return None
    if op == "/" and right == 0:
        return None
    return {"+": left + right, "-": left - right, "*": left * right, "/": left / right}[op]


def _cmp(left, right, op):
    if left is None or right is None:
        return False
    return {
        "<": left < right,
        ">": left > right,
        "<=": left <= right,
        ">=": left >= right,
        "==": left == right,
        "!=": left != right,
    }[op]


def _truthy(value):
    return bool(value) if value is not None else False
'''


class _CodeGen:
    def __init__(self, param_names: frozenset[str] = frozenset()) -> None:
        self.lines: list[str] = []
        self.counter = 0
        self.param_names = param_names

    def temp(self) -> str:
        name = f"t{self.counter}"
        self.counter += 1
        return name

    def emit(self, line: str) -> None:
        self.lines.append(line)

    def expr(self, node: Node, env: str, prev: str, params: str) -> str:
        name = self.temp()
        if node.kind == "num":
            self.emit(f"{env}[{name!r}] = {node.value!r}")
        elif node.kind == "bool":
            self.emit(f"{env}[{name!r}] = {bool(node.value)}")
        elif node.kind == "series":
            self.emit(f"{env}[{name!r}] = hist[{node.value!r}][-1]")
        elif node.kind == "ref":
            if node.value in self.param_names:
                self.emit(f"{env}[{name!r}] = self.p_{node.value}")
            else:
                self.emit(f"{env}[{name!r}] = {env}.get({node.value!r})")
        elif node.kind == "unary":
            child = self.expr(node.children[0], env, prev, params)
            if node.value == "-":
                self.emit(
                    f"{env}[{name!r}] = None if {env}[{child!r}] is None else -{env}[{child!r}]"
                )
            else:
                self.emit(f"{env}[{name!r}] = {env}[{child!r}]")
        elif node.kind == "bin":
            left = self.expr(node.children[0], env, prev, params)
            right = self.expr(node.children[1], env, prev, params)
            self.emit(
                f"{env}[{name!r}] = _arith({env}[{left!r}], {env}[{right!r}], {node.value!r})"
            )
        elif node.kind == "cmp":
            left = self.expr(node.children[0], env, prev, params)
            right = self.expr(node.children[1], env, prev, params)
            self.emit(
                f"{env}[{name!r}] = _cmp({env}[{left!r}], {env}[{right!r}], {node.value!r})"
            )
        elif node.kind in {"and", "or"}:
            left = self.expr(node.children[0], env, prev, params)
            right = self.expr(node.children[1], env, prev, params)
            join = "and" if node.kind == "and" else "or"
            self.emit(
                f"{env}[{name!r}] = _truthy({env}[{left!r}]) {join} _truthy({env}[{right!r}])"
            )
        elif node.kind == "not":
            child = self.expr(node.children[0], env, prev, params)
            self.emit(f"{env}[{name!r}] = not _truthy({env}[{child!r}])")
        elif node.kind == "call":
            args = [self.expr(child, env, prev, params) for child in node.children]
            if node.value in {"CROSS_ABOVE", "CROSS_BELOW"}:
                left, right = args
                fn = "_cross" if node.value == "CROSS_ABOVE" else "_cross_below"
                self.emit(
                    f"{env}[{name!r}] = {fn}({prev}.get({left!r}), {env}[{left!r}], "
                    f"{prev}.get({right!r}), {env}[{right!r}])"
                )
            elif node.value in {"BOLL_UP", "BOLL_MID", "BOLL_LOW"}:
                index = {"BOLL_UP": 0, "BOLL_MID": 1, "BOLL_LOW": 2}[node.value]
                series = node.children[0].value
                self.emit(
                    f"{env}[{name!r}] = _boll(hist[{series!r}], "
                    f"int({env}[{args[1]!r}]), {env}[{args[2]!r}])[{index}]"
                )
            else:
                fn = {"MA": "_ma", "EMA": "_ema", "RSI": "_rsi", "REF": "_ref"}[node.value]
                series = node.children[0].value
                self.emit(
                    f"{env}[{name!r}] = {fn}(hist[{series!r}], "
                    + ", ".join(f"{env}[{a!r}]" for a in args[1:])
                    + ")"
                )
        else:
            _fail(f"unsupported node {node.kind}")
        return name


def compile_program(program: Program, dsl_source: str) -> str:
    """Compile a parsed DSL program into runner-contract Python source."""
    gen = _CodeGen(frozenset(p.name for p in program.params))
    param_lines = []
    for param in program.params:
        cast = "int" if param.type == "integer" else "float"
        param_lines.append(
            f"        self.p_{param.name} = {cast}("
            f"self.parameters.get({param.name!r}, {param.default!r}))"
        
        )
    env, prev, params = "env", "prev_env", "self"
    for name, node in program.assigns:
        temp = gen.expr(node, env, prev, params)
        gen.emit(f"{env}[{name!r}] = {env}[{temp!r}]")
    buy_temp = gen.expr(program.buy, env, prev, params) if program.buy else None
    sell_temp = gen.expr(program.sell, env, prev, params) if program.sell else None
    body = [f"        {line}" for line in gen.lines]
    helper = _HELPERS.strip()
    code = f'''"""Generated from the QTrade strategy DSL; edit the formula, not this source."""

{helper}


class DslStrategy(Strategy):
    def on_start(self):
{chr(10).join(param_lines) if param_lines else "        pass"}
        self.position_value = float(self.parameters.get("position_value", {program.position!r}))
        self.lot = int(self.parameters.get("lot_size", 100))
        self.history = {{}}
        self.prev = {{}}
        self.quantity = {{}}

    def on_bar(self, bar):
        inst = bar.instrument_id
        hist = self.history.setdefault(
            inst,
            {{"close": [], "open": [], "high": [], "low": [], "volume": []}},
        )
        hist["open"].append(float(bar.open))
        hist["high"].append(float(bar.high))
        hist["low"].append(float(bar.low))
        hist["close"].append(float(bar.close))
        hist["volume"].append(float(bar.volume))
        prev_env = self.prev.get(inst, {{}})
        env = {{}}
{chr(10).join(body)}
        buy_signal = _truthy(env[{buy_temp!r}]) if {buy_temp!r} in env else False
        sell_signal = _truthy(env[{sell_temp!r}]) if {sell_temp!r} in env else False
        held = self.quantity.get(inst, 0)
        if sell_signal and held > 0:
            self.sell(held, instrument_id=inst)
            self.quantity[inst] = 0
        elif buy_signal and held == 0:
            size = int(self.position_value / hist["close"][-1] / self.lot) * self.lot
            if size > 0:
                self.buy(size, instrument_id=inst)
                self.quantity[inst] = size
        self.prev[inst] = env
'''
    code = code.replace(
        "class DslStrategy(Strategy):",
        "from qtrade import Strategy\n\n\nclass DslStrategy(Strategy):",
    )
    code = f'DSL_SOURCE = """{dsl_source}"""\n\n' + code
    return code


def extract_dsl(code: str) -> str | None:
    """Recover the embedded DSL source from generated strategy code."""
    marker = 'DSL_SOURCE = """'
    if marker not in code:
        return None
    start = code.index(marker) + len(marker)
    end = code.index('"""', start)
    return code[start:end]
    return code
