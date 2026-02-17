# Heartbeat

This file is checked periodically (default: every 30 minutes).
Add tasks below for the agent to execute automatically.

---

## Market Opportunity Scan

Scan both Polymarket and Kalshi for trading opportunities and log findings.

Steps:
1. Call `trading_status` to check current state — is the circuit breaker active? What is current exposure?
2. If trading is halted, report the halt reason and skip trading actions.
3. Call `polymarket_summary` to see the Polymarket landscape (if enabled).
4. Call `kalshi_scan` (niche markets only) to see Kalshi opportunities (if enabled).
5. Identify the top 1–2 opportunities based on: mid-range probability (38–54¢), high volume/open interest, and any clear data advantage.
6. Log a brief summary of findings using `remember` with a key like `scan_YYYYMMDD_HHMM`.
7. Do NOT place any trades unless confidence is 0.8 or higher and all risk checks pass.

---

## Position Review

Check for any resolved positions and update P&L tracking.

Steps:
1. Call `kalshi_positions` to list open positions.
2. For each open position, assess whether the underlying market has resolved.
3. If a market has resolved, call `trading_close_position` with exit_price=1.0 (YES wins) or exit_price=0.0 (NO wins).
4. Report a brief P&L summary from `trading_status`.
