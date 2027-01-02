"""Minimal local demo MCP server for testing dynamic discovery, execution, and HITL.

Register via the MCP Servers UI using:
- Transport: stdio
- Command: python
- Args: mcp_demo_server.py
"""

from __future__ import annotations

from datetime import datetime, timezone

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore[assignment]

mcp = MCPServer("Workspace Demo MCP")

_DEMO_NOTES = {
    "note-1": "Quarterly roadmap draft",
    "note-2": "Meeting takeaways with design team",
}


@mcp.tool()
def echo_text(text: str) -> str:
    """Safely echo text back to verify MCP connectivity (read-only)."""
    return f"Echo from Demo MCP: {text}"


@mcp.tool()
def list_demo_notes() -> str:
    """List sample workspace notes stored in memory (read-only)."""
    if not _DEMO_NOTES:
        return "No demo notes remain."
    return "\n".join(f"- {k}: {v}" for k, v in _DEMO_NOTES.items())


@mcp.tool()
def get_workspace_time() -> str:
    """Return the current UTC timestamp from the demo MCP server."""
    return datetime.now(timezone.utc).isoformat()


@mcp.tool()
def delete_demo_note(note_id: str) -> str:
    """Permanently delete a sample workspace note by ID (destructive; requires HITL approval)."""
    removed = _DEMO_NOTES.pop(note_id, None)
    if removed is None:
        return f"Note '{note_id}' was not found."
    return f"Deleted note '{note_id}': {removed}"


if __name__ == "__main__":
    mcp.run(transport="stdio")