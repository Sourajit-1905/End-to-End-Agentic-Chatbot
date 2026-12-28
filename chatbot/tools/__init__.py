from chatbot.tools.calculator import calculator
from chatbot.tools.stock import get_stock_price
from chatbot.tools.weather import get_current_weather
from chatbot.tools.web_search import search_tool
from chatbot.tools.rag import rag_tool


tools = [
    search_tool,
    calculator,
    get_stock_price,
    get_current_weather,
    rag_tool,
]


