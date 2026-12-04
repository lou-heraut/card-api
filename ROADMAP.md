> **Statut : ce qui reste à faire, et seulement cela,** pour le service
> web : le corpus de fiches a son registre dans card, le moteur dans stase.
> Ce qui est fait en sort et devient une entrée de `CHANGELOG.md`, qui
> renvoie au document expliquant le détail. Un point devenu trop lourd
> ouvre un plan daté dans `dev/plans/`, vers lequel ce fichier renvoie
> tant qu'il est en cours.

# Feuille de route de card-api (mise à jour 2026-12-03)

## Vers MAKAHO

Le but est que MAKAHO (`../../MAKAHO_project/MAKAHO-next/`) prenne tout
son contenu scientifique au service. Son chantier se mène depuis son
propre dossier : son `CLAUDE.md` et son `ROADMAP.md` disent où il en
est, ne pas le redire ici.

Ce que MAKAHO demande au service est dans `dev/messages/`, deux messages
des 11 et 12 novembre, dont les constats ont été vérifiés dans le code
le 2026-12-02. Il en reste un, mineur : les plafonds d'une clé de
priorité, que rien ne publie (point 2 du 11).

Les fiches d'un même indicateur à un paramètre près (point 3 du 12)
relèvent de card.

## La présentation de la semaine du 7 décembre

Décidé le 2026-12-03 : le service est présenté en 1.0.0, son contrat
déclaré stable (`dev/decisions.md`, "Exploitation, diffusion et
versions"). Reste le déploiement (`make update`), qui emporte aussi le
catalogue gardé en mémoire (`CHANGELOG.md`, "Non publié") : ensuite,
`/v1/health` doit annoncer 1.0.0, et `/v1/cards` répondre en un dixième
de seconde dès la deuxième demande, contre 1,5 s le 2026-12-03.

À préparer avec l'utilisateur, à partir du 2026-12-03. Le public est
fait de chercheurs, et le but est d'abord de leur faire comprendre ce
qu'est une API, et une API REST en particulier : en quoi cela les
concerne, où cela les aide, et ce qui relève de leur responsabilité de
comprendre ou de demander de l'aide. Hub'Eau sert d'exemple d'API
puissante et large mais aride, card-api d'API qui leur est destinée,
dont l'utilisateur devra les aider à se servir. Reste à choisir quoi
dire et quoi montrer du fonctionnement du service. Matière déjà là :
les schémas du cache (`dev/plans/2026-12-02_referential.md`, fin), le
README (portes d'entrée, provenance d'un résultat), `/docs`, l'exemple R
(`examples/`), MAKAHO comme client réel, et sa mesure avant et après
la 0.11.0 (`dev/plans/2026-09-19_cache-followup.md`, B2b).

## Un suivi commun aux services de la VM, plus tard

Retenu pour plus tard par l'utilisateur le 2026-12-03 : unifier avec
safran-fairy, qui partage la VM, la surveillance et le comptage d'usage.
Le plan est dans safran-fairy
(`../../get-data_project/safran-fairy/dev/plans/2026-12-03_vm-tracking.md`),
ce qu'il relève dans card-api dans `dev/messages/2026-12-03_safran-fairy.md`.

- **La surveillance.** La sonde (`scripts/veille_sante.py`) lit
  `/v1/health`, échéance du pool comprise, mais rien ne la lance.
  Remise à plus tard le 2026-11-09 : l'utilisateur envisage une
  surveillance commune à ses services, à part. Le plan propose d'en
  faire une sonde commune hors de la VM, dont `anomalie` serait le
  contrôle de card-api (point 3 du message).
- **Le comptage d'usage selon COUNTER**, la règle de DataCite et de
  Recherche Data Gouv (point 1). Le journal ne garde pas le logiciel
  client, ne fusionne pas deux appels rapprochés et n'écarte aucun
  robot : ses chiffres ne se comparent pas aux leurs. La liste de robots
  COUNTER brute classe python, curl et wget en robots, donc les scripts
  des chercheurs : elle ne s'emploie qu'expurgée. Trois pistes dans le
  message, à trancher alors : garder la classe du client dans le
  journal, compter depuis un journal Apache commun (`GlobalLog`, sans
  toucher au vhost, point 2), ou les deux.
- Deux questions du plan touchent aussi card-api : la durée de
  conservation des journaux, et le compte d'utilisateurs distincts sur
  un mois, que COUNTER ne prévoit pas et que `make stats` affiche.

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

Exploré depuis le 2026-12-04 dans un dossier à part, `../card-api-lab/`,
en tâche de fond et sans toucher au service (FYRE Hydro, SIM2 agrégé sur
les bassins Explore2). Son `ROADMAP.md` dit où il en est et ce qu'il
attend de l'utilisateur.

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

Les trois questions que le référentiel a laissées ouvertes
(`dev/plans/2026-12-02_referential.md`, fin) : `/v1/stations` rend une
fiche de 7 champs quand `stations_meta` en rend 39, les codes Sandre
relayés sans libellé, une écriture au registre par fiche servie.
