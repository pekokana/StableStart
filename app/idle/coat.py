"""Coat colour genetics + SVG icon.

Simplified loci: Extension (E/e: black pigment), Agouti (A/a: bay vs
black), Grey (G/g: dominant, greys out), Cream (Cr: dilutes).
Genotype is inherited allele-by-allele from sire/dam.
"""
import random
from dataclasses import dataclass, field

COATS = {
    "black":  ("青毛", "#2b2320", "#171310"),
    "bay":    ("鹿毛", "#7a4a28", "#2b1c10"),
    "chestnut": ("栗毛", "#a05a2c", "#7a3f1c"),
    "grey":   ("芦毛", "#c9c9c9", "#8a8a8a"),
    "palomino": ("月毛", "#d9b36c", "#f2e3bb"),
    "buckskin": ("河原毛", "#c2a15c", "#2b1c10"),
}

@dataclass
class CoatGenotype:
    extension: tuple = ("E", "e")
    agouti: tuple = ("A", "a")
    grey: tuple = ("g", "g")
    cream: tuple = ("n", "n")

    @classmethod
    def random(cls, rng):
        pick = lambda a, b, p: (a if rng.random() < p else b,
                                 a if rng.random() < p else b)
        return cls(pick("E","e",0.7), pick("A","a",0.6),
                   pick("G","g",0.08), pick("Cr","n",0.06))

    def inherit(self, other, rng):
        mix = lambda x, y: (rng.choice(x), rng.choice(y))
        return CoatGenotype(mix(self.extension, other.extension),
                            mix(self.agouti, other.agouti),
                            mix(self.grey, other.grey),
                            mix(self.cream, other.cream))

    @property
    def phenotype(self):
        if "G" in self.grey:
            return "grey"
        if "E" not in self.extension:
            return "palomino" if "Cr" in self.cream else "chestnut"
        if "A" in self.agouti:
            return "buckskin" if "Cr" in self.cream else "bay"
        return "black"

    @property
    def label(self):
        return COATS[self.phenotype][0]

def coat_svg(genotype: CoatGenotype, size=64, blaze=False) -> str:
    _, body, mane = COATS[genotype.phenotype]
    blaze_path = '<path d="M46 14 L50 30 L44 30 Z" fill="#f5f0e6"/>' if blaze else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
            f'viewBox="0 0 64 64"><ellipse cx="32" cy="38" rx="20" ry="11" fill="{body}"/>'
            f'<path d="M44 32 L54 14 L58 16 L50 34 Z" fill="{body}"/>'
            f'<path d="M46 30 L54 12 L57 13 L50 32 Z" fill="{mane}"/>'
            f'<path d="M14 34 Q6 40 8 52 L12 52 Q12 42 17 38 Z" fill="{mane}"/>'
            f'<rect x="20" y="46" width="4" height="14" fill="{body}"/>'
            f'<rect x="40" y="46" width="4" height="14" fill="{body}"/>'
            f'{blaze_path}</svg>')
