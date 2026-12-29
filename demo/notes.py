"""Teksterne, der forklarer hvert forsøg i demoen. Ret dem frit.

Nøglen er funktionens navn i experiments.py. Et forsøg uden tekst virker stadig.
"""
NOTES = {
    "exp1_unsafe": {
        "concepts": ["Lost update", "Read Committed", "CHECK"],
        "why": "Begge læste 1 og skrev 0. B overskrev A's ændring ud fra en forældet læsning, "
               "og CHECK (stock >= 0) griber ikke ind, fordi 0 er gyldigt.",
        "gain": "Ingen ventetid i forsøget",
        "cost": "Varen sælges to gange",
        "use": "Aldrig til lager",
    },
    "exp2_conditional": {
        "concepts": ["Betinget opdatering", "Rækkelås", "Read Committed"],
        "why": "Kontrol og ændring sker i samme sætning. Da A committede, vurderede PostgreSQL "
               "stock > 0 igen for B, og lageret var 0.",
        "gain": "Én sætning og ingen retry",
        "cost": "Reglen skal kunne stå i WHERE, og 0 rækker fortæller ikke hvorfor",
        "use": "Kontrollen er enkel. Mit standardvalg",
    },
    "exp3_for_update": {
        "concepts": ["Pessimistisk låsning", "Rækkelås"],
        "why": "A låste rækken allerede ved læsningen. B kunne først læse, da A var færdig, "
               "og så derfor det nye lager.",
        "gain": "Plads til flere kontroller, før der skrives",
        "cost": "Låsen holdes længere, så andre kan vente længere",
        "use": "Flere ting skal kontrolleres først",
    },
    "exp4_optimistic": {
        "concepts": ["Optimistisk concurrency", "Versionsnummer", "Rækkelås"],
        "why": "Begge læste version 1. A ændrede den til 2, så B's opdatering ramte 0 rækker. Det betyder "
               "konflikt, så B læste igen og så, at varen var udsolgt.",
        "gain": "Ingen lås mellem læsning og skrivning",
        "cost": "Applikationen skal selv håndtere konflikter og læse igen",
        "use": "Konflikter er sjældne",
        "version": True,
    },
}
