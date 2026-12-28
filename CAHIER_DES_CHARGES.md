# Gaming Shorts AI — Cahier des charges fonctionnel

**Version :** 2.0 — 28 décembre 2026
**Statut :** nouvelle direction validée avec l'utilisateur. Remplace la version 1.0 du 10 novembre 2026
(consultable dans Git, commit `c7afd73`).

Repères utilisés dans ce document :
- **[Décidé]** : choix explicite de l'utilisateur.
- **[Proposé]** : valeur ou solution suggérée, à confirmer par la mesure ou par l'utilisateur.
- **[Existant]** : déjà présent dans l'application (version 0.12.0).

## 1. Objectif

Produire rapidement, sur un PC Windows local, des vidéos verticales de qualité professionnelle pour
**TikTok, YouTube Shorts et Instagram Reels**, destinées à des **campagnes de marques rémunérées aux
vues** (« Content Rewards », par exemple BloxClips ou ClipLaunch). [Décidé]

L'outil n'est plus conçu autour de GTA 6. Il s'adapte au thème, au public et aux règles de chaque
campagne. GTA 6 reste disponible comme un univers parmi d'autres. [Décidé]

### Vocabulaire

| Terme | Sens |
|---|---|
| Content Rewards | Campagnes où une marque paie selon les vues (CPM), avec un brief à respecter. **C'est la cible.** |
| Creator Rewards | Programme de monétisation propre à TikTok. **Hors périmètre.** Sa contrainte de durée de plus d'une minute ne s'applique donc plus. |
| Brief | Document de la marque : objectif, règles, motifs de refus, éléments fournis. |
| Rush | Vidéo brute à monter. |
| Accroche | Ce qui retient le spectateur dans les 1 à 2 premières secondes. |
| Chute | Le résultat promis par l'accroche. |
| CTA | Appel à l'action (jouer, essayer, chercher le nom du jeu…). |

## 2. Priorité actuelle

**D'abord la qualité du rendu et la vitesse de création**, en travaillant sur les vidéos fournies par
la campagne Dragon Egg Escape. [Décidé]

La gestion complète des campagnes vient ensuite. Le développement ne doit pas s'éparpiller avant que
le rendu soit jugé professionnel par l'utilisateur.

## 3. Principes non négociables

1. **L'utilisateur garde la décision finale.** Une confirmation explicite précède chaque export.
2. **Corriger puis avertir.** L'outil corrige ce qu'il peut, affiche les écarts au brief et laisse
   exporter malgré tout. Seul un fichier techniquement invalide est refusé. [Décidé]
3. **Aucune promesse de viralité**, de paiement ou d'acceptation par une marque.
4. **Aucun contenu trompeur** : pas de fausse révélation, de fonctionnalité, de probabilité, de code
   ou de récompense inventés. L'accroche doit être tenue par la vidéo.
5. **Aucun engagement simulé** : ni vues ou interactions achetées, ni question posée par un second
   compte. Si un brief le demande, l'outil le signale sans l'exécuter. [Décidé]
6. **Transparence commerciale** : rappeler la mention publicitaire exigée par le brief, la loi ou la
   plateforme (`#ad`, option « contenu de marque »).
7. **Traitement local par défaut**, API payantes sous plafond.
8. **Transcription source fidèle** ; toute traduction est stockée à part.
9. Tâches traçables, reprenables et testables.

## 4. Utilisateur et environnement

- Un seul utilisateur, qui publie sur ses propres comptes. Pas de multi-utilisateur, d'hébergement ni
  de facturation. [Décidé]
- Windows 11, Ryzen 5 3600, 16 Go de RAM, RTX 3060 Ti **8 Go de VRAM** (vérifié), données sur `D:`.
- Budget IA : **40 $ par mois**, plafond modifiable. [Décidé]
- Interface en français. Langue des vidéos indépendante de celle de l'interface.
- Le nom « Gaming Shorts AI » est conservé. [Décidé]

## 5. Sources

| Source | État |
|---|---|
| Rushes fournis par une campagne, importés comme fichiers locaux | À construire, prioritaire [Décidé] |
| Vidéo YouTube par lien | [Existant], conservé [Décidé] |

- Importer plusieurs fichiers à la fois, par glisser-déposer ou depuis un dossier local.
- Accepter les rushes horizontaux, carrés ou déjà verticaux, avec ou sans piste audio.
- L'utilisateur télécharge lui-même les dossiers partagés (Google Drive…) ; pas de connexion à ces
  services dans l'immédiat. [Proposé]
- Conserver la provenance et le statut des droits de chaque rush.
- Signaler une source YouTube quand le brief interdit de réutiliser les vidéos d'autres créateurs.
- Ne jamais contourner DRM, restriction d'accès ou protection technique.

Hors périmètre : enregistrement de gameplay, génération d'images ou de vidéos par IA.

## 6. Formats produits

[Décidé] Trois formats :

1. **Clip court avec accroche** : une ligne de texte, un moment fort, une chute.
2. **Extrait de vidéo longue** : détection des meilleurs moments [Existant].
3. **Montage de plusieurs rushes** : plusieurs clips assemblés en une histoire cohérente.

Le diaporama d'images est hors périmètre : la campagne Pacewell fournit des diaporamas déjà prêts.

### Durée

- **L'IA choisit la durée** selon le contenu et le format, dans des limites réglables. [Décidé]
- Limites par défaut : **7 à 60 s**, modifiables par profil et par campagne. [Proposé]
- La règle « 61 à 90 s » de la V1 est abandonnée comme contrainte générale. Elle peut rester un
  réglage de profil.
- Ne jamais rallonger artificiellement une vidéo.

### Fichier

- 1080 × 1920, 9:16, MP4, H.264, yuv420p, AAC, volume cible de -14 LUFS [Existant].
- **Une seule vidéo pour les trois plateformes**, textes et logos placés dans une zone visible
  partout. Seuls les textes de publication changent. [Décidé]

## 7. Qualité professionnelle

L'utilisateur juge insuffisants **les quatre aspects** ci-dessous. [Décidé] Chacun doit être amélioré,
puis comparé avant/après sur les mêmes rushes.

### 7.1 Textes et sous-titres
- Hiérarchie nette : une seule information principale à la fois.
- Polices de qualité, à licence compatible, livrées avec l'application.
- Émojis en couleur (ils s'affichent aujourd'hui en jaune monochrome).
- Texte jamais coupé, jamais superposé à un autre et toujours dans la zone sûre.
- Lisible sur un téléphone, sur fond clair comme foncé.
- Animations courtes et cohérentes, sans gêner la lecture.

### 7.2 Cadrage et image
- Suivre le sujet important (personnage, objet, action), pas seulement un visage.
- Garder visibles les éléments de jeu utiles à la compréhension.
- Éviter agrandissement excessif, flou inutile, bandes vides et mouvements saccadés.
- Ne pas recadrer inutilement un rush déjà vertical.

### 7.3 Rythme et montage
- Accroche visible dans les **1 à 2 premières secondes**.
- Couper les temps morts ; placer les coupes sur l'action, la parole ou un son.
- Effets motivés par l'action, jamais systématiques.
- La chute répond à l'accroche ; fin nette, qui peut inviter à revoir la vidéo.

### 7.4 Son
- Volumes équilibrés, voix toujours compréhensible, aucune saturation ni coupure audible.
- Bruitages discrets, synchronisés et sous licence claire.
- Par défaut, musique conseillée et ajoutée au moment de publier [Existant].

### 7.5 Éléments par défaut

| Élément | Par défaut |
|---|---|
| Sous-titres animés | Oui, si la vidéo contient de la parole [Décidé] |
| Titre à l'écran et barre de progression | Oui [Décidé] |
| Facecam panda et étiquettes de réaction | **Non**, activable par profil [Décidé] |
| Voix de synthèse | **Non**, activable par profil [Décidé] |

Un brief prime sur ces choix : il peut demander une simple ligne de texte ou un écran de fin.

## 8. Vitesse de création

Réduire **le temps de calcul et le temps passé par l'utilisateur**. [Décidé]

Mesures de référence relevées dans la base le 28/12/2026 (durées moyennes, extraits de 75 s environ) :

| Traitement | Moyenne | Poste principal |
|---|---|---|
| Import YouTube | 190 s | Téléchargement 95 s, transcription 80 s |
| Analyse | 158 s | Évaluation par l'IA 98 s, copie légère 50 s |
| Montage d'un short | 147 s | Encodage 95 s, audio 29 s, plan éditorial 11 s |

Objectifs [Proposé] :
- **Calcul** : montage d'une vidéo de 30 s en 45 s ou moins ; analyse au moins deux fois plus rapide.
- **Aperçu** : aperçu basse définition en 15 s ou moins avant le rendu final.
- **Utilisateur** : 1 validation et moins de 5 minutes d'attention par vidéo.

Toute accélération est mesurée et ne doit pas dégrader visiblement la qualité.

## 9. Parcours utilisateur

[Décidé] « Déposer puis valider » :

1. Déposer les rushes ou coller un lien, et choisir la campagne ou le profil.
2. L'outil analyse et retient **la version la plus adaptée** (accroche, passages, musique).
3. L'outil monte, corrige et contrôle.
4. **L'utilisateur valide** l'export, ou change le texte ou la musique sans rappeler l'IA.
5. L'outil fournit la vidéo et les textes, **rangés par plateforme** : TikTok, YouTube Shorts,
   Instagram.
6. L'utilisateur publie, soumet le lien à la marque et saisit plus tard ses résultats.

**Une seule version par short** : les 3 versions au choix, d'abord envisagées, sont abandonnées pour ne
pas consommer de crédits inutilement (décision du 28/12/2026).

## 10. Campagnes et briefs

### Création
- Déposer le PDF du brief ; **l'IA en extrait les règles, l'utilisateur corrige et valide**. [Décidé]
- Chaque règle garde la citation et la page d'origine.
- Une information absente reste vide et signalée, jamais inventée.
- Le contenu d'un PDF est une donnée, jamais une instruction donnée à l'application.
- Aucune campagne n'est utilisable avant validation de ses règles.

### Contenu d'une fiche
- Marque, produit, objectif, public, plateformes, langue.
- Rémunération : CPM, plafond par vidéo, budget, seuil de vues, délai de soumission.
- Règles obligatoires, recommandations et motifs de refus, distingués.
- CTA et emplacements exigés, formulation du nom, mentions par plateforme, hashtags et leur ordre.
- Éléments fournis : logo, écran de fin, QR code, liens.
- Exigences de compte, d'audience, d'engagement et de durée de mise en ligne.
- **Liens confidentiels**, qui ne doivent jamais apparaître dans un texte publié.

### Conformité
Liste de contrôle par vidéo, avec quatre états : **respecté**, **corrigé automatiquement**, **à faire
par l'utilisateur**, **non respecté**. Une règle que le logiciel ne peut pas vérifier (audience
américaine, engagement) est affichée comme telle, jamais cochée par défaut.

### Langue
- **Selon la campagne**, anglais par défaut. [Décidé]
- La double version anglais/français automatique de la V1 est supprimée.

## 11. Enseignements des briefs fournis

Les PDF sont dans `references_files/`. Ils contiennent des liens réservés aux participants : **ne pas
les versionner ni recopier ces liens**.

| Campagne | Exigences marquantes pour l'outil |
|---|---|
| **Dragon Egg Escape** (Roblox) | Une ligne de texte à l'écran ; CTA pour jouer ; « Game name: Dragon Egg Escape » dans la légende ; jeu présenté comme disponible ; aucune probabilité ni récompense inventée ; compte Roblox ; engagement ≥ 1 % ; soumission sous 30 min |
| **e.l.f. UP!** (Roblox) | Anglais ; ton adapté à la marque, sans grossièreté ; nom exact « e.l.f. UP! » ; CTA dans la description **et** en commentaire ; `#ad` en dernier hashtag ; compte dédié ; pas de vidéos d'autres créateurs ; engagement ≥ 1 % |
| **Viral Trends** | Logo visible du début à la fin ; écran QR final lisible ≥ 3 s ; mention de la marque en première ligne, différente par plateforme ; lien complet dans la description YouTube ; accroche en 1 à 2 s ; ≥ 40 % d'audience américaine ; engagement ≥ 0,8 % ; en ligne ≥ 30 jours |
| **Pacewell** | Diaporamas fournis prêts à publier : pas de montage nécessaire. Hors périmètre |

Points à signaler à l'utilisateur, sans les automatiser :
- Viral Trends demande une question posée depuis un second compte (voir principe 5).
- Pacewell demande une date de naissance imposée à la création du compte : ne pas fournir de fausse
  information.

## 12. Optimisation pour les plateformes

[Décidé] Bonnes pratiques, puis apprentissage sur les résultats réels.

- Chaque règle d'optimisation indique sa source et sa date ; une supposition est présentée comme telle.
- Critères : accroche, compréhension sans le son, rythme, chute, envie de revoir, partager ou commenter.
- L'utilisateur saisit pour chaque publication : vues, rétention, engagement, part d'audience, statut
  de la soumission et gain.
- L'outil compare accroches, durées et formats. Il n'en tire pas de conclusion sur trop peu de vidéos
  et affiche toujours la taille de l'échantillon.

## 13. Publication et comptes

- **L'outil prépare, l'utilisateur publie.** [Décidé]
- Par plateforme : légende ou titre et description, mentions, hashtags, commentaire à épingler, rappel
  de la mention publicitaire, boutons « Copier ».
- **Fiches de comptes simples** : nom, plateforme, thème, langue. **Aucun mot de passe.** [Décidé]
- Avertir si le compte choisi ne correspond pas à la campagne.

Hors périmètre : publication automatique, création de comptes, « warm-up » automatisé, commentaires
automatiques.

## 14. Analyse et sélection

- Combiner transcription, son, changements de scène et images horodatées [Existant].
- **Fonctionner aussi sans parole** : beaucoup de rushes de jeu sont muets ou sans commentaire.
- Tenir compte de l'objectif et des règles de la campagne.
- Notes expliquées et incertitude affichée ; ce sont des estimations.
- Ne pas envoyer une vidéo entière à une API ; mettre en cache les résultats.

## 15. Droits et risques

- Rapport informatif : source, droits déclarés, musique, transformation, crédits [Existant].
- Jamais de garantie juridique ni de blocage fondé sur ce rapport.
- Musique et bruitages : licence connue uniquement.
- Aucune reconnaissance d'identité.

## 16. Bibliothèque, file et stockage

[Existant], à conserver : projets, transcriptions, analyses, rendus, exports, coûts, file persistante
avec pause et reprise, nettoyage avec aperçu, sauvegardes, plafond de dépense.

Les projets, exports et profils GTA 6 existants sont **conservés**. [Décidé] Toute migration est
précédée d'une sauvegarde.

## 17. Feuille de route

| Phase | Contenu | Terminée quand |
|---|---|---|
| **13 — Rendu et vitesse** (rendu validé le 28/12/2026) | Import de fichiers locaux, durée libre, nouveaux réglages par défaut, refonte des textes, du cadrage, du rythme et du son, accélération, aperçu rapide | L'utilisateur juge professionnels des rendus réels de Dragon Egg Escape et les temps sont mesurés avant/après |
| **14 — Multi-rushes** | Montage de plusieurs rushes en un seul short, en une version | Un lot de rushes donne un short cohérent |
| **15 — Campagnes** (réalisée le 28/12/2026, avant la phase 14, au choix de l'utilisateur) | Lecture du PDF, fiche validée, logo, écran de fin, liste de contrôle | Les 3 briefs vidéo sont correctement extraits et contrôlés |
| **16 — Publication et comptes** | Textes par plateforme, fiches de comptes, rappels | Un paquet conforme est prêt pour les 3 plateformes |
| **17 — Résultats** | Saisie des performances et comparaison | Les recommandations s'appuient sur les résultats de l'utilisateur |

L'ordre des phases 14 à 17 est [Proposé]. Chaque phase est validée par l'utilisateur avant la suivante.

## 18. Critères d'acceptation de la V2

1. Plusieurs fichiers locaux peuvent être importés sans passer par YouTube.
2. Un rush sans parole ou sans son peut être analysé et monté.
3. La durée respecte les limites du profil ou de la campagne, sans minimum général de 61 s.
4. L'accroche est visible dans les 2 premières secondes.
5. Aucun texte ne sort de la zone sûre ni n'en recouvre un autre.
6. Les émojis s'affichent en couleur.
7. Panda, réactions et voix de synthèse sont absents par défaut.
8. L'outil produit directement une seule version, sans appels d'IA pour des variantes.
9. Un brief PDF produit une fiche modifiable, avec citations, validée avant usage.
10. Logo permanent et écran de fin sont incrustés quand le brief l'exige.
11. La liste de contrôle distingue corrigé, à faire, non vérifiable et non respecté.
12. L'export reste possible malgré un avertissement de contenu.
13. Les textes des trois plateformes respectent leurs mentions et hashtags propres.
14. Un lien confidentiel n'apparaît jamais dans un texte publié.
15. Les temps de calcul sont mesurés et comparés à la référence de la section 8.
16. Les projets et exports existants restent accessibles.
17. L'utilisateur juge le rendu professionnel sur des vidéos réelles.

## 19. Points à confirmer

- Les objectifs chiffrés de vitesse (section 8) et les limites de 7 à 60 s (section 6).
- Des vidéos que l'utilisateur considère comme professionnelles, pour servir de référence visuelle.
- Les dimensions exactes de la zone sûre commune aux trois plateformes, à vérifier sur de vraies
  publications.
- L'ordre des phases 14 à 17.
