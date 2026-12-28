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
    "exp4a_optimistic_last": {
        "concepts": ["Optimistisk concurrency", "Versionsnummer", "Rækkelås"],
        "why": "A ændrede versionen, så B's opdatering passede ikke længere. "
               "En ny læsning viste, at varen var udsolgt.",
        "use": "Konflikter er sjældne",
        "version": True,
    },
    "exp4b_optimistic_retry": {
        "concepts": ["Optimistisk concurrency", "Versionsnummer", "Retry"],
        "why": "0 rækker betød konflikt, ikke udsolgt. B læste igen og købte den sidste vare.",
        "use": "Konflikter er sjældne, og applikationen kan prøve igen",
        "version": True,
    },
    "exp5_deadlock": {
        "concepts": ["Deadlock", "Fejl 40P01", "Retry"],
        "why": "A og B låste varerne i modsat rækkefølge og ventede på hinanden. PostgreSQL afbrød "
               "den ene, som prøvede hele ordren igen.",
        "use": "Undgå: brug fast rækkefølge",
    },
    "exp6_fixed_order": {
        "concepts": ["Låserækkefølge", "Rækkelås"],
        "why": "Begge låste vare 1 først. B måtte vente, men A og B kunne ikke komme til at vente på hinanden.",
        "use": "Altid, når en ordre har flere varer",
    },
}
