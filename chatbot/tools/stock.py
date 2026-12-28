import os
import requests

from langchain_core.tools import tool


@tool
def get_stock_price(symbol: str) -> dict:
    """
    Fetch the latest available stock price.

    Examples: AAPL, MSFT, TSLA.
    """

    api_key = os.getenv("ALPHAVANTAGE_API_KEY")

    if not api_key:
        return {
            "status": "error",
            "message": "Stock API key is missing.",
        }

    try:
        response = requests.get(
            "https://www.alphavantage.co/query",
            params={
                "function": "GLOBAL_QUOTE",
                "symbol": symbol,
                "apikey": api_key,
            },
            timeout=10,
        )

        response.raise_for_status()

        data = response.json()

        api_error = (
            data.get("Error Message")
            or data.get("Information")
            or data.get("Note")
        )

        if api_error:
            return {
                "status": "error",
                "symbol": symbol,
                "message": (
                    "Stock quote unavailable. "
                    "The API returned an error or rate limit."
                ),
            }

        quote = data.get("Global Quote", {})

        if not quote or not quote.get("05. price"):
            return {
                "status": "error",
                "symbol": symbol,
                "message": "No valid stock quote was returned.",
            }

        return {
            "status": "success",
            "symbol": quote.get("01. symbol"),
            "price": quote.get("05. price"),
            "latest_trading_day": quote.get("07. latest trading day"),
            "change": quote.get("09. change"),
            "change_percent": quote.get("10. change percent"),
        }

    except requests.RequestException:
        return {
            "status": "error",
            "symbol": symbol,
            "message": "Unable to connect to the stock API.",
        }

