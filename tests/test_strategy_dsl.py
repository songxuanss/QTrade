import sys
import types
from types import SimpleNamespace

import pytest

from qtrade_domain.strategy_dsl import DslError, compile_program, parse, schema_for

PROGRAM = """
param fast = 5 [2..60]
param slow = 20 [3..250]
fast_ma = MA(close, fast)
slow_ma = MA(close, slow)
rsi14 = RSI(close, 14)
buy when CROSS_ABOVE(fast_ma, slow_ma) and rsi14 < 70
sell when CROSS_BELOW(fast_ma, slow_ma)
position = 150000
"""


class FakeStrategy:
    def __init__(self, parameters=None):
        self.parameters = parameters or {}
        self.trades = []

    def buy(self, size, instrument_id=None):
        self.trades.append(("buy", size, instrument_id))

    def sell(self, size, instrument_id=None):
        self.trades.append(("sell", size, instrument_id))


def run_generated(code, bars, parameters=None):
    module = types.ModuleType("qtrade")
    module.Strategy = FakeStrategy
    saved = sys.modules.get("qtrade")
    sys.modules["qtrade"] = module
    try:
        namespace = {}
        exec(code, namespace)  # noqa: S102 - generated DSL output under test
        strategy = namespace["DslStrategy"](parameters or {})
        strategy.on_start()
        for bar in bars:
            strategy.on_bar(bar)
        return strategy
    finally:
        if saved is None:
            sys.modules.pop("qtrade", None)
        else:
            sys.modules["qtrade"] = saved


def bar(index, price):
    return SimpleNamespace(
        instrument_id="600519.SH",
        open=price,
        high=price,
        low=price,
        close=price,
        volume=1000,
        index=index,
    )


def test_parse_and_schema():
    program = parse(PROGRAM)
    schema = schema_for(program)
    assert '"fast"' in schema and '"position_value"' in schema and '"lot_size"' in schema
    assert program.position == 150000


@pytest.mark.parametrize(
    "source",
    [
        PROGRAM.replace("sell when", "exit when"),  # missing sell rule
        PROGRAM + "\nfast_ma = MA(close, 3)",  # redeclare
        "buy when MEDIAN(close, 3) > 1\nsell when close < 1\nposition = 1000",  # unknown indicator
        "x = MA(fast_ma, 3)\nbuy when x > 1\nsell when x < 1\nposition = 1",  # first arg not series
        "buy when close > 1\nsell when close < 1\n",  # missing position
    ],
)
def test_invalid_programs_rejected(source):
    with pytest.raises(DslError):
        parse(source)


PLAIN = """
param fast = 5 [2..60]
param slow = 20 [3..250]
fast_ma = MA(close, fast)
slow_ma = MA(close, slow)
buy when CROSS_ABOVE(fast_ma, slow_ma)
sell when CROSS_BELOW(fast_ma, slow_ma)
position = 150000
"""


def test_generated_code_trades_on_cross_and_matches_reference():
    prices = [100] * 25 + [100 + i for i in range(1, 25)] + [124 - i for i in range(1, 25)]
    bars = [bar(i, price) for i, price in enumerate(prices)]
    strategy = run_generated(compile_program(parse(PLAIN), PLAIN), bars)
    assert strategy.trades, "expected at least one buy on the uptrend cross"
    assert strategy.trades[0][0] == "buy"
    assert strategy.trades[-1][0] == "sell"

    # Reference: same SMA cross logic as the shipped template.
    reference = []
    closes = []
    held = 0
    for price in prices:
        closes.append(price)
        if len(closes) < 21:
            continue
        fast_now = sum(closes[-5:]) / 5
        slow_now = sum(closes[-20:]) / 20
        fast_prev = sum(closes[-6:-1]) / 5
        slow_prev = sum(closes[-21:-1]) / 20
        if fast_prev <= slow_prev and fast_now > slow_now and held == 0:
            reference.append("buy")
            held = 1
        elif fast_prev >= slow_prev and fast_now < slow_now and held == 1:
            reference.append("sell")
            held = 0
    assert [side for side, _, _ in strategy.trades] == reference


def test_warmup_produces_no_signal():
    bars = [bar(i, 100 + i) for i in range(5)]
    strategy = run_generated(compile_program(parse(PROGRAM), PROGRAM), bars)
    assert strategy.trades == []


def test_none_propagation_blocks_signal():
    source = "buy when RSI(close, 14) > 50\nsell when RSI(close, 14) < 40\nposition = 1000"
    bars = [bar(i, 100 + (i % 3)) for i in range(10)]
    strategy = run_generated(compile_program(parse(source), source), bars)
    assert strategy.trades == []  # RSI needs 15 bars; None must not signal
