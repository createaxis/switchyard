"""Estimated USD per 1M tokens (input, output). Used for budget enforcement and cost dashboards; override as prices change."""
PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (15.0, 75.0),
    "claude-sonnet-5-5": (3.0, 15.0),
    "claude-haiku-5-5": (1.0, 5.0),
    "gpt-5": (1.25, 10.0),
    "gpt-5-mini": (0.25, 2.0),
    "simulated": (3.0, 15.0),  # priced like a mid-tier model so budgets behave realistically in demos
}


def cost(model: str, input_tokens: int, output_tokens: int) -> float:
    name = model.split(":")[-1]
    pin, pout = next((v for k, v in PRICES.items() if name.startswith(k)), (3.0, 15.0))
    return round(input_tokens / 1e6 * pin + output_tokens / 1e6 * pout, 6)
