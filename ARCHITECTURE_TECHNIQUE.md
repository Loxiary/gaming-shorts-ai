# Gaming Shorts AI — Architecture technique

**Version :** 2.0 — 28 décembre 2026
**Principe :** faire évoluer l'application existante (version 0.12.0), sans la réécrire.

Les solutions décrites comme « pistes » ne sont pas décidées : elles sont retenues après prototype et
mesure. Le besoin fonctionnel est défini dans `CAHIER_DES_CHARGES.md`, qui prime.

> **Avancement au 28/12/2026 (version 0.13.0).** Le parcours « accroche simple » (`hook_short`) est en
> place : `services/rushes.py`, `render/hook_plan.py`, `render/hook_render.py`,
> `workers/pipeline/hook.py`. Il couvre l'import local (section 4), une première forme du plan de
> montage (section 5) et le rendu rapide (section 7). Les constats ci-dessous sur la V1 restent vrais
> pour le parcours YouTube, qui n'a pas été modifié. Mesures : `docs/BENCHMARK_RENDU.md`.

## 1. État actuel

```text
Navigateur ──► Frontend React/TypeScript (Vite, 127.0.0.1:5173)
                   │  /api
                   ▼
              API FastAPI (127.0.0.1:8000) ──► SQLite (WAL) dans GSA_DATA_DIR
                                                   ▲
              Worker (processus séparé) ───────────┘  un job à la fois
```

| Domaine | Solution en place |
|---|---|
| Backend | Python 3.13, FastAPI, Pydantic, SQLAlchemy, Alembic (migrations 0001 à 0014) |
| Frontend | React, TypeScript, Vite, TanStack Query |
| Média | FFmpeg / ffprobe, sous-titres ASS (libass) |
| Transcription | faster-whisper large-v3-turbo, sur GPU |
| IA | Claude Sonnet 5.5, sorties structurées, coût vérifié avant chaque appel |
| Audio local | PANNs (musique), Demucs (séparation), Piper (voix) |
| Image locale | YuNet (position des visages, sans identité) |

Jobs existants : `ingest_youtube`, `analyze_clips`, `render_clip`. Leurs étapes sont persistées et
reprenables ; leur détail est dans `README.md`.

Machine : Ryzen 5 3600, 16 Go de RAM, RTX 3060 Ti 8 Go, dont 4 à 5 Go réellement libres quand les
applications de bureau tournent.

## 2. Ce que la nouvelle direction change

| Hypothèse de la V1 dans le code | Emplacement | Évolution |
|---|---|---|
| Durée fixe de 61 à 90 s | `models/analysis.py` (`MIN_CLIP_SECONDS`, `MAX_CLIP_SECONDS`), `analysis/candidates.py`, `render/ffmpeg_render.py`, `pipeline/render.py`, libellés | Limites lues dans le profil, puis la campagne |
| Une source est une vidéo YouTube | `pipeline/ingest.py`, `services/imports.py`, `source_urls.py` | Ajouter un import de fichiers locaux |
| Un rendu vient d'un seul extrait d'une seule source | `models/render.py` (`candidate_id`, `start_seconds`, `end_seconds`) | Liste de plans issus de plusieurs rushes |
| Une vidéo contient de la parole | `candidates.py`, sous-titres | Repères visuels et sonores quand il n'y a pas de parole |
| Double version anglais / français | `pipeline/render.py`, `services/renders.py` | Langue donnée par la campagne |
| Panda, réactions et voix activés | profils, `render/editorial.py` | Désactivés par défaut |
| Prompts centrés sur le gaming | `analysis/judge.py`, `render/editorial.py` | Contexte fourni par le profil et la campagne |
| Textes pour TikTok et YouTube | `services/publication.py` | Ajouter Instagram et les règles du brief |

## 3. Architecture cible

```text
Brief PDF ──► Extraction IA ──► Fiche campagne validée par l'utilisateur
                                         │
Rushes locaux / YouTube ──► Import ──► Analyse ──► meilleure version (IA)
                                                                        │
              Export ◄── VALIDATION ◄── Contrôle ◄── Montage ◄──────────┘
                 │
                 └──► Textes par plateforme ──► publication manuelle ──► résultats saisis
```

Règles de conception :
- Conserver un seul worker et SQLite tant qu'une mesure ne justifie pas autre chose.
- Les règles d'une campagne sont des **données validées**, jamais du code par marque.
- Un rendu garde une copie du profil et de la campagne utilisés, pour rester reproductible.
- Les modules proches de 700 lignes (`pipeline/render.py`, `pipeline/analyze.py`) sont découpés
  lorsqu'ils sont modifiés en profondeur.

## 4. Import de fichiers locaux

Nouveau job `ingest_local` [nom proposé], qui réutilise `probing_media`, `extracting_audio` et
`transcribing`.

- Contrôler extension, contenu réel (ffprobe), taille et espace disque.
- Nom de fichier interne généré ; aucun chemin fourni par l'utilisateur utilisé tel quel.
- Écriture en flux vers un fichier temporaire, puis renommage.
- Empreinte du fichier pour détecter les doublons.
- Absence de piste audio ou de parole : cas normal, pas une erreur.
- Traiter la rotation, les cadences variables et les formats verticaux ou carrés.

## 5. Plan de montage

Introduire un plan de montage structuré et versionné, indépendant du moteur de rendu :

- `clips` : source, début, fin, vitesse, cadrage ;
- `texts` : rôle (accroche, sous-titre, CTA), contenu, moment, zone ;
- `overlays` : logo, écran de fin, barre de progression ;
- `audio` : sons conservés, bruitages, volumes, fondus ;
- `effects` : type, moment, raison ;
- format, langue, durée et version du schéma.

Le LLM propose ce plan ; le code le valide et corrige durées, chevauchements et zones. Il ne fournit
jamais de commande. Les sorties structurées de l'API refusent un schéma trop complexe : garder le
schéma envoyé à l'IA simple, sans champ optionnel ni union (contrainte déjà rencontrée en V1).

## 6. Qualité du rendu : pistes à comparer

| Sujet | Limite actuelle | Pistes |
|---|---|---|
| Émojis et animations | libass affiche les émojis en monochrome | Images d'émojis incrustées par FFmpeg ; textes prérendus en images transparentes ; moteur de rendu web |
| Polices | Polices de Windows | Polices à licence libre embarquées |
| Cadrage | Suivi du visage uniquement (YuNet) | Zone d'intérêt donnée par l'IA sur les images clés ; mouvement ; suivi d'objet léger |
| Rythme | Coupes calées sur les phrases | Coupes sur l'action, les pics sonores et les changements de scène ; retrait des temps morts |
| Son | Effets synthétisés, mixage par règles | Banque de bruitages sous licence ; contrôle du niveau par passage |

Pour chaque sujet : prototype court, mêmes rushes, comparaison avant/après montrée à l'utilisateur.
Un moteur de rendu web n'est adopté que si le gain visuel justifie sa dépendance, sa licence et son
temps de calcul.

### Zone sûre
Une constante unique décrit la zone visible commune à TikTok, Shorts et Reels. Tous les textes, logos
et QR codes passent par elle. Ses valeurs sont vérifiées sur de vraies publications, puis datées.

## 7. Vitesse

Référence : moyennes en base au 28/12/2026 (83 montages, 15 analyses, 8 imports).

| Étape | Moyenne | Piste, par ordre de priorité |
|---|---|---|
| `rendering` | 95 s (65 % du montage) | Tous les profils utilisent `libx264`. Comparer avec `h264_nvenc`, déjà pris en charge ; mesurer le coût des filtres (flou, zoom, textes) |
| `scoring_candidates` | 98 s (62 % de l'analyse) | Extraits évalués **un par un** : appels parallèles limités, présélection locale |
| `preparing_proxy` | 50 s, jusqu'à 247 s | Éviter la copie pour un rush court ; décodage matériel |
| `preparing_audio` | 29 s, jusqu'à 94 s | Demucs tourne sur le processeur, seulement si une musique est détectée : essayer le GPU ; ignorer l'étape pour un rush dont le son est fourni par la marque |
| `transcribing` | 80 s | Ignorer la transcription d'un rush sans parole |
| `creating_editorial_plan` | 11 s | Garder un seul plan par short |

Le gain de NVENC n'est pas acquis : si les filtres, exécutés sur le processeur, dominent, changer
d'encodeur aura peu d'effet. **Mesurer avant de modifier.**

Avec des appels parallèles, le plafond de dépense doit rester garanti : réserver le coût estimé de
chaque appel avant de l'envoyer.

### Mesure
- Conserver un jeu de rushes de référence local, non versionné.
- Script de mesure reproductible : temps par étape, taille, qualité, RAM et VRAM.
- Enregistrer les résultats dans `docs/BENCHMARK_RENDU.md`.

### Aperçu
Rendu basse définition depuis le même plan de montage, pour choisir une version avant le rendu final.

## 8. Campagnes

Entités envisagées, créées seulement à la phase qui en a besoin :

| Entité | Rôle | Phase |
|---|---|---|
| `render_clips` | Plans d'un montage multi-rushes | 14 |
| `campaigns` (en place) | Fiche complète en JSON (règles, citations, contrôles), liens, images, statut | 15 |
| `accounts` | Nom, plateforme, thème, langue ; aucun secret | 16 |
| `publications` | Lien, date, statut, gain | 17 |
| `publication_metrics` | Relevés de vues, rétention, engagement | 17 |

> En place depuis la version 0.14.0 : `app/campaigns/` (lecture et conformité),
> `services/campaigns.py`, migration 0015. Une seule table suffit : les règles sont toujours lues et
> modifiées avec leur fiche.

### Extraction du brief
1. Lire localement le texte et les liens du PDF.
2. Envoyer le contenu à l'IA avec un schéma strict.
3. Vérifier que chaque citation existe réellement dans le document.
4. Présenter la fiche à l'utilisateur, qui corrige et valide.

Le PDF est une source non fiable : son texte ne peut déclencher ni téléchargement, ni ouverture de
lien, ni action. Avertir que son contenu est envoyé à l'API et permettre la saisie manuelle.

### Moteur de conformité
Contrôles exécutés par le code quand c'est possible : présence et ordre des mentions et hashtags,
nom exact, durée du QR code, présence du logo, langue, lien confidentiel absent. Les jugements
subjectifs (ton, chute tenue) sont évalués par l'IA et présentés comme des estimations. Le reste est
marqué « à faire » ou « non vérifiable ».

## 9. Sécurité et confidentialité

- Écoute sur `127.0.0.1` uniquement ; clé API dans `.env` uniquement ; jamais dans les journaux.
- Aucun mot de passe de réseau social stocké.
- Liens confidentiels marqués et filtrés de tous les textes à publier.
- `references_files/` et les éléments fournis par les marques ne sont pas versionnés.
- Aucune commande construite à partir d'un texte d'IA, d'un PDF ou d'un nom de fichier.
- Aucun contournement de DRM, d'accès ou de protection.

## 10. Contrôle qualité

Existant : durée, résolution, codecs, lecture complète, synchronisation, volume, saturation.

À ajouter : durée selon le profil ou la campagne, textes dans la zone sûre et sans chevauchement,
accroche présente au début, logo et écran de fin, QR code réellement décodable, images noires ou
figées involontaires.

Seul un défaut technique critique bloque l'export.

## 11. Tests

- Tests unitaires et d'intégration à chaque changement, avec FFmpeg réel et IA simulée.
- Fichiers synthétiques : vertical, carré, sans audio, sans parole, très court, cadence variable.
- Tests d'extraction de brief avec des documents fictifs, sans lien privé.
- Tests de non-régression sur les projets et profils existants.
- La qualité visuelle est validée par l'utilisateur sur des rendus réels, pas seulement par les tests.

## 12. Migrations

- Sauvegarder la base avant toute migration.
- Conserver projets, profils, rendus et exports ; un ancien rendu garde ses réglages d'origine.
- Ne pas appliquer les nouveaux réglages par défaut aux profils existants sans l'annoncer.
- Avancer une migration à la fois, avec test sur une copie de la base réelle.
