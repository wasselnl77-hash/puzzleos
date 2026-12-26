"""Choices shown to the user."""
import os

from .l10n import N_

# (label, console keymap for /etc/vconsole.conf, X11 layout, X11 variant)
KEYBOARDS = [
    (N_("German (QWERTZ)"), "de", "de", ""),
    (N_("US English"), "us", "us", ""),
    (N_("UK English"), "uk", "gb", ""),
    (N_("German, no dead keys"), "de-latin1-nodeadkeys", "de", "nodeadkeys"),
    (N_("Swiss German"), "sg", "ch", ""),
    (N_("French (AZERTY)"), "fr", "fr", ""),
    (N_("Spanish"), "es", "es", ""),
    (N_("Italian"), "it", "it", ""),
    (N_("Dutch"), "nl", "nl", ""),
    (N_("Polish"), "pl2", "pl", ""),
    (N_("Portuguese"), "pt-latin1", "pt", ""),
    (N_("Portuguese (Brazil)"), "br-abnt2", "br", ""),
    (N_("Swedish"), "sv-latin1", "se", ""),
    (N_("Norwegian"), "no", "no", ""),
    (N_("Danish"), "dk-latin1", "dk", ""),
    (N_("Finnish"), "fi", "fi", ""),
    (N_("Czech"), "cz", "cz", ""),
    (N_("Turkish"), "trq", "tr", ""),
    (N_("Russian"), "ru", "ru", ""),
]

# (label, locale, suggested keyboard index, suggested time zone)
LANGUAGES = [
    ("English (United States)", "en_US.UTF-8", 1, "America/New_York"),
    ("English (United Kingdom)", "en_GB.UTF-8", 2, "Europe/London"),
    ("Deutsch (Deutschland)", "de_DE.UTF-8", 0, "Europe/Berlin"),
    ("Deutsch (Schweiz)", "de_CH.UTF-8", 4, "Europe/Zurich"),
    ("Deutsch (Österreich)", "de_AT.UTF-8", 0, "Europe/Vienna"),
    ("Francais", "fr_FR.UTF-8", 5, "Europe/Paris"),
    ("Espanol", "es_ES.UTF-8", 6, "Europe/Madrid"),
    ("Italiano", "it_IT.UTF-8", 7, "Europe/Rome"),
    ("Nederlands", "nl_NL.UTF-8", 8, "Europe/Amsterdam"),
    ("Polski", "pl_PL.UTF-8", 9, "Europe/Warsaw"),
    ("Portugues (Portugal)", "pt_PT.UTF-8", 10, "Europe/Lisbon"),
    ("Portugues (Brasil)", "pt_BR.UTF-8", 11, "America/Sao_Paulo"),
    ("Svenska", "sv_SE.UTF-8", 12, "Europe/Stockholm"),
    ("Turkce", "tr_TR.UTF-8", 17, "Europe/Istanbul"),
]


# the regions of the time zone menu; tui.py shows them through tr(), the zone keeps its English name
REGIONS = (N_("Africa"), N_("America"), N_("Antarctica"), N_("Arctic"), N_("Asia"), N_("Atlantic"), N_("Australia"),
           N_("Europe"), N_("Indian"), N_("Pacific"))


def time_zones(root="/usr/share/zoneinfo"):
    """{region: [city, ...]} from zone.tab (zone1970.tab leaves out cities such as Amsterdam, Stockholm and Oslo)."""
    zones = set()
    try:
        with open(os.path.join(root, "zone.tab")) as f:
            for line in f:
                if line.startswith("#") or not line.strip():
                    continue
                parts = line.rstrip("\n").split("\t")
                if len(parts) >= 3:
                    zones.add(parts[2])
    except OSError:
        pass
    if not zones:
        zones = {"UTC"}
    zones.add("UTC")
    res = {}
    for z in sorted(zones):
        region, _, city = z.partition("/")
        res.setdefault(region if city else "UTC", []).append(city or "UTC")
    return res
