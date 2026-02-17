"""Polymarket REST API client.

Fetches prediction market data from Polymarket's public CLOB and Gamma APIs.
No authentication required for reading market data.

Strategy targets mid-range markets (0.38–0.54 implied probability) where
pricing inefficiencies are most common, and weather/event markets where
real-time data provides an information edge.
"""

import logging
from dataclasses import dataclass
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

CLOB_BASE = "https://clob.polymarket.com"
GAMMA_BASE = "https://gamma-api.polymarket.com"

# Mid-range probability band where edge is most exploitable
DEFAULT_MIN_PRICE = 0.38
DEFAULT_MAX_PRICE = 0.54

WEATHER_KEYWORDS = [
    "rain", "snow", "temperature", "hurricane", "tornado", "flood",
    "drought", "storm", "weather", "celsius", "fahrenheit", "precipitation",
]


@dataclass
class PolymarketMarket:
    market_id: str
    question: str
    yes_price: float
    no_price: float
    volume: float
    end_date: Optional[str]
    category: Optional[str]
    is_weather: bool = False

    @property
    def in_midrange(self) -> bool:
        return DEFAULT_MIN_PRICE <= self.yes_price <= DEFAULT_MAX_PRICE

    @property
    def best_side(self) -> str:
        """Return 'YES' or 'NO' depending on which is in the mid-range band."""
        if DEFAULT_MIN_PRICE <= self.yes_price <= DEFAULT_MAX_PRICE:
            return "YES"
        if DEFAULT_MIN_PRICE <= self.no_price <= DEFAULT_MAX_PRICE:
            return "NO"
        return "YES"

    def to_dict(self) -> dict:
        return {
            "market_id": self.market_id,
            "question": self.question,
            "yes_price": round(self.yes_price, 4),
            "no_price": round(self.no_price, 4),
            "volume": round(self.volume, 2),
            "end_date": self.end_date,
            "category": self.category,
            "is_weather": self.is_weather,
            "in_midrange": self.in_midrange,
            "best_side": self.best_side,
        }


class PolymarketClient:
    """Async client for Polymarket public market data."""

    def __init__(
        self,
        min_price: float = DEFAULT_MIN_PRICE,
        max_price: float = DEFAULT_MAX_PRICE,
        min_volume: float = 1000.0,
    ):
        self.min_price = min_price
        self.max_price = max_price
        self.min_volume = min_volume
        self._http = httpx.AsyncClient(timeout=30.0)

    async def close(self):
        await self._http.aclose()

    async def get_markets(
        self,
        limit: int = 100,
        category: Optional[str] = None,
        keyword: Optional[str] = None,
    ) -> list[PolymarketMarket]:
        """Fetch active markets from the Gamma API.

        Args:
            limit: Maximum number of markets to return.
            category: Filter by category (e.g. 'sports', 'politics', 'crypto').
            keyword: Filter markets whose question contains this keyword.
        """
        params: dict = {
            "active": "true",
            "closed": "false",
            "limit": min(limit, 500),
        }
        if category:
            params["category"] = category

        try:
            resp = await self._http.get(f"{GAMMA_BASE}/markets", params=params)
            resp.raise_for_status()
            raw_markets = resp.json()
        except httpx.HTTPError as e:
            logger.error("Polymarket Gamma API error: %s", e)
            return []
        except Exception as e:
            logger.error("Unexpected error fetching Polymarket markets: %s", e)
            return []

        markets = []
        for item in raw_markets:
            try:
                market = self._parse_gamma_market(item)
                if market is None:
                    continue
                if market.volume < self.min_volume:
                    continue
                if keyword and keyword.lower() not in market.question.lower():
                    continue
                markets.append(market)
            except Exception as e:
                logger.debug("Error parsing market %s: %s", item.get("id"), e)

        return markets

    def _parse_gamma_market(self, item: dict) -> Optional[PolymarketMarket]:
        """Parse a raw Gamma API market item."""
        market_id = item.get("id", "")
        question = item.get("question", "")
        if not market_id or not question:
            return None

        # Price can be in bestAsk / bestBid or outcomePrices
        outcome_prices = item.get("outcomePrices", [])
        yes_price = 0.5
        if outcome_prices and len(outcome_prices) >= 1:
            try:
                yes_price = float(outcome_prices[0])
            except (ValueError, TypeError):
                yes_price = 0.5
        no_price = round(1.0 - yes_price, 4)

        volume = float(item.get("volume", 0) or 0)
        end_date = item.get("endDate") or item.get("end_date")
        category = item.get("category")

        question_lower = question.lower()
        is_weather = any(kw in question_lower for kw in WEATHER_KEYWORDS)

        return PolymarketMarket(
            market_id=str(market_id),
            question=question,
            yes_price=yes_price,
            no_price=no_price,
            volume=volume,
            end_date=end_date,
            category=category,
            is_weather=is_weather,
        )

    async def get_midrange_markets(self, limit: int = 50) -> list[PolymarketMarket]:
        """Return markets whose YES price is in the mid-range probability band."""
        all_markets = await self.get_markets(limit=200)
        return [m for m in all_markets if m.in_midrange][:limit]

    async def get_weather_markets(self) -> list[PolymarketMarket]:
        """Return weather-related markets — highest information-edge category."""
        all_markets = await self.get_markets(limit=500)
        return [m for m in all_markets if m.is_weather]

    async def find_opportunities(
        self,
        category: Optional[str] = None,
        min_volume: float = 5000.0,
    ) -> list[PolymarketMarket]:
        """Find mid-range markets sorted by volume descending.

        High volume in mid-range means more liquidity + more likely to
        have a tradeable edge vs low-information markets.
        """
        markets = await self.get_markets(limit=500, category=category)
        candidates = [
            m for m in markets
            if m.in_midrange and m.volume >= min_volume
        ]
        return sorted(candidates, key=lambda m: m.volume, reverse=True)

    async def get_market_by_id(self, market_id: str) -> Optional[PolymarketMarket]:
        """Fetch a single market by its ID."""
        try:
            resp = await self._http.get(f"{GAMMA_BASE}/markets/{market_id}")
            resp.raise_for_status()
            item = resp.json()
            return self._parse_gamma_market(item)
        except httpx.HTTPError as e:
            logger.error("Error fetching market %s: %s", market_id, e)
            return None

    async def get_summary(self) -> dict:
        """Return a quick summary of the current market landscape."""
        all_markets = await self.get_markets(limit=500)
        midrange = [m for m in all_markets if m.in_midrange]
        weather = [m for m in all_markets if m.is_weather]
        weather_midrange = [m for m in all_markets if m.is_weather and m.in_midrange]

        return {
            "total_active": len(all_markets),
            "midrange_count": len(midrange),
            "weather_count": len(weather),
            "weather_midrange_count": len(weather_midrange),
            "top_opportunities": [
                m.to_dict() for m in
                sorted(midrange, key=lambda m: m.volume, reverse=True)[:5]
            ],
        }
