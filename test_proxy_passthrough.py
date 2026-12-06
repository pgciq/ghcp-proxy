#!/usr/bin/env python3
"""Offline tests for non-model route forwarding in responses_translate_proxy."""
import http.server
import importlib.util
import json
import threading
import unittest

MODULE_PATH = __file__.replace("test_proxy_passthrough.py", "responses_translate_proxy.py")
spec = importlib.util.spec_from_file_location("responses_translate_proxy", MODULE_PATH)
proxy_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proxy_module)


class UpstreamHandler(http.server.BaseHTTPRequestHandler):
    seen = []

    def _handle(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length else b""
        type(self).seen.append((self.command, self.path, self.headers.get("Authorization"), body))
        payload = json.dumps({"method": self.command, "path": self.path, "body": body.decode("utf-8")}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    do_GET = _handle
    do_HEAD = _handle
    do_POST = _handle
    do_PUT = _handle
    do_PATCH = _handle
    do_DELETE = _handle
    do_OPTIONS = _handle

    def log_message(self, *_args):
        pass


class ProxyTestHTTPServer(http.server.ThreadingHTTPServer):
    """Record unexpected handler exceptions so client-reset behavior is testable."""

    def __init__(self, *args, **kwargs):
        self.handler_errors = []
        super().__init__(*args, **kwargs)

    def handle_error(self, request, client_address):
        import sys
        self.handler_errors.append(sys.exc_info()[1])


class ProxyPassthroughTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upstream = http.server.ThreadingHTTPServer(("127.0.0.1", 0), UpstreamHandler)
        cls.upstream_thread = threading.Thread(target=cls.upstream.serve_forever, daemon=True)
        cls.upstream_thread.start()
        cls.old_upstream = proxy_module.GHC_PROXY
        proxy_module.GHC_PROXY = f"http://127.0.0.1:{cls.upstream.server_port}"
        cls.proxy = ProxyTestHTTPServer(("127.0.0.1", 0), proxy_module.Handler)
        cls.proxy_thread = threading.Thread(target=cls.proxy.serve_forever, daemon=True)
        cls.proxy_thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.proxy.shutdown()
        cls.proxy.server_close()
        cls.upstream.shutdown()
        cls.upstream.server_close()
        proxy_module.GHC_PROXY = cls.old_upstream

    def setUp(self):
        UpstreamHandler.seen.clear()

    def request(self, method, path, body=None):
        import urllib.error
        import urllib.request

        data = body
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.proxy.server_port}{path}",
            data=data,
            headers={"Authorization": "Bearer test-token", "Content-Type": "application/json"},
            method=method,
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.headers, resp.read()

    def test_get_admin_paths_preserve_path_query_and_auth(self):
        for path in ("/", "/dashboard", "/requests?limit=4", "/metrics/dashboard?range=1h", "/v1/models", "/health"):
            with self.subTest(path=path):
                status, _headers, body = self.request("GET", path)
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body)["path"], path)
                self.assertEqual(UpstreamHandler.seen[-1][2], "Bearer test-token")

    def test_post_non_model_path_passes_body(self):
        payload = b'{"enabled":true}'
        status, _headers, body = self.request("POST", "/dashboard/action?dry_run=1", payload)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["body"], payload.decode())
        self.assertEqual(UpstreamHandler.seen[-1][:3], ("POST", "/dashboard/action?dry_run=1", "Bearer test-token"))

    def test_put_patch_delete_and_options_methods_are_forwarded(self):
        for method in ("PUT", "PATCH", "DELETE", "OPTIONS"):
            with self.subTest(method=method):
                self.request(method, "/requests/42", b"body")
                self.assertEqual(UpstreamHandler.seen[-1][0], method)

    def test_idle_client_disconnect_does_not_log_handler_error(self):
        import socket

        sock = socket.create_connection(("127.0.0.1", self.proxy.server_port), timeout=2)
        sock.sendall(b"GET /healthz HTTP/1.1\r\nHost: localhost\r\n\r\n")
        response = sock.recv(4096)
        self.assertIn(b"200", response)
        sock.close()

        # Open then immediately close a keep-alive connection before sending a
        # request line, reproducing the recv_into reset shown in the report.
        idle = socket.create_connection(("127.0.0.1", self.proxy.server_port), timeout=2)
        idle.close()
        import time
        time.sleep(0.1)
        self.assertEqual(self.proxy.handler_errors, [])

    def test_chat_completions_route_remains_reserved_for_translation(self):
        # An invalid JSON body is rejected locally, proving the model route did
        # not get sent through the generic passthrough path.
        import urllib.error
        import urllib.request

        req = urllib.request.Request(
            f"http://127.0.0.1:{self.proxy.server_port}/v1/chat/completions",
            data=b"not-json",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(caught.exception.code, 400)
        self.assertEqual(UpstreamHandler.seen, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
