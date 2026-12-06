"""Estimated USD per 1M tokens (input, output). Used for budget enforcement and cost dashboards; override as prices change."""
PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (15.0, 75.0),
    "claude-sonnet-5-5": (3.0, 15.0),
    "claude-haiku-5-5": (1.0, 5.0),
    "gpt-5.5": (5.0, 30.0),  # conservative estimate: keeps budget caps safe until confirmed against OpenAI pricing
    "gpt-5": (1.25, 10.0),
    "gpt-5-mini": (0.25, 2.0),
    "simulated": (3.0, 15.0),  # priced like a mid-tier model so budgets behave realistically in demos
}


def cost(model: str, input_tokens: int, output_tokens: int) -> float:
    name = model.split(":")[-1]
    # longest matching prefix wins, so "gpt-5-mini" is not priced as "gpt-5"
    key = max((k for k in PRICES if name.startswith(k)), key=len, default=None)
    pin, pout = PRICES[key] if key else (3.0, 15.0)
    return round(input_tokens / 1e6 * pin + output_tokens / 1e6 * pout, 6)
