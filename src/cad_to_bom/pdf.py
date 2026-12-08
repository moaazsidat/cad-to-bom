"""`guide-pdf`: the assembly booklet (/assemble?print) printed to PDF by a headless Chrome or Chromium.

The booklet is the page the server already draws, so the PDF and the screen cannot drift
apart. cad-to-bom has no PDF library of its own (it has no dependencies); a browser is
the one thing nearly every computer has that lays out and prints a page well.
"""
import os
import pathlib
import shutil
import subprocess
import tempfile
import threading

BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


def browser():
    env = os.environ.get("CAD_TO_BOM_CHROME")
    for b in ((env,) if env else ()) + BROWSERS:
        p = shutil.which(b) or (b if os.path.isfile(b) else None)
        if p:
            return p
    return None


def write(project, out):
    import http.server

    from .server import make_handler

    exe = browser()
    if not exe:
        raise SystemExit("cad-to-bom: no Chrome, Chromium or Edge found to print with (set CAD_TO_BOM_CHROME). "
                         "Or run `cad-to-bom serve`, open /assemble?print and print it to PDF from the browser.")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), make_handler(project))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    out = pathlib.Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory() as prof:
            url = f"http://127.0.0.1:{srv.server_port}/assemble?print"
            r = subprocess.run([exe, "--headless=new", "--disable-gpu", f"--user-data-dir={prof}", "--no-pdf-header-footer",
                                "--virtual-time-budget=15000", "--run-all-compositor-stages-before-draw",
                                f"--print-to-pdf={out}", url], capture_output=True, text=True, timeout=180)
        if not out.is_file() or out.stat().st_size == 0:
            raise SystemExit(f"cad-to-bom: the browser wrote no PDF ({exe}): {r.stderr.strip()[-400:]}")
    finally:
        srv.shutdown()
    return out
