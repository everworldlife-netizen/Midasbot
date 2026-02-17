"""Signal evaluation and risk management layer.

Controls position sizing, exposure limits, cooldowns, and consecutive-loss
circuit breakers to protect capital while allowing the agent to act on signals.

Inspired by the @0x_Siddharth multi-agent architecture (CIO / Risk Auditor model)
and the @crpyKenny Kalshi execution setup with strict position and cooldown policy.
"""

import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class SignalDecision(str, Enum):
    APPROVED = "approved"
    REJECTED = "rejected"
    HALTED = "halted"       # Circuit breaker tripped


@dataclass
class TradingSignal:
    """A proposed trade signal from any source (heartbeat, agent, data feed)."""
    market_id: str           # Polymarket market_id or Kalshi ticker
    platform: str            # "polymarket" | "kalshi"
    side: str                # "yes" | "no" | "YES" | "NO"
    confidence: float        # 0.0–1.0 (drives position sizing)
    reason: str              # Human-readable rationale
    raw_price: float         # Current market price in dollars (0–1)
    source: str = "manual"   # "heartbeat" | "agent" | "manual"


@dataclass
class SignalResult:
    decision: SignalDecision
    signal: TradingSignal
    approved_size_usd: float = 0.0
    rejection_reason: str = ""


@dataclass
class TradeRecord:
    """Record of an executed trade for P&L tracking."""
    market_id: str
    platform: str
    side: str
    size_usd: float
    entry_price: float
    exit_price: Optional[float] = None
    pnl_usd: Optional[float] = None
    timestamp: float = field(default_factory=time.time)
    closed: bool = False

    @property
    def is_win(self) -> Optional[bool]:
        if self.pnl_usd is None:
            return None
        return self.pnl_usd > 0


class RiskManager:
    """Enforces position limits, cooldowns, and loss circuit breakers.

    Parameters
    ----------
    max_position_usd : float
        Maximum USD size for a single position (default $20).
    max_exposure_usd : float
        Maximum total open exposure across all positions (default $100).
    cooldown_seconds : int
        Minimum seconds between trades on the same market (default 300).
    max_consecutive_losses : int
        Number of consecutive losses that trip the circuit breaker (default 3).
    confidence_scale : bool
        If True, position size scales linearly with confidence [0.5–1.0]
        so a 50% confidence signal gets half the max position.
    """

    def __init__(
        self,
        max_position_usd: float = 20.0,
        max_exposure_usd: float = 100.0,
        cooldown_seconds: int = 300,
        max_consecutive_losses: int = 3,
        confidence_scale: bool = True,
    ):
        self.max_position_usd = max_position_usd
        self.max_exposure_usd = max_exposure_usd
        self.cooldown_seconds = cooldown_seconds
        self.max_consecutive_losses = max_consecutive_losses
        self.confidence_scale = confidence_scale

        # State
        self._open_trades: dict[str, TradeRecord] = {}   # market_id → trade
        self._closed_trades: list[TradeRecord] = []
        self._last_trade_time: dict[str, float] = {}     # market_id → timestamp
        self._consecutive_losses: int = 0
        self._halted: bool = False
        self._halt_reason: str = ""

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def evaluate(self, signal: TradingSignal) -> SignalResult:
        """Evaluate a signal and return an approval decision with sizing."""
        if self._halted:
            return SignalResult(
                decision=SignalDecision.HALTED,
                signal=signal,
                rejection_reason=f"Circuit breaker active: {self._halt_reason}",
            )

        # Cooldown check
        last = self._last_trade_time.get(signal.market_id, 0)
        elapsed = time.time() - last
        if elapsed < self.cooldown_seconds:
            wait = int(self.cooldown_seconds - elapsed)
            return SignalResult(
                decision=SignalDecision.REJECTED,
                signal=signal,
                rejection_reason=f"Cooldown active — {wait}s remaining on {signal.market_id}",
            )

        # Exposure check
        current_exposure = self._total_exposure()
        if current_exposure >= self.max_exposure_usd:
            return SignalResult(
                decision=SignalDecision.REJECTED,
                signal=signal,
                rejection_reason=f"Max exposure reached: ${current_exposure:.2f} / ${self.max_exposure_usd:.2f}",
            )

        # Duplicate position check
        if signal.market_id in self._open_trades:
            existing = self._open_trades[signal.market_id]
            return SignalResult(
                decision=SignalDecision.REJECTED,
                signal=signal,
                rejection_reason=f"Already have open position on {signal.market_id} ({existing.side})",
            )

        # Size the position
        size_usd = self._compute_size(signal, current_exposure)
        if size_usd < 1.0:
            return SignalResult(
                decision=SignalDecision.REJECTED,
                signal=signal,
                rejection_reason="Computed position size below $1.00 minimum",
            )

        return SignalResult(
            decision=SignalDecision.APPROVED,
            signal=signal,
            approved_size_usd=round(size_usd, 2),
        )

    def record_open(self, signal: TradingSignal, size_usd: float):
        """Record that a trade was opened."""
        trade = TradeRecord(
            market_id=signal.market_id,
            platform=signal.platform,
            side=signal.side,
            size_usd=size_usd,
            entry_price=signal.raw_price,
        )
        self._open_trades[signal.market_id] = trade
        self._last_trade_time[signal.market_id] = time.time()
        logger.info(
            "Trade opened: %s %s %s @ %.4f — $%.2f",
            signal.platform, signal.market_id, signal.side,
            signal.raw_price, size_usd
        )

    def record_close(self, market_id: str, exit_price: float):
        """Record that an open trade was closed and update loss counter."""
        trade = self._open_trades.pop(market_id, None)
        if trade is None:
            logger.warning("record_close: no open trade for %s", market_id)
            return

        # P&L: (exit - entry) * size / entry  (simplified for binary markets)
        pnl = (exit_price - trade.entry_price) * trade.size_usd
        if trade.side.lower() == "no":
            pnl = -pnl

        trade.exit_price = exit_price
        trade.pnl_usd = round(pnl, 2)
        trade.closed = True
        self._closed_trades.append(trade)

        if trade.is_win:
            self._consecutive_losses = 0
            logger.info("Trade closed WIN: %s PnL=$%.2f", market_id, pnl)
        else:
            self._consecutive_losses += 1
            logger.info(
                "Trade closed LOSS: %s PnL=$%.2f (consecutive losses: %d)",
                market_id, pnl, self._consecutive_losses
            )
            if self._consecutive_losses >= self.max_consecutive_losses:
                self._halted = True
                self._halt_reason = (
                    f"{self._consecutive_losses} consecutive losses — manual review required"
                )
                logger.warning("CIRCUIT BREAKER TRIPPED: %s", self._halt_reason)

    def reset_circuit_breaker(self, reason: str = "manual reset"):
        """Manually re-enable trading after a circuit breaker halt."""
        self._halted = False
        self._halt_reason = ""
        self._consecutive_losses = 0
        logger.info("Circuit breaker reset: %s", reason)

    def get_status(self) -> dict:
        """Return current risk state for the agent / dashboard."""
        closed = self._closed_trades
        wins = [t for t in closed if t.is_win]
        losses = [t for t in closed if t.is_win is False]
        total_pnl = sum(t.pnl_usd or 0 for t in closed)
        win_rate = len(wins) / len(closed) if closed else 0.0

        return {
            "halted": self._halted,
            "halt_reason": self._halt_reason,
            "consecutive_losses": self._consecutive_losses,
            "open_positions": len(self._open_trades),
            "total_exposure_usd": round(self._total_exposure(), 2),
            "max_exposure_usd": self.max_exposure_usd,
            "total_trades": len(closed),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": round(win_rate, 3),
            "total_pnl_usd": round(total_pnl, 2),
            "open_positions_detail": [
                {
                    "market_id": t.market_id,
                    "platform": t.platform,
                    "side": t.side,
                    "size_usd": t.size_usd,
                    "entry_price": t.entry_price,
                }
                for t in self._open_trades.values()
            ],
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _total_exposure(self) -> float:
        return sum(t.size_usd for t in self._open_trades.values())

    def _compute_size(self, signal: TradingSignal, current_exposure: float) -> float:
        """Scale position size by confidence and available headroom."""
        base = self.max_position_usd

        if self.confidence_scale:
            # Confidence 0.5 → 50% of base; 1.0 → 100%
            confidence_factor = max(0.0, (signal.confidence - 0.5) * 2.0)
            base = base * confidence_factor

        # Don't exceed remaining headroom
        headroom = self.max_exposure_usd - current_exposure
        return min(base, headroom, self.max_position_usd)
