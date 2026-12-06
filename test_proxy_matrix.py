#!/usr/bin/env python3
"""Systematic test matrix for responses_translate_proxy.py.

Exercises request/response shapes that WorkBuddy (or any Chat-Completions
style client) may send, against a model that only speaks the Responses API
(gpt-6.1-terra) and one that only speaks Chat Completions natively (gpt-4o),
through the translation proxy at 127.0.0.1:8315.
"""
import json
import urllib.request
import urllib.error

PROXY = "http://127.0.0.1:8315/v1/chat/completions"
API_KEY = "ghcp-proxy-key"
RESPONSES_MODEL = "gpt-6.1-terra"   # only supports /v1/responses
NATIVE_MODEL = "gpt-4o"             # only supports /v1/chat/completions

results = []


def call(payload, label, stream=False, timeout=30):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        PROXY,
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"},
        method="POST",
    )
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        if stream:
            raw = resp.read().decode("utf-8", errors="replace")
            return True, raw
        raw = resp.read()
        return True, json.loads(raw)
    except urllib.error.HTTPError as e:
        err_raw = e.read().decode("utf-8", errors="replace")
        return False, err_raw
    except Exception as e:
        return False, str(e)


def record(label, ok, detail=""):
    status = "PASS" if ok else "FAIL"
    results.append((label, status, detail))
    print(f"[{status}] {label}" + (f" -- {detail}" if detail and not ok else ""))


# ---------------------------------------------------------------------------
# 1. Basic non-stream, both model families
# ---------------------------------------------------------------------------
ok, resp = call({"model": RESPONSES_MODEL, "messages": [{"role": "user", "content": "Reply with exactly: PONG"}], "stream": False}, "basic")
record("1a. responses-only model, basic non-stream", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:300])

ok, resp = call({"model": NATIVE_MODEL, "messages": [{"role": "user", "content": "Reply with exactly: PONG"}], "stream": False}, "basic")
record("1b. chat-completions-only model, basic non-stream", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:300])

# ---------------------------------------------------------------------------
# 2. system / developer role messages
# ---------------------------------------------------------------------------
ok, resp = call({
    "model": RESPONSES_MODEL,
    "messages": [
        {"role": "system", "content": "You always answer in exactly one word."},
        {"role": "user", "content": "What is the capital of France?"},
    ],
    "stream": False,
}, "system role")
record("2a. system role message", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:300])

ok, resp = call({
    "model": RESPONSES_MODEL,
    "messages": [
        {"role": "developer", "content": "You always answer in exactly one word."},
        {"role": "user", "content": "What is the capital of Japan?"},
    ],
    "stream": False,
}, "developer role")
record("2b. developer role message", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:300])

# ---------------------------------------------------------------------------
# 3. Tool calling: single tool, non-stream (regression)
# ---------------------------------------------------------------------------
weather_tool = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get current weather for a city",
        "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
    },
}
ok, resp = call({
    "model": RESPONSES_MODEL,
    "messages": [{"role": "user", "content": "What is the weather in Shenzhen? Use the tool."}],
    "tools": [weather_tool],
    "tool_choice": "auto",
    "stream": False,
}, "single tool call")
has_tool_call = ok and isinstance(resp, dict) and resp.get("choices", [{}])[0].get("message", {}).get("tool_calls")
record("3a. single tool call, non-stream", bool(has_tool_call), str(resp)[:400])

# ---------------------------------------------------------------------------
# 4. Tool calling: multiple tools offered, parallel calls requested
# ---------------------------------------------------------------------------
time_tool = {
    "type": "function",
    "function": {
        "name": "get_time",
        "description": "Get current time for a city",
        "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
    },
}
ok, resp = call({
    "model": RESPONSES_MODEL,
    "messages": [{"role": "user", "content": "I need both the weather AND the time in Shenzhen right now. Call both tools."}],
    "tools": [weather_tool, time_tool],
    "tool_choice": "auto",
    "stream": False,
}, "parallel tools")
tc = resp.get("choices", [{}])[0].get("message", {}).get("tool_calls") if (ok and isinstance(resp, dict)) else None
record("4a. multiple tools offered (parallel or single ok)", bool(tc), f"tool_calls={tc}" if not tc else f"count={len(tc)}")

# ---------------------------------------------------------------------------
# 5. Full tool round-trip: call -> tool result -> final answer (regression)
# ---------------------------------------------------------------------------
ok, resp = call({
    "model": RESPONSES_MODEL,
    "messages": [
        {"role": "user", "content": "What is the weather in Shenzhen?"},
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "call_abc123", "type": "function", "function": {"name": "get_weather", "arguments": '{"city":"Shenzhen"}'}}
        ]},
        {"role": "tool", "tool_call_id": "call_abc123", "content": '{"temp":22,"condition":"sunny"}'},
    ],
    "stream": False,
}, "tool roundtrip")
record("5a. tool call + tool result -> final answer", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:400])

# ---------------------------------------------------------------------------
# 6. assistant history with structured content (output_text) (regression)
# ---------------------------------------------------------------------------
ok, resp = call({
    "model": RESPONSES_MODEL,
    "messages": [
        {"role": "user", "content": "What is 2+2?"},
        {"role": "assistant", "content": [{"type": "text", "text": "2+2 is 4."}]},
        {"role": "user", "content": "And 3+3?"},
    ],
    "stream": False,
}, "assistant structured content")
record("6a. assistant history with array content", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:300])

# ---------------------------------------------------------------------------
# 7. Streaming: plain text
# ---------------------------------------------------------------------------
ok, raw = call({"model": RESPONSES_MODEL, "messages": [{"role": "user", "content": "Count 1 to 3"}], "stream": True}, "stream text", stream=True)
has_done = ok and "[DONE]" in raw and "chat.completion.chunk" in raw
record("7a. streaming plain text", has_done, raw[:300] if not has_done else "")

# ---------------------------------------------------------------------------
# 8. Streaming: tool call
# ---------------------------------------------------------------------------
ok, raw = call({
    "model": RESPONSES_MODEL,
    "messages": [{"role": "user", "content": "What is the weather in Beijing? Use the tool."}],
    "tools": [weather_tool],
    "tool_choice": "auto",
    "stream": True,
}, "stream tool call", stream=True)
has_tool_chunk = ok and '"tool_calls"' in raw and "[DONE]" in raw
record("8a. streaming tool call", has_tool_chunk, raw[:500] if not has_tool_chunk else "")

# ---------------------------------------------------------------------------
# 9. Multimodal: image_url in user message
# ---------------------------------------------------------------------------
TINY_PNG_DATA_URI = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
ok, resp = call({
    "model": RESPONSES_MODEL,
    "messages": [{
        "role": "user",
        "content": [
            {"type": "text", "text": "What color is this 1x1 image? Answer in one word."},
            {"type": "image_url", "image_url": {"url": TINY_PNG_DATA_URI}},
        ],
    }],
    "stream": False,
}, "multimodal")
record("9a. multimodal image_url input", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:400])

# ---------------------------------------------------------------------------
# 10. tool_choice variants: "none", "required", named function
# ---------------------------------------------------------------------------
ok, resp = call({
    "model": RESPONSES_MODEL,
    "messages": [{"role": "user", "content": "What is the weather in Shenzhen?"}],
    "tools": [weather_tool],
    "tool_choice": "none",
    "stream": False,
}, "tool_choice none")
record("10a. tool_choice='none'", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:300])

ok, resp = call({
    "model": RESPONSES_MODEL,
    "messages": [{"role": "user", "content": "What is the weather in Shenzhen?"}],
    "tools": [weather_tool],
    "tool_choice": {"type": "function", "function": {"name": "get_weather"}},
    "stream": False,
}, "tool_choice named")
record("10b. tool_choice=named function (Chat Completions shape)", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:400])

# ---------------------------------------------------------------------------
# 11. max_tokens / max_completion_tokens
# ---------------------------------------------------------------------------
ok, resp = call({"model": RESPONSES_MODEL, "messages": [{"role": "user", "content": "Tell me a long story about dragons."}], "max_tokens": 16, "stream": False}, "max_tokens")
record("11a. max_tokens respected", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:300])

ok, resp = call({"model": RESPONSES_MODEL, "messages": [{"role": "user", "content": "Tell me a long story about dragons."}], "max_completion_tokens": 16, "stream": False}, "max_completion_tokens")
record("11b. max_completion_tokens respected", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:300])

# ---------------------------------------------------------------------------
# 12. temperature / top_p passthrough
# ---------------------------------------------------------------------------
ok, resp = call({"model": RESPONSES_MODEL, "messages": [{"role": "user", "content": "Say hi"}], "temperature": 0.3, "top_p": 0.9, "stream": False}, "temp/top_p")
record("12a. temperature + top_p passthrough", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:300])

# ---------------------------------------------------------------------------
# 13. empty / null content edge cases
# ---------------------------------------------------------------------------
ok, resp = call({"model": RESPONSES_MODEL, "messages": [{"role": "user", "content": ""}], "stream": False}, "empty content")
record("13a. empty string content", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:300])

# ---------------------------------------------------------------------------
# 14. long multi-turn history (5+ turns) mixing roles
# ---------------------------------------------------------------------------
long_history = [
    {"role": "system", "content": "Be concise."},
    {"role": "user", "content": "Let's play a counting game. Say 1."},
    {"role": "assistant", "content": "1"},
    {"role": "user", "content": "2"},
    {"role": "assistant", "content": "2"},
    {"role": "user", "content": "Now continue to 3."},
]
ok, resp = call({"model": RESPONSES_MODEL, "messages": long_history, "stream": False}, "long history")
record("14a. long multi-turn history", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:300])

# ---------------------------------------------------------------------------
# 15. native (chat-completions-only) model streaming + tools, ensure pure passthrough still works
# ---------------------------------------------------------------------------
ok, raw = call({"model": NATIVE_MODEL, "messages": [{"role": "user", "content": "Count 1 to 3"}], "stream": True}, "native stream", stream=True)
has_done = ok and "[DONE]" in raw
record("15a. native model streaming passthrough", has_done, raw[:300] if not has_done else "")

ok, resp = call({
    "model": NATIVE_MODEL,
    "messages": [{"role": "user", "content": "What is the weather in Shenzhen? Use the tool."}],
    "tools": [weather_tool],
    "tool_choice": "auto",
    "stream": False,
}, "native tool call")
has_tool_call = ok and isinstance(resp, dict) and resp.get("choices", [{}])[0].get("message", {}).get("tool_calls")
record("15b. native model tool call passthrough", bool(has_tool_call), str(resp)[:400])

# ---------------------------------------------------------------------------
# 16. response_format / json mode
# ---------------------------------------------------------------------------
ok, resp = call({
    "model": RESPONSES_MODEL,
    "messages": [{"role": "user", "content": 'Return JSON: {"ok": true}'}],
    "response_format": {"type": "json_object"},
    "stream": False,
}, "json mode")
record("16a. response_format json_object passthrough", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:400])

# ---------------------------------------------------------------------------
print("\n=== SUMMARY ===")
passed = sum(1 for _, s, _ in results if s == "PASS")
failed = sum(1 for _, s, _ in results if s == "FAIL")
print(f"{passed} passed, {failed} failed out of {len(results)}")
if failed:
    print("\nFailed cases:")
    for label, status, detail in results:
        if status == "FAIL":
            print(f"  - {label}: {detail}")
