"""The optional REST provider door for a self-hosted MCP gateway, over the same FastMCP registry as /mcp.

Mounted only when IHO_GATEWAY_ISSUER is set. It never touches /mcp authentication: the gateway's actor
JWT is checked by iho.gateway_auth and put in the same auth context /mcp uses, so every tool resolves
the caller with iho.actor.current_actor() unchanged.

One answer fits both gateway kinds it was written for. A plain MCP gateway reads the MCP shapes
(Tool, CallToolResult with `content`); InHouseCloud's reads `access` per tool and `result` on execute.
"""
from __future__ import annotations

import base64
import json
import logging
import re
from functools import wraps

import jsonschema
from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import CallToolResult, TextContent
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from iho.errors import IhoError
from iho.gateway_auth import GatewayVerifier, LoginRefused

PREFIX = "/api/internal/mcp/v1"
# _meta key of a content block that is a note for the model, not part of the answer (iho.server.with_notice)
NOTICE_META_KEY = "iho/notice"
TOOL_NAME = re.compile(r"[A-Za-z0-9_-]{1,128}")
_CODED = re.compile(r"([a-z][a-z0-9_]{1,63}): (.+)", re.DOTALL)
logger = logging.getLogger("iho.audit")


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status,
                        headers={"Cache-Control": "no-store"})


def _caller_error(exc: BaseException) -> JSONResponse | None:
    """An error the caller can act on, as /mcp would report it; None for an unexpected failure.

    FastMCP wraps whatever a tool raises in a ToolError whose cause is the original exception. An IhoError
    keeps its status (400, 403 and 404; anything else is a 400), a ToolError raised by iho itself
    ("code: message") is a 400. Anything else is the provider's own failure.
    """
    innermost = exc
    while innermost.__cause__ is not None:
        if isinstance(innermost, IhoError):
            break
        innermost = innermost.__cause__
    if isinstance(innermost, IhoError):
        status = innermost.status if innermost.status in (400, 403, 404) else 400
        return _error(status, innermost.code, innermost.message)
    if isinstance(innermost, ToolError):
        coded = _CODED.fullmatch(str(innermost))
        return _error(400, coded[1], coded[2]) if coded else _error(400, "tool_error", str(innermost))
    return None


def _result_of(result: CallToolResult):
    """The answer as one JSON value: structured content, else the JSON object a dict tool printed, else text."""
    if result.structuredContent is not None:
        return result.structuredContent
    # a note for the model (iho.server.with_notice) is not part of the answer
    text = "\n".join(part.text for part in result.content
                     if isinstance(part, TextContent) and NOTICE_META_KEY not in (part.meta or {}))
    try:
        value = json.loads(text)
    except ValueError:
        value = None
    return value if isinstance(value, dict) else {"text": text}


def _access(tool) -> str:
    return "read" if tool.annotations is not None and tool.annotations.readOnlyHint else "write"


def routes(mcp: FastMCP, verifier: GatewayVerifier) -> list[Route]:
    def authenticated(fn):
        @wraps(fn)
        async def handle(request: Request) -> JSONResponse:
            context = None
            try:
                scheme, _, token = request.headers.get("authorization", "").partition(" ")
                if scheme.lower() != "bearer" or not token or any(c.isspace() for c in token):
                    return _error(401, "unauthorized", "A gateway bearer token is required.")
                access = await verifier.verify_token(token)
                if access is None:
                    return _error(401, "unauthorized", "The gateway bearer token is invalid or expired.")
                if access.only_tools is not None and fn.__name__ not in ("catalog", "execute"):
                    return _error(403, "tool_not_allowed", "This token reads the org chart only.")
                request.state.only_tools = access.only_tools
                context = auth_context_var.set(AuthenticatedUser(access))
                return await fn(request)
            except LoginRefused as exc:
                return _error(403, "person_refused", str(exc))
            except Exception as exc:
                answer = _caller_error(exc)
                if answer is not None:
                    return answer
                logger.exception("gateway door failed path=%s", request.url.path)
                return _error(500, "provider_unavailable", "The provider could not complete this request.")
            finally:
                if context is not None:
                    auth_context_var.reset(context)
        return handle

    @authenticated
    async def catalog(request: Request) -> JSONResponse:
        tools = []
        only = request.state.only_tools
        for tool in await mcp.list_tools():
            if only is not None and tool.name not in only:
                continue
            item = tool.model_dump(mode="json", by_alias=True, exclude_none=True)
            item["access"] = _access(tool)  # InHouseCloud: read or write; anything else counts as a write
            tools.append(item)
        return JSONResponse({"schema_version": "1", "tools": tools}, headers={"Cache-Control": "no-store"})

    @authenticated
    async def execute(request: Request) -> JSONResponse:
        name = request.path_params["tool"]
        if TOOL_NAME.fullmatch(name) is None:
            return _error(400, "invalid_tool_name", "The tool name is invalid.")
        if request.state.only_tools is not None and name not in request.state.only_tools:
            return _error(403, "tool_not_allowed", "This token reads the org chart only.")
        tool = next((tool for tool in await mcp.list_tools() if tool.name == name), None)
        if tool is None:
            return _error(404, "tool_not_found", "That tool does not exist.")
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            return _error(400, "invalid_arguments", "Expected a JSON object containing arguments.")
        if not isinstance(body, dict) or not isinstance(body.get("arguments"), dict):
            return _error(400, "invalid_arguments", "Expected a JSON object containing arguments.")
        # /mcp validates the advertised schema before invoking FastMCP as well.
        try:
            jsonschema.validate(body["arguments"], tool.inputSchema)
        except jsonschema.ValidationError as exc:
            return _error(400, "invalid_arguments", f"The tool arguments do not match its input schema: {exc.message}")
        result = await mcp.call_tool(name, body["arguments"])
        # Match the SDK's low-level CallToolResult normalization, keeping MCP Apps metadata.
        if not isinstance(result, CallToolResult):
            structured = None
            if isinstance(result, tuple) and len(result) == 2:
                content, structured = result
            elif isinstance(result, dict):
                structured = result
                content = [TextContent(type="text", text=json.dumps(result, indent=2))]
            else:
                content = result
            result = CallToolResult(content=list(content), structuredContent=structured, isError=False)
        out = result.model_dump(mode="json", by_alias=True, exclude_none=True)
        out.setdefault("structuredContent", None)
        out.setdefault("_meta", None)
        # InHouseCloud reads `result`: the structured answer, or the text when a tool has none. An error
        # result goes through as MCP only, so InHouseCloud reports it as an error, never as an answer.
        if not result.isError:
            out["result"] = _result_of(result)
        return JSONResponse(out, headers={"Cache-Control": "no-store"})

    @authenticated
    async def resources(_: Request) -> JSONResponse:
        return JSONResponse({"resources": [
            resource.model_dump(mode="json", by_alias=True, exclude_none=True)
            for resource in await mcp.list_resources()
        ]}, headers={"Cache-Control": "no-store"})

    @authenticated
    async def read(request: Request) -> JSONResponse:
        uri = request.query_params.get("uri", "")
        if uri not in {str(resource.uri) for resource in await mcp.list_resources()}:
            return _error(404, "resource_not_found", "That resource does not exist.")
        contents = []
        for part in await mcp.read_resource(uri):
            item = {"uri": uri, "mimeType": part.mime_type}
            if isinstance(part.content, bytes):
                item["blob"] = base64.b64encode(part.content).decode("ascii")
            else:
                item["text"] = part.content
            if part.meta is not None:
                item["_meta"] = part.meta
            contents.append(item)
        return JSONResponse({"contents": contents}, headers={"Cache-Control": "no-store"})

    return [Route(f"{PREFIX}/tools", catalog, methods=["GET"]),
            Route(f"{PREFIX}/tools/{{tool}}/execute", execute, methods=["POST"]),
            Route(f"{PREFIX}/resources", resources, methods=["GET"]),
            Route(f"{PREFIX}/resources/read", read, methods=["GET"])]
