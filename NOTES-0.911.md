# Virtuoso Android 0.911 — Porsche Edition (correctif interface)

Base : sources 0.910.

- Ancien en-tête masqué uniquement dans les trois vues de bibliothèque : Artistes, Albums, albums d’un artiste. Conserve l’ancien bandeau sur la vue Lecture et les autres pages.
- Synchronisation de la surbrillance de la pilule avec la vue réellement active : Artistes ou Albums (y compris `allalbums` et `albums`). Recalcul après insertion DOM / reflow, sans toucher aux gestionnaires du glissement.
- Moteurs audio, UPnP/DLNA, USB DAC, backend non modifiés.
- À vérifier sur Xiaomi Pad 6S Pro : surbrillance Albums, surbrillance Artistes, geste glissé avec sélection au relâchement, bandeau conservé sur Lecture.

Validation statique uniquement : les essais tactiles et compilation Android sont à réaliser sur la tablette.
