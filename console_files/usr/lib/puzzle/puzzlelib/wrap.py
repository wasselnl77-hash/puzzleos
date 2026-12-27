"""fit() of the pz tools, which the console has in /usr/lib/puzzle/pz."""
import sys

sys.path.append("/usr/lib/puzzle/pz")
try:
    from pzlib.wrap import fit
except ImportError:
    def fit(text, stream, command=False):
        return text
