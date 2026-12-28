import ast
import json
import re

from urllib.parse import urlparse

from chatbot.services.conversation import extract_text


def get_tool_display_name(tool_name):

    tool_name = tool_name.lower()

    tool_names = {
        "calculator": "Calculator",
        "get_stock_price": "Stock Price Lookup",
        "get_current_weather": "Weather Lookup",
        "tavily_search": "Tavily Web Search",
        "rag_tool": "Document Search (RAG)",
    }

    if "tavily" in tool_name or "search" in tool_name:
        return "Tavily Web Search"

    return tool_names.get(
        tool_name,
        tool_name.replace("_", " ").title(),
    )


def parse_tool_result(tool_message):

    candidates = [
        getattr(tool_message, "artifact", None),
        tool_message.content,
    ]

    for candidate in candidates:

        if isinstance(candidate, (dict, list)):
            return candidate

        if isinstance(candidate, str):

            for parser in (json.loads, ast.literal_eval):

                try:
                    return parser(candidate)

                except (
                    ValueError,
                    SyntaxError,
                    TypeError,
                ):
                    continue

    return None


def display_tavily_sources(progress, tool_message):

    result = parse_tool_result(tool_message)

    if isinstance(result, dict):

        sources = result.get("results", [])

    elif isinstance(result, list):

        sources = result

    else:

        sources = []

    if not sources:

        progress.write(
            "Tavily search completed, but source URLs "
            "were not available in the returned data."
        )

        return

    progress.write("**Websites found by Tavily:**")

    displayed_urls = set()

    for source in sources:

        if not isinstance(source, dict):
            continue

        url = source.get("url")

        if not url or url in displayed_urls:
            continue

        displayed_urls.add(url)

        title = source.get("title", "Open source")

        domain = urlparse(url).netloc

        if domain.startswith("www."):
            domain = domain[4:]

        progress.write(
            f"- [{title}]({url}) · `{domain}`"
        )


def display_rag_sources(progress, tool_message):

    content = extract_text(tool_message.content)

    matches = re.findall(
        r"\[SOURCE:\s*(.*?)\s*\|\s*PAGE:\s*(.*?)\]",
        content,
    )

    if not matches:

        if "No relevant information" in content:

            progress.write(
                "No relevant information found in the documents."
            )

        elif "RAG configuration error" in content:

            progress.write(
                "RAG index is not configured correctly."
            )

        elif "RAG retrieval failed" in content:

            progress.write(
                "Document retrieval failed."
            )

        return

    progress.write("**Retrieved document sources:**")

    displayed_sources = set()

    for source, page in matches:

        source_reference = (source, page)

        if source_reference in displayed_sources:
            continue

        displayed_sources.add(source_reference)

        progress.write(
            f"- **{source}** — Page {page}"
        )