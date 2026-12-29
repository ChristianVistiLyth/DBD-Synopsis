"""Kører forsøgene og optager dem trin for trin til demo/index.html.

Alle forsøg i EXPERIMENTS kommer med, så et nyt forsøg i experiments.py
dukker selv op i demoen. Kør: python demo/build.py
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from experiments import EXPERIMENTS, Lab  # noqa: E402
from notes import NOTES  # noqa: E402


class Recorder(list):
    """Gemmer det committede indhold af databasen efter hver hændelse."""

    def __init__(self, lab):
        super().__init__()
        self.lab, self.snapshots = lab, []

    def snapshot(self):
        products = self.lab.admin.execute(
            "SELECT id, stock, version FROM products ORDER BY id").fetchall()
        orders = self.lab.admin.execute(
            "SELECT o.customer, array_agg(l.product_id ORDER BY l.product_id) FROM orders o "
            "JOIN order_lines l ON l.order_id = o.id GROUP BY o.id ORDER BY o.id").fetchall()
        return {"products": [dict(zip(("id", "stock", "version"), p)) for p in products],
                "orders": [{"customer": c, "products": p} for c, p in orders]}

    def append(self, event):
        if self:  # tilstanden før denne hændelse er tilstanden efter den forrige
            self.snapshots.append(self.snapshot())
        super().append(event)

    def finish(self):
        self.snapshots.append(self.snapshot())


def product_in(sql):
    match = re.search(r"WHERE id = (\d+)", sql)
    return int(match[1]) if match else None


def describe(title, func, stock):
    """Det, siden skal vide om et forsøg, før det kører."""
    return {"title": title, "initial": stock,
            "notes": {"concepts": [], "why": "", "gain": "", "cost": "", "use": "", "version": False, **NOTES.get(func.__name__, {})}}


def explain(who, sql, result, waited, both, read, stock):
    """Kort dansk forklaring af et trin. read er sessionens læsning, stock det committede lager."""
    other = "B" if who == "A" else "A"
    empty = result == "0 rækker"
    if result and result.startswith("FEJL"):
        return f"Deadlock: A og B venter på hinanden. PostgreSQL afbryder {who}."
    if waited and both:
        return f"{who} venter på {other}, og {other} venter på {who}. PostgreSQL griber ind efter ca. 1 sekund."
    if waited:
        return f"{who} må vente, fordi {other} har en rækkelås."
    if sql.startswith("BEGIN"):
        return f"{who} starter en transaktion."
    if sql == "COMMIT":
        return f"{who} committer. Ændringerne er synlige for alle, og låsene slippes."
    if sql == "ROLLBACK":
        return f"{who} ruller tilbage. Intet fra transaktionen gemmes, og låsene slippes."
    if sql.startswith("INSERT"):
        return f"{who} opretter ordren i samme transaktion."
    if "FOR UPDATE" in sql:
        return f"{who} låser rækken og læser {read} på lager."
    if sql.startswith("SELECT"):
        return f"{who} læser {read} på lager uden at låse rækken."
    if empty and "version" in sql:
        return f"{who} rammer 0 rækker: versionen er ændret, siden {who} læste."
    if empty:
        return f"{who} rammer 0 rækker: PostgreSQL vurderer stock > 0 igen, og lageret er nu {stock}."
    if re.search(r"SET stock = \d", sql) and read != stock:
        return f"Lost update: {who} skriver ud fra sin gamle læsning ({read}) og overskriver {other}'s ændring."
    return f"{who} ændrer lageret. Kun {who} kan se det, indtil {who} committer."


def to_steps(events, snapshots):
    """Saml SQL og svar til ét trin, og følg hvem der låser og venter."""
    steps, sessions, locks, waits = [], {}, {}, {}
    for name in "AB":
        sessions[name] = {"status": "Ikke startet", "read": None, "pending": {}}
    asked = {}
    for (who, text), state in zip(events, snapshots):
        session = sessions[who]
        result = text[3:] if text.startswith("-> ") else None
        waiting = text.startswith("...")
        previous = steps[-1] if steps else None
        if result is None and not waiting:
            asked[who] = text
        sql = asked[who]
        product = product_in(sql)
        # Sendt, men uden svar, mens den anden har låsen: sessionen venter også her
        if (result is None and "RETURNING" in sql and sql.startswith("UPDATE")
                and locks.get(product, who) != who):
            waiting = True

        waits.pop(who, None)
        if waiting:
            session["status"] = "Venter"
            waits[who] = product
        elif result and result.startswith("FEJL"):
            session["status"] = "Afbrudt"
            locks = {p: s for p, s in locks.items() if s != who}
            session["pending"] = {}
        elif sql in ("COMMIT", "ROLLBACK"):
            session.update(status="Committet" if sql == "COMMIT" else "Rullet tilbage", pending={})
            locks = {p: s for p, s in locks.items() if s != who}
        else:
            if session["status"] == "Fik låsen" or sql.startswith("BEGIN"):
                session["status"] = "I transaktion"
            if sql.startswith("BEGIN"):
                session["read"] = None
            values = re.match(r"\[\((\d+)", result or "")
            if sql.startswith("SELECT") and values:
                session["read"] = int(values[1])
                if "FOR UPDATE" in sql:
                    locks[product] = who
            # UPDATE uden RETURNING giver intet svar og regnes som udført med det samme
            if sql.startswith("UPDATE") and (values or "RETURNING" not in sql):
                locks[product] = who
                fixed = re.search(r"SET stock = (\d+)", sql)
                before = next(p["stock"] for p in state["products"] if p["id"] == product)
                session["pending"][product] = (
                    int(values[1]) if values else int(fixed[1]) if fixed else before - 1)

        # Slippes en lås, får den ventende session den med det samme, også før svaret er vist
        text = ""
        for other, wanted in list(waits.items()):
            if wanted not in locks:
                locks[wanted] = other
                del waits[other]
                sessions[other]["status"] = "Fik låsen"
                text = f" {other} får låsen."

        stock = next((p["stock"] for p in state["products"] if p["id"] == product), None)
        step = {"who": who, "sql": [sql], "result": result, "wait": waiting,
                "text": explain(who, sql, result, waiting, len(waits) == 2, session["read"], stock) + text,
                "state": state,
                "locks": dict(locks), "waits": dict(waits),
                "sessions": json.loads(json.dumps(sessions))}
        same = previous and previous["who"] == who and (waiting or not previous["wait"])
        if same and sql.startswith("INSERT") and previous["sql"][0].startswith("INSERT"):
            step["sql"] = previous["sql"] + ([sql] if result is None else [])
            step["result"] = None
            steps[-1] = step
        elif same and (result is not None or waiting) and previous["sql"][-1] == sql:
            steps[-1] = step  # svaret hører til den SQL, der lige er vist
        else:
            steps.append(step)
    return steps


def main():
    data = []
    for title, func, stock, _ in EXPERIMENTS:
        lab = Lab(stock)
        try:
            recorder = Recorder(lab)
            lab.trace = lab.a.trace = lab.b.trace = recorder
            outcome = func(lab)
            recorder.finish()
            r = lab.result()
            data.append({**describe(title, func, stock), "oversold": r["oversold"],
                         "summary": {"oversold": r["oversold"], "waited": r["waited"], "outcome": outcome},
                         "steps": to_steps(recorder, recorder.snapshots)})
        finally:
            lab.close()
        print(f"Optaget: {title} ({len(data[-1]['steps'])} trin)")
    page = HERE / "index.html"
    start, rest = page.read_text(encoding="utf-8").split("const EXPERIMENTS = ", 1)
    end = rest[rest.index("// DATA SLUT"):]
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page.write_text(f"{start}const EXPERIMENTS = {body};\n{end}", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
