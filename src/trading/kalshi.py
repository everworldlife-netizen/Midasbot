"""Kalshi trading API client.

Implements authenticated REST requests (RSA-PSS signed) for order placement
and WebSocket streaming for real-time fill notifications.

Setup:
  1. Create an API key at https://kalshi.com/account/api
  2. Download your RSA private key (.pem file)
  3. Set kalshi.api_key_id and kalshi.private_key_path in config.json

The signing algorithm follows Kalshi's API v2 specification:
  message = timestamp_ms_str + method.upper() + path
  signature = RSA-PSS sign with SHA-256, base64url encoded
"""

import asyncio
import base64
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

PROD_BASE = "https://trading-api.kalshi.com/trade-api/v2"
DEMO_BASE = "https://demo-api.kalshi.co/trade-api/v2"
PROD_WS = "wss://trading-api.kalshi.com/trade-api/ws/v2"
DEMO_WS = "wss://demo-api.kalshi.co/trade-api/ws/v2"

# Niche market categories with highest information-edge potential
NICHE_CATEGORIES = ["sports", "weather", "entertainment", "technology"]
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
class KalshiOrder:
    ticker: str
    side: str          # "yes" or "no"
    count: int         # number of contracts
    type: str          # "limit" or "market"
    yes_price: Optional[int] = None   # cents (1-99)
    no_price: Optional[int] = None    # cents (1-99)
    client_order_id: Optional[str] = None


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
    available_balance: float   # USD
    portfolio_value: float
    total_value: float


class KalshiSigner:
    """RSA-PSS request signer for Kalshi API v2."""

    def __init__(self, private_key_path: str):
        try:
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import padding

            self._padding = padding
            self._hashes = hashes

            key_bytes = Path(private_key_path).read_bytes()
            self._private_key = serialization.load_pem_private_key(
                key_bytes, password=None
            )
            self._available = True
            logger.info("KalshiSigner: RSA private key loaded from %s", private_key_path)
        except ImportError:
            logger.warning(
                "KalshiSigner: 'cryptography' package not installed — "
                "install it with: pip install cryptography"
            )
            self._available = False
        except Exception as e:
            logger.error("KalshiSigner: failed to load private key: %s", e)
            self._available = False

    @property
    def available(self) -> bool:
        return self._available

    def sign(self, timestamp_ms: int, method: str, path: str) -> str:
        """Return base64-encoded RSA-PSS signature."""
        if not self._available:
            raise RuntimeError("Signing unavailable — cryptography package or key missing")

        message = f"{timestamp_ms}{method.upper()}{path}".encode("utf-8")
        sig = self._private_key.sign(
            message,
            self._padding.PSS(
                mgf=self._padding.MGF1(self._hashes.SHA256()),
                salt_length=self._padding.PSS.DIGEST_LENGTH,
            ),
            self._hashes.SHA256(),
        )
        return base64.b64encode(sig).decode("utf-8")


class KalshiClient:
    """Async client for Kalshi trading API with RSA-PSS signed requests."""

    def __init__(
        self,
        api_key_id: str,
        private_key_path: str = "",
        environment: str = "prod",
    ):
        self.api_key_id = api_key_id
        self.environment = environment
        self.base_url = PROD_BASE if environment == "prod" else DEMO_BASE
        self.ws_url = PROD_WS if environment == "prod" else DEMO_WS

        self._signer: Optional[KalshiSigner] = None
        if private_key_path:
            self._signer = KalshiSigner(private_key_path)

        self._http = httpx.AsyncClient(timeout=30.0)
        self._ws_task: Optional[asyncio.Task] = None
        self._fill_callbacks: list = []

    async def close(self):
        if self._ws_task and not self._ws_task.done():
            self._ws_task.cancel()
        await self._http.aclose()

    def _auth_headers(self, method: str, path: str) -> dict:
        """Build authentication headers for a signed request."""
        ts = int(time.time() * 1000)
        headers = {
            "Kalshi-Access-Key": self.api_key_id,
            "Kalshi-Access-Timestamp": str(ts),
            "Content-Type": "application/json",
        }
        if self._signer and self._signer.available:
            # path for signing must not include query string
            sign_path = path.split("?")[0]
            headers["Kalshi-Access-Signature"] = self._signer.sign(ts, method, sign_path)
        else:
            logger.warning(
                "No RSA signer configured — requests will fail authentication"
            )
        return headers

    async def _get(self, path: str, params: dict = None) -> dict:
        url = self.base_url + path
        headers = self._auth_headers("GET", path)
        try:
            resp = await self._http.get(url, headers=headers, params=params)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            logger.error("Kalshi GET %s error %d: %s", path, e.response.status_code, e.response.text[:200])
            raise
        except httpx.HTTPError as e:
            logger.error("Kalshi GET %s network error: %s", path, e)
            raise

    async def _post(self, path: str, body: dict) -> dict:
        url = self.base_url + path
        headers = self._auth_headers("POST", path)
        try:
            resp = await self._http.post(url, headers=headers, json=body)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            logger.error("Kalshi POST %s error %d: %s", path, e.response.status_code, e.response.text[:200])
            raise
        except httpx.HTTPError as e:
            logger.error("Kalshi POST %s network error: %s", path, e)
            raise

    async def _delete(self, path: str) -> dict:
        url = self.base_url + path
        headers = self._auth_headers("DELETE", path)
        try:
            resp = await self._http.delete(url, headers=headers)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            logger.error("Kalshi DELETE %s error %d: %s", path, e.response.status_code, e.response.text[:200])
            raise

    async def get_balance(self) -> KalshiBalance:
        """Get current account balance."""
        data = await self._get("/portfolio/balance")
        balance = data.get("balance", {})
        return KalshiBalance(
            available_balance=balance.get("available_balance", 0) / 100,
            portfolio_value=balance.get("portfolio_value", 0) / 100,
            total_value=balance.get("total_value", 0) / 100,
        )

    async def get_markets(
        self,
        limit: int = 100,
        status: str = "open",
        series_ticker: Optional[str] = None,
    ) -> list[KalshiMarket]:
        """Fetch active markets from Kalshi."""
        params: dict = {"limit": min(limit, 1000), "status": status}
        if series_ticker:
            params["series_ticker"] = series_ticker

        try:
            data = await self._get("/markets", params=params)
        except Exception:
            return []

        markets = []
        for item in data.get("markets", []):
            try:
                market = self._parse_market(item)
                if market:
                    markets.append(market)
            except Exception as e:
                logger.debug("Error parsing Kalshi market: %s", e)

        return markets

    def _parse_market(self, item: dict) -> Optional[KalshiMarket]:
        ticker = item.get("ticker", "")
        if not ticker:
            return None

        title = item.get("title", "")
        yes_bid = (item.get("yes_bid") or 0) / 100
        yes_ask = (item.get("yes_ask") or 0) / 100
        no_bid = (item.get("no_bid") or 0) / 100
        no_ask = (item.get("no_ask") or 0) / 100
        volume = item.get("volume") or 0
        open_interest = item.get("open_interest") or 0
        status = item.get("status", "")
        category = item.get("category")
        close_time = item.get("close_time")

        title_lower = title.lower()
        is_niche = any(kw in title_lower for kw in NICHE_KEYWORDS)

        return KalshiMarket(
            ticker=ticker,
            title=title,
            yes_bid=yes_bid,
            yes_ask=yes_ask,
            no_bid=no_bid,
            no_ask=no_ask,
            volume=volume,
            open_interest=open_interest,
            status=status,
            category=category,
            close_time=close_time,
            is_niche=is_niche,
        )

    async def get_niche_markets(self, limit: int = 50) -> list[KalshiMarket]:
        """Fetch niche markets most bots ignore (NCAAB, weather, micro sports)."""
        all_markets = await self.get_markets(limit=1000)
        niche = [m for m in all_markets if m.is_niche]
        return sorted(niche, key=lambda m: m.open_interest, reverse=True)[:limit]

    async def place_order(self, order: KalshiOrder) -> KalshiOrderResult:
        """Place a limit or market order on Kalshi.

        Prices are in cents (1–99). For YES at 45¢, set yes_price=45.
        """
        body: dict = {
            "ticker": order.ticker,
            "action": "buy",
            "side": order.side,
            "count": order.count,
            "type": order.type,
        }
        if order.yes_price is not None:
            body["yes_price"] = order.yes_price
        if order.no_price is not None:
            body["no_price"] = order.no_price
        if order.client_order_id:
            body["client_order_id"] = order.client_order_id

        try:
            data = await self._post("/portfolio/orders", body)
            o = data.get("order", {})
            return KalshiOrderResult(
                order_id=o.get("order_id", ""),
                status=o.get("status", ""),
                ticker=order.ticker,
                side=order.side,
                count=order.count,
                yes_price=order.yes_price,
            )
        except Exception as e:
            return KalshiOrderResult(
                order_id="",
                status="error",
                ticker=order.ticker,
                side=order.side,
                count=order.count,
                yes_price=order.yes_price,
                error=str(e),
            )

    async def cancel_order(self, order_id: str) -> bool:
        """Cancel an open order. Returns True on success."""
        try:
            await self._delete(f"/portfolio/orders/{order_id}")
            return True
        except Exception:
            return False

    async def get_positions(self) -> list[dict]:
        """Get current open positions."""
        try:
            data = await self._get("/portfolio/positions")
            return data.get("market_positions", [])
        except Exception:
            return []

    async def get_fills(self, limit: int = 25) -> list[dict]:
        """Get recent order fills via REST (polling fallback)."""
        try:
            data = await self._get("/portfolio/fills", params={"limit": limit})
            return data.get("fills", [])
        except Exception:
            return []

    def on_fill(self, callback):
        """Register a callback for WebSocket fill events."""
        self._fill_callbacks.append(callback)

    async def connect_websocket(self):
        """Start WebSocket stream for real-time fill notifications.

        Automatically reconnects on disconnect. Calls registered fill
        callbacks when a fill event is received.
        """
        self._ws_task = asyncio.create_task(self._ws_loop())

    async def _ws_loop(self):
        """Persistent WebSocket connection loop with exponential backoff."""
        try:
            import websockets
        except ImportError:
            logger.error("websockets package not installed")
            return

        delay = 2
        while True:
            try:
                ts = int(time.time() * 1000)
                headers = {"Kalshi-Access-Key": self.api_key_id}
                if self._signer and self._signer.available:
                    headers["Kalshi-Access-Signature"] = self._signer.sign(
                        ts, "GET", "/trade-api/ws/v2"
                    )
                    headers["Kalshi-Access-Timestamp"] = str(ts)

                async with websockets.connect(self.ws_url, extra_headers=headers) as ws:
                    logger.info("Kalshi WebSocket connected")
                    delay = 2  # reset on successful connect

                    # Subscribe to fills channel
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
                logger.warning("Kalshi WebSocket disconnected (%s), reconnecting in %ds", e, delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)
