"""Agent tool definitions for Polymarket and Kalshi trading.

These tools are registered in the executor when trading is enabled in config.
The agent can call them during heartbeat tasks or in response to user commands.
"""

from ..llm.provider import ToolDefinition

POLYMARKET_TOOLS = [
    ToolDefinition(
        name="polymarket_scan",
        description=(
            "Scan Polymarket for trading opportunities. Returns active prediction markets "
            "filtered by category or keyword. Without filters, returns mid-range markets "
            "(38–54¢ YES price) — the sweet spot for information-edge trading."
        ),
        parameters={
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "description": "Filter by category (e.g. 'sports', 'politics', 'crypto', 'weather'). Optional.",
                },
                "keyword": {
                    "type": "string",
                    "description": "Filter markets whose question contains this keyword. Optional.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum markets to return (default 20, max 50).",
                    "default": 20,
                },
            },
        },
    ),
    ToolDefinition(
        name="polymarket_summary",
        description=(
            "Get a high-level summary of the Polymarket landscape: total active markets, "
            "how many are in the mid-range probability band, weather market count, "
            "and the top 5 opportunities by volume."
        ),
        parameters={"type": "object", "properties": {}},
    ),
]

KALSHI_TOOLS = [
    ToolDefinition(
        name="kalshi_scan",
        description=(
            "Scan Kalshi for open prediction markets. By default returns niche markets "
            "(NCAAB, weather, micro sports) that most bots miss and have the highest "
            "information-edge potential."
        ),
        parameters={
            "type": "object",
            "properties": {
                "niche_only": {
                    "type": "boolean",
                    "description": "If true (default), return only niche markets. Set false for all markets.",
                    "default": True,
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum markets to return (default 20).",
                    "default": 20,
                },
            },
        },
    ),
    ToolDefinition(
        name="kalshi_balance",
        description="Get current Kalshi account balance: available cash, portfolio value, and total value.",
        parameters={"type": "object", "properties": {}},
    ),
    ToolDefinition(
        name="kalshi_place_order",
        description=(
            "Place a limit order on Kalshi. The order passes through the risk layer "
            "(exposure limits, cooldowns, circuit breaker) before execution. "
            "Prices are in cents (1–99). A YES order at 45¢ means you pay $0.45 per contract "
            "and collect $1.00 if YES resolves."
        ),
        parameters={
            "type": "object",
            "properties": {
                "ticker": {
                    "type": "string",
                    "description": "Kalshi market ticker (e.g. 'KXBTC-24-T50001').",
                },
                "side": {
                    "type": "string",
                    "enum": ["yes", "no"],
                    "description": "Which outcome to bet on.",
                },
                "count": {
                    "type": "integer",
                    "description": "Number of contracts to buy.",
                },
                "yes_price_cents": {
                    "type": "integer",
                    "description": "Limit price for the YES side in cents (1–99).",
                    "minimum": 1,
                    "maximum": 99,
                },
                "confidence": {
                    "type": "number",
                    "description": "Signal confidence 0.0–1.0. Drives position sizing — higher confidence = larger position.",
                    "minimum": 0.0,
                    "maximum": 1.0,
                },
                "reason": {
                    "type": "string",
                    "description": "Rationale for the trade (stored for audit trail).",
                },
            },
            "required": ["ticker", "side", "count", "yes_price_cents"],
        },
    ),
    ToolDefinition(
        name="kalshi_cancel_order",
        description="Cancel an open Kalshi order by its order ID.",
        parameters={
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The order ID to cancel.",
                }
            },
            "required": ["order_id"],
        },
    ),
    ToolDefinition(
        name="kalshi_positions",
        description="Get all currently open Kalshi positions.",
        parameters={"type": "object", "properties": {}},
    ),
]

TRADING_STATUS_TOOLS = [
    ToolDefinition(
        name="trading_status",
        description=(
            "Get the current trading status: which platforms are active, risk manager state, "
            "open positions, P&L, win rate, and whether the circuit breaker is tripped."
        ),
        parameters={"type": "object", "properties": {}},
    ),
    ToolDefinition(
        name="trading_reset_circuit_breaker",
        description=(
            "Manually reset the trading circuit breaker after it has been tripped by "
            "consecutive losses. Only call this after reviewing why the losses occurred."
        ),
        parameters={
            "type": "object",
            "properties": {
                "reason": {
                    "type": "string",
                    "description": "Why you are resetting the circuit breaker.",
                }
            },
            "required": ["reason"],
        },
    ),
    ToolDefinition(
        name="trading_close_position",
        description=(
            "Record a position as closed and update P&L in the risk manager. "
            "Call this when a Kalshi market resolves or you manually exit a position."
        ),
        parameters={
            "type": "object",
            "properties": {
                "market_id": {
                    "type": "string",
                    "description": "The market ticker or ID of the closed position.",
                },
                "exit_price": {
                    "type": "number",
                    "description": "The final resolution price (0.0 = NO wins, 1.0 = YES wins).",
                    "minimum": 0.0,
                    "maximum": 1.0,
                },
            },
            "required": ["market_id", "exit_price"],
        },
    ),
]


def get_trading_tool_definitions(config) -> list[ToolDefinition]:
    """Return trading tool definitions based on what's enabled in config."""
    trading_cfg = getattr(config, "trading", None)
    if trading_cfg is None:
        return []

    tools = []
    if getattr(trading_cfg.polymarket, "enabled", False):
        tools.extend(POLYMARKET_TOOLS)
    if getattr(trading_cfg.kalshi, "enabled", False):
        tools.extend(KALSHI_TOOLS)
    if tools:
        tools.extend(TRADING_STATUS_TOOLS)
    return tools
