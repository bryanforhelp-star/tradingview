from dataclasses import dataclass, field


@dataclass(frozen=True)
class CostModel:
    spread: float
    slippage: float
    commission_per_side: float = 0.0
    volatile_hours_utc: tuple[int, ...] = ()
    volatile_spread_extra: float = 0.0

    def total_cost(self, hour_utc: int) -> float:
        base = self.spread + self.slippage + 2 * self.commission_per_side
        if hour_utc in self.volatile_hours_utc:
            base += self.volatile_spread_extra
        return base


MODELS: dict[str, CostModel] = {
    "XAUUSD": CostModel(
        spread=0.30,
        slippage=0.02,
        volatile_hours_utc=(12, 13, 14, 15),
        volatile_spread_extra=0.10,
    ),
    "BTCUSD": CostModel(
        spread=5.0,
        slippage=2.0,
    ),
}


def get_cost_model(symbol: str) -> CostModel:
    key = symbol.upper().replace("/", "")
    if key == "BTCUSDT":
        key = "BTCUSD"
    if key not in MODELS:
        raise ValueError(f"No cost model for {symbol}. Available: {list(MODELS)}")
    return MODELS[key]
