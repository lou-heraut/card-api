> **Statut : ce qui reste à faire, et seulement cela,** pour le service
> web : le corpus de fiches a son registre dans card, le moteur dans stase.
> Ce qui est fait en sort et devient une entrée de `CHANGELOG.md`, qui
> renvoie au document expliquant le détail. Un point devenu trop lourd
> ouvre un plan daté dans `dev/plans/`, vers lequel ce fichier renvoie
> tant qu'il est en cours.

# Feuille de route de card-api (mise à jour 2026-12-02)

## Vers MAKAHO

Le but est que MAKAHO (`../../MAKAHO_project/MAKAHO-next/`) prenne tout
son contenu scientifique au service. Son chantier se mène depuis son
propre dossier : son `CLAUDE.md` et son `ROADMAP.md` disent où il en
est, ne pas le redire ici.

Ce que MAKAHO demande au service est dans `dev/messages/`, deux messages
des 11 et 12 novembre, dont les constats ont été vérifiés dans le code
le 2026-12-02. À traiter dans cet ordre, avant la présentation du
service de la semaine du 7 décembre :

1. Le référentiel des stations (`stations_meta`) gardé en cache, pour
   qu'une panne du référentiel Hub'Eau ne fasse plus tomber une tendance
   déjà calculée (point 1 du 11, point 2 du 12), avec la superficie du
   bassin, l'altitude et le reste de ce que Hub'Eau publie d'utile
   (point 8 du 11). **En cours** : `dev/plans/2026-12-02_referential.md`.
2. Une fiche inconnue refusée d'emblée en 422, avant toute lecture de
   chronique (point 7 du 11).
3. Le plancher de 2,3 s d'une tendance tout en cache (point 1 du 12).
   C'est B2b de `dev/plans/2026-09-19_cache-followup.md`, écarté tant
   qu'aucun client ne s'en plaignait : MAKAHO s'en plaint. Mesurer
   d'abord ce qui reste une fois le point 1 livré.
4. Les plafonds d'une clé de priorité, que rien ne publie (point 2 du
   11). Mineur.

Les points 1 et 2 changent ce qu'un client voit, ils partent ensemble
dans une version. Les fiches d'un même indicateur à un paramètre près
(point 3 du 12) relèvent de card.

## Une surveillance, plus tard et hors de card-api

La sonde (`scripts/veille_sante.py`) lit `/v1/health`, échéance du pool
comprise, mais rien ne la lance. Remis à plus tard le 2026-11-09 :
l'utilisateur envisage une surveillance commune à ses services, à part
(un outil du genre Uptime Kuma), qui lirait `/v1/health`.

## Le projet d'agrégation, à écrire avant d'y toucher

L'envie est formulée : faire du service un lieu qui rassemble des données
environnementales de plusieurs sources. L'audit du 2026-10-11
(`dev/audits/2026-10-11_docs-outage-and-complexity.md`, section 4)
recommande un composant à part, que le service lirait comme il lit
Hub'Eau. Questions à trancher avant toute ligne de code : quelles données,
pour quels usagers, où cela vit, qui l'entretient.

Formulé par l'utilisateur le 2026-12-02 : un service de gestion de cache
de données et de flux temporisés, au service de processus comme celui de
card-api. Le cache et le pool par familles (`dev/decisions.md`) en
préparent la frontière.

## Rendre le catalogue lisible, pas seulement exact

Objectif de fond, formulé par l'utilisateur le 2026-07-20 : faire de la
consultation des fiches la partie la plus agréable du service, et aider
quelqu'un à comprendre ce que fait une fiche sans cloner le dépôt. Le
volet « lien citable » est livré (2026-07-22, cf. CHANGELOG). Reste la
lisibilité : la colonne `functions` est une liste de noms nus
(`rollmean_center, nanmin, return_level`) qui ne dit pas ce que fait
chacun, et la chaîne de traitement d'une fiche, que `method` décrit déjà
en prose, pourrait se donner à lire. À instruire avec le chantier
documentation de card, puisque la matière vient des fiches.

## Le dépôt HAL, annoncé par la citation

`CITATION.cff` et le README annoncent un identifiant pérenne à venir,
« dépôt HAL adossé à Software Heritage » ; la citation passe par ces deux
canaux (`dev/decisions.md`). Le dépôt est archivé sur Software Heritage
depuis le 2026-07-22 ; rien dans le dépôt ne dit que le dépôt HAL est
fait (à confirmer). Geste de l'utilisateur, avec son compte HAL ; une fois
fait, son identifiant remplace l'annonce dans les deux fichiers.

## Les mentions légales, à faire valider

Les mentions légales du README sont rédigées d'après ce que le code fait.
Éditeur, responsable de publication et hébergeur gagneraient une
validation par le service compétent d'INRAE.

## Un test pour les valeurs par défaut

Chaque réglage a sa valeur par défaut écrite à quatre endroits : le code,
`compose.yaml`, `.env.example` et le tableau d'`INSTALL.md`. Vérifiées
identiques le 2026-11-10, mais rien ne les y oblige, et le plafond à froid
de B5 était recopié dans huit fichiers. Retenu le 2026-11-10 : un test qui
les compare, sur le modèle de `tests/test_citation.py` pour le numéro de
version, plutôt que retirer des copies. À faire plus tard.

## En réserve, sans date

La phase 4 de la revue FAIR (`dev/plans/2026-07-24_fair.md`) : unités
UCUM, JSON-LD et SKOS, catalogue DCAT pour les moissonneurs. Sur décision,
si un besoin d'interopérabilité se présente.
