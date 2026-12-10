#!/usr/bin/env python3
"""本地静态页 + 商店图/AAB 上传转发。

浏览器直连 https://androidpublisher.googleapis.com/upload/... 常被 CORS 拦住，
表现为 Failed to fetch。本脚本把 /google-upload/ 转到 Google 官方 upload 地址，
页面和上传变成同源，不再走浏览器跨域。

用法:
  python3 serve.py
  打开 http://127.0.0.1:5173/index.html
"""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
import ssl
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 5173
UPLOAD_PREFIX = "/google-upload/"
TARGET = "https://www.googleapis.com/upload/"
SSL_CTX = ssl.create_default_context()


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/__gp_proxy":
            self.send_response(204)
            self.send_header("X-GP-Proxy", "1")
            self.end_headers()
            return
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith(UPLOAD_PREFIX):
            return self.proxy_upload()
        self.send_error(501, "Unsupported method ('POST')")

    def log_message(self, format, *args):
        sys.stderr.write("%s - %s\n" % (self.log_date_time_string(), format % args))

    def proxy_upload(self):
        url = TARGET + self.path[len(UPLOAD_PREFIX):]
        length = int(self.headers.get("Content-Length") or "0")
        body = self.rfile.read(length) if length else None
        req = urllib.request.Request(url, data=body, method="POST")
        for name in ("Authorization", "Content-Type"):
            value = self.headers.get(name)
            if value:
                req.add_header(name, value)
        try:
            with urllib.request.urlopen(req, timeout=300, context=SSL_CTX) as resp:
                data = resp.read()
                self.send_response(resp.status)
                self.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        except urllib.error.HTTPError as e:
            data = e.read() or b""
            self.send_response(e.code)
            self.send_header("Content-Type", e.headers.get("Content-Type", "application/json"))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception as e:
            msg = ("本地转发 Google /upload 失败: %s" % e).encode("utf-8")
            self.send_response(502)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)


if __name__ == "__main__":
    httpd = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print("打开 http://127.0.0.1:%s/index.html" % PORT)
    print("商店图/AAB 会经本机转发到 Google /upload，避免浏览器 CORS。")
    httpd.serve_forever()
