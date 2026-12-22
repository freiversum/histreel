"""Remix: zwei weitere Fassungen der Sprüche je Seite. Zahlen und Befunde bleiben."""
from .i18n import percent, tr

COUNT = 3       # die Fassung aus story.py und zwei hier


def _cover(page, d, f):
    return [dict(text=[tr('Zurückspulen: {year}.', year=f['year']), tr('Alles Getippte, neu aufgerollt.')]),
            dict(text=[tr('Film ab für {year}.', year=f['year']), tr('Die Hauptrolle: dein Prompt.')])]


def _zahlen(page, d, f):
    return [dict(text=[tr('{n} Zeichen, selbst getippt.', n=f['characters']), tr('Die Tastatur meldet Überstunden.')][:len(page.text)]),
            dict(text=[tr('Zusammen {n} Zeichen.', n=f['characters']), tr('Tab hat hoffentlich geholfen.')][:len(page.text)])]


def _top(page, d, f):
    return [dict(title=[tr('Dauerbrenner')]),
            dict(title=[tr('Dein Kader')])]


def _uhr(page, d, f):
    return [dict(text=[tr('{n}-mal Enter in dieser Stunde.', n=d['n'])],
                 more=[tr('{n} Befehle nach Mitternacht.', n=d['night']), tr('Da schläft sonst nur der Cron.')] if d['night'] else [tr('Nachts blieb alles still.'), tr('Der Cursor blinkte allein.')]),
            dict(text=[tr('Da glüht die Tastatur: {n}-mal.', n=d['n'])],
                 more=[tr('Nachtschicht: {n}-mal Enter.', n=d['night']), tr('Der Lüfter hat es gehört.')] if d['night'] else [tr('Von 0 bis 5 Uhr: Funkstille.'), tr('Vorbildlich.')])]


def _typ(page, d, f):
    return {
        'packages': [dict(text=[tr('{n}-mal Pakete angefasst.', n=d['n']), tr('Die Spiegelserver'), tr('kennen deinen Namen.')]),
            dict(text=[tr('Paketverwaltung: {n}-mal.', n=d['n']), tr('Irgendwo wartet immer'), tr('noch ein Update.')])],
        'remote': [dict(text=[tr('{n}-mal in die Ferne.', n=d['n']), tr('Zu Hause bist du,'), tr('wo ssh hinzeigt.')]),
            dict(text=[tr('Ferngespräche: {n}.', n=d['n']), tr('Port 22 und du,'), tr('das hält.')])],
        'build': [dict(text=[tr('{n}-mal angeworfen.', n=d['n']), tr('Der Lüfter kennt'), tr('dich beim Vornamen.')]),
            dict(text=[tr('Gebaut, gestartet: {n}-mal.', n=d['n']), tr('Warnungen sind'), tr('auch nur Meinungen.')])],
        'git': [dict(text=[tr('{n}-mal festgehalten.', n=d['n']), tr('Deine Vergangenheit'), tr('hat Hashes.')]),
            dict(text=[tr('Git und Co.: {n}-mal.', n=d['n']), tr('Commit, push,'), tr('durchatmen.')])],
        'files': [dict(text=[tr('{n}-mal Dateien bewegt.', n=d['n']), tr('Irgendwo wird es'), tr('schon liegen.')]),
            dict(text=[tr('Umzüge: {n}.', n=d['n']), tr('Ordnung ist eine'), tr('Daueraufgabe.')])],
        'containers': [dict(text=[tr('{n}-mal in der Kiste.', n=d['n']), tr('Was kaputtgeht,'), tr('wird neu gestartet.')]),
            dict(text=[tr('Container und VMs: {n}.', n=d['n']), tr('Echte Hardware'), tr('ist auch nur Theorie.')])],
        'editors': [dict(text=[tr('{n}-mal den Editor auf.', n=d['n']), tr('Und jedes Mal'), tr('wieder rausgefunden.')]),
            dict(text=[tr('Editor-Starts: {n}.', n=d['n']), tr('Konfigurieren zählt'), tr('auch als Schreiben.')])],
        None: [dict(text=[tr('Kein Schwerpunkt:'), tr('du kannst einfach alles.')]),
            dict(text=[tr('Schweizer Taschenmesser,'), tr('Ausführung Terminal.')])],
    }[d['group']]


def _ritual(page, d, f):
    return [dict(text=[tr('Schon {n}-mal genau so.', n=d['n']), tr('Muskelgedächtnis.')],
                 more=[tr('lief am meisten: {commands}.', commands=d['record'])]),
            dict(text=[tr('{n}-mal im Doppelpack.', n=d['n']), tr('Das eine nie ohne das andere.')],
                 more=[tr('brachte den Rekord: {commands}.', commands=d['record'])])]


def _jahrgang(page, d, f):
    return [dict(text=[tr('{share} greifen zum Bewährten:', share=percent(d['share'])), tr('grep, cat, less und Freunde.')],
                 more=[tr('rg und fd warten geduldig.'), tr('Noch.')] if page.more else []),
            dict(text=[tr('Klassikeranteil: {share}.', share=percent(d['share'])), tr('Werkzeug mit Patina.')],
                 more=[tr('eza schickt eine Postkarte.'), tr('ls sagt: keine Zeit.')] if page.more else [])]


def _archiv(page, d, f):
    return [dict(text=[tr('Der Dauergast im alten Bestand,'), tr('leider ohne Datum.'), tr('Für {year} zählt er nicht.', year=f['year'])]),
            dict(text=[tr('Aus der Kiste ganz hinten:'), tr('oft getippt, nie datiert.'), tr('{year} bleibt davon unberührt.', year=f['year'])])]


def _gedaechtnis(page, d, f):
    return [dict(text=[tr('Älteres hat die Shell vergessen.') if f['first'] > f'{f["year"]}-01-07' else tr('Rot heißt: du warst da.'), *page.text[1:]]),
            dict(text=[tr('Vorher: Filmriss.') if f['first'] > f'{f["year"]}-01-07' else tr('Ein Punkt je Tag im Terminal.'), *page.text[1:]])]


def _vorjahr(page, d, f):
    return [dict(text=[tr('Tempo angezogen, je Tag.') if d['change'] > 0 else tr('Etwas ruhiger, je Tag.') if d['change'] < 0 else tr('Punktgleich, je Tag.')]),
            dict(text=[tr('Je Tag mehr auf der Uhr.') if d['change'] > 0 else tr('Je Tag kürzer getreten.') if d['change'] < 0 else tr('Je Tag exakt wie zuvor.')])]


def _commits(page, d, f):
    return [dict(title=[tr('Zu zweit'), tr('am Werk.')] if d['agent'] else [tr('Fein'), tr('versioniert.')]),
            dict(title=[tr('Teamarbeit,'), tr('sozusagen.')] if d['agent'] else [tr('Alles'), tr('festgehalten.')])]


def _maschine(page, d, f):
    return [dict(title=[tr('Blick in den'), tr('Maschinenraum')]),
            dict(title=[tr('Die Kiste'), tr('hat auch gezählt.')])]


def _bon(page, d, f):
    return [dict(text=[tr('Keine Rückgabe ohne History.')]),
            dict(text=[tr('Danke für Ihren Befehl.')])]


PAGES = {"cover": _cover, "zahlen": _zahlen, "top": _top, "uhr": _uhr, "typ": _typ, "ritual": _ritual, "jahrgang": _jahrgang, "archiv": _archiv, "gedaechtnis": _gedaechtnis, "vorjahr": _vorjahr, "commits": _commits, "maschine": _maschine, "bon": _bon}


def apply(page, f):
    """Ersetzt die Sprüche der Seite durch die in f["remix"] gewählte Fassung."""
    pick = f.get("remix", {}).get(page.name, 0) % COUNT
    if pick and page.name in PAGES:
        for key, value in PAGES[page.name](page, page.data, f)[pick - 1].items():
            setattr(page, key, value)
    return page
