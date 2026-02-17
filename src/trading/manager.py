"""Trading manager — orchestrates Polymarket monitoring and Kalshi execution.

The manager is initialized lazily and only creates API clients when trading
is enabled and API credentials are configured. It integrates with the
existing scheduler/heartbeat system for periodic market scans.
"""

import logging
from typing import Optional

from .polymarket import PolymarketClient
from .kalshi import KalshiClient, KalshiOrder
from .signal import RiskManager, TradingSignal, SignalDecision

logger = logging.getLogger(__name__)


class TradingManager:
    """Central coordinator for all trading activity.

    Holds references to the Polymarket client, Kalshi client, and risk manager.
    Exposes a clean API for the agent tools and heartbeat tasks to use.
    """

    def __init__(self, config):
        self.config = config
        trading_cfg = getattr(config, "trading", None)

        self._polymarket: Optional[PolymarketClient] = None
        self._kalshi: Optional[KalshiClient] = None
        self._risk: Optional[RiskManager] = None

        if trading_cfg is None:
            logger.info("TradingManager: no trading config — running in passive mode")
            return

        # Initialize Polymarket client (no auth required)
        if getattr(trading_cfg.polymarket, "enabled", False):
            self._polymarket = PolymarketClient(
                min_price=trading_cfg.polymarket.min_price,
                max_price=trading_cfg.polymarket.max_price,
            )
            logger.info("TradingManager: Polymarket client initialized")

        # Initialize Kalshi client
        kalshi_cfg = trading_cfg.kalshi
        if getattr(kalshi_cfg, "enabled", False) and kalshi_cfg.api_key_id:
            self._kalshi = KalshiClient(
                api_key_id=kalshi_cfg.api_key_id,
                private_key_path=getattr(kalshi_cfg, "private_key_path", ""),
                environment=getattr(kalshi_cfg, "environment", "prod"),
            )
            logger.info("TradingManager: Kalshi client initialized (env=%s)", kalshi_cfg.environment)

            # Wire fill callback to risk manager
            self._risk = RiskManager(
                max_position_usd=kalshi_cfg.max_position_usd,
                max_exposure_usd=kalshi_cfg.max_exposure_usd,
                cooldown_seconds=kalshi_cfg.cooldown_seconds,
                max_consecutive_losses=kalshi_cfg.max_consecutive_losses,
            )
            self._kalshi.on_fill(self._on_fill)

    async def start(self):
        """Start background services (Kalshi WebSocket fill stream)."""
        if self._kalshi:
            await self._kalshi.connect_websocket()
            logger.info("TradingManager: Kalshi WebSocket stream started")

    async def stop(self):
        """Gracefully shut down all trading clients."""
        if self._polymarket:
            await self._polymarket.close()
        if self._kalshi:
            await self._kalshi.close()
        logger.info("TradingManager: shut down")

    # ------------------------------------------------------------------
    # Polymarket methods (exposed to agent tools)
    # ------------------------------------------------------------------

    async def scan_polymarket(
        self,
        category: Optional[str] = None,
        keyword: Optional[str] = None,
        limit: int = 20,
    ) -> dict:
        """Scan Polymarket for trading opportunities."""
        if not self._polymarket:
            return {"error": "Polymarket is not enabled in config"}

        if keyword:
            markets = await self._polymarket.get_markets(limit=500, keyword=keyword)
        elif category:
            markets = await self._polymarket.get_markets(limit=500, category=category)
        else:
            markets = await self._polymarket.get_midrange_markets(limit=limit)

        return {
            "count": len(markets),
            "markets": [m.to_dict() for m in markets[:limit]],
        }

    async def get_polymarket_summary(self) -> dict:
        """Get a high-level summary of the Polymarket landscape."""
        if not self._polymarket:
            return {"error": "Polymarket is not enabled in config"}
        return await self._polymarket.get_summary()

    # ------------------------------------------------------------------
    # Kalshi methods (exposed to agent tools)
    # ------------------------------------------------------------------

    async def scan_kalshi(self, niche_only: bool = True, limit: int = 20) -> dict:
        """Scan Kalshi for open markets."""
        if not self._kalshi:
            return {"error": "Kalshi is not enabled in config"}

        if niche_only:
            markets = await self._kalshi.get_niche_markets(limit=limit)
        else:
            markets = await self._kalshi.get_markets(limit=limit)

        return {
            "count": len(markets),
            "markets": [m.to_dict() for m in markets],
        }

    async def get_kalshi_balance(self) -> dict:
        """Get current Kalshi account balance."""
        if not self._kalshi:
            return {"error": "Kalshi is not enabled in config"}
        try:
            bal = await self._kalshi.get_balance()
            return {
                "available_usd": bal.available_balance,
                "portfolio_usd": bal.portfolio_value,
                "total_usd": bal.total_value,
            }
        except Exception as e:
            return {"error": str(e)}

    async def place_kalshi_order(
        self,
        ticker: str,
        side: str,
        count: int,
        yes_price_cents: int,
        confidence: float = 0.7,
        reason: str = "agent-initiated",
    ) -> dict:
        """Evaluate and place a Kalshi order through the risk layer.

        Args:
            ticker: Kalshi market ticker (e.g. 'KXNCAAB-24-...')
            side: 'yes' or 'no'
            count: number of contracts
            yes_price_cents: limit price for YES side in cents (1-99)
            confidence: signal confidence (0.0-1.0), drives sizing
            reason: human-readable reason for audit trail
        """
        if not self._kalshi:
            return {"error": "Kalshi is not enabled in config"}
        if not self._risk:
            return {"error": "Risk manager not initialized"}

        raw_price = yes_price_cents / 100.0
        signal = TradingSignal(
            market_id=ticker,
            platform="kalshi",
            side=side,
            confidence=confidence,
            reason=reason,
            raw_price=raw_price,
            source="agent",
        )

        result = self._risk.evaluate(signal)

        if result.decision == SignalDecision.HALTED:
            return {
                "status": "halted",
                "reason": result.rejection_reason,
            }
        if result.decision == SignalDecision.REJECTED:
            return {
                "status": "rejected",
                "reason": result.rejection_reason,
            }

        # Approved — place the order
        order = KalshiOrder(
            ticker=ticker,
            side=side,
            count=count,
            type="limit",
            yes_price=yes_price_cents,
        )
        order_result = await self._kalshi.place_order(order)

        if order_result.status == "error":
            return {
                "status": "error",
                "order_id": "",
                "error": order_result.error,
            }

        self._risk.record_open(signal, result.approved_size_usd)
        return {
            "status": "placed",
            "order_id": order_result.order_id,
            "ticker": ticker,
            "side": side,
            "count": count,
            "yes_price_cents": yes_price_cents,
            "approved_size_usd": result.approved_size_usd,
        }

    async def cancel_kalshi_order(self, order_id: str) -> dict:
        """Cancel an open Kalshi order."""
        if not self._kalshi:
            return {"error": "Kalshi is not enabled in config"}
        success = await self._kalshi.cancel_order(order_id)
        return {"cancelled": success, "order_id": order_id}

    async def get_kalshi_positions(self) -> dict:
        """Get current Kalshi open positions."""
        if not self._kalshi:
            return {"error": "Kalshi is not enabled in config"}
        try:
            positions = await self._kalshi.get_positions()
            return {"positions": positions, "count": len(positions)}
        except Exception as e:
            return {"error": str(e)}

    # ------------------------------------------------------------------
    # Risk / status methods
    # ------------------------------------------------------------------

    def get_trading_status(self) -> dict:
        """Return combined trading status for all platforms."""
        status: dict = {
            "polymarket_enabled": self._polymarket is not None,
            "kalshi_enabled": self._kalshi is not None,
        }
        if self._risk:
            status["risk"] = self._risk.get_status()
        return status

    def reset_circuit_breaker(self, reason: str = "manual") -> dict:
        """Manually reset the trading circuit breaker."""
        if not self._risk:
            return {"error": "Risk manager not initialized"}
        self._risk.reset_circuit_breaker(reason)
        return {"reset": True, "reason": reason}

    def record_trade_close(self, market_id: str, exit_price: float) -> dict:
        """Mark a position as closed and update P&L."""
        if not self._risk:
            return {"error": "Risk manager not initialized"}
        self._risk.record_close(market_id, exit_price)
        return {"closed": True, "market_id": market_id}

    # ------------------------------------------------------------------
    # Internal callbacks
    # ------------------------------------------------------------------

    async def _on_fill(self, fill_event: dict):
        """Handle incoming WebSocket fill from Kalshi."""
        logger.info("Kalshi fill received: %s", fill_event)
        # Future: auto-close position on fill and update risk manager
