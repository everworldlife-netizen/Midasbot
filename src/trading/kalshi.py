"""Kalshi trading API client using the official kalshi_python_sync SDK.

Wraps the synchronous SDK in async-compatible helpers using run_in_executor,
and adds WebSocket streaming for real-time fill notifications.

Setup:
  1. Create an API key at https://kalshi.com/account/api
  2. Download your RSA private key (.pem file)
  3. Set kalshi.api_key_id and kalshi.private_key_path in config.json

The SDK handles RSA-PSS signing automatically via KalshiAuth.
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

PROD_HOST = "https://trading-api.kalshi.com/trade-api/v2"
DEMO_HOST = "https://demo-api.kalshi.co/trade-api/v2"
PROD_WS = "wss://trading-api.kalshi.com/trade-api/ws/v2"
DEMO_WS = "wss://demo-api.kalshi.co/trade-api/ws/v2"

NICHE_KEYWORDS = [
    "ncaab", "ncaa", "college basketball", "weather", "temperature",
    "rain", "snow", "hurricane", "earthquake", "ufc", "boxing",
]


@dataclass
class KalshiMarket:
    ticker: str
    title: str
    yes_bid: float
    yes_ask: float
    no_bid: float
    no_ask: float
    volume: int
    open_interest: int
    status: str
    category: Optional[str] = None
    close_time: Optional[str] = None
    is_niche: bool = False

    @property
    def mid_yes(self) -> float:
        return round((self.yes_bid + self.yes_ask) / 2, 4)

    @property
    def spread(self) -> float:
        return round(self.yes_ask - self.yes_bid, 4)

    def to_dict(self) -> dict:
        return {
            "ticker": self.ticker,
            "title": self.title,
            "yes_bid": self.yes_bid,
            "yes_ask": self.yes_ask,
            "no_bid": self.no_bid,
            "no_ask": self.no_ask,
            "mid_yes": self.mid_yes,
            "spread": self.spread,
            "volume": self.volume,
            "open_interest": self.open_interest,
            "status": self.status,
            "category": self.category,
            "close_time": self.close_time,
            "is_niche": self.is_niche,
        }


@dataclass
class KalshiOrderResult:
    order_id: str
    status: str
    ticker: str
    side: str
    count: int
    yes_price: Optional[int]
    error: Optional[str] = None


@dataclass
class KalshiBalance:
    available_balance: float
    portfolio_value: float


def _build_sdk_client(api_key_id: str, private_key_pem: str, environment: str):
    """Build a KalshiClient from the official SDK.

    Returns None if the SDK is unavailable or credentials are missing.
    """
    try:
        import kalshi_python_sync as k
    except ImportError:
        logger.error("kalshi_python_sync not installed — run: pip install kalshi_python_sync")
        return None

    host = PROD_HOST if environment == "prod" else DEMO_HOST
    config = k.Configuration(host=host)
    # KalshiClient reads these two custom attributes to init KalshiAuth
    config.api_key_id = api_key_id
    config.private_key_pem = private_key_pem

    try:
        client = k.KalshiClient(configuration=config)
        logger.info("Kalshi SDK client ready (env=%s)", environment)
        return client
    except Exception as e:
        logger.error("Failed to create Kalshi SDK client: %s", e)
        return None


class KalshiClient:
    """Async wrapper around the synchronous kalshi_python_sync SDK."""

    def __init__(
        self,
        api_key_id: str,
        private_key_path: str = "",
        environment: str = "prod",
    ):
        self.api_key_id = api_key_id
        self.environment = environment
        self.ws_url = PROD_WS if environment == "prod" else DEMO_WS

        self._sdk = None
        self._fill_callbacks: list = []
        self._ws_task: Optional[asyncio.Task] = None

        if not api_key_id:
            logger.warning("KalshiClient: no api_key_id configured — trading disabled")
            return

        private_key_pem = ""
        if private_key_path:
            try:
                private_key_pem = Path(private_key_path).read_text()
            except Exception as e:
                logger.error("KalshiClient: cannot read private key %s: %s", private_key_path, e)
                return

        self._sdk = _build_sdk_client(api_key_id, private_key_pem, environment)

    @property
    def available(self) -> bool:
        return self._sdk is not None

    async def _run(self, fn, *args, **kwargs):
        """Run a synchronous SDK call in a thread pool executor."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, lambda: fn(*args, **kwargs))

    async def close(self):
        if self._ws_task and not self._ws_task.done():
            self._ws_task.cancel()

    # ------------------------------------------------------------------
    # Market data
    # ------------------------------------------------------------------

    async def get_markets(
        self,
        limit: int = 100,
        status: str = "open",
        series_ticker: Optional[str] = None,
    ) -> list[KalshiMarket]:
        if not self._sdk:
            return []
        try:
            kwargs = {"limit": min(limit, 1000), "status": status}
            if series_ticker:
                kwargs["series_ticker"] = series_ticker
            resp = await self._run(self._sdk.get_markets, **kwargs)
            markets = resp.markets or []
            return [self._to_market(m) for m in markets if m]
        except Exception as e:
            logger.error("Kalshi get_markets error: %s", e)
            return []

    def _to_market(self, m) -> KalshiMarket:
        """Convert SDK Market model to our KalshiMarket dataclass."""
        yes_bid = (m.yes_bid or 0) / 100
        yes_ask = (m.yes_ask or 0) / 100
        no_bid = (m.no_bid or 0) / 100
        no_ask = (m.no_ask or 0) / 100
        title = getattr(m, "title", "") or ""
        title_lower = title.lower()
        is_niche = any(kw in title_lower for kw in NICHE_KEYWORDS)
        return KalshiMarket(
            ticker=m.ticker or "",
            title=title,
            yes_bid=yes_bid,
            yes_ask=yes_ask,
            no_bid=no_bid,
            no_ask=no_ask,
            volume=m.volume or 0,
            open_interest=m.open_interest or 0,
            status=m.status or "",
            category=getattr(m, "category", None),
            close_time=str(m.close_time) if m.close_time else None,
            is_niche=is_niche,
        )

    async def get_niche_markets(self, limit: int = 50) -> list[KalshiMarket]:
        all_markets = await self.get_markets(limit=1000)
        niche = [m for m in all_markets if m.is_niche]
        return sorted(niche, key=lambda m: m.open_interest, reverse=True)[:limit]

    # ------------------------------------------------------------------
    # Account
    # ------------------------------------------------------------------

    async def get_balance(self) -> KalshiBalance:
        if not self._sdk:
            raise RuntimeError("Kalshi SDK not initialized")
        resp = await self._run(self._sdk.get_balance)
        return KalshiBalance(
            available_balance=(resp.balance or 0) / 100,
            portfolio_value=(resp.portfolio_value or 0) / 100,
        )

    async def get_positions(self) -> list[dict]:
        if not self._sdk:
            return []
        try:
            resp = await self._run(self._sdk.get_positions)
            positions = resp.market_positions or []
            return [
                {
                    "ticker": p.ticker,
                    "position": p.position,
                    "market_exposure": (p.market_exposure or 0) / 100,
                    "realized_pnl": (p.realized_pnl or 0) / 100,
                }
                for p in positions
            ]
        except Exception as e:
            logger.error("Kalshi get_positions error: %s", e)
            return []

    async def get_fills(self, limit: int = 25) -> list[dict]:
        if not self._sdk:
            return []
        try:
            resp = await self._run(self._sdk.get_fills, limit=limit)
            fills = resp.fills or []
            return [f.model_dump() for f in fills]
        except Exception as e:
            logger.error("Kalshi get_fills error: %s", e)
            return []

    # ------------------------------------------------------------------
    # Order management
    # ------------------------------------------------------------------

    async def place_order(
        self,
        ticker: str,
        side: str,
        count: int,
        yes_price_cents: int,
        order_type: str = "limit",
    ) -> KalshiOrderResult:
        if not self._sdk:
            return KalshiOrderResult(
                order_id="", status="error", ticker=ticker, side=side,
                count=count, yes_price=yes_price_cents,
                error="Kalshi SDK not initialized",
            )
        try:
            import kalshi_python_sync as k
            req = k.CreateOrderRequest(
                ticker=ticker,
                side=side,
                action="buy",
                count=count,
                type=order_type,
                yes_price=yes_price_cents,
            )
            resp = await self._run(self._sdk.create_order, req)
            o = resp.order
            return KalshiOrderResult(
                order_id=o.order_id or "",
                status=o.status or "",
                ticker=ticker,
                side=side,
                count=count,
                yes_price=yes_price_cents,
            )
        except Exception as e:
            logger.error("Kalshi place_order error: %s", e)
            return KalshiOrderResult(
                order_id="", status="error", ticker=ticker, side=side,
                count=count, yes_price=yes_price_cents, error=str(e),
            )

    async def cancel_order(self, order_id: str) -> bool:
        if not self._sdk:
            return False
        try:
            await self._run(self._sdk.cancel_order, order_id)
            return True
        except Exception as e:
            logger.error("Kalshi cancel_order error: %s", e)
            return False

    # ------------------------------------------------------------------
    # WebSocket fill stream
    # ------------------------------------------------------------------

    def on_fill(self, callback):
        self._fill_callbacks.append(callback)

    async def connect_websocket(self):
        """Start WebSocket stream for real-time fill notifications."""
        self._ws_task = asyncio.create_task(self._ws_loop())

    async def _ws_loop(self):
        """Persistent WebSocket connection loop with exponential backoff."""
        try:
            import websockets
        except ImportError:
            logger.error("websockets package not installed")
            return

        # Build auth headers for WS handshake
        try:
            import kalshi_python_sync as k
            # Re-use KalshiAuth from the SDK to generate headers
            auth = self._sdk.kalshi_auth if self._sdk else None
        except Exception:
            auth = None

        delay = 2
        ws_path = "/trade-api/ws/v2"

        while True:
            try:
                headers = {}
                if auth:
                    ts = int(time.time() * 1000)
                    msg = f"{ts}GET{ws_path}".encode("utf-8")
                    import base64
                    from cryptography.hazmat.primitives import hashes
                    from cryptography.hazmat.primitives.asymmetric import padding
                    sig = auth.private_key.sign(
                        msg,
                        padding.PSS(
                            mgf=padding.MGF1(hashes.SHA256()),
                            salt_length=padding.PSS.DIGEST_LENGTH,
                        ),
                        hashes.SHA256(),
                    )
                    headers = {
                        "KALSHI-ACCESS-KEY": self.api_key_id,
                        "KALSHI-ACCESS-SIGNATURE": base64.b64encode(sig).decode(),
                        "KALSHI-ACCESS-TIMESTAMP": str(ts),
                    }

                async with websockets.connect(self.ws_url, extra_headers=headers) as ws:
                    logger.info("Kalshi WebSocket connected")
                    delay = 2

                    sub_msg = {
                        "id": 1,
                        "cmd": "subscribe",
                        "params": {"channels": ["fill"]},
                    }
                    await ws.send(json.dumps(sub_msg))

                    async for raw in ws:
                        try:
                            msg = json.loads(raw)
                            if msg.get("type") == "fill":
                                for cb in self._fill_callbacks:
                                    asyncio.create_task(cb(msg))
                        except Exception as e:
                            logger.debug("WS message parse error: %s", e)

            except asyncio.CancelledError:
                logger.info("Kalshi WebSocket stopped")
                return
            except Exception as e:
                logger.warning(
                    "Kalshi WebSocket disconnected (%s), reconnecting in %ds", e, delay
                )
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)
