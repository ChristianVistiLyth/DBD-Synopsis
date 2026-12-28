"""Live-udgave af demoen: hvert nyt trin kører den næste SQL-sætning i PostgreSQL.

Forsøgene er de samme som i experiments.py. De kører i en baggrundstråd, som
stopper før hver SQL-sætning og venter på næste klik. Kør: python demo/live.py
"""
import json
import os
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import psycopg

from build import EXPERIMENTS, HERE, Lab, Recorder, describe, to_steps

PORT = 8765


class Aborted(Exception):
    """Der er valgt et nyt forsøg, før det gamle var færdigt."""


class LiveRecorder(Recorder):
    def __init__(self, lab, gate, waiting):
        super().__init__(lab)
        self.waiting = waiting
        self.gate, self.last_sql = gate, ("", "")

    def append(self, event):
        who, text = event
        if not text.startswith(("-> ", "...")):
            # Ordren og dens linjer vises som ét trin, ligesom i optagelsen
            same_order = text.startswith("INSERT") and self.last_sql[0] == who \
                and self.last_sql[1].startswith("INSERT")
            if not same_order:
                self.gate()
            self.last_sql = event
        elif text.startswith("-> FEJL"):
            self.gate(False)  # deadlocken vises først ved næste klik
        super().append(event)
        self.waiting()


class Run:
    """Ét forsøg, der kører trin for trin."""

    def __init__(self, index):
        _, self.func, stock, _ = EXPERIMENTS[index]
        self.steps, self.done, self.oversold, self.error = [], False, False, None
        self.aborted, self.go, self.ready = False, threading.Event(), threading.Event()
        self.lab = Lab(stock)
        self.recorder = LiveRecorder(self.lab, self.gate, self.waiting)
        self.lab.trace = self.lab.a.trace = self.lab.b.trace = self.recorder
        self.thread = threading.Thread(target=self.work, daemon=True)
        self.thread.start()
        self.ready.wait(30)

    def show(self):
        self.steps = to_steps(self.recorder, self.recorder.snapshots + [self.recorder.snapshot()])
        self.ready.set()

    def waiting(self):
        """Venter begge, så vis det nu og ikke først, når PostgreSQL har afbrudt den ene."""
        steps = to_steps(self.recorder, self.recorder.snapshots + [self.recorder.snapshot()])
        if len(steps[-1]["waits"]) == 2:
            self.steps = steps
            self.ready.set()

    def gate(self, show=True):
        """Vis, hvor langt vi er, og vent på næste klik."""
        if show:
            self.show()
        self.go.wait()
        self.go.clear()
        if self.aborted:
            raise Aborted

    def work(self):
        try:
            self.func(self.lab)
            self.recorder.finish()
            self.steps = to_steps(self.recorder, self.recorder.snapshots)
            self.oversold = self.lab.result()["oversold"]
        except Aborted:
            # En session kan stadig vente på en lås, så begge afbrydes i databasen
            for session in (self.lab.a, self.lab.b):
                self.lab.admin.execute("SELECT pg_terminate_backend(%s)",
                                       (session.conn.info.backend_pid,))
        except Exception as e:  # vises på siden i stedet for at stoppe serveren
            self.error = f"{type(e).__name__}: {e}"
        finally:
            self.lab.close()
            self.done = True
            self.ready.set()

    def next(self):
        if not self.done:
            self.ready.clear()
            self.go.set()
            self.ready.wait(30)

    def abort(self):
        if not self.done:
            self.aborted = True
            self.go.set()
            self.thread.join(10)

    def view(self):
        return {"steps": self.steps, "done": self.done, "oversold": self.oversold, "error": self.error}


class Handler(BaseHTTPRequestHandler):
    run, lock = None, threading.Lock()

    def reply(self, body, kind, status=200):
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/":
            return self.reply(b"", "text/plain", 404)
        page = (HERE / "index.html").read_text(encoding="utf-8")
        start, rest = page.split("const EXPERIMENTS = ", 1)
        end = rest[rest.index("// DATA SLUT"):]
        # Sammenligningen og de grå, kommende trin kommer fra den seneste optagelse
        recorded = json.loads(rest[:rest.index("// DATA SLUT")].strip().rstrip(";"))
        recorded = {e["title"]: {
            "summary": e["summary"],
            "plan": [{k: step[k] for k in ("who", "sql", "wait")} for step in e["steps"]],
        } for e in recorded}
        data = [{**describe(t, f, s), **recorded.get(t, {}), "oversold": False, "done": False, "steps": []}
                for t, f, s, _ in EXPERIMENTS]
        page = f"{start}const EXPERIMENTS = {json.dumps(data)};\n{end}".replace(
            "const LIVE = false;", "const LIVE = true;")
        self.reply(page.encode(), "text/html")

    def do_POST(self):
        with Handler.lock:
            try:
                if self.path == "/next" and Handler.run:
                    Handler.run.next()
                elif self.path.startswith("/start/"):
                    index = int(self.path.rsplit("/", 1)[1])
                    if Handler.run:
                        Handler.run.abort()
                    Handler.run = None
                    Handler.run = Run(index)
                else:
                    return self.reply(b"", "text/plain", 404)
                view = Handler.run.view()
            except psycopg.OperationalError:
                view = {"steps": [], "done": True, "oversold": False,
                        "error": "Kan ikke nå databasen. Kør: docker compose up -d --wait"}
            self.reply(json.dumps(view).encode(), "application/json")

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # ellers kan to servere på Windows dele porten
    daemon_threads = True


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        server = Server((os.getenv("BIND", "127.0.0.1"), PORT), Handler)
    except OSError:
        sys.exit(f"Port {PORT} er optaget. Kører live-demoen allerede?")
    print(f"Live-demo: http://127.0.0.1:{PORT}  (stop med Ctrl+C)", flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(f"http://127.0.0.1:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if Handler.run:
            Handler.run.abort()
