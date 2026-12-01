"""Serve the published asset tree and open a disposable headless page."""
import http.server
import mimetypes
import re
from urllib.parse import urlsplit
import threading
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "/gear-museum/"


class Published(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        rel = self.path.split("?")[0].removeprefix(BASE) or "index.html"
        path = (ROOT / rel).resolve()
        if (not self.path.startswith(BASE) or not path.is_relative_to(ROOT)
                or path.relative_to(ROOT).parts[:1] != (rel.split("/")[0],)
                or any(part.startswith(".") for part in Path(rel).parts)
                or rel.split("/")[0] not in {"index.html", "src", "machines", "thumbs", "shots"}
                or not path.is_file()):
            self.send_error(404)
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(path)[0] or "application/octet-stream")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


@contextmanager
def published_site():
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Published) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield "http://127.0.0.1:" + str(server.server_port) + BASE
        finally:
            server.shutdown()


@contextmanager
def headless_page(width, height=900, reduced="reduce"):
    with sync_playwright() as api:
        # A single-process shell can also run in restricted macOS sessions.
        cache = Path.home() / "Library/Caches/ms-playwright"
        shells = sorted(cache.glob("chromium_headless_shell-*/*/chrome-headless-shell"), reverse=True)
        flags = ["--proxy-server=http://127.0.0.1:9"]
        if shells:
            flags.extend(["--single-process", "--in-process-gpu", "--disable-gpu"])
        browser = api.chromium.launch(headless=True, executable_path=str(shells[0]) if shells else None, args=flags)
        try:
            page = browser.new_page(viewport={"width": width, "height": height}, reduced_motion=reduced)
            page.context.route(re.compile(r"^https?://"), lambda r: r.continue_() if
                urlsplit(r.request.url).hostname == "127.0.0.1" else r.abort())
            try:
                yield page
            finally:
                page.close()
        finally:
            browser.close()


def capture_replay():
    import json
    import subprocess
    import tempfile

    # Acquire only the two read-only public snapshots. The headless page stays isolated.
    desk = "https://loopfunder.com/api/desk"
    snapshots = {}
    for action in ("activity", "timeline"):
        url = f"{desk}?action={action}&project=gear-museum"
        raw = subprocess.check_output(["curl", "-qfsS", "--max-time", "10", url])
        snapshots[url] = json.loads(raw)
    if not (ROOT / "machines/index.json").is_file():
        raise RuntimeError("The published machines/index.json must exist before capture.")
    shots = ROOT / "shots"
    shots.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=shots, prefix=".replay-") as scratch:
        folder = Path(scratch)
        with published_site() as origin, headless_page(1280, 800) as page:
            def snapshot(route):
                value = snapshots.get(route.request.url)
                if value is None or route.request.method != "GET":
                    return route.abort()
                return route.fulfill(json=value, headers={"Access-Control-Allow-Origin": "*"})
            page.route(re.compile("^https://"), snapshot)
            page.goto(origin + "?replay=1")
            slider = page.locator("#scrub")
            page.wait_for_function("document.querySelector('#scrub').max > 0 && !document.querySelector('#scrub').disabled")
            steps = int(slider.get_attribute("max"))
            # Match the viewer clock at eight frames per second; hold the bookends.
            frame_total = max(1, min(320, steps * 2))
            positions = [0] * 4 + [round(n * steps / frame_total) for n in range(frame_total + 1)] + [steps] * 8
            last = None
            for number, position in enumerate(positions):
                if position != last:
                    slider.evaluate("(el, n) => { el.value = n; el.dispatchEvent(new Event('input')); }", position)
                    page.locator("#gallery").evaluate("g => g.scrollIntoView({block:'start'})")
                    page.evaluate("Promise.all(Array.from(document.querySelectorAll('#floor img'), i=>i.decode()))")
                    frame = page.screenshot(type="jpeg", quality=90)
                    last = position
                (folder / f"{number:04d}.jpg").write_bytes(frame)
        video = folder / "replay.webm"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-framerate", "8",
                        "-i", str(folder / "%04d.jpg"), "-c:v", "libvpx-vp9", "-b:v", "0",
                        "-crf", "32", "-pix_fmt", "yuv420p", str(video)], check=True)
        video.replace(shots / "replay.webm")
        (folder / f"{len(positions)-1:04d}.jpg").replace(shots / "replay.jpg")
        print(f"Rendered {steps} steps, {len(positions)} frames to shots/replay.webm and shots/replay.jpg")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture", action="store_true", required=True)
    parser.parse_args()
    capture_replay()
