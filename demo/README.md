# Visuel demo

Åbn [index.html](index.html) i en browser fra en lokal kopi af repoet. Den kræver hverken Docker eller internet.

- Vælg et forsøg øverst, og brug **Næste**, **Tilbage** eller piletasterne.
- Kunde A og B står i siderne. Databasen i midten viser det, der er committet.
- En farvet ramme om en vare viser, hvem der har låst rækken.

Demoen afspiller en optagelse af en rigtig kørsel. Lager og ordrer er læst fra PostgreSQL efter hvert trin, og ventetider er bekræftet med `pg_blocking_pids`. Hvem der holder en lås, er udledt af de udførte SQL-sætninger.

Optag igen, når du har ændret `experiments.py`. Databasen skal køre:

```powershell
python demo/build.py
```

Alle forsøg i listen `EXPERIMENTS` kommer automatisk med.
