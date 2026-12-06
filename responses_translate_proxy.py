#!/usr/bin/env python3
"""
Chat Completions <-> Responses API protocol translation proxy.

WorkBuddy (openai-chat-completions) -> this proxy (127.0.0.1:8315)
  -> ghc-proxy (127.0.0.1:8314), either natively via /v1/chat/completions
     or translated via /v1/responses, depending on what the requested
     model supports.

ghc-proxy models fall into two mutually exclusive groups: some only
accept /v1/chat/completions (e.g. gpt-4o, claude-*, kimi-k3), others
only accept /v1/responses (e.g. gpt-6.1-terra, grok-4.x, mai-code-2).
This proxy auto-detects which group a model belongs to (cheap, free
probe request - ghc-proxy rejects the wrong protocol instantly with
HTTP 400 "unsupported_api_for_model", no inference/token cost), caches
the result per model name for the lifetime of the process, and from
then on routes that model straight to the right protocol - translating
Responses <-> Chat Completions only when actually needed.

WorkBuddy only ever needs to talk to this single proxy with
api=openai-chat-completions, regardless of which protocol the
underlying model actually speaks.
"""
import json
import uuid
import time
import threading
import http.server
import urllib.request
import urllib.error

GHC_PROXY = "http://127.0.0.1:8314"
PORT = 8315

# Per-model protocol cache: {model_name: "chat_completions" | "responses"}
# Populated lazily on first request per model, so WorkBuddy can point every
# model at this single proxy without needing to know which native protocol
# ghc-proxy requires for it.
_PROTOCOL_CACHE = {}
_PROTOCOL_CACHE_LOCK = threading.Lock()


def new_id(prefix="chatcmpl"):
    return f"{prefix}-{uuid.uuid4().hex}"


class ProtocolMismatchError(Exception):
    """Raised when ghc-proxy rejects a request because the cached/assumed
    protocol turned out to be wrong for this model (e.g. ghc-proxy changed
    which endpoint a model supports). Carries the raw error body so the
    caller can still surface it if self-healing also fails."""

    def __init__(self, err_body):
        self.err_body = err_body
        super().__init__("protocol mismatch")


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Keep upstream redirects visible to the client instead of following them."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def handle(self):
        """Treat clients closing an idle keep-alive socket as a normal disconnect.

        BaseHTTPRequestHandler reads the next request line after completing a
        response when HTTP/1.1 keep-alive is active. Browsers and clients may
        close that socket first; on Windows, recv_into can then raise
        ConnectionResetError and socketserver would otherwise print a traceback.
        """
        try:
            super().handle()
        except (ConnectionError, TimeoutError):
            self.close_connection = True

    def __getattr__(self, name):
        # BaseHTTPRequestHandler normally returns 501 for unrecognized verbs.
        # Forward them too, so future ghc-proxy endpoints are not blocked here.
        if name.startswith("do_"):
            method = name[3:]
            return lambda: self._proxy_body_method(method)
        raise AttributeError(name)

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length) if content_length else b""

        request_path = self.path.partition("?")[0]
        if request_path not in ("/v1/chat/completions", "/chat/completions"):
            self._proxy_to_ghc_proxy("POST", body=body)
            return

        try:
            req_data = json.loads(body) if body else {}
        except json.JSONDecodeError:
            self._send_json_error(400, "invalid_request_error", "Invalid JSON body")
            return

        model = req_data.get("model", "")
        stream = bool(req_data.get("stream", False))
        auth_header = self.headers.get("Authorization", "")

        with _PROTOCOL_CACHE_LOCK:
            cached_protocol = _PROTOCOL_CACHE.get(model)

        # Decide which protocol to try first. If we have no cached guess yet,
        # default to probing chat_completions first (cheap, instant rejection
        # for unsupported models).
        protocol = cached_protocol or "chat_completions"

        try:
            self._dispatch(protocol, body, req_data, auth_header, stream)
        except ProtocolMismatchError as e:
            # Self-heal: the protocol we tried (whether cached or the default
            # guess) was wrong for this model - maybe ghc-proxy changed what
            # it supports, or our first guess was simply wrong. Flip to the
            # other protocol, retry once, and only update the cache once the
            # retry actually succeeds.
            other = "responses" if protocol == "chat_completions" else "chat_completions"
            try:
                self._dispatch(other, body, req_data, auth_header, stream)
            except ProtocolMismatchError as e2:
                # Both protocols rejected it - not a mismatch issue, surface
                # the most recent upstream error as-is and drop any stale cache.
                with _PROTOCOL_CACHE_LOCK:
                    _PROTOCOL_CACHE.pop(model, None)
                self._send_upstream_error(400, e2.err_body)
                return
            with _PROTOCOL_CACHE_LOCK:
                _PROTOCOL_CACHE[model] = other

    def _dispatch(self, protocol, body, req_data, auth_header, stream):
        """Run one protocol attempt. Raises ProtocolMismatchError if ghc-proxy
        rejects the request specifically because this model doesn't support
        that protocol (so the caller can retry with the other one)."""
        if protocol == "chat_completions":
            resp_or_err = self._try_native_chat_completions(body, auth_header)
        else:
            resp_or_err = self._try_responses(req_data, auth_header)

        kind, payload = resp_or_err
        if kind == "mismatch":
            raise ProtocolMismatchError(payload)
        if kind == "error":
            status, err_body = payload
            self._send_upstream_error(status, err_body)
            return
        if kind == "network_error":
            self._send_json_error(502, "upstream_error", f"Failed to reach ghc-proxy: {payload}")
            return

        # kind == "ok"
        resp = payload
        with _PROTOCOL_CACHE_LOCK:
            _PROTOCOL_CACHE[req_data.get("model", "")] = protocol
        if protocol == "chat_completions":
            self._relay_native_response(resp, stream)
        else:
            model = req_data.get("model", "")
            if stream:
                self._stream_response(resp, model)
            else:
                self._translate_non_stream_response(resp.read(), model)

    def _try_native_chat_completions(self, body, auth_header):
        """Attempt the native /v1/chat/completions call. Returns a tuple
        ("ok", resp) | ("mismatch", err_body) | ("error", (status, err_body))
        | ("network_error", exc)."""
        fwd_req = urllib.request.Request(
            f"{GHC_PROXY}/v1/chat/completions",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": auth_header,
            },
            method="POST",
        )
        try:
            resp = urllib.request.urlopen(fwd_req, timeout=120)
        except urllib.error.HTTPError as e:
            err_body = e.read()
            if self._error_code(err_body) == "unsupported_api_for_model":
                return ("mismatch", err_body)
            return ("error", (e.code, err_body))
        except Exception as e:
            return ("network_error", e)
        return ("ok", resp)

    def _try_responses(self, req_data, auth_header):
        """Attempt the translated /v1/responses call. Returns a tuple in the
        same shape as _try_native_chat_completions."""
        try:
            responses_req, model, stream = self._translate_request(req_data)
        except Exception as e:
            return ("error", (400, json.dumps({
                "error": {"message": f"Failed to translate request: {e}", "type": "invalid_request_error"}
            }).encode("utf-8")))

        return self._post_responses(responses_req, auth_header, retried_params=set())

    def _post_responses(self, responses_req, auth_header, retried_params):
        """POST to /v1/responses, with one automatic retry per unsupported
        parameter. Some models (e.g. reasoning models like gpt-6.1-terra)
        reject parameters like 'temperature'/'top_p' that are meaningful for
        other models but meaningless for them, with
        "Unsupported parameter: '<name>' is not supported with this model."
        Rather than surfacing that as a hard failure for a client that just
        forwarded its usual sampling params, strip the offending parameter
        and retry once per parameter (bounded by retried_params to avoid
        infinite loops)."""
        forward_body = json.dumps(responses_req).encode("utf-8")
        fwd_req = urllib.request.Request(
            f"{GHC_PROXY}/v1/responses",
            data=forward_body,
            headers={
                "Content-Type": "application/json",
                "Authorization": auth_header,
            },
            method="POST",
        )
        try:
            resp = urllib.request.urlopen(fwd_req, timeout=120)
        except urllib.error.HTTPError as e:
            err_body = e.read()
            code = self._error_code(err_body)
            if code in ("unsupported_model", "unsupported_api_for_model"):
                return ("mismatch", err_body)
            unsupported_param = self._unsupported_param(err_body)
            if unsupported_param and unsupported_param in responses_req and unsupported_param not in retried_params:
                retried_params = retried_params | {unsupported_param}
                responses_req = dict(responses_req)
                responses_req.pop(unsupported_param)
                return self._post_responses(responses_req, auth_header, retried_params)
            return ("error", (e.code, err_body))
        except Exception as e:
            return ("network_error", e)
        return ("ok", resp)

    def _unsupported_param(self, err_body):
        try:
            parsed = json.loads(err_body)
        except json.JSONDecodeError:
            return None
        err = parsed.get("error", {}) if isinstance(parsed, dict) else {}
        message = err.get("message", "")
        marker = "Unsupported parameter: '"
        if message.startswith(marker):
            return message[len(marker):].split("'", 1)[0]
        return None

    def _error_code(self, err_body):
        try:
            parsed = json.loads(err_body)
        except json.JSONDecodeError:
            return None
        err = parsed.get("error", {}) if isinstance(parsed, dict) else {}
        return err.get("code")

    def _relay_native_response(self, resp, stream):
        """Response is already in Chat Completions format: relay bytes as-is."""
        if stream:
            # SSE streaming responses have no known Content-Length and are not
            # chunked-encoded here, so under HTTP/1.1 keep-alive the client has
            # no way to tell when the body ends - it just blocks until its own
            # read timeout fires, even though [DONE] was already sent. Closing
            # the connection after the stream is the actual end-of-body signal.
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                while True:
                    chunk = resp.read(4096)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                resp.close()
        else:
            body = resp.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def _translate_request(self, req_data):
        req_data = dict(req_data)  # avoid mutating caller's dict unexpectedly
        messages = req_data.pop("messages", [])
        stream = bool(req_data.pop("stream", False))
        model = req_data.pop("model", "gpt-6.1-terra")

        input_items = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            if role == "tool":
                # Chat Completions represents a tool result as a message with
                # role="tool" + tool_call_id. The Responses API has no "tool"
                # role at all - tool results must be a separate item of type
                # "function_call_output" keyed by call_id.
                call_id = msg.get("tool_call_id", "")
                output = content if isinstance(content, str) else json.dumps(content)
                input_items.append({
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": output,
                })
                continue

            if role == "assistant" and msg.get("tool_calls"):
                # Represent any text content first, then one function_call
                # item per tool call, matching Responses API's output shape.
                # content is often null/None here since the assistant turn
                # was pure tool-calling with no accompanying text.
                if content:
                    input_items.append({"role": "assistant", "content": self._translate_content(content, role="assistant")})
                for tc in msg["tool_calls"]:
                    fn = tc.get("function", {})
                    input_items.append({
                        "type": "function_call",
                        "call_id": tc.get("id", ""),
                        "name": fn.get("name", ""),
                        "arguments": fn.get("arguments", "{}"),
                    })
                continue

            input_items.append({"role": role, "content": self._translate_content(content, role=role)})

        max_tokens = req_data.pop("max_tokens", None)
        max_completion_tokens = req_data.pop("max_completion_tokens", None)
        max_output_tokens = max_tokens if max_tokens is not None else max_completion_tokens

        responses_req = {
            "model": model,
            "input": input_items,
            "stream": stream,
        }
        if max_output_tokens is not None:
            responses_req["max_output_tokens"] = max_output_tokens

        # Drop fields that have no meaning / different meaning in Responses API,
        # pass through everything else (temperature, top_p, etc.)
        for k in ("n", "frequency_penalty", "presence_penalty", "logit_bias", "user"):
            req_data.pop(k, None)
        tools = req_data.pop("tools", None)
        tool_choice = req_data.pop("tool_choice", None)
        for k, v in req_data.items():
            responses_req[k] = v
        if tools is not None:
            responses_req["tools"] = self._translate_tools(tools)
        if tool_choice is not None:
            responses_req["tool_choice"] = self._translate_tool_choice(tool_choice)

        return responses_req, model, stream

    def _translate_tool_choice(self, tool_choice):
        """Translate Chat Completions tool_choice into Responses API shape.

        "auto" / "none" / "required" are the same string in both APIs and
        pass through unchanged. A named-function choice is nested in Chat
        Completions:
            {"type": "function", "function": {"name": "get_weather"}}
        but must be flattened for Responses API:
            {"type": "function", "name": "get_weather"}
        Passing the nested shape through causes ghc-proxy to reject it with
        "Missing required parameter: 'tool_choice.name'."
        """
        if isinstance(tool_choice, str):
            return tool_choice
        if isinstance(tool_choice, dict) and tool_choice.get("type") == "function" and "function" in tool_choice:
            return {"type": "function", "name": tool_choice["function"].get("name", "")}
        return tool_choice

    def _translate_tools(self, tools):
        """Translate Chat Completions tool defs into Responses API shape.

        Chat Completions nests the function spec:
            {"type": "function", "function": {"name", "description", "parameters"}}
        Responses API expects it flattened at the top level:
            {"type": "function", "name", "description", "parameters"}
        Passing the nested Chat Completions shape straight through makes
        ghc-proxy reject it with "Missing required parameter: 'tools[0].name'"
        because it looks for "name" at the top level, not inside "function".
        """
        translated = []
        for tool in tools:
            if not isinstance(tool, dict):
                continue
            if tool.get("type") == "function" and "function" in tool:
                fn = tool["function"]
                flat = {"type": "function", "name": fn.get("name", "")}
                if "description" in fn:
                    flat["description"] = fn["description"]
                if "parameters" in fn:
                    flat["parameters"] = fn["parameters"]
                if "strict" in fn:
                    flat["strict"] = fn["strict"]
                translated.append(flat)
            else:
                # Already flattened (or a non-function tool type) - pass through.
                translated.append(tool)
        return translated

    def _translate_content(self, content, role="user"):
        """Translate Chat Completions message content into Responses API content.

        - plain string -> returned as-is (Responses API accepts string content)
        - multimodal list -> translate text + image_url parts into Responses
          content parts, instead of silently dropping images.

        Responses API uses different text-part types depending on which side
        of the conversation it belongs to: "input_text" for user/system/
        developer turns, but "output_text" for assistant turns (prior model
        output is represented as "output", not "input"). Using input_text
        for an assistant message is rejected with
        "Invalid value: 'input_text'. Supported values are: 'output_text'
        and 'refusal'." - so the text part type must track the role.
        """
        text_type = "output_text" if role == "assistant" else "input_text"

        if isinstance(content, str):
            return content
        if not isinstance(content, list):
            return content

        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append({"type": text_type, "text": part})
                continue
            if not isinstance(part, dict):
                continue
            ptype = part.get("type")
            if ptype == "text":
                parts.append({"type": text_type, "text": part.get("text", "")})
            elif ptype == "image_url":
                image_url = part.get("image_url", {})
                url = image_url.get("url") if isinstance(image_url, dict) else image_url
                if url:
                    parts.append({"type": "input_image", "image_url": url})
            elif ptype in ("input_text", "output_text"):
                # already a Responses-format text part; normalize to the
                # type expected for this role rather than trusting the
                # caller's choice.
                parts.append({"type": text_type, "text": part.get("text", "")})
            elif ptype == "input_image":
                # already in Responses format
                parts.append(part)
        return parts if parts else ""

    def _send_json_error(self, status, err_type, message):
        payload = {"error": {"message": message, "type": err_type}}
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_upstream_error(self, status, raw_body):
        message = raw_body.decode("utf-8", errors="replace")
        try:
            parsed = json.loads(message)
            if isinstance(parsed, dict) and "error" in parsed:
                body = json.dumps(parsed).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
        except json.JSONDecodeError:
            pass
        self._send_json_error(status, "upstream_error", message)

    def _stream_response(self, resp, model):
        # Same reasoning as _relay_native_response: no Content-Length on an
        # SSE stream means the client can't detect end-of-body under
        # keep-alive, so force a connection close once we're done writing.
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()

        chat_id = new_id()
        created = int(time.time())
        sent_role = False
        buf = b""

        try:
            while True:
                chunk = resp.read(4096)
                if not chunk:
                    break
                buf += chunk
                while b"\n\n" in buf:
                    raw_event, buf = buf.split(b"\n\n", 1)
                    for line in raw_event.decode("utf-8", errors="replace").split("\n"):
                        if not line.startswith("data: "):
                            continue
                        payload = line[6:]
                        if payload.strip() == "[DONE]":
                            continue
                        try:
                            event_data = json.loads(payload)
                        except json.JSONDecodeError:
                            continue

                        event_type = event_data.get("type", "")

                        if event_type == "response.output_text.delta":
                            delta = event_data.get("delta", "")
                            if not delta:
                                continue
                            delta_obj = {"content": delta}
                            if not sent_role:
                                delta_obj["role"] = "assistant"
                                sent_role = True
                            out = {
                                "id": chat_id,
                                "object": "chat.completion.chunk",
                                "created": created,
                                "model": model,
                                "choices": [{
                                    "index": 0,
                                    "delta": delta_obj,
                                    "finish_reason": None,
                                }],
                            }
                            self.wfile.write(f"data: {json.dumps(out)}\n\n".encode())
                            self.wfile.flush()

                        elif event_type == "response.output_item.done":
                            item = event_data.get("item", {})
                            if item.get("type") == "function_call":
                                tool_call = {
                                    "index": 0,
                                    "id": item.get("call_id") or item.get("id", new_id("call")),
                                    "type": "function",
                                    "function": {
                                        "name": item.get("name", ""),
                                        "arguments": item.get("arguments", "{}"),
                                    },
                                }
                                out = {
                                    "id": chat_id,
                                    "object": "chat.completion.chunk",
                                    "created": created,
                                    "model": model,
                                    "choices": [{
                                        "index": 0,
                                        "delta": {"tool_calls": [tool_call]},
                                        "finish_reason": None,
                                    }],
                                }
                                self.wfile.write(f"data: {json.dumps(out)}\n\n".encode())
                                self.wfile.flush()

                        elif event_type == "response.completed":
                            response_obj = event_data.get("response", {})
                            finish_reason = "stop"
                            for item in response_obj.get("output", []):
                                if item.get("type") == "function_call":
                                    finish_reason = "tool_calls"
                                    break
                            final = {
                                "id": chat_id,
                                "object": "chat.completion.chunk",
                                "created": created,
                                "model": model,
                                "choices": [{
                                    "index": 0,
                                    "delta": {},
                                    "finish_reason": finish_reason,
                                }],
                            }
                            self.wfile.write(f"data: {json.dumps(final)}\n\n".encode())
                            self.wfile.write(b"data: [DONE]\n\n")
                            self.wfile.flush()

                        elif event_type == "response.failed" or event_type == "error":
                            err = event_data.get("response", event_data).get("error", {"message": "upstream error"})
                            out = {
                                "id": chat_id,
                                "object": "chat.completion.chunk",
                                "created": created,
                                "model": model,
                                "choices": [{
                                    "index": 0,
                                    "delta": {"content": f"\n[proxy error: {err}]"},
                                    "finish_reason": "stop",
                                }],
                            }
                            self.wfile.write(f"data: {json.dumps(out)}\n\n".encode())
                            self.wfile.write(b"data: [DONE]\n\n")
                            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            resp.close()

    def _translate_non_stream_response(self, resp_body, model):
        try:
            resp_json = json.loads(resp_body)
        except json.JSONDecodeError:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp_body)))
            self.end_headers()
            self.wfile.write(resp_body)
            return

        text_content = ""
        tool_calls = []
        for item in resp_json.get("output", []):
            if item.get("type") == "message":
                for part in item.get("content", []):
                    if part.get("type") == "output_text":
                        text_content += part.get("text", "")
            elif item.get("type") == "function_call":
                tool_calls.append({
                    "id": item.get("call_id") or item.get("id", new_id("call")),
                    "type": "function",
                    "function": {
                        "name": item.get("name", ""),
                        "arguments": item.get("arguments", "{}"),
                    },
                })

        usage = resp_json.get("usage", {}) or {}
        chat_usage = {
            "prompt_tokens": usage.get("input_tokens", 0),
            "completion_tokens": usage.get("output_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0),
        }

        chat_resp = {
            "id": new_id(),
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": text_content,
                },
                "finish_reason": "stop" if not tool_calls else "tool_calls",
            }],
            "usage": chat_usage,
        }

        if tool_calls:
            chat_resp["choices"][0]["message"]["tool_calls"] = tool_calls
            chat_resp["choices"][0]["message"]["content"] = text_content or None

        body = json.dumps(chat_resp).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/healthz":
            # Keep an explicit local liveness endpoint. /health belongs to
            # ghc-proxy and is consumed by its dashboard to populate status.
            body = b'{"status":"ok","upstream":"' + GHC_PROXY.encode() + b'"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path in ("/protocol-cache", "/debug/protocol-cache"):
            with _PROTOCOL_CACHE_LOCK:
                snapshot = dict(_PROTOCOL_CACHE)
            body = json.dumps(snapshot).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            # All non-local endpoints (including /, /dashboard, /requests,
            # /metrics/dashboard, /v1/models, and unknown future routes) are
            # passed through without path or query rewriting.
            self._proxy_body_method("GET")

    def do_HEAD(self):
        self._proxy_to_ghc_proxy("HEAD")

    def do_PUT(self):
        self._proxy_body_method("PUT")

    def do_PATCH(self):
        self._proxy_body_method("PATCH")

    def do_DELETE(self):
        self._proxy_body_method("DELETE")

    def do_TRACE(self):
        self._proxy_body_method("TRACE")

    def do_OPTIONS(self):
        self._proxy_body_method("OPTIONS")

    def _proxy_body_method(self, method):
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length) if content_length else b""
        self._proxy_to_ghc_proxy(method, body=body)

    def _proxy_to_ghc_proxy(self, method, body=None):
        """Forward a non-translated HTTP request to ghc-proxy unchanged.

        The original request target (including its query string), method,
        body, authorization and end-to-end headers are preserved. Hop-by-hop
        headers are removed because this proxy terminates one HTTP connection
        and creates another.
        """
        connection_tokens = {
            token.strip().lower()
            for token in self.headers.get("Connection", "").split(",")
            if token.strip()
        }
        hop_by_hop = {
            "connection", "keep-alive", "proxy-authenticate",
            "proxy-authorization", "te", "trailer", "transfer-encoding", "upgrade",
        }
        request_headers = {}
        for key, value in self.headers.items():
            lower_key = key.lower()
            if lower_key in hop_by_hop or lower_key in connection_tokens or lower_key in ("host", "content-length"):
                continue
            request_headers[key] = value

        url = f"{GHC_PROXY}{self.path}"
        request = urllib.request.Request(url, data=body, headers=request_headers, method=method)
        if body is not None:
            request.add_header("Content-Length", str(len(body)))

        try:
            opener = urllib.request.build_opener(_NoRedirectHandler())
            upstream = opener.open(request, timeout=120)
        except urllib.error.HTTPError as e:
            # HTTP errors (including redirects) are valid upstream responses;
            # relay their status and body instead of converting them to 502.
            upstream = e
        except Exception as e:
            self._send_json_error(502, "upstream_error", f"Failed to reach ghc-proxy: {e}")
            return

        try:
            status = getattr(upstream, "code", None) or upstream.getcode()
            content_length = upstream.headers.get("Content-Length")
            upstream_connection_tokens = {
                token.strip().lower()
                for token in upstream.headers.get("Connection", "").split(",")
                if token.strip()
            }
            no_body = method == "HEAD" or status in (204, 304)
            self.send_response(status)
            for key, value in upstream.headers.items():
                lower_key = key.lower()
                if lower_key in hop_by_hop or lower_key in upstream_connection_tokens or lower_key == "content-length":
                    continue
                self.send_header(key, value)
            if content_length is not None:
                self.send_header("Content-Length", content_length)
            elif not no_body:
                # urllib decodes upstream chunked framing. Close-delimit this
                # response so streaming endpoints still work without buffering.
                self.close_connection = True
                self.send_header("Connection", "close")
            self.end_headers()
            if not no_body:
                while True:
                    chunk = upstream.read(64 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            upstream.close()

    def log_message(self, format, *args):
        pass  # suppress default stderr logging; keep stdout banner only


class ThreadingHTTPServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"[responses_translate_proxy] listening on http://127.0.0.1:{PORT}")
    print(f"[responses_translate_proxy]   WorkBuddy -> http://127.0.0.1:{PORT}/v1/chat/completions")
    print(f"[responses_translate_proxy]   -> ghc-proxy -> {GHC_PROXY}/v1/responses")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[responses_translate_proxy] shutting down")
        server.shutdown()
