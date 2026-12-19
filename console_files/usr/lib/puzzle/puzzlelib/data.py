"""Choices shown to the user."""
import os

# (label, console keymap for /etc/vconsole.conf, X11 layout, X11 variant)
KEYBOARDS = [
    ("German (QWERTZ)", "de", "de", ""),
    ("US English", "us", "us", ""),
    ("UK English", "uk", "gb", ""),
    ("German, no dead keys", "de-latin1-nodeadkeys", "de", "nodeadkeys"),
    ("Swiss German", "sg", "ch", ""),
    ("French (AZERTY)", "fr", "fr", ""),
    ("Spanish", "es", "es", ""),
    ("Italian", "it", "it", ""),
    ("Dutch", "nl", "nl", ""),
    ("Polish", "pl2", "pl", ""),
    ("Portuguese", "pt-latin1", "pt", ""),
    ("Portuguese (Brazil)", "br-abnt2", "br", ""),
    ("Swedish", "sv-latin1", "se", ""),
    ("Norwegian", "no", "no", ""),
    ("Danish", "dk-latin1", "dk", ""),
    ("Finnish", "fi", "fi", ""),
    ("Czech", "cz", "cz", ""),
    ("Turkish", "trq", "tr", ""),
    ("Russian", "ru", "ru", ""),
]

# (label, locale, suggested keyboard index, suggested time zone)
LANGUAGES = [
    ("English (United States)", "en_US.UTF-8", 1, "America/New_York"),
    ("English (United Kingdom)", "en_GB.UTF-8", 2, "Europe/London"),
    ("Deutsch (Deutschland)", "de_DE.UTF-8", 0, "Europe/Berlin"),
    ("Deutsch (Schweiz)", "de_CH.UTF-8", 4, "Europe/Zurich"),
    ("Deutsch (Oesterreich)", "de_AT.UTF-8", 0, "Europe/Vienna"),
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
