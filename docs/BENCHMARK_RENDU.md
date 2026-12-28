# Mesures de rendu — phase 13

Machine : Ryzen 5 3600, 16 Go de RAM, RTX 3060 Ti 8 Go, FFmpeg 9.0.1. Mesures du 28/12/2026.

## 1. Où passe le temps du rendu

Même extrait de 6 s (`Candy King 1 in 7.5 billion`, 2304×1440, 60 i/s), une seule mesure par ligne.

| Rendu | Temps | Taille |
|---|---|---|
| Ancien style complet (panda, flou, zooms), libx264 | 10,3 s | 6,0 Mo |
| Ancien style complet, carte graphique | 9,0 s | 13,3 Mo |
| Ancien style sans panda, carte graphique | 7,8 s | 12,4 Mo |
| Prototype simple, libx264 | 5,1 s | 4,9 Mo |
| Prototype simple, carte graphique | 3,1 s | 12,4 Mo |

Conclusion : les filtres d'image (panda, flou, zooms) coûtent plus que l'encodage. Changer seulement
d'encodeur fait peu gagner. Similarité entre les deux encodages du prototype : SSIM 0,994.

## 2. Style « accroche simple » dans l'application

Trois rushes de Dragon Egg Escape, traités l'un après l'autre par le worker, IA comprise.

| Rush | Durée du short | Import | IA | Rendu | Contrôle | Total | Coût |
|---|---|---|---|---|---|---|---|
| Quick steal and escape | 7,2 s | 0,1 s | 10,0 s | 2,7 s | 0,7 s | **13,5 s** | 0,018 $ |
| Guardian right behind you | 13,0 s | 0,2 s | 12,5 s | 5,0 s | 1,1 s | **18,9 s** | 0,022 $ |
| Candy King 1 in 7.5 billion | 7,5 s | 0,6 s | 10,7 s | 2,8 s | 0,7 s | **14,9 s** | 0,018 $ |

Volume mesuré : -14,1 à -14,5 LUFS. Aucun contrôle qualité en alerte.

À titre de repère, l'ancien parcours prenait en moyenne 147 s de montage et 158 s d'analyse, mais
pour des extraits de 75 s environ : les deux parcours ne se comparent pas directement.

### Avec musique et recherche précise de la chute (même jour)

| Rush | Durée | Total | Coût |
|---|---|---|---|
| Candy King 1 in 7.5 billion | 7,5 s | 25,7 s | 0,032 $ |
| Guardian right behind you | 11,8 s | 26,1 s | 0,034 $ |
| Quick steal and escape | 7,0 s | 24,8 s | 0,032 $ |

Sans la recherche précise, la chute choisie par l'IA était en retard de 0,3 à 0,7 s sur l'image. Avec
elle, l'écart constaté sur ces trois rushes est d'environ 0,1 s ou moins. Changer seulement le texte
ou la musique ne rappelle pas l'IA.

Le poste principal est maintenant l'appel à l'IA (environ 70 % du total).
