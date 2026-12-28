# Visuel demo

Kunde A og B står i siderne. Databasen i midten viser det, der er committet. En farvet ramme om en vare viser, hvem der har låst rækken. Brug **Næste**, **Tilbage** eller piletasterne.

## Optagelse

Åbn [index.html](index.html) i en browser fra en lokal kopi af repoet. Den afspiller en rigtig kørsel og kræver hverken Docker eller internet.

Optag igen, når du har ændret `experiments.py`. Databasen skal køre:

```powershell
python demo/build.py
```

## Live

```powershell
docker compose up -d --wait
```

```powershell
pip install -r requirements.txt
```

```powershell
python demo/live.py
```

Siden åbner på http://127.0.0.1:8765. Hvert nyt trin kører den næste SQL-sætning i PostgreSQL. Når B venter, hænger sessionen i databasen, indtil du klikker A videre.

- **Tilbage** viser kun tidligere trin. Databasen rulles ikke tilbage.
- Klik på et forsøg for at nulstille tabellerne og starte det forfra.
- Stop med Ctrl+C.

Kig selv i databasen undervejs fra et andet vindue:

```powershell
docker compose exec postgres psql -U shop -c "SELECT * FROM products"
```

```powershell
docker compose exec postgres psql -U shop -c "SELECT pid, wait_event_type, query FROM pg_stat_activity WHERE wait_event_type = 'Lock'"
```

## Hvad er målt, og hvad er udledt?

Lager og ordrer er læst fra PostgreSQL efter hvert trin, og ventetider er bekræftet med `pg_blocking_pids`. Hvem der holder en lås, er udledt af de udførte SQL-sætninger. Alle forsøg i listen `EXPERIMENTS` kommer automatisk med.
