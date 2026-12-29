# Kør demoen fra VS Code

Kræver kun Docker Desktop. Du behøver ikke Python.

## Start

- Åbn Docker Desktop, og vent, til den kører.
- Åbn mappen `DBD-Synopsis` i VS Code.
- Åbn terminalen: **Terminal > New Terminal**.
- Kør:

  ```powershell
  docker compose up demo
  ```

- Vent på linjen `Live-demo: http://127.0.0.1:8765`. Første gang tager det lidt længere og kræver internet.
- Hold Ctrl nede, og klik på linket.

## Brug

- Start med **Problemet**, og gå videre til de tre løsninger. Diagrammet viser hele forløbet, og kommende trin er grå.
- Den aktuelle pil lyser op. Hele SQL-sætningen og forklaringen står til højre.
- Bjælken på databasen viser, hvem der har låst rækken. En rød bjælke viser, at kunden venter.
- Klik på en kørt pil for at se trinnet igen.
- **Næste** eller højre piletast kører næste SQL-sætning i PostgreSQL.
- **Tilbage** viser kun tidligere trin. Databasen rulles ikke tilbage.
- Klik på forsøget igen for at starte det forfra.
- Sidste trin viser årsagen og regnestykket: på lager, solgt og hvem der fik varen.
- **Trade-offs** viser fordel og pris for hver løsning i én tabel.

## Stop

- Tryk Ctrl+C i terminalen.
- Ryd op:

  ```powershell
  docker compose --profile demo down
  ```

## Hvis noget driller

- **Docker svarer ikke:** Docker Desktop er ikke startet.
- **Port 8765 er optaget:** Demoen kører allerede i en anden terminal.
- **Uden Docker:** Åbn optagelsen i stedet:

  ```powershell
  start demo\index.html
  ```

## Vis, at B venter i databasen

- Åbn en ekstra terminal med **+**, mens B venter, og kør:

  ```powershell
  docker compose exec postgres psql -U shop -c "SELECT pid, wait_event_type, query FROM pg_stat_activity WHERE wait_event_type = 'Lock'"
  ```

## Har du ændret forsøgene?

- Ret fagbegreber og forklaringer i `notes.py`.
- Lav en ny optagelse. Det kræver Python og `pip install -r requirements.txt`:

  ```powershell
  docker compose up -d --wait
  ```

  ```powershell
  python demo/build.py
  ```
