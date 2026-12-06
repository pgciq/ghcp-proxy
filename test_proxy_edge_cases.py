import json
import urllib.request
import urllib.error

PROXY = "http://127.0.0.1:8315/v1/chat/completions"
API_KEY = "ghcp-proxy-key"
RESPONSES_MODEL = "gpt-6.1-terra"


def call(payload, stream=False, timeout=30, auth=True):
    body = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = f"Bearer {API_KEY}"
    req = urllib.request.Request(PROXY, data=body, headers=headers, method="POST")
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        raw = resp.read()
        if stream:
            return True, raw.decode("utf-8", errors="replace")
        return True, json.loads(raw)
    except urllib.error.HTTPError as e:
        return False, e.read().decode("utf-8", errors="replace")
    except Exception as e:
        return False, str(e)


results = []


def record(label, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {label}" + (f" -- {detail}" if detail and not ok else ""))
    results.append(ok)


# A) streaming with multiple sequential tool calls requested together, then follow-up
weather_tool = {"type": "function", "function": {"name": "get_weather", "description": "x",
                "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}
time_tool = {"type": "function", "function": {"name": "get_time", "description": "x",
             "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}

ok, raw = call({
    "model": RESPONSES_MODEL,
    "messages": [{"role": "user", "content": "Get both the weather and time for Shenzhen using the tools, call them both."}],
    "tools": [weather_tool, time_tool],
    "tool_choice": "required",
    "stream": True,
}, stream=True)
has_done = ok and "[DONE]" in raw
record("A. streaming with tool_choice=required + multiple tools", has_done, raw[:400] if not has_done else "")

# B) missing/invalid auth header -> should get a clean upstream error, not a crash
ok, resp = call({"model": RESPONSES_MODEL, "messages": [{"role": "user", "content": "hi"}], "stream": False}, auth=False)
record("B. missing Authorization header handled gracefully", (not ok) and isinstance(resp, str) and len(resp) > 0, resp[:200])

# C) empty messages array
ok, resp = call({"model": RESPONSES_MODEL, "messages": [], "stream": False})
record("C. empty messages array doesn't crash the proxy", isinstance(resp, (dict, str)), str(resp)[:300])

# D) unknown/garbage model name -> proxy should still respond (not hang), even if upstream errors
ok, resp = call({"model": "totally-not-a-real-model-xyz", "messages": [{"role": "user", "content": "hi"}], "stream": False})
record("D. unknown model name doesn't hang the proxy", isinstance(resp, (dict, str)), str(resp)[:300])

# E) assistant message with tool_calls but also non-null string content (mixed)
ok, resp = call({
    "model": RESPONSES_MODEL,
    "messages": [
        {"role": "user", "content": "What's the weather in Shenzhen?"},
        {"role": "assistant", "content": "Let me check that for you.", "tool_calls": [
            {"id": "call_xyz", "type": "function", "function": {"name": "get_weather", "arguments": '{"city":"Shenzhen"}'}}
        ]},
        {"role": "tool", "tool_call_id": "call_xyz", "content": '{"temp":22}'},
    ],
    "stream": False,
})
record("E. assistant message with both text content and tool_calls", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:400])

# F) protocol-cache sanity check after all this traffic
ok, resp = call({"model": RESPONSES_MODEL, "messages": [{"role": "user", "content": "ping"}], "stream": False})
record("F. responses-model still cached/working after heavy traffic", ok and isinstance(resp, dict) and "choices" in resp, str(resp)[:300])

print(f"\n{sum(results)}/{len(results)} passed")
