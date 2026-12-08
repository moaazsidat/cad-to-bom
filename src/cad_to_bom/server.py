"""The local web app: the checklist page, its JSON API, and mesh previews.

GET  /                       the page
GET  /api/project?cur=EUR    items, links, status, costs and totals in that currency
POST /api/item               {"id": ..., "status"|"note"|"pick"|"link"|"unlink": ...}
GET  /api/mesh?id=<item id>  a printed part as binary STL
GET  /assemble               the assembly page (?print: the booklet to print or save as PDF)
GET  /api/assembly           the kit to collect and the steps, from the guide
POST /api/assembly           {"collect": key, "value": bool} or {"done": step, "value": bool}
GET  /guide/<file>           a drawing or guide.json from the guide folder
"""
import http.server
import json
import pathlib
from urllib.parse import parse_qs, urlparse

from . import assembly, mesh

WEB = pathlib.Path(__file__).parent / "web"
MAX_BODY = 64 * 1024


def make_handler(project):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            pass

        def _send(self, body, ctype, code=200, cache="no-store"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", cache)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8", code)

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            try:
                if u.path in ("/", "/index.html"):
                    return self._send((WEB / "index.html").read_bytes(), "text/html; charset=utf-8")
                if u.path in ("/assemble", "/assemble.html"):
                    return self._send((WEB / "assemble.html").read_bytes(), "text/html; charset=utf-8")
                if u.path == "/api/assembly":
                    rep = assembly.report(project)
                    if rep is None:
                        return self._json({"error": "this project has no guide/guide.json and no [[tools]]"}, 404)
                    return self._json(rep)
                if u.path.startswith("/guide/"):
                    from urllib.parse import unquote
                    f = assembly.guide_file(project, unquote(u.path[len("/guide/"):]))
                    if not f:
                        return self._json({"error": "no such guide file"}, 404)
                    ctype = "image/svg+xml" if f.suffix == ".svg" else "application/json"
                    return self._send(f.read_bytes(), ctype, cache="max-age=5")
                if u.path == "/api/project":
                    return self._json(project.report(q.get("cur", [None])[0]))
                if u.path == "/api/mesh":
                    p = project.mesh_path(q.get("id", [""])[0])
                    if not p or not p.is_file():
                        return self._json({"error": "no such printed part"}, 404)
                    return self._send(mesh.stl_bytes(p), "model/stl", cache="max-age=30")
            except Exception as e:
                return self._json({"error": f"{type(e).__name__}: {e}"}, 500)
            self._json({"error": "not found"}, 404)

        def do_POST(self):
            path = urlparse(self.path).path
            if path not in ("/api/item", "/api/assembly"):
                return self._json({"error": "not found"}, 404)
            n = int(self.headers.get("Content-Length", 0))
            if n > MAX_BODY:
                return self._json({"error": "too large"}, 413)
            try:
                body = json.loads(self.rfile.read(n))
                if path == "/api/assembly":
                    return self._json(assembly.update(project, body))
                return self._json(project.update(str(body.pop("id")), body))
            except (KeyError, ValueError, TypeError) as e:
                return self._json({"error": str(e)}, 400)

    return H


def serve(project, host="127.0.0.1", port=8765):
    srv = http.server.ThreadingHTTPServer((host, port), make_handler(project))
    print(f"cad-to-bom: {project.config} on http://{host}:{port}/  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
