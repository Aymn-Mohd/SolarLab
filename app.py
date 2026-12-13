from http.server import BaseHTTPRequestHandler, HTTPServer
from sim import *
import webbrowser, sys
from urllib.parse import urlsplit


def page(live):
    return (
        (ROOT / "dashboard.html")
        .read_text()
        .replace("CASES_TOKEN", (ROOT / "results/cases.json").read_text())
        .replace("REPORT_TOKEN", (ROOT / "results/checks.json").read_text())
        .replace("LIVE_TOKEN", json.dumps(live))
    )


class App(BaseHTTPRequestHandler):
    def reply(self, status, kind, data):
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(data.encode())

    def do_GET(self):
        if urlsplit(self.path).path != "/":
            return self.send_error(404)
        self.reply(200, "text/html", page(True))

    def do_POST(self):
        if (
            self.path != "/run"
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.send_error(400)
        try:
            req = json.loads(
                self.rfile.read(min(65536, int(self.headers["Content-Length"])))
            )
            seed = int(req["seed"])
            if not 100 <= seed <= 104:
                raise ValueError("Use development seeds 100–104")
            band = (
                json.loads((ROOT / "results/checks.json").read_text())["band_pp"] / 100
            )
            result, _ = run(req["config"], seed, ROOT / "data/custom" / str(seed), band)
            self.reply(200, "application/json", json.dumps(result, allow_nan=False))
        except Exception as err:
            self.reply(422, "text/plain", str(err))


if __name__ == "__main__":
    if "--export" in sys.argv:
        (ROOT / "SolarLab.html").write_text(page(False))
    else:
        url = "http://127.0.0.1:8765"
        server = HTTPServer(("127.0.0.1", 8765), App)
        print(url, flush=True)
        webbrowser.open(url)
        server.serve_forever()
