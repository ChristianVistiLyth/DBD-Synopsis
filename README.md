# DBD-Synopsis

Forsøg til synopsis i Databases for Developers.

> Hvordan kan en webshop i PostgreSQL sikre, at samtidige ordrer ikke sælger flere varer, end der er på lager?

To databasesessioner, A og B, køber samtidig. Rækkefølgen er styret, så resultatet kan gentages.

## Kør forsøgene

Kræver Docker og Python 3.10 eller nyere.

```powershell
docker compose up -d --wait
```

```powershell
pip install -r requirements.txt
```

```powershell
python experiments.py
```

Scriptet nulstiller tabellerne før hvert forsøg og fejler, hvis et resultat afviger fra det forventede. Fjern databasen igen med `docker compose down`.

## Vis det visuelt

- **Optagelse:** Åbn [demo/index.html](demo/index.html) fra en lokal kopi. Kræver hverken Docker eller internet.
- **Live:** Kør `docker compose up demo`, og åbn http://127.0.0.1:8765. Hvert klik kører den næste SQL-sætning i PostgreSQL.

Se [demo/README.md](demo/README.md).

## Resultater

Målt på PostgreSQL 17.11 med Read Committed. Hele tidslinjen for A og B står i [results/run.md](results/run.md).

| Forsøg | Startlager | Ordrer | Slutlager | Oversalg | Ventede på lås | Fejl og retry |
|---|---|---|---|---|---|---|
| Problemet: læs, og skriv en fast værdi | 1 | 2 | 0 | **Ja** | Nej | ingen |
| Løsning 1: betinget opdatering | 1 | 1 | 0 | Nej | Ja | ingen, udsolgt |
| Løsning 2: `SELECT ... FOR UPDATE` | 1 | 1 | 0 | Nej | Ja | ingen, udsolgt |
| Løsning 3: optimistisk versionstjek | 1 | 1 | 0 | Nej | Ja | læs igen, udsolgt |

Tre kontrolforsøg underbygger konklusionerne. De køres af scriptet, men vises ikke i demoen.

| Kontrol | Startlager | Ordrer | Slutlager | Oversalg | Ventede på lås | Fejl og retry |
|---|---|---|---|---|---|---|
| A. Optimistisk, to på lager | 2 | 2 | 0 | Nej | Nej | 1 retry, lykkes |
| B. To varer, modsat rækkefølge | 5 / 5 | 2 | 3 / 3 | Nej | Ja | `40P01`, 1 retry, lykkes |
| C. To varer, fast rækkefølge | 5 / 5 | 2 | 3 / 3 | Nej | Ja | ingen |

## Hvad resultaterne viser

- **En transaktion er ikke nok.** I problemforsøget læser begge lager = 1 og skriver 0. `CHECK (stock >= 0)` opdager intet, fordi 0 er gyldigt.
- **Alle tre løsninger forhindrer oversalg.** Forskellen er, hvornår B venter, og hvad applikationen skal gøre bagefter.
- **Optimistisk betyder ikke uden låse.** I løsning 3 venter B stadig, fordi A's `UPDATE` holder en rækkelås.
- **0 rækker betyder ikke altid udsolgt.** I kontrol A er versionen ændret, men der er en vare tilbage, så B skal læse igen og prøve igen.
- **Flere varer kræver fast rækkefølge.** I kontrol B afbryder PostgreSQL den ene ordre. Når begge låser varerne efter id, opstår den deadlock ikke (kontrol C).

## Begrænsninger

- To styrede sessioner viser korrekthed, ikke ydelse under stor belastning.
- »Ventede på lås« viser om, ikke hvor længe. Ventetiden afhænger af, hvornår den anden transaktion slutter.
- I kontrol B vælger PostgreSQL selv, om A eller B afbrydes.
- Betaling, gentagne requests og distribueret lager er ikke med.

## Filer

- [experiments.py](experiments.py): forsøgene og kontrollen af resultaterne
- [sql/schema.sql](sql/schema.sql): tabellerne
- [CONTRIBUTING.md](CONTRIBUTING.md): arbejdsgangen med issues og pull requests
