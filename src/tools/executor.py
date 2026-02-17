"""Tool executor for the agent loop.

Defines available tools and executes them when called by the LLM.
"""

import json
import logging
import asyncio
import subprocess
from ..llm.provider import ToolDefinition, ToolCall, Message
from ..tools.web_search import web_search
from ..tools.trading_tools import get_trading_tool_definitions

logger = logging.getLogger(__name__)

# Global trading manager reference — set by main.py when trading is enabled
_trading_manager = None


def set_trading_manager(manager):
    """Register the trading manager so execute_tool can dispatch to it."""
    global _trading_manager
    _trading_manager = manager


def get_tool_definitions(config) -> list[ToolDefinition]:
    """Return the list of tools available to the agent."""
    tools = [
        ToolDefinition(
            name="web_search",
            description="Search the web for current information. Use this when you need up-to-date data or don't know something.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query",
                    }
                },
                "required": ["query"],
            },
        ),
        ToolDefinition(
            name="remember",
            description="Save important information to long-term memory so you can recall it in future conversations.",
            parameters={
                "type": "object",
                "properties": {
                    "key": {
                        "type": "string",
                        "description": "A short label for this memory (e.g. 'user_name', 'project_details')",
                    },
                    "value": {
                        "type": "string",
                        "description": "The information to remember",
                    },
                },
                "required": ["key", "value"],
            },
        ),
        ToolDefinition(
            name="recall_memory",
            description="Read your long-term memory to recall previously stored information.",
            parameters={
                "type": "object",
                "properties": {},
            },
        ),
    ]

    # Add shell tool if enabled
    if config.tools.shell_enabled:
        tools.append(
            ToolDefinition(
                name="run_command",
                description=(
                    "Run a shell command. Only allowed commands are permitted. "
                    "Use for system tasks the user has explicitly authorized."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "command": {
                            "type": "string",
                            "description": "The shell command to execute",
                        }
                    },
                    "required": ["command"],
                },
            )
        )

    # Add trading tools if any platform is enabled
    tools.extend(get_trading_tool_definitions(config))

    return tools


async def execute_tool(tool_call: ToolCall, config, memory_store) -> str:
    """Execute a tool call and return the result as a string."""
    try:
        args = json.loads(tool_call.arguments) if tool_call.arguments else {}
    except json.JSONDecodeError:
        return f"Error: invalid tool arguments: {tool_call.arguments}"

    name = tool_call.name

    if name == "web_search":
        query = args.get("query", "")
        if not query:
            return "Error: search query is required"
        return await web_search(
            query,
            engine=config.tools.web_search_engine,
            api_key=config.tools.web_search_api_key,
        )

    elif name == "remember":
        key = args.get("key", "")
        value = args.get("value", "")
        if not key or not value:
            return "Error: both key and value are required"
        memory_store.save_memory(key, value)
        return f"Remembered: {key}"

    elif name == "recall_memory":
        return memory_store.get_memory() or "No memories stored yet."

    elif name == "run_command":
        if not config.tools.shell_enabled:
            return "Error: shell commands are not enabled"
        command = args.get("command", "")
        if not command:
            return "Error: command is required"

        # Validate against allowlist
        allowed = config.tools.shell_allowed_commands
        if allowed:
            cmd_base = command.split()[0] if command.split() else ""
            if cmd_base not in allowed:
                return f"Error: command '{cmd_base}' is not in the allowed list: {allowed}"

        try:
            result = await asyncio.wait_for(
                asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: subprocess.run(
                        command,
                        shell=True,
                        capture_output=True,
                        text=True,
                        timeout=30,
                    ),
                ),
                timeout=35,
            )
            output = result.stdout
            if result.stderr:
                output += f"\nSTDERR: {result.stderr}"
            if result.returncode != 0:
                output += f"\n(exit code: {result.returncode})"
            return output[:4000] if output else "(no output)"
        except (subprocess.TimeoutExpired, asyncio.TimeoutError):
            return "Error: command timed out (30s limit)"
        except Exception as e:
            return f"Error executing command: {e}"

    # Trading tools
    elif name in (
        "polymarket_scan", "polymarket_summary",
        "kalshi_scan", "kalshi_balance", "kalshi_place_order",
        "kalshi_cancel_order", "kalshi_positions",
        "trading_status", "trading_reset_circuit_breaker", "trading_close_position",
    ):
        return await _dispatch_trading_tool(name, args)

    else:
        return f"Error: unknown tool '{name}'"


async def _dispatch_trading_tool(name: str, args: dict) -> str:
    """Dispatch a trading tool call to the TradingManager."""
    if _trading_manager is None:
        return "Error: trading is not initialized. Enable trading in config.json."

    try:
        if name == "polymarket_scan":
            result = await _trading_manager.scan_polymarket(
                category=args.get("category"),
                keyword=args.get("keyword"),
                limit=int(args.get("limit", 20)),
            )
        elif name == "polymarket_summary":
            result = await _trading_manager.get_polymarket_summary()
        elif name == "kalshi_scan":
            result = await _trading_manager.scan_kalshi(
                niche_only=args.get("niche_only", True),
                limit=int(args.get("limit", 20)),
            )
        elif name == "kalshi_balance":
            result = await _trading_manager.get_kalshi_balance()
        elif name == "kalshi_place_order":
            result = await _trading_manager.place_kalshi_order(
                ticker=args["ticker"],
                side=args["side"],
                count=int(args["count"]),
                yes_price_cents=int(args["yes_price_cents"]),
                confidence=float(args.get("confidence", 0.7)),
                reason=args.get("reason", "agent-initiated"),
            )
        elif name == "kalshi_cancel_order":
            result = await _trading_manager.cancel_kalshi_order(args["order_id"])
        elif name == "kalshi_positions":
            result = await _trading_manager.get_kalshi_positions()
        elif name == "trading_status":
            result = _trading_manager.get_trading_status()
        elif name == "trading_reset_circuit_breaker":
            result = _trading_manager.reset_circuit_breaker(
                reason=args.get("reason", "manual")
            )
        elif name == "trading_close_position":
            result = _trading_manager.record_trade_close(
                market_id=args["market_id"],
                exit_price=float(args["exit_price"]),
            )
        else:
            return f"Error: unknown trading tool '{name}'"

        return json.dumps(result, indent=2)[:4000]

    except Exception as e:
        logger.error("Trading tool '%s' error: %s", name, e)
        return f"Error executing trading tool '{name}': {e}"
