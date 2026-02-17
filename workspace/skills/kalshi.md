# Skill: Kalshi Trading

You have access to Kalshi prediction market trading through these tools:
- `kalshi_scan` — find open markets (niche markets by default)
- `kalshi_balance` — check available capital
- `kalshi_place_order` — place a limit order (goes through risk layer)
- `kalshi_cancel_order` — cancel an open order
- `kalshi_positions` — see current open positions
- `trading_status` — full status including P&L and circuit breaker state
- `trading_reset_circuit_breaker` — re-enable trading after halt (requires reason)
- `trading_close_position` — mark a position closed after market resolution

## Core Strategy: Target Niche Markets

The biggest edge on Kalshi is targeting markets most bots ignore:
- **NCAAB (college basketball)** mention markets
- **Weather** (temperature, precipitation, storm events)
- **Micro sports** (boxing rounds, UFC method of victory)

Use `kalshi_scan niche_only=true` to find these. The community data shows
a **71% win rate on 62 trades** targeting NCAAB mention markets specifically.

## The Execution Flow

1. **Check balance first**: `kalshi_balance` — never trade with money you don't have
2. **Check status**: `trading_status` — verify no circuit breaker, check exposure headroom
3. **Scan for opportunities**: `kalshi_scan` — focus on niche markets
4. **Evaluate a market**:
   - What is the YES/NO spread? (tighter = more liquid)
   - What is the open interest? (higher = more active)
   - What data source gives you edge here?
5. **Place with confidence level**: Use `kalshi_place_order` with a confidence 0.5–1.0
   - 0.5 = minimum viable signal (50% of max position)
   - 0.7 = moderate conviction (70% of max position)
   - 0.9 = high conviction (90% of max position)

## Risk Rules — Always Follow These

- **Respect the risk layer**: If an order is REJECTED or HALTED, do not try to circumvent it
- **Never exceed exposure cap**: The risk manager enforces this, but be aware of it
- **Cooldown exists for a reason**: 5 minutes between trades on the same market prevents churn
- **3 consecutive losses = halt**: This is a hard stop. Review what went wrong before resetting
- **Always explain your reasoning** in the `reason` field — it creates an audit trail

## Multi-Agent Pattern (Recommended)

For high-stakes decisions, simulate multiple perspectives:
- **Researcher view**: What does the underlying data say?
- **Risk Auditor view**: Is exposure within limits? What's the downside?
- **Execution view**: Is the spread acceptable? Is there enough liquidity?

Only proceed if all three views agree the trade is sound.

## After a Market Resolves

When you learn a Kalshi market has resolved, call `trading_close_position`:
- Market resolved YES: `exit_price=1.0`
- Market resolved NO: `exit_price=0.0`
This updates P&L tracking so the risk manager stays accurate.
