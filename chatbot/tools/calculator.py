import math

from langchain_core.tools import tool


@tool
def calculator(expression: str) -> str:
    """
    Useful for simple math calculations.

    Input should be a valid math expression.

    Examples:
    2 + 2
    math.sqrt(16)
    10 * 5
    """

    try:
        allowed = {
            "math": math,
            "abs": abs,
            "round": round,
            "min": min,
            "max": max,
            "sum": sum,
        }

        result = eval(
            expression,
            {"__builtins__": {}},
            allowed,
        )

        return str(result)

    except Exception as error:
        return f"Calculation error: {str(error)}"


