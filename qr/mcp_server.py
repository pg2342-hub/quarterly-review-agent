"""The stand-in tools as a stdio MCP server (JSON-RPC 2.0, one message per line).

    python -m qr.mcp_server                # acts as the lead advisor
    QR_USER=u-assoc python -m qr.mcp_server

Add it to any MCP client as a stdio server. It answers initialize, tools/list and tools/call.
"""

import json
import os
import sys

from qr import tools

PROTOCOL = "2025-06-18"


def handle(msg, user):
    mid, method = msg.get("id"), msg.get("method")
    if method == "initialize":
        result = {
            "protocolVersion": PROTOCOL,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "quarterly-review-standin", "version": "0.1.0"},
        }
    elif method == "tools/list":
        result = {
            "tools": [
                {"name": t["name"], "description": t["description"], "inputSchema": t["input_schema"]}
                for t in tools.TOOLS
            ]
        }
    elif method == "tools/call":
        p = msg.get("params") or {}
        out = tools.run(user, p.get("name"), p.get("arguments") or {})
        result = {"content": [{"type": "text", "text": tools.dumps(out)}], "isError": "errors" in out}
    elif method == "ping":
        result = {}
    elif mid is None:
        return None  # a notification
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Unknown method {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main():
    user = os.environ.get("QR_USER", "u-lead")
    for line in sys.stdin:
        if not line.strip():
            continue
        reply = handle(json.loads(line), user)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
