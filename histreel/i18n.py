"""Deutsch und Englisch. Deutsch ist die Quelle: tr() bekommt den deutschen Satz
und liefert ihn in der gewählten Sprache. Fehlt eine Übersetzung, schlägt ein
Test fehl."""
import datetime as dt
import os

from .i18n_en import EN

LANGUAGES = ("de", "en")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
LANG = "de"


def detect(env=None):
    """Sprache aus LC_ALL, LC_MESSAGES oder LANG; alles außer Deutsch wird Englisch."""
    env = os.environ if env is None else env
    value = env.get("LC_ALL") or env.get("LC_MESSAGES") or env.get("LANG") or ""
    return "de" if value.lower().startswith("de") else "en"


def set_language(code):
    global LANG
    LANG = code if code in LANGUAGES else "en"


def tr(german, **values):
    text = german if LANG == "de" else EN.get(german, german)
    return text.format(**values) if values else text


def plural(n, one, many):
    return f"{n} {tr(one) if n == 1 else tr(many)}"


def day(iso):
    d = dt.date.fromisoformat(iso)
    return d.strftime("%d.%m.") if LANG == "de" else f"{MONTHS[d.month - 1]} {d.day}"


def span(first, last):
    return f"{day(first)}–{day(last)}" if LANG == "de" else f"{day(first)} – {day(last)}"


def clock(hour):
    return f"{hour} Uhr" if LANG == "de" else f"{hour}:00"


def percent(n):
    return f"{n} %" if LANG == "de" else f"{n}%"


def weekdays():
    return tr("Mo Di Mi Do Fr Sa So").split()
