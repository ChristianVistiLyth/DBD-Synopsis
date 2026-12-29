"""Teksterne, der forklarer hvert forsøg i demoen. Ret dem frit.

Nøglen er funktionens navn i experiments.py. Et forsøg uden tekst virker stadig.
"""
NOTES = {
    "exp1_unsafe": {
        "concepts": ["Lost update", "Read Committed", "CHECK"],
        "why": "Begge læste 1 og skrev 0. B overskrev A's ændring ud fra en forældet læsning, "
               "og CHECK (stock >= 0) griber ikke ind, fordi 0 er gyldigt.",
        "use": "Aldrig til lager",
    },
    "exp2_conditional": {
        "concepts": ["Betinget opdatering", "Rækkelås", "Read Committed"],
        "why": "Kontrol og ændring sker i samme sætning. Da A committede, vurderede PostgreSQL "
               "stock > 0 igen for B, og lageret var 0.",
        "use": "Standardvalg: enkel kontrol på én række",
    },
    "exp3_for_update": {
        "concepts": ["Pessimistisk låsning", "Rækkelås"],
        "why": "A låste rækken allerede ved læsningen. B kunne først læse, da A var færdig, "
               "og så derfor det nye lager.",
        "use": "Flere kontroller, før der skrives",
    },
    "exp4_optimistic": {
        "concepts": ["Optimistisk concurrency", "Versionsnummer", "Rækkelås"],
        "why": "Begge læste version 1. A ændrede den til 2, så B's opdatering ramte 0 rækker. Det betyder "
               "konflikt, så B læste igen og så, at varen var udsolgt.",
        "use": "Konflikter er sjældne, og applikationen kan læse igen",
        "version": True,
    },
}
