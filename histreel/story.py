"""Was auf den Seiten steht: Texte und Zahlen, ohne Layout.

SVG-Export (pages.py) und TUI (tui.py) lesen beide von hier, damit dieselben
Befunde dieselben Sätze ergeben. Jede Funktion gibt None zurück, wenn es für
die Seite keinen Befund gibt.
"""
import datetime as dt
from dataclasses import dataclass, field


from . import i18n, remix
from .i18n import clock, day, percent, plural, span, tr
from .tips import habit_tips

def types():
    """Gruppe -> Titel (zwei Zeilen), Sprüche ({n} = Aufrufe)."""
    return {
        "packages": ((tr("Nachschub-"), tr("Chef")),
                     [tr("{n}-mal Paketverwaltung."), tr("Du wartest nicht auf Updates,"), tr("Updates warten auf dich.")]),
        "remote": ((tr("Fern-"), tr("Lotse")), [tr("{n}-mal ssh und Verwandte."), tr("Dein Rechner ist nur"), tr("das Cockpit.")]),
        "build": ((tr("Werkstatt-"), tr("Mensch")), [tr("{n}-mal gebaut oder gestartet."), tr("Es läuft. Meistens.")]),
        "git": ((tr("Commit-"), tr("Sammler")),
                [tr("{n}-mal git und Verwandte."), tr("Jede Kleinigkeit hat"), tr("bei dir eine Geschichte.")]),
        "files": ((tr("Akten-"), tr("Schubser")), [tr("{n}-mal gewechselt, verschoben,"), tr("kopiert und gelöscht.")]),
        "containers": ((tr("Container-"), tr("Kapitän")),
                       [tr("{n}-mal Container und VMs."), tr("Auf deinem Rechner läuft es."), tr("In der Kiste auch.")]),
        "editors": ((tr("Text-"), tr("Täter")), [tr("{n}-mal ein Editor."), tr("Geschrieben wird im Terminal.")]),
        None: ((tr("All-"), tr("rounder")), [tr("Von allem etwas,"), tr("von nichts zu viel.")]),
    }


TYPE_MIN_SHARE = 0.15
MIN_CALLS = 20
HISTORY_TIPS = {"bash": ["HISTSIZE=-1", "HISTFILESIZE=-1"], "zsh": ["HISTSIZE=1000000", "SAVEHIST=1000000"]}


@dataclass
class Page:
    name: str
    kicker: str
    title: list = field(default_factory=list)   # Überschrift, eine oder zwei Zeilen
    big: str = ""                               # die große Zahl oder das große Wort
    text: list = field(default_factory=list)
    rows: list = field(default_factory=list)    # (Beschriftung, Wert)
    more: list = field(default_factory=list)    # zweiter Textblock
    data: dict = field(default_factory=dict)


def archetype(f):
    """(Gruppe, Aufrufe): die größte Gruppe, wenn sie mindestens 15 % ausmacht."""
    group, n = max(f["groups"].items(), key=lambda kv: kv[1])
    return (group, n) if f["calls"] and n / f["calls"] >= TYPE_MIN_SHARE else (None, 0)


def vintage(f):
    """1991 + 35 × Anteil neuerer Werkzeuge; None bei zu wenigen Aufrufen."""
    total = f["classic"] + f["modern"]
    if total < MIN_CALLS:
        return None
    return 1991 + round(35 * f["modern"] / total), round(100 * f["classic"] / total)


def since(f, label, iso):
    """Beschriftung mit Startdatum, wenn eine Quelle nicht das ganze Jahr abdeckt."""
    late = iso and dt.date.fromisoformat(iso) > dt.date(f["year"], 1, 7)
    return tr("{label} ab {day}", label=label, day=day(iso)) if late else label


def hours(f):
    return [sum(row[h] for row in f["heat"]) for h in range(24)]


def cover(f):
    return Page("cover", tr("EIN RÜCKBLICK"), big="Histreel",
                text=[tr("Dein Terminal-Jahr {year},", year=f["year"]), tr("so weit es sich erinnert.")],
                data={"span": span(f["first"], f["last"])})


def numbers(f):
    sheets = round(f["characters"] / 1500)
    return Page("zahlen", tr("DIE GROSSE ZAHL"), big=str(f["commands"]),
                title=[tr("Befehl getippt.") if f["commands"] == 1 else tr("Befehle getippt.")],
                text=[tr("Das sind {n} Zeichen", n=f["characters"])]
                + ([tr("und damit rund {sheets}.", sheets=plural(sheets, "Normseite", "Normseiten"))] if sheets else []),
                rows=[(tr("Tag am Prompt") if f["days"] == 1 else tr("Tage am Prompt"), f["days"]),
                      (tr("verschiedene Programme"), f["programs"]), (tr("Mal mit sudo"), f["sudo"])])


def top(f):
    best = f["top"][:5]
    if len(best) < 2:
        return None
    return Page("top", tr("ON REPEAT"), title=[tr("Deine Top {n}", n=len(best))], rows=best)


def week(f):
    by_hour = hours(f)
    best = max(range(24), key=by_hour.__getitem__)
    night = sum(by_hour[:5])
    more = ([tr("Zwischen 0 und 5 Uhr: {commands}.", commands=plural(night, "Befehl", "Befehle")),
             tr("Der Kernel schläft auch nicht.")]
            if night else [tr("Zwischen 0 und 5 Uhr: nichts."), tr("Gesunder Schlaf. Verdächtig.")])
    ran = plural(by_hour[best], "Befehl", "Befehle")
    said = (tr("{commands} lief in dieser Stunde.", commands=ran) if by_hour[best] == 1
            else tr("{commands} liefen in dieser Stunde.", commands=ran))
    return Page("uhr", tr("DEINE WOCHE"), title=[tr("Deine Stunde:")], big=clock(best), text=[said], more=more,
                data={"n": by_hour[best], "night": night})


def kind(f):
    if f["calls"] < MIN_CALLS:
        return None
    group, n = archetype(f)
    title, jokes = types()[group]
    pk = f["packages"]
    return Page("typ", tr("PERSÖNLICHKEIT"), title=[tr("Dein Typ:")], big="".join(title),
                text=[j.format(n=n) for j in jokes],
                rows=[(tr("installiert"), pk["installed"]), (tr("aktualisiert"), pk["upgraded"]),
                      (tr("entfernt"), pk["removed"])] if pk else [],
                more=[tr("Pakete seit dem {day}", day=day(pk["since"]))] if pk else [],
                data={"lines": title, "group": group, "n": n})


def ritual(f):
    if not f["follows"] or f["follows"][0][1] < 3:
        return None
    pair, n = f["follows"][0]
    first, then = pair.split(" → ")
    record = plural(f["record_day"][1], "Befehl", "Befehle")
    return Page("ritual", tr("IMMER WIEDER"), title=[tr("Dein Ritual")], big=day(f["record_day"][0]),
                text=[tr("{n}-mal direkt hintereinander.", n=n), tr("Die Reihenfolge sitzt.")],
                more=[tr("war dein Rekordtag: {commands}.", commands=record)],
                data={"first": first, "then": then, "n": n, "record": record})


def jahrgang(f):
    result = vintage(f)
    if not result:
        return None
    year, share = result
    return Page("jahrgang", tr("BEWÄHRT STATT NEU"), title=[tr("Dein Terminal-"), tr("Jahrgang:")], big=str(year),
                text=[tr("{share} deiner Werkzeugwahl sind", share=percent(share)), tr("Klassiker wie cat, grep oder less.")],
                rows=[(tr("klassisch"), f["classic"]), (tr("modern"), f["modern"])],
                more=[tr("rg, bat, fd und eza hätten"), tr("Zeit für dich.")] if share > 50 else [],
                data={"share": share, "formula": tr("Rechnung: 1991 + 35 × Anteil neuer Werkzeuge")})


def archive(f):
    found = f["archive"]["top"]
    if not found or found[0][1] < 10:
        return None
    name, n = found[0]
    return Page("archiv", tr("FLOHMARKT"), title=[tr("Aus dem Archiv")], big=f"{n}×",
                text=[tr("Dein meistgetippter Befehl aus allem,"), tr("was kein Datum hat."),
                      tr("Deshalb zählt es nicht für {year}.", year=f["year"])],
                rows=found[1:5], data={"name": name})


def memory(f):
    tip = next((HISTORY_TIPS[s] for s in ("bash", "zsh") if s in f["shells"]), [])
    early = dt.date.fromisoformat(f["first"]) > dt.date(f["year"], 1, 7)
    text = [tr("Davor gibt es keine datierte Spur.") if early else tr("Jeder rote Punkt ist ein Tag am Prompt.")]
    if tip:
        text.append(tr("So bleibt {year} erhalten:", year=f["year"] + 1))
    big = tr("{n} Tag.", n=f["days"]) if f["days"] == 1 else tr("{n} Tage.", n=f["days"])
    return Page("gedaechtnis", tr("GEDÄCHTNISLÜCKE"), title=[tr("Dein Terminal"), tr("erinnert sich an")],
                big=big, text=text, more=tip)


def versus(f):
    old = f.get("previous")
    if not old or not old["commands"]:
        return None
    change = round(100 * ((f["commands"] / f["days"]) / (old["commands"] / old["days"]) - 1))
    said = (tr("mehr Befehle je Tag am Prompt.") if change > 0 else
            tr("weniger Befehle je Tag am Prompt.") if change < 0 else tr("so viele Befehle je Tag wie zuvor."))
    return Page("vorjahr", tr("VORJAHR"), title=[tr("Gegen {year}", year=old["year"])],
                big=("+" if change > 0 else "±" if not change else "-") + percent(abs(change)), text=[said],
                rows=old["rows"],
                more=[tr("Tage mit History: {before_year}: {before}, {year}: {now}.", before_year=old["year"],
                         before=old["days"], year=f["year"], now=f["days"]),
                      tr("Balken zeigen die Anzahl, die Prozentzahl je Tag.")],
                data={"year": old["year"], "change": change})


def fleet(f):
    found = f.get("machines")
    if not found:
        return None
    rows = []
    for i, m in enumerate(sorted(found, key=lambda m: -m["commands"]), 1):
        group = m["group"] if m["calls"] >= MIN_CALLS and m["group_calls"] / m["calls"] >= TYPE_MIN_SHARE else None
        kind_name = "".join(types()[group][0]) if m["calls"] >= MIN_CALLS else ""
        rows.append((m["host"] or tr("Rechner {n}", n=i), m["commands"], kind_name))
    more = [tr("weitere: {n}", n=len(rows) - 4)] if len(rows) > 4 else []
    return Page("rechner", tr("MEHRERE RECHNER"), title=[tr("Deine Flotte")], big=str(len(rows)),
                text=[tr("Rechner im Einsatz")], rows=rows[:4], more=more,
                data={"total": tr("{n} Befehle zusammen", n=f["commands"]),
                      "note": tr("Rechnernamen nur mit --names.") if any(not m["host"] for m in found) else ""})


def extras(f):
    """Zahlen aus git und Journal, als Zeilen für den Kassenbon."""
    out = []
    g, apps, started = f.get("git"), f.get("flatpak"), f.get("boots")
    if g:
        out.append((since(f, tr("Commits"), g["since"]), g["commits"]))
        if g["with_agent"]:
            out.append((tr("davon mit Claude"), g["with_agent"]))
    if apps:
        out.append((since(f, tr("App-Updates"), apps["since"]), apps["updated"]))
    if started:
        out.append((since(f, tr("Neustarts"), started["since"]), started["boots"]))
    return out


def receipt(f):
    commands, days = tr("Befehle").capitalize(), tr("Tage").capitalize()
    sums = [(since(f, commands, f["first"]), f["commands"]), (days, f["days"]), (tr("Zeichen"), f["characters"]),
            ("sudo", f["sudo"]), ("Pipes", f["pipes"]), (tr("Längste Zeile"), f["longest"])]
    if f["packages"]:
        start = f["packages"]["since"]
        sums += [(since(f, tr("Pakete neu"), start), f["packages"]["installed"]),
                 (since(f, tr("Updates"), start), f["packages"]["upgraded"])]
    more = extras(f)
    return Page("bon", tr("ZUM MITNEHMEN"), title=["HISTREEL"], rows=f["top"][:6 if more else 8], more=sums + more,
                text=[tr("Umtausch ausgeschlossen.")], data={"extras": len(more)})


def commits(f):
    g = f.get("git")
    if not g or not g["commits"]:
        return None
    total, agent = g["commits"], g["with_agent"]
    mine = total - agent
    where = (tr("in {n} Repos seit dem {day}", n=g["repos"], day=day(g["since"])) if g["repos"]
             else tr("seit dem {day}", day=day(g["since"])))
    title = ([tr("Du hast nicht"), tr("allein gebaut.")] if agent > mine else [tr("Und dann"), tr("war da git.")])
    more = [tr("Jeder {n}. Commit ist ganz deiner.", n=round(total / mine))] if agent > mine > 0 else []
    return Page("commits", "COMMITS", title=title, big=str(total), text=["Commits", where],
                rows=[(tr("mit Claude"), agent), (tr("von Hand"), mine)] if agent else [], more=more,
                data={"hand": max(1, round(100 * mine / total)) if mine else 0, "agent": agent > mine})


def machine(f):
    started, apps = f.get("boots"), f.get("flatpak")
    if not started and not apps:
        return None
    if started:
        hours_ = started["longest_hours"]
        number = str(round(hours_ / 24, 1)) if i18n.LANG == "en" else str(round(hours_ / 24, 1)).replace(".", ",")
        big, label = str(started["boots"]), tr("Neustart") if started["boots"] == 1 else tr("Neustarts")
        text = [tr("Längster Lauf am Stück: {hours} Stunden,", hours=hours_), tr("also {days} Tage.", days=number)]
    else:
        big, label, text = str(apps["updated"]), tr("Flatpak-Updates"), []
    rows = [(tr("aktualisiert"), apps["updated"]), (tr("installiert"), apps["installed"]),
            (tr("entfernt"), apps["removed"])] if apps else []
    begin = min(s["since"] for s in (started, apps) if s)
    late = dt.date.fromisoformat(begin) > dt.date(f["year"], 1, 7)
    return Page("maschine", tr("MASCHINE"), title=[tr("Und der"), tr("Rechner so?")], big=big, text=[label, *text],
                rows=rows, more=[tr("dazu {n}-mal Laufzeitumgebungen", n=apps["runtimes"])] if apps else [],
                data={"note": tr("Journal reicht zurück bis zum {day}", day=day(begin)) if late else ""})


def advice(f):
    found = habit_tips(f.get("habits"))[:3]
    if not found:
        return None
    count = (tr("Ein Ding"), tr("Zwei Dinge"), tr("Drei Dinge"))[len(found) - 1]
    return Page("tipps", tr("TIPPS"), title=[count, tr("für {year}.", year=f["year"] + 1)],
                rows=[(t.big, t.head, t.rows) for t in found], data={"note": tr("Sicherheit prüft die TUI unter 4 Tipps.")})


PAGES = (cover, numbers, top, week, kind, ritual, jahrgang, archive, memory, versus, fleet, commits, machine, advice,
         receipt)


def build(f):
    return [remix.apply(page, f) for page in (make(f) for make in PAGES) if page]
