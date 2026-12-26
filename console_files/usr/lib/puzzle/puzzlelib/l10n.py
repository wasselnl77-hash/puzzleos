"""The installer's texts in the chosen language: /usr/lib/puzzle/pzl10n.py, the same as the desktop uses."""
try:
    from pzl10n import N_, tr, use
except ImportError:  # no catalog tool: English
    def N_(text):
        return text

    def tr(text):
        return text

    def use(language=None):
        pass
