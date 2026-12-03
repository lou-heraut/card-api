# Journal des modifications

Évolutions notables de `card-api`, le service web qui expose les fiches
CARD sur les chroniques Hub'Eau. Format inspiré de [Keep a
Changelog](https://keepachangelog.com/fr/1.1.0/). Les paquets `card` et
`stase` tiennent chacun le leur.

**Numérotation.** Le service n'est pas une bibliothèque : personne ne
l'importe, il est déployé. Il suit `main` pour card comme pour stase, si
bien qu'une correction arrive en ligne au `make update` suivant. Ce qui
rend un résultat reproductible n'est donc pas un numéro figé mais le
**commit** que chaque réponse publie, résolu à la construction de
l'image, accompagné de son identifiant pérenne Software Heritage
(`swh:1:rev:<commit>`). Les trois dépôts sont archivés sur Software
Heritage depuis le 2026-07-22, donc ces identifiants résolvent. Publier
une version tient en une commande : `python scripts/set_version.py
0.3.0`, qui accorde `pyproject.toml`, `CITATION.cff` et
`codemeta.json`.

**Quand couper ?** Ici, presque jamais, et c'est délibéré : personne
n'installe le service, si bien qu'un numéro qui suivrait le rythme des
correctifs n'apporterait rien que le commit publié ne dise déjà mieux.

Une exception, et une seule : **le numéro est un contrat.**
`API_VERSION` le lit dans les métadonnées du paquet et le publie dans
chaque réponse comme dans le document OpenAPI. Donc dès que ce qu'un
client voit change (une route, un champ de réponse, le calcul
d'empreinte, une règle de quota), on coupe le jour où c'est livré : sans
numéro, un client n'a aucun moyen de désigner la rupture, ni de dire
contre quelle forme du service il a écrit son code. Le reste du temps,
laisser le numéro en place est le bon comportement, pas un oubli.

**Quel chiffre ?** Depuis la 1.0.0 (2026-12-03), SemVer rapporté à
l'API que le service déclare, c'est-à-dire ce que documentent `/docs`
(le document OpenAPI) et le README. Ce que la documentation ne promet
pas n'engage pas. Le numéro majeur doit rester rare.

- **Majeur.** Retirer ou renommer une route, un paramètre ou un champ
  documenté, ou en changer le sens. Pour que cela reste rare, la forme
  nouvelle s'ajoute à côté de l'ancienne, l'ancienne est marquée
  obsolète (`deprecated` dans l'OpenAPI), et les retraits attendent
  ensemble une même version majeure.
- **Mineur.** Un ajout (route, paramètre, champ, valeur acceptée), ou un
  changement visible qui ne casse rien de ce qui était documenté.
- **Correctif.** Une correction, y compris celle qui ramène le service à
  ce que dit sa documentation, même si un client s'appuyait sur l'écart.
  Par exemple, refuser en 422 une fiche inconnue, qui sortait en 404.

`python scripts/set_version.py --etat` donne les faits (dernier tag,
commits depuis, entrées non publiées) sans rien décider. La même commande
existe dans card et dans stase, où la règle est plus exigeante puisqu'on
les installe : leur cinquième phrase de CHANGELOG dit laquelle.

Chaque entrée dit ce qui a changé et renvoie au document qui l'explique.
Rien n'est recopié ici : une information recopiée finit par mentir à un
des deux endroits.

## Non publié

### Modifié

- **Le catalogue ne relit plus les fiches à chaque demande
  (2026-12-03).** `/v1/cards` relisait et analysait les 226 fiches YAML à
  chaque ouverture, même filtrée : 1,5 s en production. Chaque jeu de
  filtres est désormais gardé en mémoire jusqu'au prochain redémarrage
  du service. En local, de 2,5 s à 0,13 s dès la deuxième demande. Rien
  ne change pour un client. Détail : `main._catalogue`.

## 1.0.0 (2026-12-03)

### Modifié

- **Le contrat est déclaré stable (2026-12-03).** Rien ne change dans
  les réponses, sauf le numéro. Désormais, une rupture de l'API
  documentée passe au numéro majeur, qui reste rare (doctrine en tête de
  ce fichier). Le pourquoi : `dev/decisions.md`, "Exploitation,
  diffusion et versions".

### Documentation

- **La 0.11.0 est mesurée en production (2026-12-03),** dans les
  conditions de MAKAHO : une tendance QA tout en cache sur les 228
  stations du RRSE passe de 2,3 s à 0,8 ou 0,9 s par clic, avec ou sans
  le référentiel. Demandé par `dev/messages/2026-11-12_makaho.md`,
  point 1. Détail : `dev/plans/2026-09-19_cache-followup.md`, B2b.

## 0.11.0 (2026-12-03)

### Ajouté

- **Chaque réponse publie le commit de card-api (2026-12-03),** sous
  `api_commit` et `api_swhid`, comme elle publiait déjà ceux de card et
  de stase. Le numéro de version ne bouge qu'avec le contrat : entre
  deux versions, rien ne disait quel code avait répondu. Le commit est
  celui du dossier de construction, lu par `make refs`, et il est absent
  si ce dossier a des modifications locales. Ce qu'un client voit
  change, deux champs : d'où cette version. Détail : `INSTALL.md`,
  "Savoir ce qui tourne".

### Modifié

- **Une demande tout en cache ne relit plus les chroniques
  (2026-12-03).** Leur relecture et leur signature faisaient près de la
  moitié du temps d'une tendance dont les séries sont déjà gardées :
  2,3 s par clic pour MAKAHO sur le RRSE. L'empreinte de chaque
  chronique est désormais écrite dans le pied de son fichier au
  téléchargement, et lue sans les données. En local, une tendance QA
  tout en cache sur 51 stations passe de 0,71 s à 0,30 s. Rien ne change
  pour un client : mêmes réponses, mêmes empreintes. Au premier passage
  après le déploiement, le pool relit une fois chez Hub'Eau chaque
  chronique écrite sans empreinte. Détail :
  `dev/plans/2026-09-19_cache-followup.md`, B2b. Demandé par MAKAHO :
  `dev/messages/2026-11-12_makaho.md`, point 1.

## 0.10.0 (2026-12-02)

### Modifié

- **Le référentiel des stations est gardé en cache, et ne fait plus
  tomber une réponse (2026-12-02).** `stations_meta` partait chez Hub'Eau
  à chaque demande, après le calcul, et une lenteur du référentiel
  rendait un 504 qui jetait la tendance calculée (deux chargements de
  MAKAHO sur treize le 2026-11-12). Les fiches sont désormais gardées
  comme les chroniques, renouvelées par le pool, évincées par la même
  règle. Quand Hub'Eau ne répond pas, la dernière copie est servie,
  datée par `stations_meta_fetched_at`, et une station sans fiche est
  nommée dans `stations_meta_missing`. Chaque fiche réunit désormais la
  station et son site : superficie du bassin, altitude, cours d'eau,
  influence, régime, historique, commune, département et région, 39
  champs au lieu de 7, dont le Lambert 93 que le service calcule depuis
  la longitude et la latitude (`dev/decisions.md`, « Ce que la fiche du
  référentiel relaie »). `/v1/health` gagne `data.referential_mb`. Ce
  qu'un client voit change : à publier avec la prochaine version.
  Détail : `dev/plans/2026-12-02_referential.md`, et pour la règle,
  `dev/decisions.md`. Demandé par MAKAHO :
  `dev/messages/2026-11-11_makaho.md`, points 1 et 8, et
  `dev/messages/2026-11-12_makaho.md`, point 2.
- **Une fiche inconnue est refusée d'emblée, en 422 (2026-12-02).** Elle
  n'était découverte qu'après la lecture des chroniques, et rendue en
  404, comme si aucune station n'avait de série. Le refus nomme les
  identifiants proches (`QAA` : « proches : QA, QNA... »). Ce qu'un client
  voit change, un code de retour : à publier avec la prochaine version.
  Détail : `dev/messages/2026-11-11_makaho.md`, point 7.
- **Le cache et le pool travaillent par familles de donnée source
  (2026-12-02),** la chronique et le référentiel, au lieu de la seule
  chronique. Rien ne change pour un client.

### Corrigé

- **Trois erreurs visibles relevées par MAKAHO (2026-12-02).** Deux
  exemples du README filtraient le catalogue par libellé
  (`phenomenon=basses%20eaux`, `output=série`) et répondaient 422 : ils
  passent par les identifiants (`low-flows`, `series`), et un test essaie
  désormais chaque lien de découverte du README. L'exemple R joignait les
  positions sur `id` et classait sur `H`, devenus `code_station` et `h` :
  sa carte sortait vide. `codemeta.json` déclarait `GPL-3.0-only` quand
  `pyproject.toml` et `CITATION.cff` disent `GPL-3.0-or-later`, et
  `tests/test_citation.py` accorde désormais les licences comme les
  versions. Le détail : `dev/messages/2026-11-11_makaho.md`, points 4 à 6.

### Documentation

- **Les demandes des autres projets ont leur dossier (2026-12-02),**
  `dev/messages/`, où les deux messages de MAKAHO sont rangés. Ce qu'ils
  demandent encore entre dans `ROADMAP.md`.

- **Ménage du 2026-11-10.** `CARD_API_CHRONICLE_STATIONS`, seul réglage
  absent de `.env.example` et d'`INSTALL.md`, y entre ; les valeurs par
  défaut ont été vérifiées identiques dans le code, `compose.yaml`,
  `.env.example` et `INSTALL.md`. Le tableau des endpoints du README gagne
  `GET /v1/jobs` et `DELETE /v1/jobs/{id}`. Le plan de suivi du cache ne
  dit plus B5 à reporter dans le `.env`, fait au déploiement du
  2026-11-09. Les renvois à l'`ORIGINE_R.md` de card suivent son
  déplacement (`dev/r-origin.md`). Le dépôt HAL annoncé par la citation
  entre dans `ROADMAP.md`, où rien ne le suivait.
- **Première clé de priorité distribuée (2026-11-10)**, à MAKAHO : les
  versions sont désormais des engagements, et le service reste en 0.x
  tant que son contrat mûrit (`dev/decisions.md`). Le repère sur les clés
  antérieures au durcissement du 2026-07-18 est retiré, aucune n'ayant
  existé. Le README parlait encore du préfixe d'empreinte `v1:`, devenu
  `v2:` en 0.8.0 : il en dit désormais le rôle, sans la valeur.

## 0.9.1 (2026-11-10)

### Corrigé

- **Le corps de `POST /v1/jobs` refuse un champ inconnu (2026-11-10).**
  La 0.9.0 refusait les paramètres de requête mal orthographiés, mais le
  corps d'un dépôt de job ignorait encore en silence un champ qu'il ne
  connaît pas : `"max_agee": 0` partait avec l'âge par défaut. Il répond
  désormais 422 (`extra_forbidden`), et le contrat annonce le corps comme
  fermé (`additionalProperties: false`). Le README ne recopie plus le
  plafond de stations d'un job : il renvoie à `/v1`.

## 0.9.0 (2026-11-09)

### Ajouté

- **`/v1/health` publie l'état du pool, et la sonde le vérifie
  (2026-11-09).** Un pool arrêté ne se voyait qu'en lisant `make stats`.
  Le bloc `pool` donne la fin de sa dernière passe et `next_pass_by`,
  l'heure avant laquelle la suivante doit être finie, que le pool calcule
  depuis son propre rythme ; une passe qui échoue ne la repousse pas.
  `scripts/veille_sante.py` alerte quand cette heure est passée ou que le
  pool est coupé, sans seuil à régler. Ce qu'un client voit change : un
  champ de plus dans `/v1/health`, à publier avec la prochaine version.
  Détail : `dev/plans/2026-09-19_cache-followup.md` (B3).

### Modifié

- **FastAPI et Swagger UI sont épinglés (2026-10-11).** FastAPI décide de
  la forme du contrat, et `/docs` chargeait la dernière Swagger UI 5.x du
  CDN : l'un comme l'autre pouvait changer à une reconstruction de
  l'image sans qu'aucun commit le dise. Régénéré depuis la version
  désormais fixée (5.33.1), le calque de couleurs a changé de douze
  lignes : Swagger dessinait entre-temps ses icônes (cadenas, flèches)
  par `color` au lieu de `fill`, ce que l'ancien calque n'atteignait plus.
  Un test exige que le calque vienne de la version que la page charge.
  Rien ne change pour un client.

- **Le pool renouvelle les copies un peu avant l'âge accepté, et non
  plus au bout d'une semaine (2026-11-06).** Son seuil était un réglage à
  part, à 7 jours, sans raison écrite : la fraîcheur réelle était donc
  d'une semaine alors que le service a décidé qu'un mois suffit, et chaque
  chronique était retéléchargée quatre fois par mois, ses séries
  recalculées autant de fois. Le seuil se déduit désormais de
  `CARD_API_MAX_AGE_DAYS` (25 jours pour 30) et `CARD_API_POOL_REFRESH_DAYS`
  disparaît : s'il reste dans un `.env`, il ne sert plus et peut être
  retiré. Rien ne change pour un client. Détail :
  `dev/plans/2026-09-19_cache-followup.md` (B6).

- **Au-delà de trois stations à télécharger, la demande part en job, et
  non plus au-delà de dix (2026-11-06).** Le seuil avait été fixé sur une
  mesure de juillet, ~1,2 s par chronique. Remesuré sur dix stations du
  RRSE, une chronique entière coûte en production ~11 s en médiane et
  jusqu'à ~22 s : dix stations à froid tenaient plusieurs minutes en
  réponse immédiate, sans rien renvoyer ni montrer d'avancement, là où un
  job donne un ticket et sa progression. Ce qu'un client
  voit change : la valeur publiée par `/v1` (`limits.sync.
  stations_to_download`), donc à publier avec la prochaine version. En
  production, corriger `CARD_API_SYNC_STATIONS` dans le `.env`. Le chiffre
  de juillet était recopié dans huit fichiers, dont la note de `/v1` et la
  description de `/v1/extract` : les textes disent désormais la règle sans
  le chiffre, et les mesures vivent dans `dev/plans/2026-09-19_cache-followup.md`
  (B5).

- **Un paramètre inconnu est refusé par FastAPI lui-même, sur les routes
  qui filtrent ou calculent (2026-11-09).** La règle maison qui le faisait
  pour toutes les routes recalculait à côté du framework la liste des
  paramètres acceptés, et elle a cassé `/docs` deux fois (audit du
  2026-10-11). Chaque route qui filtre ou calcule range désormais ses
  paramètres dans un modèle qui refuse le reste : `/v1/cards`,
  `/v1/stations` et `lang` y passent, extract, trend et chronicles y
  étaient déjà. Un test refuse tout paramètre de requête écrit hors d'un
  tel modèle. Le contrat ne change pas, paramètre par paramètre. Ce qu'un
  client voit change, à publier avec la prochaine version : le 422 prend
  la forme de FastAPI (`"type": "extra_forbidden"`) et ne liste plus les
  paramètres acceptés, que le contrat donne ; les routes sans paramètre
  (`/v1`, `/v1/health`, les jobs...) ignorent ce qu'on leur passe au lieu
  de répondre 422.

- **La sonde et l'exemple R visent l'adresse HTTPS du service
  (2026-11-09)**, `https://card-api.riverly.inrae.fr`, et non plus l'IP
  nue de la VM en HTTP. Rien ne change pour un client.

### Retiré

- **`?key=` (2026-11-09).** La clé de priorité ne se présente plus que
  par l'en-tête `X-API-Key` : dans une URL, elle finissait dans les
  journaux du frontal et l'historique du navigateur. Aucune clé n'avait
  été distribuée. Sur une route de calcul, `?key=` est refusé comme tout
  paramètre inconnu ; ailleurs, il est ignoré.

### Corrigé

- **La description de `/v1/cards` comptait six facettes et quatre filtres
  libres (2026-11-09)** ; il y en a sept et trois. Elle les nomme
  désormais sans les compter.

### Documentation

- **Les documents de développement prennent la structure commune aux
  dépôts de l'écosystème (2026-11-06).** `docs/dev/CHANTIERS.md` devient
  `ROADMAP.md` à la racine, `docs/dev/API.md` devient `dev/decisions.md`,
  les plans passent dans `dev/plans/` avec leur date de création dans le
  nom, l'audit dans `dev/audits/`, le thème de `/docs` dans
  `dev/docs-theme.md`. Le `CLAUDE.md` passe d'environ 27 à 9 Ko : son bloc
  « Structure » redisait les docstrings des modules, vérifié point par
  point, et ce qu'il était seul à porter rejoint `dev/decisions.md`. Deux
  décisions n'étaient écrites nulle part ailleurs : le déploiement qui ne
  part jamais du CI, et la sauvegarde du volume écartée. Corrigés au
  passage : `dev/decisions.md` disait la production épinglée sur des tags
  (elle suit `main`) et ne connaissait que trois dépôts ; quatre textes
  affirmaient qu'une demande à froid bloquait les autres derrière le
  sémaphore, ce qui est faux depuis `pipeline.py` (2026-07-29). Campagne
  commune : `../card/dev/plans/2026-11-06_layout-alignment.md`.

- **Ménage du 2026-11-06.** Le README annonçait encore qu'une demande
  devient un job « au-dessus de 10 stations ou 20 fiches », règle fausse
  depuis 0.7.0 : il renvoie maintenant aux plafonds publiés par `/v1`.
  `INSTALL.md` donnait 226 pour `CARD_API_PRIORITY_CARDS`, qui vaut 0
  (sans limite) partout ailleurs. `PLAN_FAIR.md` se disait en cours avec
  ses quatre phases livrées sauf une en réserve. Une copie de cache au
  format CSV d'avant 0.8.0, suivie par git par erreur, sort du dépôt.

- **Audit du 2026-10-11** : la page `/docs` en panne, ce qu'elle dit de
  la complexité du service, et l'envie d'agréger davantage de données
  (`dev/audits/2026-10-11_docs-outage-and-complexity.md`). Ses
  suites sont dans `ROADMAP.md`. Ouvrir `/docs` après un `make update`
  entre dans la procédure de `INSTALL.md`.

## 0.8.1 (2026-10-11)

### Corrigé

- **`/docs` ne proposait plus aucun champ sur les routes de calcul
  (2026-10-11).** `extract`, `trend`, `chronicles` et leurs variantes
  `.csv` et `/figure` reçoivent leurs paramètres par un modèle, et
  FastAPI ne déplie un modèle dans `openapi.json` que s'il est le seul
  paramètre de requête de la route, dépendances comprises. Depuis 0.4.0
  (2026-08-13), la dépendance de quota déclarait `?key=` à côté, masqué
  du schéma. Le contrat n'annonçait donc plus qu'un paramètre `p`, la
  page n'offrait plus rien à remplir, et le lien de téléchargement des
  `.csv` ne pouvait plus apparaître. Les appels, eux, marchaient, parce
  que FastAPI lit une requête dépendance par dépendance : rien ne
  rougissait.

  `?key=` n'est plus déclaré nulle part, et le refus des paramètres
  inconnus l'accepte par son nom. Un test vérifie qu'aucun paramètre du
  contrat n'est un modèle entier. Ce qu'un client voit change :
  `openapi.json` annonce de nouveau chaque champ, là où un client généré
  depuis le contrat de 0.4.0 à 0.8.0 attendait un objet `p`.

- **La page `/docs` s'affichait sans son thème (2026-10-11).** Elle
  appelle ses deux feuilles avec leur empreinte (`?v=`), et depuis le
  refus des paramètres inconnus (0.4.0, 2026-08-13), la route des
  feuilles répondait 422 à cette adresse-là. Le navigateur écartait la
  feuille sans rien signaler, et la production a montré Swagger en clair
  dès le premier déploiement qui a suivi. L'API, elle, n'était pas
  touchée. Le paramètre est désormais déclaré sur cette route.

  La suite restait verte parce qu'elle demandait chaque feuille à son
  adresse nue, jamais à celle que la page émet. Un test suit maintenant
  chaque `<link>` de `/docs` comme le ferait un navigateur. Rien ne change
  pour un client : la route est hors du contrat, d'où aucun numéro.

- **La fenêtre « Authorize » envoyait encore vers une issue du dépôt
  (2026-10-11)** pour demander une clé, alors que ce passage a été retiré
  le 2026-07-29 au profit du courriel. Elle renvoie maintenant au lien de
  courriel en tête de page, comme `INSTALL.md`. Un test lit cette
  description, qui est celle du schéma de sécurité et que le test de
  l'en-tête ne lisait pas.

## 0.8.0 (2026-09-19)

### Corrigé

- **La même chronique portait deux empreintes selon son chemin
  (2026-09-19).** Les copies locales étaient en CSV gzippé, et
  l'aller-retour perdait le dernier bit de 16 % des valeurs (1 ulp,
  2,5e-16 en relatif) : assez pour changer `data_fingerprint`, qui hache
  les octets des colonnes. La même donnée Hub'Eau portait donc une
  empreinte différente selon qu'elle venait du réseau ou du disque.

  Trois conséquences, toutes silencieuses. Un client voyait deux empreintes
  pour une donnée identique, alors que ce champ existe précisément pour
  identifier l'état de la source et rendre un export citable. La clé du
  second étage de cache contenant l'empreinte, elle changeait après chaque
  rafraîchissement, donc une série était recalculée pour rien. Et un
  résultat n'était pas reproductible au bit près selon l'état du cache.

  **Les chroniques sont désormais en Parquet**, comme les séries : le cadre
  est restitué exactement, empreinte comprise, et un test le tient. Le
  défaut était pré-existant, il a été trouvé en instruisant tout autre
  chose, à savoir pourquoi une relecture coûtait 18 ms.

  `FINGERPRINT_VERSION` passe donc à **v2**. Vu du dehors, une donnée
  identique change de signature, et c'est exactement ce que ce préfixe sert
  à départager : sans lui, un client croirait que SA donnée a changé. Les
  empreintes publiées avant ce jour ne sont pas comparables à celles
  d'après, et c'est dit plutôt que découvert.

### Modifié

- **Une chronique se relit quatre fois plus vite, et s'écrit dix-huit fois
  plus vite (2026-09-19).** Conséquence du même changement de format,
  mesurée sur une chronique réelle de 22 335 jours : 18,4 ms → 4,2 ms en
  lecture, 138,7 ms → 7,5 ms en écriture, pour 2,5 fois plus de place
  (102 Kio → 253 Kio). Sur la vue MAKAHO complète, 200 stations réelles :
  un rechargement passe de 5,7 s à **3,1 s**, le curseur de signification
  de 5,7 s à **2,9 s**, la première ouverture de 11,8 s à 8,9 s. L'écriture
  plus rapide allège aussi le pool, qui réécrit tout le cache chaque
  semaine.

  Le nom des copies porte la marque de format, qui passe à `v3` : les
  copies actuelles ne sont donc plus trouvées et sont retéléchargées une
  fois, puis l'éviction ramasse les anciennes sans attendre leur délai de
  lecture. Profil de ce qui reste, tout en cache : 61 % à lire et signer
  les chroniques, 23 % à relire les séries, 15 % de tendance. Suite
  éventuelle dans `dev/plans/2026-09-19_cache-followup.md` (B2b), non décidée.

### Ajouté

- **Le cache est borné en place, pas seulement dans le temps
  (2026-09-19).** L'éviction effaçait ce que personne n'avait lu depuis 90
  jours, ce qui ne bornait pas sa TAILLE : si l'usage explose, le disque se
  remplit avant que la première entrée ne devienne évinçable. Au-delà de
  `CARD_API_CACHE_MAX_GB` (5 Go par défaut, les deux étages ensemble), les
  entrées les MOINS RÉCEMMENT LUES partent jusqu'à repasser dessous. Même
  information de dernière lecture, même registre : une seule question posée
  deux fois, avec deux réponses différentes, « plus personne ne veut de ça »
  et « je n'ai plus la place ».

  **Le plafond est absolu, et non une fraction de la place libre.** La VM est
  partagée : un pourcentage ferait évincer le cache parce qu'un AUTRE service
  a rempli le disque, donc pour une raison qui ne le regarde pas et que
  personne ne pourrait relier à la cause le jour où les demandes redeviennent
  lentes. Mesuré, une chronique pèse ~100 Kio et une série ~4 Kio : ce
  plafond n'arbitre pas une place rare, il donne une borne à une dérive.
  `/v1/health` publie la taille de chaque étage et l'état du disque, de quoi
  voir le rapport entre les deux. `make stats` montre la place rendue par la
  dernière passe.

### Corrigé

- **Le cache ne peut plus faire échouer une demande (audit du
  2026-09-19).** Trois défauts trouvés en cherchant à casser ce qui venait
  d'être livré, et le premier était grave.

  **Un disque qui refuse l'écriture cassait chaque calcul.** Dossier non
  inscriptible, disque plein, système de fichiers en lecture seule : la
  `PermissionError` remontait jusqu'au client. Le second étage écrit six
  cents entrées là où le premier en écrivait quelques-unes, si bien qu'une
  faute de ce genre passait d'un incident rare à une panne générale. La
  règle est maintenant écrite en tête de `cache.py` et tenue par des tests :
  le cache est une accélération, jamais une dépendance. On renonce à garder
  ou à relire, et on sert le résultat.

  **L'éviction pouvait effacer sur une information absente.** Si le
  registre des lectures ne répond pas, elle se rabattait sur les dates de
  fichier, c'est-à-dire effaçait ce qui sert. Elle s'abstient désormais et
  le dit ; le pool continue de rafraîchir, les deux gestes d'une passe
  répondant à deux questions différentes.

  **Deux fils pouvaient écrire dans le même fichier temporaire.** Son nom
  ne portait que le processus, or le sémaphore de calcul laisse passer deux
  demandes à la fois et elles peuvent porter sur la même entrée : les deux
  ouvraient le même temporaire et le tronquaient l'un pour l'autre. Aucune
  réponse n'en aurait été fausse, un fichier abîmé se relisant comme une
  absence, mais on aurait payé un calcul pour rien. Le nom porte maintenant
  le fil, dont l'identifiant est unique parmi les vivants, ce qui est
  exactement la garantie nécessaire.

- **La bascule `CARD_ROLL_COMPAT` entre dans la clé du cache (2026-09-19).**
  Elle change la moyenne mobile de card, donc VCN10 et tout ce qui en
  découle, et card la lit au moment du CALCUL. L'identité de construction
  ne la couvrait pas : la même image redémarrée avec une autre valeur
  aurait servi d'autres résultats sous les mêmes clés, en silence. C'est
  exactement le cas que la règle de la clé vise, et il manquait.

## 0.7.0 (2026-09-19)

### Ajouté

- **Le second étage de cache : une série agrégée ne se recalcule plus
  (2026-09-19).** Le service gardait la matière première, la chronique
  journalière, et rien du produit. L'agrégation était donc repayée à chaque
  demande, même tout en cache, et derrière le sémaphore, donc par tous ceux
  qui attendaient. Mesuré à l'échelle d'une vue MAKAHO de 200 stations :
  2,4 s pour `QA`, 5,2 s pour `VCN10`, **35,4 s pour `dtLF`**. C'est cette
  dépense qui disparaît au second appel.

  **Rien ne change pour un client** : ni route, ni champ, ni valeur, donc
  pas de version coupée. Un test le vérifie en comparant, sur une fiche à
  fenêtre adaptative, le JSON servi avec le cache actif et avec le cache
  éteint.

  **La clé** énumère tout ce qui peut influencer une série : station,
  empreinte de la chronique, fiche et SWHID de son fichier, période et
  fenêtre d'échantillonnage telles que DEMANDÉES, identité de construction
  de l'image. Une version de fiche se bosse à la main, un hash de contenu
  non. Restent dehors `level`, `mk`, `series`, `orient` et
  `stations_meta` : **déplacer le curseur de signification devient
  gratuit**, alors qu'il relançait toute l'agrégation. Un test énumère les
  ingrédients, de sorte qu'un paramètre ajouté demain sans entrer dans la
  clé le casse. Sans identité de construction (hors image), l'étage est
  **désactivé, jamais dégradé** : une clé amputée confondrait deux états
  du code. `CARD_API_SERIES_CACHE=0` le ferme aussi, sans reconstruire.

  **Le magasin est en Parquet**, contre ce que le plan avait écrit, et la
  mesure a renversé la décision : un CSV relu perd le dernier bit des
  flottants, et surtout il ne sait pas qu'une variable de DATE est une
  date, si bien que `tQJXA` reviendrait en `float64` et qu'une réponse
  servie du cache différerait d'une réponse calculée, en silence. Le
  service dépend donc de `pyarrow` (~150 Mo dans l'image, 4 Kio par entrée
  au lieu de 700 octets).

  **Ce que la vérification a appris**, faite avant d'écrire la plomberie,
  sur des chroniques de longueurs différentes et sept fiches couvrant les
  quatre formes de sortie : aucun écart sur 28 couples entre une station
  seule et la même dans un lot, y compris quand la fin de période vient du
  lot ; aucun écart entre une fiche seule et avec d'autres ; `meta`
  indépendante des stations ; et la chaîne entière équivalente jusqu'au
  JSON. Deux enseignements moins confortables : le moteur rend ses
  stations dans l'ordre **trié** et non dans celui de la demande, ce
  qu'une première mesure avait manqué faute de stations d'essai
  désordonnées ; et `code_station` revient en `str` au lieu de `category`
  sur certaines fiches, écart interne qui ne sort pas du service, d'où
  l'équivalence définie sur la réponse SERVIE.

  **Les manquantes partent en un seul appel au moteur**, découpé ensuite
  par station pour le rangement : une extraction station par station coûte
  6,6 fois plus cher, le coût fixe d'un appel étant amorti par le lot.

  **Ce que le cache ne fait pas disparaître** : la lecture des chroniques
  et leur empreinte, 4,9 s pour 200 stations, l'empreinte étant un
  ingrédient de la clé. Une demande tout en cache coûte donc ~5,2 s au
  lieu de 40 s sur `dtLF`, mais reste à 5 s sur `QA`. La piste qui
  supprimerait ce plancher est écrite dans le plan et **délibérément non
  prise** : on juge d'abord sur l'observation.

  **Ce qu'on en voit** : chaque requête de calcul journalise ses séries
  servies et calculées, jobs compris, et `make stats` affiche le taux de
  succès. Les deux champs sont ABSENTS quand l'étage est éteint, un zéro se
  lisant comme un échec là où il faut lire une absence. Détail, mesures et
  preuves : `dev/plans/2026-09-18_cache.md` (A5).

- **Le cache se garde chaud et se vide tout seul (2026-09-19).** Un module
  `pool.py` tient une tâche de fond qui, à chaque passe, évince ce que
  personne n'a LU depuis 90 jours puis rafraîchit les copies qui
  vieillissent. Rien ne change pour un client : ni route, ni champ, ni
  valeur.

  **L'ensemble de travail se définit de lui-même** : le pool rafraîchit ce
  qui est DÉJÀ en cache, donc ce que des gens ont demandé. Le service n'a
  aucune liste de stations appartenant à un client à connaître, et continue
  d'ignorer ce qu'est un réseau de référence, ce qui est voulu.

  **Une seule règle évince les deux étages**, sur la même date de dernière
  lecture, et elle ramasse aussi les orphelines : quand une clé change (une
  fiche corrigée, une image reconstruite), l'ancienne entrée cesse d'être
  demandée, donc d'être lue, donc tombe dans l'éviction. Aucune liste à
  tenir de ce qu'un changement a périmé, donc aucun code qui puisse se
  tromper en la tenant. Sans date de lecture, on se rabat sur la date du
  fichier : une entrée tout juste écrite dont le marquage a échoué ne part
  pas dans la seconde qui suit.

  **Le pool ne marque aucune lecture**, et c'est la règle sur laquelle
  repose toute l'éviction : il réécrit les copies, donc écrase leur date de
  collecte, et s'il marquait aussi les lectures rien ne sortirait plus
  jamais du cache. Un test le tient, sur le vrai chemin de
  rafraîchissement.

  **Poli par construction** : les téléchargements s'étalent sur la moitié
  d'une passe, l'espacement se déduisant du nombre à faire, et la première
  passe attend que le démarrage soit passé. La chronique est retéléchargée
  ENTIÈRE, comme partout ailleurs.

  `make stats` montre la dernière passe (rafraîchies, évincées, échecs) et
  la place occupée par chaque étage. Quatre réglages dans `.env`, dont
  `CARD_API_POOL=0` qui coupe la tâche sans reconstruire l'image, utile en
  développement.

- **La chronique journalière est servie par le service (2026-09-19).**
  `GET /v1/chronicles` rend le débit journalier tel que le service l'a lu,
  et `/v1/chronicles.csv` le même contenu pour un tableur.

  **La raison est la provenance, le coût évité n'est qu'un bonus.** Un
  client qui tracerait la chronique en interrogeant Hub'Eau lui-même
  afficherait sur la même page deux choses qui ne viennent pas du même
  endroit : une carte calculée sur une copie lue il y a trois semaines et un
  graphe lu à l'instant, éventuellement révisé entre-temps. Les deux peuvent
  diverger sans que rien ne le signale. Ici elles lisent la MÊME copie, avec
  la même `data_fetched_at` et la même `data_fingerprint` : un test compare
  l'empreinte d'un export et celle d'un calcul, elles doivent être égales.

  Le plafond de stations est bas et publié par `/v1`
  (`limits.chronicles`) : ailleurs un plafond borne un calcul que la
  bascule en file rattrape, ici il borne un transfert de dizaines de
  milliers de lignes par station, et rien ne le rattrape. L'empreinte porte
  sur la chronique ENTIÈRE même quand la réponse n'en montre qu'une
  fenêtre. Le service devient ainsi un miroir partiel de Hub'Eau, ce qui
  est assumé et écrit dans `dev/decisions.md`.

- **Le plafond de la réponse immédiate suit le coût mesuré (2026-09-19).**
  Relevé sur 200 chroniques Hub'Eau réelles, une fois le second étage en
  place : une demande TOUT EN CACHE coûte environ 25 ms par station (relire
  la chronique et la signer, ce qu'aucun cache ne supprime, son empreinte
  entrant dans la clé) plus 5 ms par série. Soit 5,7 s pour 200 stations et
  une fiche, 7,7 s pour 200 stations et trois fiches, contre 43,5 s à froid
  sur `dtLF`.

  Deux conséquences. `SYNC_STATIONS_CACHED` passe de 60 à **250**, pour que
  la vue par défaut de MAKAHO (228 stations) réponde en direct : un ticket
  et un aller-retour à chaque changement de variable seraient une
  régression d'ergonomie franche par rapport à son application R, alors que
  la réponse tient en six secondes. Cette valeur dépasse le plafond dur
  public de 100 stations, elle suppose donc une clé de priorité.

  Et un troisième seuil apparaît, `CARD_API_SYNC_SERIES` (600), qui borne le
  PRODUIT stations × fiches. Sans lui, relever le plafond de stations
  ouvrait un pire cas de 250 stations par 20 fiches, une trentaine de
  secondes en réponse immédiate. Chaque seuil borne désormais un terme
  mesuré du coût, et `/v1` les publie tous les trois.

### Corrigé

- **Une copie de chronique écrite par un client plus ancien ne peut plus
  être servie (2026-09-19).** Le nom des copies porte une marque de format,
  si bien qu'une copie d'un format périmé n'est même pas trouvée : la
  station est simplement retéléchargée, et l'éviction ramasse l'ancienne
  sans attendre son délai de lecture.

  Le cas n'était pas théorique, et il a été rencontré deux fois sur un
  cache de juillet : des colonnes `id` au lieu de `code_station` (renommage
  du 2026-07-28), et des dates dupliquées que le client filtre depuis (un
  code de SITE dont deux stations mesurent en parallèle). Dans les deux
  cas, le symptôme n'était pas une erreur claire mais un 422 sur des
  « dates dupliquées » que rien ne rattachait à sa cause, le moteur ne
  reconnaissant aucune colonne identifiante et prenant deux cents stations
  pour une seule série.

  Tant que les copies vivaient 24 heures, le cas s'effaçait de lui-même. En
  portant l'âge accepté au mois, la 0.6.0 a ouvert la porte à des semaines
  de réponses cassées : c'est donc une conséquence de ce chantier, corrigée
  dans le même.

- **Un job ne survit plus au test qui l'a lancé (2026-09-19).** Rien ne
  change pour le service : c'est la suite de tests qui fuyait. Un test
  déposait une demande de onze stations pour vérifier la forme du ticket
  CSV, sans attendre la fin du job. Le worker continuait donc dans un
  autre test, avec deux ennuis à la clé : il perdait le simulateur
  Hub'Eau, retiré à la fin du test qui l'avait posé, donc il partait
  interroger le VRAI Hub'Eau ; et il écrivait son résultat dans un dossier
  de données qui n'était plus le sien, d'où une exception de thread
  attribuée à un test innocent, quarante tests plus loin.

  Ce test simule maintenant le dépôt, son sujet étant l'enveloppe du
  ticket et non le calcul. Et `conftest.py` tient la règle pour tout le
  monde : à la fin de chaque test, la file est vidée, un job encore en vol
  est attendu, puis SIGNALÉ. Attendre est de l'hygiène, signaler est ce
  qui fait corriger le test, sans quoi un job assez court pour finir
  pendant l'attente resterait invisible alors qu'il a déjà perdu son
  simulateur. Vérifié dans les deux sens : la suite ne lève plus aucune
  exception de thread, et un test qui fuit exprès est bien refusé.

## 0.6.0 (2026-09-18)

### Ajouté

- **La fraîcheur acceptée devient un paramètre de requête (2026-09-18).**
  `max_age`, un nombre de jours, sur `/v1/extract`, `/v1/trend`, leurs
  jumeaux `.csv`, la figure et le dépôt de job : « je n'accepte pas une
  copie plus vieille que N jours ». `0` exige une lecture neuve chez
  Hub'Eau. Le défaut est dans `.env` et sa valeur se lit dans `/v1`, bloc
  `limits.cache`, jamais recopiée dans une description.

  Dire le BESOIN et non l'action est ce qui rend le paramètre sûr : un
  `refresh=true` aurait dit au service quoi faire, et aurait fini dans une
  boucle qui tape sur Hub'Eau à travers lui. `max_age` dit ce que
  l'appelant accepte de lire, ce qui se satisfait avec le cache quand
  c'est possible. C'est aussi la sémantique de `Cache-Control: max-age`.

  **Le paramètre referme un bug de routage.** Le service décide avant de
  calculer si une demande part en réponse immédiate ou en file, en
  comptant les stations à télécharger. Cette décision jugeait la
  fraîcheur avec la durée de vie du service quand le calcul la jugeait
  avec ce que la requête accepte : une demande annoncée immédiate pouvait
  partir pour une minute de téléchargements, derrière le sémaphore, en
  bloquant tous ceux qui attendaient. Les deux appellent désormais
  `cache.is_fresh` avec la même valeur, résolue une fois par
  `pipeline.normalise`, et un job gèle celle de la demande qui l'a créé.
  Un test confronte les deux chemins sur des copies de dix jours.

  **Ce qu'un client voit changer**, et c'est à savoir : le défaut passe de
  24 heures à un mois. Une chronique Hub'Eau est de la donnée VALIDÉE, ce
  qui bouge est une révision ponctuelle et non un flux ; qui a besoin de
  frais le demande maintenant ; et le rafraîchissement périodique à venir
  repassera de toute façon plus souvent que ce défaut. En échange, une
  demande qui exige du frais compte des stations à télécharger, donc
  bascule plus volontiers en file : ce n'est pas un effet de bord, c'est
  le coût réel qui redevient visible. Règle et raisons dans
  `dev/decisions.md`.

- **La tendance dit sur combien de points elle a porté (2026-09-18).** La
  colonne `n` apparaît dans chaque ligne de `/v1/trend` et de
  `/v1/trend.csv` : le nombre de valeurs sur lesquelles le test a
  réellement porté. Elle vient du moteur (`stase` 0.6.5) et traverse
  `card` puis le service sans qu'une seule ligne de code ne la nomme, ce
  qui est précisément la raison d'un test : une future mise en forme de la
  table la ferait disparaître en silence.

  Elle ne se déduit pas des bornes de période, qui viennent de la colonne
  de dates sans regarder les valeurs manquantes : une série trouée annonce
  la même période qu'une série pleine, et une pente sur douze points ne se
  lit pas comme une pente sur cinquante-cinq. Demandé par l'audit de
  migration de MAKAHO, qui marque les chroniques trop courtes : le seuil
  reste son choix éditorial, l'ingrédient manquait.

### Modifié

- **Le disque du service a un seul propriétaire (2026-09-18).** Un module
  `cache.py` prend les chemins, l'âge des copies, la question de
  fraîcheur, la lecture et l'écriture ; `hubeau.py` redevient un client
  Hub'Eau. **Rien ne change pour un client** : ni route, ni champ, ni
  valeur, ni durée de vie.

  « Cette copie est-elle assez fraîche ? » est une question de politique,
  et elle se pose à trois endroits : la décision d'envoyer une demande en
  réponse immédiate ou en file, le téléchargement lui-même, et le
  rafraîchissement périodique à venir. Tant qu'ils la posent chacun de
  leur côté, ils peuvent se contredire, et c'est déjà arrivé en
  raisonnement : une demande annoncée immédiate parce que les copies sont
  « en cache » peut partir pour une minute de téléchargements si le
  critère du calcul n'est pas celui du routage. Un seul appel,
  `cache.is_fresh`, et la contradiction n'a plus d'endroit où naître.

  **Deux dates par entrée, désormais distinctes.** La date de collecte est
  celle du fichier, publiée sous `data_fetched_at` et seule à dire si une
  copie est périmée. La date de dernière lecture dit quand quelqu'un a
  demandé cette entrée, et elle vit dans un registre, `data/cache.db`,
  une ligne par entrée : sa clé, sa dernière lecture, et le nombre de fois
  qu'elle a été demandée. Elle ne pouvait pas se déduire de la première : le rafraîchissement périodique réécrit les
  copies, donc écrase leur date de collecte, et après son premier passage
  plus rien ne distinguerait la station que personne ne redemande jamais.
  D'où la règle, tenue par un test : une DEMANDE marque la lecture, un
  rafraîchissement forcé jamais. C'est ce que l'éviction attend.

  **Le registre est une table SQLite**, et l'arbitrage était binaire :
  plusieurs fichiers indépendants, ou un magasin coordonné. Un fichier
  témoin vide par entrée, dont la date aurait porté l'information, ne
  demande aucun verrou et vaut la table sur la robustesse de cette
  donnée-là ; ce qui a tranché est la pérennité. Un témoin ne porte qu'UN
  fait, et il en manquait déjà un : le journal d'usage enregistre le
  NOMBRE de stations d'une requête, jamais leurs codes, si bien que
  « quelles entrées sont les plus consultées » ne se dérivait de rien. La
  table le donne sans rien ajouter, et la question suivante s'y répondra
  par une colonne. Ce que la base coûte est dit aussi franchement : un
  schéma à migrer le jour où il bouge, et une écriture concurrente qui
  peut être refusée, contenue par le WAL, des transactions d'une ligne et
  un échec avalé. Raisonnement complet dans `dev/plans/2026-09-18_cache.md`
  (A4).

  **L'écriture devient atomique** (temporaire puis renommage). Deux
  demandes simultanées sur la même station peuvent télécharger deux fois,
  c'est du gaspillage acceptable ; rien n'empêchait jusqu'ici une lecture
  de tomber sur un fichier à moitié écrit.

  C'est la fondation de la fraîcheur réglable par requête, du pool qui se
  garde chaud et du second étage de cache : détail et suite dans
  `dev/plans/2026-09-18_cache.md`.

### Documentation

- **Une chronique se télécharge entière, et c'est écrit (2026-09-18).**
  Jamais par morceaux recollés. Hub'Eau révise n'importe quel point de
  l'historique, pas seulement la queue récente : un rafraîchissement
  partiel ne donnerait pas une donnée « un peu périmée » mais une
  chronique qui n'a jamais existé chez Hub'Eau, un corps historique d'une
  révision recollé à une queue d'une autre. Et `data_fingerprint`,
  calculée sur les octets des colonnes, signerait cet assemblage : une
  empreinte stable, reproductible, qui ne désigne aucun état réel de la
  source, soit le contraire de ce à quoi elle sert.

  Le code ne permettait déjà pas de faire autrement. Ce qui manquait est
  la règle écrite, dans `dev/decisions.md`, et un test qui vérifie que la
  demande envoyée à Hub'Eau ne porte aucune borne de date : l'idée de ne
  rafraîchir que la queue revient dès qu'on regarde une facture de bande
  passante.

## 0.5.0 (2026-09-18)

### Modifié

- **La période va au moteur, la pré-coupe disparaît (2026-09-18).**
  `pipeline.chroniques` tronquait la chronique journalière avec `start`
  et `end` avant de la passer à `card.extract`, sans dire au moteur
  quelle période était demandée. Or la période est un paramètre du
  moteur, qui l'applique dans son ordre : grille, `max_na_years`, coupe,
  puis fenêtre d'échantillonnage adaptative. Couper en amont privait
  `max_na_years` de la chronique entière, c'est-à-dire de ce sur quoi il
  est censé travailler, et le service ne pouvait pas rejouer cet ordre
  depuis l'extérieur. La période ne sert plus ici qu'à écarter une
  station qui n'a rien à dire dans la fenêtre demandée
  (`no_data_in_period`, inchangé), et l'empreinte porte toujours sur la
  chronique entière.

  Cette pré-coupe protégeait aussi, par accident, d'un défaut du moteur
  corrigé le même jour (`stase` 0.6.4) : la retirer avant lui aurait
  importé ce défaut dans le service. Les deux vont donc ensemble.

  **Ce qu'un client voit changer**, mesuré sur les 233 chroniques du
  cache, neuf fiches, période 1968 à 2026-07-27 : aucune valeur ne
  change, aucune ligne ne disparaît, et onze lignes apparaissent, sur
  quatre stations, toutes entièrement vides. Ce sont des années sans
  aucune mesure, que la pré-coupe faisait disparaître avant qu'elles
  soient comptées. Conséquence à connaître : les bornes de période de la
  tendance prennent les dates extrêmes sans regarder les valeurs
  manquantes, si bien qu'une station peut annoncer une période plus large
  que celle qui a réellement servi.

### Ajouté

- **Le plan de ce qui manque pour qu'un client puisse dépendre du
  service (2026-09-18).** Instruit à partir de l'audit de migration de
  MAKAHO : la période transmise au moteur, la fraîcheur réglable par
  requête, la règle de la chronique entière, le pool qui se garde
  chaud, le second étage de cache, le plafond synchrone, la chronique
  journalière exposée, le nombre de points de la tendance. Rien n'est
  implémenté. Le plan, les décisions retenues et les mesures qui les
  fondent sont dans `dev/plans/2026-09-18_cache.md`, y compris les deux
  affirmations de l'audit qui se sont révélées fausses à la
  vérification, et un défaut de `stase` trouvé en mesurant : la fenêtre
  d'échantillonnage adaptative s'y calculait avant le filtre de période,
  contrairement au R. Ce défaut et le premier chantier du plan ont été
  livrés le jour même (entrée ci-dessus) ; le reste attend.

## 0.4.0 (2026-08-13)

### Modifié

- **Un paramètre de requête inconnu est refusé (2026-08-13).** FastAPI
  les ignore en silence par défaut, si bien qu'une faute de frappe
  (`?phenomen=low-flows`) rendait le catalogue ENTIER et l'appelant
  croyait avoir filtré. Constaté en retirant `operator` : l'ancien appel
  continuait de répondre 200 avec les 472 lignes au lieu des 83
  attendues, sans le moindre signal. Le silence n'est pas tenable pour un
  service dont les facettes sont des listes fermées annoncées dans
  l'OpenAPI : il doit dire quand on sort de la liste, y compris quand
  c'est le NOM du filtre qui est faux. Le refus nomme les paramètres
  acceptés, de sorte que la réponse suffise à corriger l'appel.

  Conséquence trouvée en chemin : `?key=` était lu par `priority_of`
  sans être déclaré nulle part, exactement le trou déjà bouché côté
  en-tête. Il est désormais déclaré, mais **hors du schéma** : une clé
  dans une URL se retrouve dans les journaux et l'historique du
  navigateur, donc le contrat l'accepte sans que /docs la propose.

### Retiré

- **Le filtre `?operator=` de `/v1/cards` (2026-08-13).** La colonne
  disparaît de card, où elle était déduite d'un préfixe d'identifiant au
  lieu d'être déclarée. `?statistic=change` la remplace, table de
  conversion dans `RENAMING.md` de card. L'ancien appel répond 422 et dit
  quels paramètres existent.

## 0.3.2 (2026-08-12)

### Ajouté

- **La recherche de fiches filtre par opération statistique
  (2026-08-12).** `/v1/cards` gagne un paramètre `statistic`, et
  `/v1/vocabulary` une septième facette avec ses dix-huit termes. Le
  corpus a gagné cette classification en card 0.7.0, et le service
  l'aurait de toute façon publiée dans son vocabulaire, qu'il lit chez
  card : autant qu'elle soit aussi filtrable.

  Elle est **orthogonale à `aspect`** : `VCN10` et `tVCN10` sont tous
  deux un `minimum`, l'un en `magnitude`, l'autre en `timing`. Le
  descriptif du paramètre le dit, parce qu'un client qui découvre deux
  facettes voisines a besoin de savoir laquelle prendre.

  Ajout pur : aucun paramètre existant ne change, aucune réponse ne perd
  de champ. Le numéro bouge parce que **ce qu'un client voit change**,
  et c'est la seule règle de coupe de ce dépôt.

### Modifié

- **Le README ne montrait jamais ce que le service répond (2026-08-06).**
  Sur tous les blocs Python et R, une seule sortie était affichée dans
  tout le fichier, celle du `curl` de recherche de station. Un lecteur
  voyait `tr <- r$data$VCN10[1, ]` et devait appeler le service pour
  savoir ce qu'il y avait dedans. Les réponses sont désormais montrées,
  relevées sur la production, et sur cette station la baisse n'est pas
  significative : le README le dit plutôt que de choisir un exemple qui
  arrangerait la démonstration.

  Deux dettes réparées au passage. Le lien vers la section « développer sa
  propre fiche » de card était mort depuis que son README est passé à
  l'anglais, et il vivait dans la table « Quelle porte prendre ». Et
  `api_version`, que le service publie dans chaque réponse, manquait à la
  table de provenance qui listait pourtant le corpus, le moteur, les
  fiches, la date de lecture et l'empreinte. Enfin card4r entre dans la
  table de décision : un utilisateur R qui veut calculer sur ses propres
  données avait la réponse sous les yeux trop tard.

## 0.3.1 (2026-08-05)

### Modifié

- **Le service ne résout plus les versions ni les commits, il les
  demande à card.** Depuis card 0.4.0, card répond de lui-même et du
  moteur, quel que soit le mode d'installation. `pipeline.py` avait sa
  propre méthode pour le même fait, et deux méthodes divergentes pour un
  même fait finissent par se contredire : c'était déjà à moitié le cas,
  le numéro lu ici venant des métadonnées d'installation, qui périment
  en installation éditable.

  Gain visible : **les commits sont désormais publiés hors Docker
  aussi**. Ils ne l'étaient que dans l'image, seul endroit où
  `build_refs.json` existe ; une instance lancée depuis une copie de
  travail n'annonçait que des numéros. C'est card qui interroge git ou
  la PEP 610 selon le cas.

  `resolve_refs.py` et `build_refs.json` restent, et retrouvent leur
  rôle exact : l'image installe des ARCHIVES, qui ne portent aucune trace
  de leur commit, donc son constructeur est le seul à le savoir. Il le
  dit maintenant à card par `CARD_COMMIT` / `STASE_COMMIT`, que la
  résolution de card lit en premier. Un test parcourt cette chaîne en
  entier, en sous-processus, là où l'ancien forçait les constantes et ne
  disait donc rien du chemin réel.

  Le service exige de ce fait **card >= 0.4.0**. Rien ne le vérifie à
  l'installation, l'image posant la ref de son choix : l'exigence est
  donc dite par une erreur explicite au démarrage plutôt que par un
  `AttributeError`.

## 0.3.0 (2026-08-05)

### Ce qui change en suivant `card`

Le service suit `main`, donc ces changements arriveront en ligne au
`make update` suivant sans geste ici. Ils sont notés parce qu'ils se
voient dans les réponses, pas parce qu'il y aurait quelque chose à faire.
Le détail et les raisons sont dans le CHANGELOG de card (2026-07-30 et
2026-08-01).

- **Six fiches rendent d'autres valeurs.** `fQ01A`, `fQ05A`, `fQ10A` et
  leurs `delta-*_H` ne comptent plus les lacunes au dénominateur de leur
  fréquence de dépassement. Une chronique trouée rendait jusque-là une
  fréquence trop basse, exactement de sa part de lacunes. Un résultat
  antérieur n'est donc pas comparable au même appel aujourd'hui : c'est
  le commit de card publié dans chaque réponse qui les distingue.
- **`/v1/cards/{id}/figure?lang=en` est entièrement en anglais.** Les
  explications de fonctions y restaient en français, seul morceau de la
  figure à ne pas être traduit.
- **Une figure dit désormais ce qu'elle calcule** là où six fiches
  annonçaient l'inverse, et les valeurs littérales d'un appel
  (`ratio_longest_run(dQXA, 2)`) ne sont plus tues.

### Ajouté

- **La règle de numérotation dit enfin QUAND couper, et pourquoi presque
  jamais ici (2026-08-05).** « Le service n'a pas besoin d'être tagué »
  restait une décision sans frontière : elle est vraie au rythme des
  correctifs, fausse quand le contrat change, car `API_VERSION` part dans
  chaque réponse et dans l'OpenAPI. La règle nomme donc l'exception (une
  route, un champ, le calcul d'empreinte, une règle de quota se publient
  le jour où ils sont livrés) et assume le reste : laisser le numéro en
  place est le bon comportement, pas un oubli. `set_version.py --etat`
  donne les faits (dernier tag, commits depuis, entrées non publiées)
  sans rien décider. La même commande existe dans card et dans stase, où
  la règle est plus exigeante puisqu'on les installe. Au passage, le
  CLAUDE.md renvoyait à un « Versions, en quatre phrases » qui n'a jamais
  existé dans ce dépôt : c'était celui de card, recopié.

- **`/v1` publie les limites du service (2026-07-29) :** bloc `limits`,
  avec les seuils de bascule en job, les plafonds de job et les quotas
  par minute. Un client ne pouvait les découvrir qu'en se cognant à un
  422 ou à un 429, alors qu'il en a besoin pour découper sa liste,
  choisir entre l'appel direct et le job, ou espacer ses requêtes.

  Les valeurs sont LUES dans les modules qui les appliquent, jamais
  recopiées. C'est la même règle que pour les numéros de version, et elle
  vient de se rappeler à nous : la description de `/v1/extract` annonçait
  encore « défaut 10 stations, 20 fiches » alors que le seuil était
  devenu double. Les descriptions disent désormais la règle, ce bloc
  donne les valeurs, et un test refuse tout plafond écrit en clair dans
  une description d'opération ou de paramètre.

- **Le résultat d'un job a enfin toutes ses représentations
  (2026-07-29) :** `/v1/jobs/{id}/result.csv` et
  `/v1/jobs/{id}/result/figure`, en plus du JSON. Demander `trend.csv`
  et recevoir un ticket dont le résultat n'existait qu'en JSON était une
  friction absurde, et contredisait la doctrine « une représentation,
  une URL » appliquée partout ailleurs.

  Le résultat d'un job est une **ressource** : ses représentations ne
  dépendent pas de la porte d'entrée. Un job déposé en demandant du JSON
  se récupère en CSV, et l'inverse. Ce qui limite le choix n'est pas
  l'endpoint d'origine mais ce que le résultat CONTIENT : une extraction
  n'a pas de tendance à dessiner, `/result/figure` y répond 422 en
  nommant la représentation qui, elle, existe. Rien n'est recalculé et
  le JSON n'est pas resérialisé : un résultat gelé est un artefact
  citable, un CSV et une figure en sont des rendus.

  **L'ajout rouvrait le risque de duplication**, sur l'axe du rendu
  cette fois : les trois rendus étaient alimentés par les DataFrames
  vivants, alors qu'un résultat gelé n'existe que sérialisé. Trois
  occasions d'écrire un second chemin. La règle posée est donc qu'un
  rendu prend le résultat SÉRIALISÉ comme unique entrée, jamais un
  DataFrame, et les endpoints synchrones y passent aussi. Vérifié avant
  de s'engager : le CSV produit depuis l'une ou l'autre forme est
  identique à l'octet près. Un test compare désormais le CSV servi en
  direct et celui obtenu via un job.

  Au passage, l'orientation est normalisée par le rendu lui-même. Elle
  l'était chez l'appelant, ce qui suffisait tant qu'il tenait des
  DataFrames : un résultat gelé sous `orient=columns` aurait produit une
  figure vide, sans erreur.

- **Le seuil de bascule en job suit le COÛT, plus le nombre de stations
  (2026-07-29).** Mesuré en production : télécharger une chronique coûte
  environ 1,2 s, la calculer 0,04 s, trente fois moins. Les mêmes vingt
  stations valent donc 24 s à froid et 1 s à chaud. Le compteur unique
  tranchait au mauvais endroit : une demande de vingt stations déjà en
  cache partait en file, avec ticket, attente et aller-retour, pour
  économiser une seconde.

  Deux seuils désormais, chacun sur ce qu'il borne réellement.
  `CARD_API_SYNC_STATIONS` (10) compte les stations **à télécharger** et
  tient la durée d'une réponse immédiate.
  `CARD_API_SYNC_STATIONS_CACHED` (60) compte le total et évite qu'une
  demande énorme, fût-elle toute en cache, monopolise un worker. Savoir
  si une chronique est là est une lecture de date de fichier, sans
  réseau, au même critère de fraîcheur que le téléchargement.

  Conséquence assumée : la même URL peut partir en file au premier appel
  et répondre en direct au second. C'est voulu. Le coût réel varie, il
  est normal que la décision suive, et la variation joue toujours dans
  le sens de l'utilisateur.

- **Les refus de quota sont journalisés (2026-07-29).** `check_rate`
  levait son 429 avant tout `log_usage` : un utilisateur repoussé ne
  laissait aucune trace. Impossible de savoir si le plafond mordait, sur
  qui ni sur quel endpoint, donc impossible de le régler autrement qu'à
  l'intuition. Le refus s'écrit maintenant au journal comme **événement**
  et non comme usage, avec la famille, l'endpoint et le plafond atteint.
  Il ne grossit donc aucun compteur d'usage : quelqu'un qu'on repousse
  n'a rien consommé.

  `make stats` affiche une ligne `REFUS`, muette tant qu'il n'y en a pas,
  qui donne le nombre d'**IP distinctes** repoussées. C'est la question
  qui permet de trancher : une personne bloquée trente fois est un script
  à qui il faut expliquer la liste, trente personnes bloquées une fois
  est un plafond trop bas.

  L'écriture se fait hors du verrou de la fenêtre glissante : `_append`
  prend le même `_lock`, qui n'est pas réentrant, donc journaliser depuis
  la section critique aurait figé le service au premier dépassement.

- **`make stats` distingue la représentation demandée (2026-07-29).** Un
  CSV et une figure se comptaient comme du JSON : impossible de savoir si
  ces deux sorties, ajoutées la veille, servaient à quelqu'un. Le journal
  reçoit un champ `rendu` et le tableau de bord affiche la répartition.
  Les entrées antérieures n'ont pas le champ et comptent pour du JSON, ce
  qu'elles étaient.

  **Et la consultation du catalogue est enfin comptée.** Les endpoints
  de découverte (`/v1/cards`, `/v1/stations`, `/v1/vocabulary`, le détail
  et la figure d'une fiche) ne journalisaient rien, alors que c'est
  probablement là qu'est le gros du trafic : le tableau de bord
  sous-estimait l'audience, ce qui gêne précisément ce à quoi il sert.

  Le journal se fait dans la dépendance `rate_light`, en un seul endroit
  plutôt que dans cinq signatures, si bien qu'un endpoint léger ajouté
  demain sera compté sans qu'on y pense. **Restent muets** ceux qu'une
  machine appelle en boucle, et qui rempliraient le journal sans rien
  dire de l'usage : la sonde de santé, le suivi et le résultat d'un job,
  et les deux racines.

  Les deux familles, **calcul et découverte, ne sont jamais
  additionnées** : d'un ordre de grandeur différent, une somme unique
  serait écrasée par la découverte et ne dirait plus rien du calcul. Les
  entrées antérieures n'ont pas de famille et comptent pour du calcul, ce
  qu'elles étaient.

- **Mentions légales (2026-07-29).** Un service public en ligne en a
  besoin, et celui-ci d'autant plus qu'il journalise un dérivé de
  l'adresse IP. Une section du README les porte : éditeur (INRAE, UR
  RiverLy), responsable de la publication, hébergement, propriété
  intellectuelle, et un volet **données personnelles** qui dit ce qui est
  enregistré (jamais l'IP, seulement un condensat salé et tronqué),
  pourquoi (la preuve d'impact attendue en recherche publique), combien
  de temps, et à qui écrire, DPD d'INRAE compris.

  Le champ **`termsOfService`** du contrat, qui pointait jusqu'ici la
  section des quotas, pointe désormais celle-ci : c'est le champ prévu
  pour ça, et il rend les mentions lisibles par une machine autant que
  par un visiteur. Le lien visible est en fin de ligne de contacts dans
  l'en-tête.

  **Alignées sur la politique d'INRAE le même jour.** L'adresse du
  délégué à la protection des données que j'avais supposée était fausse
  (`dpd@` au lieu de `cil-dpo@`), et la relecture de
  <https://science-ouverte.inrae.fr/fr/donnees-personnelles> a surtout
  révélé un manque de fond : le texte ne traitait que le journal
  anonymisé et **passait sous silence les clés de priorité**, qui sont
  nominatives. Le fichier de clés conserve un nom et un organisme
  jusqu'à la révocation : c'est un traitement de données personnelles à
  part entière, avec sa finalité, sa base légale (l'exécution de la
  mission d'intérêt public d'INRAE, formulation d'INRAE) et des droits
  qui, eux, s'exercent réellement. Les deux traitements sont désormais
  distingués, la voie de recours CNIL est indiquée, et il est dit que la
  demande de clé passe par une **issue publique**, ce que personne ne
  devine.

  **Réserve qui subsiste** : l'éditeur, le responsable de la publication
  et l'hébergeur sont rédigés d'après le bon sens et non d'après un
  modèle institutionnel. Ces trois lignes gagneraient une validation par
  le service compétent d'INRAE.

- **card-api a enfin un CI (2026-07-29) :** pytest sur 3.11 et 3.12, ruff
  à la version épinglée du `pyproject.toml`. Le dépôt rejoint card et
  stase, et 73 tests cessent de ne tourner que sur une seule machine. Le
  **déploiement reste manuel** (`make update` sur la VM), réserve
  explicite et non rediscutée : la production suit `main`, mais le moment
  se décide. Les tests réseau restent derrière `CARD_API_LIVE`, un CI qui
  dépend d'un service tiers virant rouge un jour de maintenance.

- **Le plafond « toutes les fiches » cesse de périmer (2026-07-29) :**
  `CARD_API_PRIORITY_CARDS` vaut désormais **0 = sans limite**, au lieu
  de `226`, qui était la taille du corpus au jour où la valeur a été
  écrite. Elle voulait dire « toutes les fiches » mais redevenait un vrai
  plafond dès que card en gagnait une, sans que personne ne l'ait décidé
  et sans que rien ne le signale. Un plafond doit être un choix, pas une
  coïncidence avec une donnée qui bouge ailleurs.

- **Les listes se collent au lieu de se recopier (2026-07-28).**
  Enchaîner deux endpoints demandait de relever les identifiants un par
  un dans une réponse JSON puis de les rejoindre par des virgules à la
  main : quinze copier-coller pour une sélection de stations, autant
  pour les variables, et une faute de frappe donnait un 404 sans dire
  laquelle. `/v1/stations` rend désormais `codes` et `/v1/cards` rend
  `ids` : la sélection déjà jointe, à coller telle quelle dans le
  paramètre de l'endpoint suivant. Rien de plus qu'une chaîne de
  caractères dans la réponse, mais c'est la corvée qui décidait de
  l'abandon.

- **La fenêtre d'analyse démarre en 1968 (2026-07-28).** Sans `start`,
  le service prenait toute la chronique, et `/docs` pré-remplissait
  `1970-01-01 → 2020-12-31`, une fenêtre arbitraire close six ans avant
  aujourd'hui. Le défaut du SERVICE devient **`1968-01-01`** : la borne
  d'analyse du projet, celle des validations MAKAHO, et le point à partir
  duquel le réseau hydrométrique français est assez fourni pour que des
  stations se comparent entre elles. Laisser courir jusqu'aux plus
  anciennes séries donnait, sans que personne ne l'ait demandé, des
  périodes de longueurs très différentes d'une station à l'autre.

  **Pas de borne de fin symétrique** : on veut suivre la chronique
  jusqu'à son dernier jour disponible, donc ne pas en poser. Conséquence
  assumée : les mesures antérieures à 1968 ne sont plus reprises par
  défaut ; elles s'obtiennent en donnant `start`, et la période effective
  est publiée dans chaque réponse, donc un résultat dit toujours sur quoi
  il porte.

- **Le tableur, sans perdre la provenance (2026-07-28) :**
  `/v1/extract.csv` et `/v1/trend.csv` rendent les mêmes données qu'à
  l'URL nue, en fichier ouvrable au tableur. Virgule et point décimal,
  pas le `;` de Hub'Eau : les clients documentés dans le README sont
  pandas et R.

  Le point qui décidait de l'intérêt de la chose : **un CSV ne sait pas
  porter de bloc `versions`, de SWHID, d'empreinte ni de droits.** Livré
  nu, il devient en trois copies un tableau de chiffres dont plus
  personne ne sait d'où il vient, c'est-à-dire ce que ce service existe
  pour éviter, et Hub'Eau ne résout pas ce point. La provenance part donc
  en **lignes de commentaire `#`** en tête de fichier, que
  `read_csv(comment="#")` et `read.csv(comment.char="#")` sautent d'elles-
  mêmes et qui survivent à l'enregistrement, contrairement à un en-tête
  HTTP.

  Le nom proposé au téléchargement porte l'analyse, du plus général au
  plus particulier :
  `card-api_trend_F700000103_QA-VCN10_AR1_2005-2026_ac9c7eed.csv`. La
  période y vient de la **donnée** et non de la demande (« depuis 1970 »
  sur une station ouverte en 2005 mentirait), et le nom se termine par
  l'**empreinte des données** plutôt que par une date de génération :
  deux fichiers de même nom ont la même source, et deux extractions
  séparées par une révision Hub'Eau ne s'écrasent pas. Détail et
  arbitrages dans `dev/decisions.md`.

  **Aucune virgule dans le bandeau `#`.** Un tableur n'a pas de notion de
  commentaire : il affiche ces lignes comme des données et les découpe
  sur les virgules, éparpillant la provenance sur huit colonnes. Les
  quoter la garderait en une cellule, mais la ligne ne commencerait plus
  par `#` et pandas cesserait de la sauter : le remède serait pire. Le
  bandeau n'emploie donc que `·`, y compris pour les listes de stations
  et de fiches. Un test le garantit.

- **La tendance se lit aussi dessinée (2026-07-28) :**
  `GET /v1/trend/figure` rend le **même** résultat en table, une ligne
  par variable, avec le sens, l'ampleur dans l'unité de la variable, la
  pente relative en %/an, la p-value et le **verdict en clair**. Jusqu'ici
  il fallait savoir que `h: true` signifie « stationnarité rejetée » pour
  lire une réponse, ce que personne ne sait à la première visite.

  Livré le matin en `format=text` sur `/v1/trend`, **refait le jour même
  en endpoint séparé.** La raison est le contrat : OpenAPI ne sait pas
  dire « `text/plain` quand `format=text` », si bien que l'opération
  annonçait du JSON en rendant du texte. Aucune précaution ne rattrape
  ça, c'est une limite du format. Ce qui rendait le paramètre tentant,
  la peur de recopier neuf paramètres, n'existait pas : FastAPI accepte
  un modèle Pydantic comme paramètres de requête, les deux endpoints les
  déclarent donc **une** fois et le contrat les rend identiques. La règle
  qui en sort, écrite dans `dev/decisions.md` : **une représentation, une
  URL**, extension de chemin quand seul l'encodage change
  (`/v1/trend.csv`), sous-ressource quand l'information change
  (la figure retire les intervalles et ajoute un verdict).

- **HTTPS sur `card-api.riverly.inrae.fr`, et le contrat le dit
  (2026-07-28).** Le nom de domaine et certbot étant en place, ce qui
  bloquait la diffusion des clés est levé : un jeton ne transite plus en
  clair. L'adresse est publiée dans le bloc `servers` d'`openapi.json`,
  d'où deux effets : `/docs` affiche l'adresse réelle du service, et un
  client à qui l'on envoie le seul fichier de contrat sait où taper,
  alors qu'il devait jusqu'ici la déduire de l'endroit d'où il l'avait
  chargé. Elle vient de `CARD_API_PUBLIC_URL` et **pas** d'une constante
  du code : vide en développement, sinon le « Try it out » d'une
  instance locale part sur la production. Deux variables et non une
  (`DOMAIN` sert au frontal) parce que le schéma ne se déduit pas d'un
  nom : une IP nue reste en HTTP.

- **La clé de priorité existe enfin dans le contrat (2026-07-28).** Elle
  fonctionnait depuis le début, mais `usage.priority_of` lisait
  l'en-tête à la main, sans qu'aucun schéma de sécurité ne la déclare.
  Deux conséquences invisibles depuis le code : un client ne pouvait pas
  découvrir que le service accepte une clé, et un porteur de clé n'avait
  **aucun moyen de la présenter depuis `/docs`**, où `GET /v1/jobs`
  rendait donc 401 sans recours. Déclarée en `apiKey`/`header`, elle
  fait apparaître le bouton « Authorize » et part dans toutes les
  requêtes de la page. Elle reste **facultative** (`auto_error=False`) :
  c'est ce qui garde le service public, et rien ne change côté serveur.
  Le cadenas que Swagger ajoute alors sur chacune des quinze opérations
  est masqué : identique partout, il ne distingue rien et suggère le
  contraire de la vérité.

- **L'ordre des sections de `/docs` suit le parcours (2026-07-28) :**
  `stations` passe avant `data`. On choisit une station avant
  d'extraire, et c'est le code trouvé là qui remplit le champ `stations`
  d'`extract`. L'ordre de la page est celui de la liste `_TAGS`, ni
  alphabétique ni celui des routes.

- **La durée de chaque requête s'affiche (2026-07-28).** Sur une API où
  une extraction prend quelques secondes et une tendance davantage,
  c'est ce qui dit s'il faut passer par un job. Elle se lisait
  jusqu'ici en devinant.

- **`GET /` cesse de rendre 404 (2026-07-28).** Taper le nom de domaine
  dans une barre d'adresse renvoyait `{"detail": "Not Found"}` : correct,
  mais désobligeant pour quelqu'un qui n'a rien fait de mal. La racine
  rend désormais un **panneau indicateur** dans la forme des « landing
  pages » d'OGC API : un titre, une phrase, et un tableau `links` où
  chaque entrée porte sa **relation** (`service-desc` pour le contrat,
  `service-doc` pour la documentation, `latest-version` pour `/v1`). Un
  client générique sait suivre ces relations sans rien connaître du
  service, ce qu'une redirection vers `/docs` ne permettrait pas. Le
  détail reste dans `/v1` : la racine renvoie, elle ne redit pas. Le
  dessin n'est pas choisi au hasard, la file de calcul suit déjà OGC API
  Processes.

- **Le lint est reproductible, ou il ne sert à rien (2026-07-28).** Le
  service n'avait ni ruff dans ses dépendances de développement, ni jeu
  de règles déclaré : `ruff check` appliquait les défauts de la version
  attrapée sur la machine, qui s'élargissent au fil des sorties. C'est
  le mécanisme exact des échecs de CI à répétition rencontrés sur card.
  Deux verrous, tous deux nécessaires : la **version est épinglée** dans
  `pyproject.toml` (`[dev]`), le **jeu de règles est déclaré** dans le
  même fichier (`E4`, `E7`, `E9`, `F`, comme card et stase). Un seul
  endroit les porte : recopier le numéro dans un fichier de CI, comme le
  fait card, recrée l'écart d'un cran plus loin. `make lint` passe par
  le ruff du venv, jamais par celui du PATH.

- **Une identité visuelle sur `/docs` (2026-07-28) :** le logo INRAE
  aligné à droite du titre, qui repasse au-dessus sous 640 px, et
  l'émoji 🎴 dans l'onglet du navigateur, là où figurait celui de
  FastAPI. Aucun des deux n'est une balise injectée dans la page :
  le logo est un pseudo-élément du titre posé en **masque** (le SVG ne
  sert que de découpe, la couleur vient de la gamme, donc le logo est du
  même gris que le titre et suivra `--text` si elle change), la favicon
  une URL `data:`. Même règle que le reste du thème, et même conséquence :
  si l'une cesse un jour de s'appliquer, la page rend un titre sans logo,
  elle ne casse pas. Détail dans `dev/docs-theme.md`.

- **L'en-tête de `/docs` redevient lisible (2026-07-28).** La description
  charriait quatre liens au fil des phrases et une phrase sur la
  provenance des réponses : on ne savait plus si on lisait un texte ou un
  sommaire. Elle est maintenant **un paragraphe de prose** (ce que fait
  le service, pour qui, par où commencer) suivi de **deux lignes de
  liens de même forme** : où aller lire, puis à qui écrire (bug, demande
  de clé de priorité, courriel). La mécanique interne (commit, SWHID,
  droits) est retirée : ces champs voyagent dans chaque réponse, où ils
  servent.

  **Réorganisé le 2026-07-29 en quatre lignes**, dans l'ordre de ce
  qu'un visiteur doit retenir : la **bibliothèque Python d'abord** (le
  service est une porte d'entrée, pas un moteur de calcul de masse ; qui
  a du volume ou ses propres données a intérêt à calculer en local),
  puis à qui écrire, puis où aller lire, puis sous quels droits (code
  GPL, données Licence Ouverte).

  Les lignes absorbent la **licence** et le **contact**, que Swagger
  rendait chacun à sa façon, l'un suivi d'un « - Website » écrit en dur
  dans son code. Trois présentations d'une même chose sur quinze
  centimètres de page, c'en est une de trop.

  D'où la règle qui s'est dégagée, et qui vaut au-delà de ces deux
  champs : **`openapi.json` porte tout, `/docs` ne montre que ce qui aide
  à lire.** Un champ de plus dans le contrat ne coûte rien à personne et
  sert une machine ; une ligne de plus à l'écran coûte à chaque
  visiteur. Le bloc `info` est donc désormais **complet** (`summary`,
  `termsOfService` renvoyant aux quotas, `contact`, `license`), et
  quatre de ces champs sont **masqués par le calque**, pas retirés :
  `summary` redit la première phrase de la description, mais un
  catalogue d'API l'affiche seul ; `license` est le seul endroit où un
  moissonneur lit sous quels droits réutiliser, et il ne lit pas de la
  prose. Un test tient les deux bouts.

- **Le contrat OpenAPI pré-mâche le formulaire (2026-07-27).** Le travail
  a porté sur `openapi.json`, pas sur l'habillage : ce qu'on y écrit sert
  à la fois la personne qui remplit un champ dans `/docs` et la machine
  qui lit le contrat, alors qu'une règle de CSS ne sert que la première.
  - **Les six facettes de classification deviennent des énumérations**,
    dérivées de `card.vocabulary()` et donc jamais recopiées ici. Swagger
    les rend en **menus déroulants** au lieu d'une saisie libre que
    personne ne pouvait deviner, et un client connaît les valeurs sans
    appeler `/v1/vocabulary`. `lang`, `orient`, `mk` et `endpoint` de
    même : **neuf vérifications écrites à la main disparaissent**, le 422
    devient automatique et annonce les valeurs acceptées.
  - **La documentation des paramètres passe de la prose à chaque champ**,
    où elle se lit au moment de le remplir. Les facettes portent en plus
    la glose française de chaque slug, sans quoi le menu n'afficherait
    que `low-flows`.
  - **Le corps de `POST /v1/jobs` porte un exemple complet**, donc
    déposer un job ne demande plus de rédiger du JSON.

  Côté affichage, trois réglages de Swagger et rien d'autre :
  `docExpansion: "none"` (on arrive sur un index replié au lieu d'une
  page entièrement dépliée), `showCommonExtensions` et `showExtensions`
  remis à `false`, que **FastAPI** allume par défaut et qui imprimaient
  `pattern`, `maxLength`, `minimum` sur chaque paramètre. Aucun de ces
  réglages ne touche `openapi.json` : le contrat reste complet, c'est la
  page qui choisit ce qu'elle montre d'emblée.

- **Passe de forme sur `/docs`**, uniquement du CSS dans
  `theme-identity.css` et des `summary` de routes. La barre
  repliée d'une opération porte maintenant **ce que fait l'action**
  (« Catalogue, filtrable par facette ») alignée à droite, au lieu du
  nom de la fonction Python que FastAPI dérivait faute de `summary`. On
  lit les quatorze actions sans en dérouler aucune. Chevrons supprimés,
  badges de méthode réduits, pastilles de version ramenées à un seul
  cadre, `Execute` rendu à la taille d'un bouton, barre de couleur sous
  « Parameters » et doubles filets retirés.

  Finitions du 2026-07-28 : un paramètre obligatoire n'est plus signalé
  deux fois (l'étoile rouge collée au nom disparaît, la mention
  « required » se range en pile sous lui), le survol d'un titre de
  section passe de l'aplat à un simple retrait d'intensité, les boutons
  « Copier » et « Télécharger » d'un bloc de code cessent de se
  chevaucher, et une première règle de largeur de fenêtre rend la barre
  repliée d'une opération lisible sous 640 px.

  La règle de travail vaut d'être notée : **rien qui ne soit une règle
  CSS ou une chaîne de caractères.** Une règle qui cesse de s'appliquer
  après une montée de Swagger laisse la page reprendre son apparence
  d'origine, elle ne casse rien. C'est la différence de nature avec un
  greffon, qui s'accroche à des noms de composants internes.

- **Le thème se retouche à la main, sans rien reconstruire.** Le calque
  écrit à la main était *concaténé* au calque de couleurs engendré :
  toute retouche de style, même d'une virgule, exigeait de relancer
  `build_theme.py`, et l'oublier se manifestait par « ma règle ne marche
  pas » alors qu'elle n'était jamais partie au navigateur. Ce sont
  désormais **deux feuilles servies l'une après l'autre** :
  `static/swagger-colors.css` (engendré, ne bouge qu'à une montée de
  version de Swagger) et `static/theme-identity.css` (écrit à la main,
  servi tel quel). Retoucher l'apparence tient en deux gestes : éditer
  le second, recharger la page.

  Chaque `<link>` porte en plus une **empreinte du contenu du fichier**,
  d'où deux effets : le navigateur ne sert plus une version périmée une
  heure durant, et en production un `make update` prend effet tout de
  suite au lieu d'attendre l'expiration chez chaque visiteur.

  Le calque à la main a ensuite été rangé : sept sélecteurs étaient
  déclarés deux ou trois fois et n'agissaient que par leur dernière
  occurrence, un filet était posé puis retiré. 105 blocs sont devenus
  92, à rendu strictement identique (comparaison des captures pixel à
  pixel, avec témoins de stabilité des deux côtés).

  Deux pièges rencontrés, tous deux invisibles hors de l'écran : le CSS
  de Swagger vendorisé par un autre service n'a pas les mêmes règles que
  celui du CDN (il faut lire le bon), et un commentaire mal refermé dans
  le calque fait avaler la règle suivante sans le moindre message. Le
  `check()` de `build_theme.py` retire les commentaires avant de valider,
  donc il ne voit pas ce cas.

  Tenté puis **retiré le même jour** : replier le tableau des réponses
  documentées derrière un bouton. Swagger n'expose aucun réglage pour
  ça, et y arriver demandait d'empiler un greffon React injecté par
  remplacement de chaîne dans le gabarit HTML de FastAPI, un sélecteur
  CSS disputant une classe que Swagger partage entre le tableau
  documenté et la réponse réelle, et un correctif d'encodage pour les
  libellés français du greffon. Trois bricolages pour replier un
  tableau, et le bouton n'a même pas été vérifié au clic. Sur Swagger,
  la couleur et la configuration sont bon marché, la **forme** ne l'est
  pas : c'est le constat d'entrée de la session, et l'avoir éprouvé une
  seconde fois ne l'a pas changé.

- **Empreinte des données d'entrée** (`data_fingerprint`), qui répond à
  une question et une seule : deux résultats reposent-ils sur la même
  donnée ? Hub'Eau révise ses chroniques, et sans elle un écart entre
  deux calculs ne se distinguait pas d'un changement de code, il fallait
  enquêter. Le résultat gelé d'un job porte en plus le détail par station
  (`data_fingerprints`), la verbosité étant utile dans l'artefact qu'on
  archive et déplacée dans une réponse immédiate.

  Calculée sur les octets des colonnes et non sur le fichier de cache :
  gzip inscrit un horodatage dans son en-tête, donc deux compressions
  d'une même donnée donnent des octets différents. Passer par les
  tableaux rend aussi l'empreinte indépendante du format CSV et des
  versions de pandas. Prise sur la chronique entière, avant tout filtre
  de période, puisque c'est la source qu'on identifie. Coût mesuré :
  2 ms par station, soit un demi-dixième de seconde pour les 228 stations
  du RRSE.

- Les réponses **synchrones** portent `data_fetched_at`, qui n'existait
  que dans les jobs. Un résultat immédiat est tout aussi archivable
  qu'un résultat de job, il doit dire la même chose.

### Modifié

- **La section « État » du CLAUDE.md ne raconte plus une passe de
  travail (2026-08-05).** Le paragraphe de finalisation des 2026-07-28
  et 29 affirmait « les trois dépôts sont verts », phrase qui ne peut
  que vieillir, et redisait ce que le CHANGELOG et le CI portent déjà.
  Le déploiement resté manuel, seul point durable qu'il contenait, est
  une décision consignée dans `CHANTIERS.md`. Le CLAUDE.md indique aussi
  où lire la procédure de ménage documentaire commune aux trois dépôts
  (`../card/docs/dev/NETTOYAGE.md`), qui n'était nommée que dans card.

- **Une station sans série est écartée, plus fatale (2026-07-29).** Une
  demande de vingt stations échouait entièrement dès que l'une d'elles
  n'avait rien à donner, le travail déjà fait compris. Cas rencontré :
  `U430003001`, la Saône à Dracé, échelle aval de Mâcon. Le référentiel
  Hub'Eau la donne en service, jamais fermée, fiche à jour, et ne publie
  aucun QmnJ pour elle. C'est une échelle limnimétrique : elle mesure une
  hauteur, et sans courbe de tarage une hauteur n'est pas un débit.

  Rien ne permettait de l'éviter en amont. `/v1/stations` proxie un
  registre administratif des stations qui EXISTENT, pas un catalogue des
  séries disponibles, et ses deux champs plausibles n'en disent rien :
  `type_station` vaut STD partout, et `en_service` est à contre-emploi,
  une station fermée gardant l'historique qu'une étude de tendance veut.
  Demander la série est le seul test.

  Le résultat décrit donc maintenant ce qu'il CONTIENT : `stations` liste
  les stations calculées, `stations_requested` celles demandées, et
  `stations_omitted` les écartées avec un motif lisible par un programme
  (`no_series`, `no_data_in_period`, `ambiguous_site`) et par un humain.
  Le bloc est toujours présent, vide quand tout va bien. **`stations`
  change de sens** : il recopiait la demande, il décrit les données. Une
  jointure faite dessus porterait à faux autrement.

  La ligne de partage retenue n'est pas la gravité mais la
  reproductibilité : un fait stable de la station se rapporte, une panne
  Hub'Eau reste une erreur `504`. Sauter la seconde produirait, les jours
  d'incident, des résultats discrètement amputés que personne ne
  remarquerait. Et si aucune station n'a de série, la demande est refusée
  en `404` : un résultat sans lignes se laisse lire comme un résultat.

  L'omission voyage dans toutes les représentations, lignes `#` du CSV et
  figure comprises, comme le ticket de job la veille. Arbitrage complet
  dans `dev/decisions.md`, y compris la piste écartée d'un cache de
  disponibilité qui deviendrait faux le jour où Hub'Eau publie la série.

- **`make stats` garde la même forme, pleine ou vide (2026-07-29).** Les
  lignes n'apparaissaient qu'au-dessus de zéro. Le tableau changeait donc
  de forme d'un jour à l'autre, on cherchait des yeux une ligne qu'on
  s'attendait à trouver, et on ne distinguait plus « personne n'a appelé
  `/v1/vocabulary` » de « je ne sais pas ». Toutes les lignes sont
  désormais là, zéro compris, depuis des listes fixes. Un zéro est une
  information, souvent la plus utile : il dit qu'un endpoint qu'on
  maintient ne sert à personne.

  **La découverte est ventilée comme le calcul**, une courbe par
  endpoint : savoir si les gens consultent `stations` ou `cards` demandait
  un détail que seule la famille calcul avait. Le suivi de ses propres
  jobs (`job_list`, `job_delete`) a sa ligne à part : il partage le quota
  léger, donc la famille découverte, mais consulter ses tickets n'est pas
  consulter le catalogue. Les trois familles partagent enfin une même
  gouttière, l'alignement étant ce qui rend deux courbes comparables.

  Au passage, une ligne trop longue était coupée en silence : « ✗ 5
  échecs » se lisait « ✗ 5 éc », un chiffre amputé qu'on croit complet.
  Les compteurs de la file sont maintenant mesurés avant d'être écrits, et
  ce que le cadre coupe malgré tout porte un point de suspension.

- **Quotas par IP relevés, de 10 à 60 requêtes de calcul par minute, et
  de 60 à 300 pour le catalogue (2026-07-29).** Ils avaient été posés bas
  par prudence, avant tout usage réel. Ce compteur n'est pas ce qui
  protège la VM : le sémaphore de calcul sérialise les traitements lourds
  et la bascule en job absorbe les grosses demandes, quel que soit le
  rythme des appels. Il compte d'ailleurs des requêtes et non leur coût,
  alors qu'une requête de 10 stations et 20 fiches pèse cent fois une
  requête d'une station. Serré, il gênait surtout deux innocents : un
  établissement entier derrière une seule IP publique, DREAL ou agence de
  l'eau, où le plafond se partage entre collègues sans que personne
  n'aille vite, et la boucle station par station, premier script que tout
  le monde écrit. Les refus étant désormais mesurés, ces valeurs se
  resserreront à la charge observée s'il le faut, et plus à l'intuition.
  Raisonnement complet dans `dev/decisions.md`.

- **Le message du 429 enseigne la bonne forme d'appel (2026-07-29).** Il
  n'offrait que « demandez une clé de priorité », c'est-à-dire une
  attribution manuelle, comme seule issue à un service public par défaut.
  Il rappelle maintenant que `stations` prend une LISTE et qu'une demande
  trop grosse bascule d'elle-même en file, ce qui est la vraie réponse
  dans la quasi-totalité des cas. Même conseil ajouté au README.

- **Une clé de priorité se demande par courriel, plus par une issue
  GitHub (2026-07-29).** Le gabarit d'issue est retiré. Il était
  inutilisable, pour trois raisons qui se cumulaient et dont la première
  suffisait :

  - les issues d'un dépôt **public sont publiques**, et le réglage
    n'existe pas : le jeton ne pouvait pas repartir par là sans être
    divulgué à tous ;
  - le formulaire **ne demandait aucune adresse**, donc il n'existait
    aucun canal pour répondre en privé ;
  - il fallait un **compte GitHub**, barrière rédhibitoire pour le
    public visé, agences de l'eau, DREAL et bureaux d'études.

  Le lien de l'en-tête est désormais un `mailto:` qui porte l'objet et le
  canevas de la demande, ce qui donne la structure du formulaire sans le
  formulaire. Rien n'a été mis à la place du gabarit dans le sélecteur
  d'issues : le README et l'en-tête disent déjà où écrire, une entrée de
  plus n'aurait fait qu'un détour supplémentaire. À l'échelle réelle, quelques demandes par an et une
  attribution manuelle assumée, le courriel n'est pas un pis-aller :
  c'est le bon outil. Un formulaire hébergé n'éviterait pas d'avoir à
  répondre par courriel de toute façon.

- **Le ticket de job n'est plus pré-rempli dans `/docs` (2026-07-29).**
  Il portait `3f2a9c1b7e4d8506`, qui a exactement la forme d'un vrai
  ticket, seize hexadécimaux comme en produit `token_hex(8)` : rien ne le
  distinguait d'une valeur prête à exécuter. Or **tous les autres
  exemples de la page marchent** si on les exécute, alors que celui-ci ne
  pouvait jamais marcher, un ticket n'appartenant qu'à la demande qui l'a
  produit. Le champ semblait donc rempli et rendait un 404.

  Vide, il se voit : Swagger signale un paramètre de chemin manquant et
  refuse d'exécuter, ce qui est justement la consigne à transmettre. La
  description dit maintenant où prendre son ticket, et le 404 le redit
  pour qui colle un ticket périmé. La règle est consignée à côté des
  autres exemples, avec le critère qui la justifie : un exemple qui ne
  peut pas fonctionner n'est pas un exemple.

- **Le sélecteur de serveur de `/docs` est masqué (2026-07-29).**
  Swagger le rend dès qu'un bloc `servers` existe, même avec une seule
  entrée : un menu déroulant qui ne sélectionne rien et répète l'adresse
  de la page qu'on lit. Masqué et non retiré du contrat, parce que les
  deux ne coûtent pas la même chose : `servers` donne au contrat une
  adresse absolue, la seule dont dispose un générateur de client ou
  quiconque lit `openapi.json` ailleurs que sur cette page. Le retirer
  produirait des clients pointant sur `/` pour gagner trente pixels.
  Même doctrine que les autres champs masqués, cf. `dev/docs-theme.md`, qui
  note aussi la condition : le masque suppose un seul serveur.

- **`CHANTIERS.md` ne garde qu'une piste ouverte (2026-07-29).** Le thème
  de `/docs` est refermé, le déploiement depuis le CI est une décision
  prise et non une piste, et la veille sur les décomptes est devenue une
  règle. Chaque élément est parti dans le document qui en porte la
  matière : `dev/docs-theme.md` pour la doctrine du thème, `CLAUDE.md` pour
  les deux règles. Un registre de pistes ouvertes qui accumule des
  décisions closes cesse de dire ce qui reste à faire.

- **La colonne de station devient `code_station` (2026-07-28),** et la
  colonne de valeurs d'`extract.csv` devient `value`. Avec la règle qui
  les décide, écrite dans `dev/decisions.md` : une colonne porte un nom
  **anglais snake_case**, sauf lorsqu'elle **relaie telle quelle** une
  donnée d'une source extérieure, auquel cas elle garde le nom de la
  source pour qu'une jointure se fasse sans traduction.

  Le code station n'est pas une valeur que le service calcule, c'est une
  valeur que Hub'Eau donne et qu'il transporte : joindre un `trend.csv`
  au référentiel obtenu par `stations_meta=true` s'écrit désormais
  `pd.merge(trend, meta)`, sans `left_on`/`right_on`. `id` ne disait pas
  l'identifiant de quoi, et `station` aurait été une métonymie : une
  station a un libellé et des coordonnées, la colonne n'en porte que le
  code. `valeur` était du français isolé au milieu de `date` et
  `variable`, une inattention de la veille.

  **L'empreinte des données change, et son préfixe reste `v1`.** Elle
  hache aussi le NOM des colonnes : une même chronique donne donc une
  empreinte différente d'avant sans que la donnée ait bougé. C'est le cas
  prévu par le préfixe de version, mais il n'a pas été incrémenté, et
  c'est délibéré : aucune empreinte n'avait encore été publiée à
  quiconque, il n'y avait donc rien à départager, et brûler un numéro sur
  un changement que personne ne peut observer aurait affaibli le signal
  pour le jour où il servira.

  **Au déploiement : vider `data/chroniques/` avant `make update`.** Les
  fichiers de cache portent l'ancien en-tête ; ils se retéléchargent
  seuls, rien n'est perdu.

- **La colonne `H` de la tendance devient `h` (2026-07-28),** en suivant
  stase où le renommage a eu lieu. C'était le dernier reste du portage R
  au milieu de `level`, `p`, `a`, `b`, `period_start` : dans le même
  dictionnaire de sortie, `P`, `STAT` et `TREND` avaient déjà été mis en
  minuscules, `H` avait été oublié. Rupture assumée, faite maintenant
  parce que les trois dépôts n'ont pas encore d'utilisateur extérieur.

  Les CSV de référence MAKAHO engendrés par R **ne sont pas touchés** :
  la traduction se fait à la lecture, dans `tests/test_makaho.py`. La
  validation contre ces goldens passe donc à l'identique, ce qui est la
  preuve que le renommage n'a rien changé au calcul.

- **Les facettes de `/v1/cards` filtrent par slug, et par lui seul**
  (rupture assumée : `?phenomenon=basses eaux` renvoie désormais 422 avec
  la liste des valeurs valides). Une requête désigne un concept, donc par
  un identifiant neutre ; une réponse le présente, donc dans une langue.
  Les libellés restent dans le résultat, dans `/v1/vocabulary` et sous
  `lang=`. La bibliothèque `card.list_cards()` reste plus permissive et
  accepte les libellés. Sans ce resserrement, un même concept avait trois
  orthographes et le contrat ne pouvait plus annoncer ses valeurs.

- **Revue FAIR (2026-07-24) et premiers correctifs.** Aucun changement
  récent de card ne casse le service (les 41 tests hors-ligne passent
  contre le card à jour : le rangement des fiches par régime et les
  renommages remontent par l'API Python, jamais par des chemins). Livré
  en phase 1 :
  - **route d'accueil `GET /v1`** : décrit le service, relie l'écosystème
    (card définit, stase calcule, Hub'Eau fournit) et pointe la
    réutilisation (API ponctuelle, lib Python, citation par swhid) ;
  - **bloc `rights`** dans les réponses de résultat et l'accueil : données
    Hub'Eau en Licence Ouverte / Etalab 2.0, définitions en GPL-3.0,
    résultat citable. Le trou FAIR-Reusable le plus réel (les droits sur
    la sortie n'étaient énoncés nulle part) ;
  - **CORS** ouvert (lecture) : un site web tiers peut appeler le service ;
  - **OpenAPI enrichi** : description qui situe le projet, `contact`,
    `license_info`, endpoints groupés par tags (service, cards, data,
    stations, jobs).

  Plan complet et phases suivantes : `dev/plans/2026-07-24_fair.md`.

- **`/docs` : champs éditables d'emblée et exemples pré-remplis.** Il
  fallait cliquer « Try it out » avant chaque essai, et les champs étaient
  vides. On ouvre maintenant `/docs`, on déplie `/v1/extract` et on exécute
  une vraie requête sans rien chercher (`F700000103`, `QA,VCN10`). Le pavé
  « Schemas » est masqué, il noyait la page. Les endpoints sont groupés par
  tags, le contact dit ce qu'il est (dépôt GitHub du service, il annonçait
  « INRAE, UR RiverLy » en pointant un dépôt personnel).

- **Thème sombre de `/docs`**, à la deuxième tentative. La première,
  le matin même, posait une centaine de règles écrites à l'estime : elles
  ne recouvraient qu'une fraction des 179 ko de CSS de Swagger, d'où un
  fond sombre avec la moitié des composants restés clairs, pire que le
  thème par défaut. Elle avait été « vérifiée » en constatant que le CSS
  était *injecté*, jamais que la page *rendait*.

  Le thème livré ne devine plus aucune classe : `scripts/build_theme.py`
  relit le CSS réel de Swagger et ré-émet chacune de ses règles de
  couleur transposée dans la gamme sombre, ce qui en couvre environ 420.
  Il s'est jugé à la capture d'écran, page dépliée et requête exécutée,
  ce qui a fait ressortir ce qu'aucun test n'aurait vu : « Request URL »
  en sombre sur sombre, boutons copier/télécharger restés clairs, champ
  invalide viré au saumon, et le coloriseur de Swagger qui barbouillait
  la barre de calendrier de la fiche dessinée.

  Gris neutres à gamme ouverte, couleur réservée aux méthodes HTTP et
  jamais seule porteuse de l'information, hors axe rouge/vert. Conception,
  palette et façon de vérifier : `dev/docs-theme.md`.

- README : les cinq exemples Python et les quatre exemples R sont
  rejoués contre une instance locale à Hub'Eau simulé, ce qui n'avait
  plus été fait depuis leur écriture. Tous passent. Ajoutés :
  `stations_meta=true`, qui rend un résultat autoportant et n'était pas
  documenté, les deux liens vers la définition d'une fiche, et une
  section « Citer » qui reflète la provenance réellement publiée plutôt
  que la seule version de card.

### Corrigé

- **Une station muette n'annule plus un JOB non plus, et la chaîne
  n'est plus écrite deux fois (2026-07-29).** La correction de la veille
  ne portait que sur les réponses immédiates. `jobs.py::_execute`
  réimplémentait la même chaîne, pour la seule raison d'afficher la
  progression, si bien qu'une demande de vingt stations continuait de
  mourir sur la première station sans série. Sa docstring affirmait
  « Même chaîne que les endpoints synchrones » : elle ne l'était pas.

  En mesurant les deux portes, **trois autres divergences** sont
  apparues, toutes antérieures : `data_fetched_at` imbriqué côté job au
  lieu d'être à la racine, `stations_omitted` et `stations_requested`
  absents, et surtout **une fenêtre temporelle différente** :
  `START_DEFAUT` n'était appliqué que dans les endpoints synchrones,
  donc un `POST /v1/jobs` sans `start` calculait sur toute la chronique
  là où `GET /v1/extract` partait de 1968. Sans rien dire. Celle-là est
  la plus grave : une panne se voit, un résultat faux non.

  La chaîne vit maintenant dans un module unique, `pipeline.py`, que les
  deux portes appellent. Il ne connaît rien de HTTP et lève des
  exceptions neutres, que `main.py` traduit en codes et que le worker
  enregistre : c'est cette indépendance qui rend le partage possible. La
  progression est devenue un paramètre, et non plus une raison de
  recopier. `normalise()` applique défauts et validations **avant** que
  la demande ne bifurque, ce qui règle la divergence de fenêtre sans la
  traiter comme un cas particulier.

  **Le vrai livrable est le garde-fou.** `test_job_trend_matches_sync`
  comparait les deux portes depuis toujours, mais seulement `data` : les
  quatre divergences vivaient dans son angle mort. Un nouveau test
  compare les enveloppes entières, avec la liste explicite des champs
  autorisés à ne vivre que côté job (`job`, `data_fingerprints`,
  `ltp_seed`). Il aurait attrapé les quatre.

  Et `test_failed_job_surfaces_error`, qui garantissait qu'un job sur
  station inconnue échoue, est resté vert pendant tout le bug : il ne
  décrivait plus le comportement voulu mais l'oubli de le porter. Il dit
  désormais ce qu'il veut dire, un job dont **toutes** les stations sont
  muettes échoue.

- **Une demande trop grosse ne casse plus le CSV ni la figure
  (2026-07-29).** Au-dessus des plafonds synchrones (10 stations, 20
  fiches), la demande bascule en file de calcul. Cette bascule ne
  fonctionnait qu'en JSON : `/v1/extract.csv`, `/v1/trend.csv` et
  `/v1/trend/figure` rendaient un **500** au lieu du ticket, alors même
  que le job partait bien en file. Le ticket était fabriqué directement
  sous forme de réponse JSON, que ces trois représentations tentaient
  ensuite de relire comme des données pour y prendre le numéro de job.

  Le ticket est désormais construit en **données**, et chaque
  représentation le rend dans son propre medium : JSON pour `/v1/extract`
  et `/v1/trend`, lignes `#` pour les deux `.csv`, phrase en clair pour
  la figure. Les trois portent maintenant l'en-tête `Location` comme la
  réponse JSON, si bien qu'un ticket se suit de la même façon quel que
  soit le point d'entrée. Couvert par un test paramétré sur les trois
  chemins, pour que la prochaine représentation ajoutée hérite du cas.

- **`make stats` ne comptait pas un job deux fois (2026-07-29).** Le
  tableau de bord retenait comme requête toute entrée du journal portant
  un `endpoint`. Or l'événement `job_done` en porte un, celui du
  traitement exécuté : chaque job était donc compté au dépôt PUIS à sa
  fin, et la famille calcul surestimait d'autant. Le filtre écarte
  désormais les événements, qui ne sont pas des requêtes. Premiers tests
  du tableau de bord au passage : ses chiffres servent de preuve d'impact
  pour les financements, un chiffre faux n'y saute pas aux yeux.

- **Un code de site échouait sur un doublon de Hub'Eau (2026-07-29).**
  Interrogé avec un code de **site** (les anciens codes Banque Hydro en
  sont), Hub'Eau sert **deux fois la même mesure** : une ligne étiquetée
  avec la station qui l'a produite, une ligne sans étiquette. Vérifié sur
  `K0114020` et `K0018723` : à une date donnée, les deux ne diffèrent que
  par `code_station` et `date_prod`, la valeur est identique sur 365
  jours comparés. Non filtré, ce doublon faisait échouer la demande par
  un 422 « dates dupliquées » dont le message conseillait un paramètre
  Python inatteignable depuis HTTP. Le client ne garde que les lignes
  étiquetées.

  **Le cas restant est refusé explicitement.** Un site peut porter
  plusieurs stations qui mesurent **en parallèle avec des valeurs
  différentes** (`K0018723` : 1358 jours concernés depuis 2017). Là il
  n'y a pas de doublon à écarter, ce sont des mesures réelles, et
  choisir serait un arbitrage hydrologique que le service n'a pas à
  prendre. Il rend donc un 422 qui **nomme les stations concernées, dit
  combien de jours divergent, et donne l'appel suivant**
  (`/v1/stations?code=...`). Des stations qui se SUCCÈDENT dans le temps
  ne déclenchent rien : elles forment l'enregistrement continu d'un même
  point, ce qu'un site désigne précisément.

- **La suite « hors-ligne » ne l'était plus (2026-07-29).** `conftest`
  place le cache des chroniques dans un dossier temporaire, donc toujours
  vide : les tests ajoutés la veille, qui appellent `/v1/trend` et
  `/v1/extract.csv` sans simuler Hub'Eau, partaient chercher la vraie
  chronique sur le réseau. Une suite qui se dit hors-ligne et dépend d'un
  service tiers est lente, et rouge le jour d'une maintenance. La
  chronique simulée devient une fixture partagée (`hubeau_simule`) au
  lieu d'être recopiée par fichier, et la suite passe désormais **réseau
  coupé**, ce qui est la seule vérification qui vaut.

- **`/v1` cachait une partie du service (2026-07-28).** Sa liste
  `endpoints` était recopiée à la main : les trois endpoints ajoutés le
  jour même (`extract.csv`, `trend.csv`, `trend/figure`) n'y figuraient
  pas, ni la racine `/`. La porte d'entrée annonçait donc moins que ce
  que le service offre. Elle est désormais **dérivée des routes
  déclarées**, comme `versions()` l'est des métadonnées, et un test
  vérifie qu'aucune route `/v1` n'en est absente. Même leçon que partout
  ailleurs : un point de sortie recopié à la main finit par mentir.

- **Le service annonçait `0.1.0` pour les trois paquets (2026-07-28)**
  alors que les dépôts étaient en 0.5.0 et 0.2.0. `versions()` lit les
  métadonnées de l'**installation**, et une installation éditable faite
  avant un changement de version garde l'ancien numéro : chaque réponse,
  chaque bandeau de CSV et la pastille de `/docs` répétaient le mauvais.
  Le cas est local (l'image Docker est reconstruite), mais un résultat
  qui se cite avec un mauvais numéro est exactement ce que la discipline
  de versions doit empêcher : un test le refuse désormais.

- **Des décomptes de fiches figés dans les descriptions d'API
  (2026-07-28) :** « 72 des 226 fiches ». Le corpus grandit, la phrase
  serait restée. Les descriptions disent la règle, pas le décompte, et un
  test refuse le motif.

- **« fenêtre propre à chaque fiche » ne voulait rien dire
  (2026-07-28).** La phrase apparaissait dans le bandeau des CSV et,
  sous une autre forme, dans la description du paramètre `sampling`.
  Elle laissait croire à une valeur unique par fiche, sans dire ce qui
  variait. Ce réglage décide en réalité du **jour où commence l'année de
  calcul**, et **72 des 226 fiches** le calculent sur la donnée : leur
  année démarre à une date propre à **chaque couple station-variable**.
  La description disait en outre « pour les fiches d'étiage et de crue »,
  alors que les pluies extrêmes et la sensibilité climatique sont aussi
  concernées.

- **La colonne `id` du catalogue était annoncée partout sans être rendue
  (2026-07-28).** La description de `cards`, celle de `/v1/cards/{id}` et
  le README renvoyaient tous à « la colonne `id` de /v1/cards » ; cette
  colonne n'existait pas dans la réponse. On devinait donc `variable_en`,
  qui est le bon identifiant pour 129 fiches sur 472 et le mauvais pour
  les 343 autres : `ETPMA_month.yaml` produit `ETPMA_jan` à `ETPMA_dec`,
  et c'est le nom du FICHIER qu'attendent les endpoints. Le catalogue
  rend maintenant cette colonne. Cherché en ajoutant `ids`, trouvé en
  se demandant quel identifiant y mettre : la fonctionnalité a révélé le
  défaut.

- **Les exemples ne pré-remplissaient rien.** L'entrée du 2026-07-24
  annonçait des champs pré-remplis permettant d'exécuter une requête
  « sans rien chercher » : à l'écran, `stations` et `cards` affichaient
  un placeholder gris. En cause, `examples=` de FastAPI, qui range la
  valeur dans le **schéma** du paramètre, là où Swagger ne la lit pas.
  `openapi_examples=` remplit bien, mais produit des `examples`
  **nommés au niveau du paramètre**, que Swagger surmonte d'un **menu
  déroulant**. Avec un seul exemple, ce menu n'affichait que le libellé
  de la valeur déjà présente dans la case juste en dessous (« Étiage
  VCN10 » au-dessus de `VCN10`) : une ligne de plus à lire pour rien.
  La forme retenue est `json_schema_extra={"example": ...}`, soit
  `example` **au singulier** dans le schéma, la seule des trois que
  Swagger recopie dans le champ **sans rien poser au-dessus**. Le mot
  n'existe pas dans JSON Schema 2020-12, qui n'a qu'`examples` : un
  validateur strict l'ignore comme annotation inconnue, c'est le prix
  du pré-remplissage sans menu. La glose de chaque valeur, qui vivait
  dans le libellé du menu, est passée dans la `description` du
  paramètre, où elle se lit à côté du champ. Même leçon que le thème
  raté de juillet : constater qu'une chose est déclarée ne dit rien de
  ce qui rend, ça se regarde.

- **Le LTP n'était pas reproductible.** Il départage les ex-æquo au
  hasard, choix documenté dans le `tools.R` d'origine, et `stase` permet
  de fixer la graine ; le service ne la passait pas. Deux appels
  identiques rendaient donc des p-values différentes (mesuré : 0.90398,
  0.90446, 0.90401 sur la même série). Une graine est désormais fixée
  en dur, et publiée dans la provenance d'un
  job, pour qu'un calcul puisse être rejoué.
- **`data_fetched_at` datait le calcul, pas la lecture des données.** Le
  cache des chroniques vit 24 h : les deux pouvaient différer d'autant,
  alors que Hub'Eau révise ses données et que c'est la date de lecture
  qui rend deux résultats comparables. La date vient maintenant du cache
  lui-même, et à défaut d'information, de l'instant courant, qui reste
  une borne vraie.

## 0.2.0 (2026-07-22)

### Corrigé

- La validation croisée MAKAHO échouait sur `tQJXA` et `dtLF` depuis
  stase 0.4.0, sans que personne le voie : le test comparait
  `a_relative` au `a_normalise` de R pour des variables **non
  relatives**. Or 0.4.0 a délibérément séparé les registres, et
  `a_relative` vaut désormais NaN dans ce cas, là où R recopiait la
  pente absolue. Le test vérifie maintenant le contrat réel, en prouvant
  au passage que la copie de R était bien redondante avec `a` (aucune
  information perdue). La parité de fond, `a`, `p` et `H` contre MAKAHO
  à 1e-12 sur 228 stations, n'a jamais bougé.

### Modifié

- Documentation restructurée comme dans card et stase : un rôle par
  fichier, un bandeau de statut en tête. `dev/decisions.md` perd son
  état d'avancement figé au 2026-07-16 (il annonçait encore le
  déploiement comme restant à faire) et ses étapes, toutes réalisées,
  au profit de ce journal ; il garde la carte de l'écosystème, le modèle
  d'accès et les arbitrages, qui engagent encore le code.

## 2026-07-20

### Corrigé

- `GET /v1/cards/{id}` déguisait un bug serveur en fiche inconnue.
  `card.info()` lève `FileNotFoundError` pour deux causes sans rapport,
  la fiche absente du corpus ou un fichier de données du paquet
  illisible ; le `except` attrapait les deux et répondait 404, ce qui a
  fait chercher l'erreur du côté de l'identifiant demandé alors que
  l'empaquetage de card était en cause. Seule la première reste un 404,
  la seconde repart en 500 avec sa trace.

### Modifié

- La conception du service est rapatriée dans ce dépôt, et la conception
  de l'export SKOS repart dans card, dont la classification est la
  source de vérité. Chaque sujet chez son propriétaire.

## 2026-07-18

### Ajouté

- `GET /v1/jobs` liste les jobs de l'appelant, sur présentation de sa
  clé. Pas de listing public.
- `DELETE /v1/jobs/{id}` (dismiss OGC), le ticket faisant capacité, avec
  un 409 tant que le calcul tourne : le calcul n'est pas interruptible.
- `stations_meta=true` sur extract, trend et jobs joint les
  enregistrements du référentiel Hub'Eau, ce qui rend un résultat
  autoportant. La carte d'exemple n'a plus besoin d'une seconde série
  d'appels.
- `CITATION.cff` et `codemeta.json` (voie Software Heritage et HAL, pas
  de Zenodo, choix de l'utilisateur), plus une section « Citer » au
  README.
- `scripts/veille_sante.py` : surveillance de santé à lancer **hors de
  la VM** par cron, une sentinelle hébergée sur la machine surveillée
  mourant avec elle. Seuils par variables d'environnement, notification
  ntfy.sh optionnelle.

### Modifié

- **Clés de priorité durcies.** `keys.json` ne stocke plus que
  `{préfixe: sha256, nom}` : le jeton n'est montré qu'une fois, à la
  création, et la recherche se fait par empreinte. Le journal et les
  jobs enregistrent le préfixe et jamais le nom, si bien que le lien
  entre préfixe et personne ne vit que dans `keys.json` et meurt avec la
  révocation. Mention RGPD ajoutée au formulaire de demande. Tickets de
  job portés à 64 bits. **Non rétroactif** : les clés sont à recréer au
  déploiement.
- Journal segmenté par année (`usage-AAAA.jsonl`) : la rotation devient
  structurelle, la rétention redevient de la gestion de fichiers.
- `/v1/health` distingue le disque de la VM entière, qui est ce qui
  borne les jobs et qui est partagé avec les autres services, de
  l'empreinte propre du service (cache, jobs, journal). Fin de la
  confusion « le disque a l'air plein ».

## 2026-07-17

### Ajouté

- **Premier déploiement**, sur la VM de l'utilisateur. Le frontal n'est
  pas Caddy mais l'Apache déjà en place, qui sert d'autres services :
  `make apache` génère le vhost reverse-proxy depuis `DOMAIN`, le
  conteneur n'écoute que sur `127.0.0.1`, et `CARD_API_PORT` rend le
  port hôte configurable (8000 était déjà pris). Caddy devient un profil
  compose optionnel, pour le cas d'une VM nue.
- `GET /v1/trend?series=true` joint les séries extraites du calcul qui a
  produit la tendance, ce qui lève le doute entre cache et révisions de
  données quand on compare deux appels.
- `examples/carte_tendance_QA.R` : carte de tendance sur les 228
  stations du RRSE, de bout en bout par le motif job.

### Corrigé

- `/v1/health` annonçait la version « dev » : `CARD_VERSION` cherchait
  une distribution nommée `card` alors qu'elle s'appelle `card-stase`,
  le nom PyPI étant en attente.

### Modifié

- README réécrit autour des parcours d'usage, chaque exemple vérifié par
  exécution contre une instance locale.

## 2026-07-16

Création du service, de l'ébauche au dépôt complet.

### Ajouté

- `GET /v1/cards` et `/v1/cards/{id}` : le catalogue, filtrable par les
  facettes de la classification dans les deux langues.
- `GET /v1/stations` : recherche dans le référentiel Hub'Eau, pour ne
  pas avoir à connaître les codes à l'avance. Les codes ont changé à la
  refonte Hydro, ce qui rend le service d'autant plus utile.
- `GET /v1/extract` : chroniques journalières Hub'Eau (`obs_elab`,
  QmnJ) mises en cache, puis exécution des fiches. Les fiches dont
  l'entrée n'est pas un débit sont refusées explicitement, faute de quoi
  l'affectation automatique de colonne de card calculerait une variable
  de pluie sur du débit, en silence.
- `GET /v1/trend` : extraction puis `stase.trend`, sur les seules fiches
  `output: series`, ce que la classification permet de vérifier. AR1 par
  défaut, les étiages étant autocorrélés.
- `sampling=preferred|MM-JJ` : impose la fenêtre annuelle déclarée par
  la fiche, ce qui reproduit le protocole de MAKAHO et rend les stations
  comparables entre elles.
- **Motif job** en forme OGC API Processes : `POST /v1/jobs` répond 202
  et Location, le suivi donne l'avancement par station, et le résultat
  est gelé avec un bloc de provenance (paramètres, versions, date de
  récupération des données) qui le rend citable. Une demande synchrone
  trop grosse bascule automatiquement en job au lieu d'être refusée.
  File bornée en mémoire et fils d'exécution, sans Redis.
- **Quotas par IP** en fenêtre glissante, avec 429 et Retry-After, et
  journal d'usage anonymisé : l'IP n'est jamais stockée en clair, elle
  est hachée avec un sel. C'est la matière première des bilans d'impact
  pour les dossiers de financement.
- **Clés de priorité** gratuites, attribuées à la main sur demande :
  quotas par minute sautés, plafonds relevés, et tête de file.
- Tableau de bord terminal (`make stats`, `make watch`).
- Client Hub'Eau durci : trois tentatives à pause croissante sur
  expiration, erreur de transport ou 5xx, puis un 504 propre avec
  Retry-After plutôt qu'un 500 brut.
- **Validation croisée MAKAHO** : `stase.trend` sur leurs séries
  agrégées reproduit leurs tendances à la précision machine (1e-12, 228
  stations). Point de protocole découvert à cette occasion : MAKAHO
  n'utilise pas l'échantillonnage adaptatif des fiches, il impose leur
  fenêtre préférée partout.

Détail de la conception : `dev/decisions.md`. Déploiement et variables
d'environnement : `INSTALL.md`.
