import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer

import app


class AppHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def request(self, path):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
        connection.request("GET", path)
        response = connection.getresponse()
        body = response.read()
        headers = dict(response.getheaders())
        connection.close()
        return response.status, headers, body

    def test_api_config_exposes_provider_status_not_secret_values(self):
        status, headers, body = self.request("/api/config")
        payload = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(payload["providers"]["wikipedia"], True)
        self.assertNotIn("BRAVE_SEARCH_API_KEY", body.decode())
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")

    def test_unknown_routes_and_sources_are_rejected(self):
        status, _, _ = self.request("/README.md")
        self.assertEqual(status, 404)
        status, _, body = self.request("/api/search?q=test&source=invalid")
        self.assertEqual(status, 400)
        self.assertIn("نامعتبر", json.loads(body)["error"])


if __name__ == "__main__":
    unittest.main()
