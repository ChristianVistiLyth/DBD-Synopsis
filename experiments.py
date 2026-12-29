"""Ét problem, tre løsninger og tre kontrolforsøg med samtidige ordrer i PostgreSQL.

To sessioner, A og B, køres i en fast rækkefølge, så resultatet kan gentages.
Scriptet kontrollerer hvert resultat og skriver tidslinjerne til results/run.md.
"""
import os
import sys
import time
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from pathlib import Path

import psycopg

DSN = (f"host={os.getenv('DB_HOST', '127.0.0.1')} port={os.getenv('DB_PORT', '5439')} "
       "user=shop password=shop dbname=shop connect_timeout=5")
ROOT = Path(__file__).parent

CONDITIONAL = "UPDATE products SET stock = stock - 1 WHERE id = %s AND stock > 0 RETURNING stock"
OPTIMISTIC = ("UPDATE products SET stock = stock - 1, version = version + 1 "
              "WHERE id = %s AND version = %s AND stock > 0 RETURNING stock, version")


class Session:
    """En databasesession med sin egen tråd, så den kan vente på en lås."""

    def __init__(self, name, trace):
        self.name, self.trace, self.waited = name, trace, False
        self.conn = psycopg.connect(DSN, autocommit=True)  # BEGIN/COMMIT skrives selv
        self.pool = ThreadPoolExecutor(1)

    def start(self, sql, *params):
        """Send SQL uden at vente på svaret."""
        shown = sql
        for p in params:
            shown = shown.replace("%s", repr(p), 1)
        self.trace.append((self.name, shown))
        return self.pool.submit(self._execute, sql, params)

    def _execute(self, sql, params):
        cur = self.conn.execute(sql, params or None)
        return cur.fetchall() if cur.description else None

    def finish(self, future):
        """Vent på svaret og skriv det i tidslinjen."""
        try:
            rows = future.result(timeout=30)
        except psycopg.Error as e:
            self.trace.append((self.name, f"-> FEJL {e.sqlstate}: {e.diag.message_primary}"))
            raise
        if rows is not None:
            self.trace.append((self.name, f"-> {rows if rows else '0 rækker'}"))
        return rows

    def run(self, sql, *params):
        return self.finish(self.start(sql, *params))

    def begin(self):
        self.run("BEGIN ISOLATION LEVEL READ COMMITTED")

    def add_order(self, *products):
        order_id = self.run("INSERT INTO orders (customer) VALUES (%s) RETURNING id", self.name)[0][0]
        for product in products:
            self.run("INSERT INTO order_lines VALUES (%s, %s, 1)", order_id, product)

    def close(self):
        self.conn.close()
        self.pool.shutdown()


class Lab:
    def __init__(self, stock):
        """stock: startlager pr. vare, fx {1: 1}."""
        self.initial, self.trace = stock, []
        self.admin = psycopg.connect(DSN, autocommit=True)
        self.admin.execute((ROOT / "sql/schema.sql").read_text(encoding="utf-8"))
        for product, amount in stock.items():
            self.admin.execute("INSERT INTO products (id, name, stock) VALUES (%s, %s, %s)",
                               (product, f"Vare {product}", amount))
        self.a, self.b = Session("A", self.trace), Session("B", self.trace)

    def expect_wait(self, session, future):
        """Bekræft via PostgreSQL, at sessionen faktisk er blokeret af en lås."""
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not future.done():
            blockers = self.admin.execute("SELECT pg_blocking_pids(%s)",
                                          (session.conn.info.backend_pid,)).fetchone()[0]
            if blockers:
                session.waited = True
                self.trace.append((session.name, "... venter på lås"))
                return
            time.sleep(0.01)
        raise AssertionError(f"{session.name} ventede ikke som forventet")

    def result(self):
        stock = dict(self.admin.execute("SELECT id, stock FROM products ORDER BY id").fetchall())
        sold = {p: 0 for p in stock}
        sold.update(self.admin.execute(
            "SELECT product_id, sum(quantity)::int FROM order_lines GROUP BY product_id").fetchall())
        orders = self.admin.execute("SELECT count(*) FROM orders").fetchone()[0]
        return {"orders": orders, "stock": stock, "sold": sold,
                "oversold": any(sold[p] > self.initial[p] for p in stock),
                "waited": self.a.waited or self.b.waited}

    def close(self):
        for s in (self.a, self.b, self.admin):
            s.close()


def exp1_unsafe(lab):
    a, b = lab.a, lab.b
    a.begin(); b.begin()
    seen_a = a.run("SELECT stock FROM products WHERE id = 1")[0][0]
    seen_b = b.run("SELECT stock FROM products WHERE id = 1")[0][0]
    for s, seen in ((a, seen_a), (b, seen_b)):
        s.run("UPDATE products SET stock = %s WHERE id = 1", seen - 1)
        s.add_order(1)
        s.run("COMMIT")
    return "ingen"


def exp2_conditional(lab):
    a, b = lab.a, lab.b
    a.begin(); b.begin()
    assert a.run(CONDITIONAL, 1)
    a.add_order(1)
    pending = b.start(CONDITIONAL, 1)
    lab.expect_wait(b, pending)
    a.run("COMMIT")
    assert b.finish(pending) == []
    b.run("ROLLBACK")
    return "ingen, udsolgt"


def exp3_for_update(lab):
    a, b = lab.a, lab.b
    lock = "SELECT stock FROM products WHERE id = 1 FOR UPDATE"
    a.begin(); b.begin()
    assert a.run(lock) == [(1,)]
    pending = b.start(lock)
    lab.expect_wait(b, pending)
    a.run("UPDATE products SET stock = stock - 1 WHERE id = 1")
    a.add_order(1)
    a.run("COMMIT")
    assert b.finish(pending) == [(0,)]  # B ser den nye værdi efter ventetiden
    b.run("ROLLBACK")
    return "ingen, udsolgt"


def exp4_optimistic(lab):
    a, b = lab.a, lab.b
    read = "SELECT stock, version FROM products WHERE id = 1"
    a.begin(); b.begin()
    version_a, version_b = a.run(read)[0][1], b.run(read)[0][1]
    assert a.run(OPTIMISTIC, 1, version_a)
    a.add_order(1)
    pending = b.start(OPTIMISTIC, 1, version_b)
    lab.expect_wait(b, pending)  # også et optimistisk UPDATE tager en rækkelås
    a.run("COMMIT")
    assert b.finish(pending) == []
    b.run("ROLLBACK")
    assert b.run(read)[0][0] == 0
    return "læs igen, udsolgt"


def control_a_two_in_stock(lab):
    a, b = lab.a, lab.b
    read = "SELECT stock, version FROM products WHERE id = 1"
    a.begin(); b.begin()
    version_a, version_b = a.run(read)[0][1], b.run(read)[0][1]
    assert a.run(OPTIMISTIC, 1, version_a)
    a.add_order(1)
    a.run("COMMIT")
    assert b.run(OPTIMISTIC, 1, version_b) == []  # konflikt, men ikke udsolgt
    b.run("ROLLBACK")
    b.begin()
    assert b.run(OPTIMISTIC, 1, b.run(read)[0][1])
    b.add_order(1)
    b.run("COMMIT")
    return "1 retry, lykkes"


def control_b_deadlock(lab):
    a, b = lab.a, lab.b
    a.begin(); b.begin()
    assert a.run(CONDITIONAL, 1)
    assert b.run(CONDITIONAL, 2)
    pending_a = a.start(CONDITIONAL, 2)
    lab.expect_wait(a, pending_a)
    pending_b = b.start(CONDITIONAL, 1)
    victims = []
    # PostgreSQL vælger selv, hvilken transaktion der afbrydes. Den afbrudte tages først,
    # fordi den anden først kan fortsætte bagefter.
    failed, _ = wait((pending_a, pending_b), timeout=30, return_when=FIRST_EXCEPTION)
    pairs = [(a, pending_a), (b, pending_b)]
    pairs.sort(key=lambda pair: not (pair[1] in failed and pair[1].exception()))
    for s, pending in pairs:
        try:
            assert s.finish(pending)
        except psycopg.errors.DeadlockDetected:
            s.run("ROLLBACK")
            victims.append(s)
        else:
            s.add_order(1, 2)
            s.run("COMMIT")
    assert len(victims) == 1
    victim = victims[0]
    victim.begin()  # hele ordren prøves igen, ikke kun den sidste UPDATE
    for product in (1, 2):
        assert victim.run(CONDITIONAL, product)
    victim.add_order(1, 2)
    victim.run("COMMIT")
    return "40P01, 1 retry, lykkes"


def control_c_fixed_order(lab):
    a, b = lab.a, lab.b
    a.begin(); b.begin()
    assert a.run(CONDITIONAL, 1)
    pending = b.start(CONDITIONAL, 1)
    lab.expect_wait(b, pending)
    assert a.run(CONDITIONAL, 2)
    a.add_order(1, 2)
    a.run("COMMIT")
    assert b.finish(pending)
    assert b.run(CONDITIONAL, 2)
    b.add_order(1, 2)
    b.run("COMMIT")
    return "ingen"


# titel, funktion, startlager, forventet (ordrer, lager, oversalg, ventetid)
# EXPERIMENTS vises i demoen: problemet og tre løsninger på samme situation, to kunder og én vare. CONTROLS køres kun her.
EXPERIMENTS = [
    ("Problemet: læs, og skriv en fast værdi", exp1_unsafe, {1: 1}, (2, {1: 0}, True, False)),
    ("Løsning 1: betinget opdatering", exp2_conditional, {1: 1}, (1, {1: 0}, False, True)),
    ("Løsning 2: SELECT ... FOR UPDATE", exp3_for_update, {1: 1}, (1, {1: 0}, False, True)),
    ("Løsning 3: optimistisk versionstjek", exp4_optimistic, {1: 1}, (1, {1: 0}, False, True)),
]
CONTROLS = [
    ("Kontrol A. Optimistisk, to på lager", control_a_two_in_stock, {1: 2}, (2, {1: 0}, False, False)),
    ("Kontrol B. To varer, modsat rækkefølge", control_b_deadlock, {1: 5, 2: 5}, (2, {1: 3, 2: 3}, False, True)),
    ("Kontrol C. To varer, fast rækkefølge", control_c_fixed_order, {1: 5, 2: 5}, (2, {1: 3, 2: 3}, False, True)),
]


def main():
    summary = ["| Forsøg | Startlager | Ordrer | Slutlager | Oversalg | Ventede på lås | Fejl og retry |",
               "|---|---|---|---|---|---|---|"]
    details, failed = [], False
    fmt = lambda stock: " / ".join(map(str, stock.values()))
    yes = lambda value: "Ja" if value else "Nej"
    for title, func, stock, expected in EXPERIMENTS + CONTROLS:
        lab = Lab(stock)
        try:
            outcome = func(lab)
            r = lab.result()
            ok = (r["orders"], r["stock"], r["oversold"], r["waited"]) == expected
            version = lab.admin.execute("SHOW server_version").fetchone()[0]
        finally:
            lab.close()
        failed |= not ok
        print(f"{'OK  ' if ok else 'FEJL'} {title}: {r}, {outcome}")
        summary.append(f"| {title} | {fmt(stock)} | {r['orders']} | {fmt(r['stock'])} | "
                       f"{yes(r['oversold'])} | {yes(r['waited'])} | {outcome} |")
        timeline = "\n".join(f"{who}  {text}" for who, text in lab.trace)
        details.append(f"## {title}\n\n```text\n{timeline}\n```\n")
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results/run.md").write_text(
        f"# Resultater\n\nSkrevet af `experiments.py`. PostgreSQL {version}.\n\n"
        + "\n".join(summary) + "\n\n" + "\n".join(details), encoding="utf-8", newline="\n")
    return failed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
