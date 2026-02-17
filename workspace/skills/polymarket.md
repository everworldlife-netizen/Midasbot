# Skill: Polymarket Trading

You have access to Polymarket prediction market data through these tools:
- `polymarket_scan` — find active markets, optionally filtered by category or keyword
- `polymarket_summary` — get a high-level view of the market landscape

## Core Strategy

Target markets in the **38¢–54¢ YES probability range** (mid-range band).
These are statistically the most exploitable — neither clear favorites nor longshots,
meaning small information edges create real profit opportunities.

## Information Edge Framework

The most reliable edge on Polymarket comes from knowing something the market doesn't:

1. **Weather markets**: Monitor real-time radar data. Markets often price weather events
   10–20% below their true probability until 1–2 hours before resolution.
   Use `polymarket_scan category=weather` to find these.

2. **Data-delayed markets**: Any market where you have faster access to the underlying
   data source (sports APIs, economic data releases, satellite data) creates edge.

3. **Volume as a signal**: High-volume mid-range markets attract more sophisticated
   participants. Low-volume mid-range markets with clear data sources are the sweet spot.

## How to Use These Tools

### Daily market scan (heartbeat task):
1. Call `polymarket_summary` to see the overall landscape
2. Call `polymarket_scan` with no filters to see top mid-range opportunities
3. If you find a weather market, check `polymarket_scan keyword=weather`
4. Report the top 3 opportunities with rationale

### Evaluating a specific market:
- Check YES price: is it in 38–54¢ range?
- Check volume: higher volume = more liquid, easier to exit
- Check end date: shorter duration = faster resolution, less uncertainty
- Ask: "Do I have any information advantage here?"

## Risk Principles

- **Never trade on gut feeling** — only trade when you have a clear data edge
- **Mid-range only** — avoid <10¢ or >90¢ markets (low edge vs. risk)
- **Check `trading_status` before any recommendation** to see current exposure
- **If circuit breaker is tripped**, report it to the user and wait for manual reset
