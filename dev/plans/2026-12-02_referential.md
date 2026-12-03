> **Statut : terminé le 2026-12-02.** Le référentiel des stations
> gardé en cache, et le cache et le pool réorganisés par familles pour
> l'accueillir. Vient des messages de MAKAHO (`dev/messages/`). Livré
> dans la 0.10.0 (`CHANGELOG.md`), déployé et mesuré en production le
> même jour (étape 5).
>
> | étape                                    | état                   |
> |------------------------------------------|------------------------|
> | 1. les décisions dans `dev/decisions.md` | **fait** le 2026-12-02 |
> | 2. le cache et le pool par familles      | **fait** le 2026-12-02 |
> | 3. la famille des fiches de station      | **fait** le 2026-12-02 |
> | 4. les champs de la fiche                | **fait** le 2026-12-02 |
> | 5. livrer, puis mesurer en production    | **fait** le 2026-12-02 |

# Le référentiel des stations en cache

## D'où ça vient

`stations_meta` joint à une réponse les fiches du référentiel Hub'Eau des
stations demandées. Il était lu chez Hub'Eau à chaque demande, après le
calcul, et deux fois : dans `main.py` pour la réponse immédiate, dans
`jobs.py` pour la file. MAKAHO en a relevé le prix
(`dev/messages/2026-11-11_makaho.md` point 1,
`dev/messages/2026-11-12_makaho.md` point 2) :

- 0,8 s par clic sur une tendance pourtant tout en cache ;
- un 504 qui jette la tendance calculée quand le référentiel traîne, deux
  chargements de sa page sur treize le 2026-11-12 ;
- ni la superficie du bassin ni l'altitude, que Hub'Eau publie dans
  `referentiel/sites` et que MAKAHO 1.0.0 affichait (point 8 du 11).

Ce qui est décidé, et pourquoi, est dans `dev/decisions.md` : « Le
référentiel accompagne le calcul, il ne le conditionne pas » et « Le
cache et le pool par familles ». Ce plan ne le redit pas.

## 2. Le cache et le pool par familles

Aucun changement visible. La preuve attendue : la suite existante passe
**sans qu'on la modifie**, puisqu'elle appelle directement les fonctions
de chronique du cache (`chronicle_path`, `is_fresh`, `mark_read`...).

- `cache.py` décrit une famille de données source : son dossier, sa
  marque de format, son suffixe, son préfixe dans le registre. Les deux
  dates, la fraîcheur, la lecture notée, l'ensemble de travail et
  l'éviction s'écrivent une fois pour toutes les familles. Les fonctions
  de chronique gardent leur nom et deviennent le cas de la famille
  chronique.
- `pool.py` demande à chaque famille ses lots à renouveler : une
  chronique par lot, cent fiches par lot (le plafond d'un appel au
  référentiel). Les lots de toutes les familles s'étalent sur la moitié
  de la période, comme aujourd'hui les chroniques.
- Les séries ne sont pas une famille de donnée source : elles gardent
  leur clé et partagent seulement l'éviction.

Fait le 2026-12-02. Un seul test a été touché, et pas pour un
comportement : `test_une_passe_qui_echoue_ne_repousse_pas_l_echeance`
remplace `cached_stations` par une doublure sans argument, alors que le
pool lui passe désormais la famille. L'éviction par le temps et par la
place, qui parcouraient chacune le disque à leur façon, passent par un
seul parcours (`cache._fichiers`).

## 3. La famille des fiches de station

- `hubeau.py` lit les fiches par paquets de cent : `referentiel/stations`,
  puis `referentiel/sites` pour les codes de site trouvés, fusionnés en
  une fiche plate par station. Les champs du site portent déjà leur
  suffixe (`altitude_site`) ou un nom propre (`surface_bv`) : aucune
  collision avec ceux de la station.
- `pipeline.py` porte la seule fonction du référentiel, appelée par les
  deux portes. Fiche assez fraîche : lue sur le disque. Sinon : lue chez
  Hub'Eau par paquets, gardée. Hub'Eau ne répond pas : l'ancienne copie
  est servie, ou la station est nommée comme manquante. Un échec de
  Hub'Eau est journalisé comme événement, pour se voir dans `make stats`.
- La réponse garde `stations_meta` (une liste, comme aujourd'hui) et
  gagne deux champs, présents dès que `stations_meta` est demandé :
  `stations_meta_fetched_at`, la date de lecture de la plus ancienne
  fiche servie, et `stations_meta_missing`, vide quand tout va bien
  (`code_station` et `reason` : `unknown` si Hub'Eau ne connaît pas le
  code, `unavailable` s'il n'a pas répondu et qu'aucune copie n'existe).
- `/v1/health` et `make stats` montrent la place de la nouvelle famille.
- Tests, Hub'Eau simulé : une fiche fraîche ne coûte aucun appel ; une
  panne sert l'ancienne copie avec sa date ; une panne sans copie rend
  200 et nomme la station ; les deux portes rendent le même contrat ; le
  pool renouvelle les fiches sans marquer de lecture ; l'éviction les
  ramasse.

Fait le 2026-12-02 (`tests/test_referential.py`, et un test live sur la
Tardes à Évaux-les-Bains : 850 km², 324 m). La liste de champs de
l'étape 4 est déjà en place (`hubeau.STATION_FIELDS`, `SITE_FIELDS`),
37 champs lus avec `fields=` pour ne rapatrier qu'eux. Une fiche gardée
qui n'a pas exactement ces champs vaut une absence : changer la liste ne
demande pas de toucher à la marque de format. Six tests existants
simulaient l'ancien appel ou comparaient la forme exacte d'un bilan ou
de `/v1/health` : ils suivent, sans rien perdre de ce qu'ils vérifient.
Dans `make stats`, la famille s'appelle « référentiel », le mot
« fiches » y désignant déjà les fiches CARD.

## 4. Les champs de la fiche

Principe arrêté avec l'utilisateur le 2026-12-02 : relayer tout ce qui
peut servir scientifiquement, ou épargner une jointure à un humain, sous
une liste déclarée (chaque champ décrit dans `/docs`, aucun qui change
sans commit). Le poids ne départage pas, mesuré le 2026-12-02 sur les 228
stations du RRSE :

```
                          brut       gzip
avant (7 champs)          57 Kio     10 Kio
liste proposée (33)       310 Kio    39 Kio
tout (stations + sites)   551 Kio    63 Kio
```

Une fiche complète pèse ~2,4 Kio, une chronique ~100 Kio sur le disque.

Liste de travail, noms de la source (règle des colonnes relayées) :

- identité : `code_station`, `libelle_station`, `type_station`,
  `code_site`, `libelle_site`
- position : `longitude_station`, `latitude_station`, Lambert (question
  ci-dessous)
- administratif : `code_commune_station`, `libelle_commune`,
  `code_departement`, `libelle_departement`, `code_region`,
  `libelle_region`, ajoutés le 2026-12-02 pour épargner une jointure
- rivière : `code_cours_eau`, `libelle_cours_eau`, `uri_cours_eau`,
  `code_zone_hydro_site`
- bassin et relief : `surface_bv`, `altitude_site`,
  `code_systeme_alti_site` (le système d'altitude varie : code 3 sur 139
  sites du RRSE, 2 sur 64, 0 sur 20)
- régime et influence : `influence_generale_site`,
  `influence_locale_station`, leurs deux commentaires,
  `code_regime_station`, `premier_mois_annee_hydro_site`,
  `premier_mois_etiage_site`
- histoire : `en_service`, `date_ouverture_station`,
  `date_fermeture_station`, `commentaire_station`, `commentaire_site`,
  `descriptif_station`
- qualité et réseaux : `qualification_donnees_station`,
  `code_sandre_reseau_station`
- mise à jour de la fiche chez Hub'Eau : `date_maj_station`,
  `date_maj_site`

Écartés : la position du site et la géométrie GeoJSON (la même position
redite), `altitude_ref_alti_station` et ses trois dates (d'après son nom
et ses dates, le zéro de l'échelle, qui sert aux hauteurs et non aux
débits, à confirmer), les codes de lois statistiques, la finalité, le
statut et le type du site, le tronçon et l'entité hydrographique (le
cours d'eau, redit).

**Les Lambert, tranché le 2026-12-02.** Hub'Eau donne
`coordonnee_x_station` et `coordonnee_y_station` dans le système que dit
`code_projection`, et ce système n'est pas le même partout : 227 stations
du RRSE en code 26, dont les valeurs sont celles du Lambert 93, et
`O347000101` (le Tarn à Saint-Victor-et-Melvieu) en code 5,
y = 1 896 653, qui ressemble au Lambert II étendu. Relayés tels quels,
ils tendent le piège des conversions. Décision : la longitude et la
latitude restent relayées (Leaflet, MAKAHO), et le service ajoute
`x_lambert93` et `y_lambert93`, CALCULÉS depuis elles (noms anglais,
puisque le service les produit), pour les scientifiques qui veulent du
Lambert traçable. Les x et y bruts de Hub'Eau ne sont pas relayés.

Fait le 2026-12-02 : `hubeau.lambert93`, les formules de la conique
conforme de Lambert sur l'ellipsoïde GRS80, sans dépendance. Contre les
227 stations du RRSE que Hub'Eau donne en Lambert 93, l'écart le plus
grand est de 5 mm. Un test en garde quatre, aux extrémités du réseau
(Bretagne, Corse, Pas-de-Calais, Pyrénées-Orientales), et l'origine de
la projection. La décision est écrite dans `dev/decisions.md`, « Ce que
la fiche du référentiel relaie ».

## 5. Livrer, puis mesurer

Les étapes 3 et 4 changent ce qu'un client voit : elles partent dans une
même version, avec la fiche inconnue refusée en 422 (`ROADMAP.md`). Le
déploiement reste un geste de l'utilisateur (`make update`), avant sa
présentation de la semaine du 7 décembre. Ensuite : rejouer la mesure de
MAKAHO (une tendance tout en cache, avec et sans `stations_meta`), et
lire dans `make stats` les échecs du référentiel.

La 0.10.0 est coupée le 2026-12-02, avec la fiche inconnue refusée en
422, et déployée le même jour (`/v1/health` rend 0.10.0).

La mesure de MAKAHO a été rejouée le soir même, dans ses conditions du
2026-11-12 : `/v1/trend`, QA, les 228 stations du RRSE,
`sampling=preferred`, avec la clé MAKAHO et par son client, depuis le
poste de l'utilisateur, six appels à la suite :

```
appel  stations_meta  durée  ce qui s'est passé
1      sans           9,4 s  premier appel depuis le déploiement
2      sans           2,4 s
3      avec           6,5 s  228 fiches lues chez Hub'Eau puis gardées
4      avec           2,4 s
5      avec           2,2 s
6      sans           2,3 s
```

- Le référentiel gardé ne coûte plus rien de mesurable : 2,2 à 2,4 s
  avec ou sans lui, quand il ajoutait 0,8 s le 2026-11-12. Aucune fiche
  manquante.
- Le premier remplissage coûte environ 4 s, une fois (appel 3).
- Le premier appel recalcule sans doute les séries, la version de
  l'image entrant dans leur clé (non vérifié). Une fois par
  déploiement.
- Le plancher de 2,3 s reste entier. Le référentiel n'y était pour
  rien. Il tombe à 0,8 s avec la 0.11.0, mesuré le 2026-12-03
  (`2026-09-19_cache-followup.md`, B2b).

## Questions laissées pour plus tard

- `/v1/stations` cherche toujours en direct et rend 7 champs : une même
  station a donc deux formes de fiche selon la route. Le servir depuis
  la famille demanderait de chercher dans le cache, ce qui est une autre
  question.
- Les codes Sandre (influence, régime, qualification, système
  d'altitude) sont relayés tels quels. Les décoder en libellés est une
  étape à part.
- Chaque fiche servie note une lecture au registre, comme chaque
  chronique : 228 écritures SQLite par demande. Rien de mesurable le
  2026-12-02 (étape 5).

## Le cache en schémas

Dessinés pendant la session du 2026-12-02 pour être réutilisés (la
présentation du service), à jour de la 0.10.0. Les durées sont les
valeurs par défaut, que `/v1` publie (bloc `limits`).

Une demande de tendance :

```
GET /v1/trend?stations=...&cards=QA&stations_meta=true
 │
 ▼
1 chroniques   copie de moins de 30 j ?     non ─▶ Hub'Eau obs_elab, puis gardée
 │ (étage 1)   oui : relue sur le disque
 │
 │             chaque chronique est signée (empreinte)
 ▼
2 séries       déjà calculée pour sa clé ?  non ─▶ card agrège, puis gardée
 │ (étage 2)   oui : relue sur le disque
 ▼
3 tendance     stase : Mann-Kendall, pente de Sen
 │
 ▼
4 référentiel  fiche de moins de 30 j ?     non ─▶ Hub'Eau referentiel/stations
 │ (étage 1)   oui : relue sur le disque           et referentiel/sites, puis gardée
 │             Hub'Eau en panne : la dernière fiche est servie, datée,
 │             ou la réponse dit laquelle manque
 ▼
réponse        200 dès que le calcul a réussi
```

Ce que le cache garde :

```
                    vient de dehors ?     vieillit ?   le pool la renouvelle ?   le pool l'évince ?
chronique           oui, Hub'Eau          oui          oui, une par appel        oui
fiche du référ.     oui, Hub'Eau          oui          oui, cent par appel       oui
série annuelle      non, card la calcule  non          non, sa clé change        oui
```

Le pool, et les deux dates :

```
le pool, dans le service, toutes les 6 h
 1. évince ce que personne n'a lu depuis 90 j, familles et séries
 2. renouvelle ce qui approche de l'âge accepté (25 j sur 30), par lots
      chroniques          lots de 1     obs_elab, chronique entière
      fiches du référ.    lots de 100   referentiel/stations + sites
    les lots de toutes les familles s'étalent sur la moitié de la période

chaque copie porte deux dates
 collecte          lue chez Hub'Eau          ─▶ fraîcheur, data_fetched_at
 dernière lecture  demandée par quelqu'un    ─▶ éviction
une demande marque une lecture, le pool jamais
```

La clé d'une série, et pourquoi elle ne se périme pas avec le temps :

```
clé d'une série = SHA-256 de tout ce qui peut changer sa valeur
 station    K518302002
 empreinte  SHA-256 de la chronique entière (~22 000 jours)
 fiche      QA, et le SWHID de son fichier YAML
 période    start et end, tels que demandés
 sampling   tel que demandé
 build      l'image du service (versions de card et stase)
 roll       un réglage de card qui change la moyenne mobile

 jour 0    chronique lue chez Hub'Eau     empreinte A   série calculée, rangée sous la clé A
 jour 12   une demande                    empreinte A   clé A trouvée, série relue
 jour 26   le pool relit la chronique,
           Hub'Eau a révisé 1987          empreinte B
 jour 30   une demande                    empreinte B   clé B absente, série recalculée
 jour 116  la clé A n'a plus été lue depuis 90 j        elle est évincée
```

La frontière que les familles tracent (`dev/decisions.md`) :

```
 la donnée source                            le calcul
 hubeau.py   lire chez Hub'Eau               pipeline.py   calculer
 cache.py    garder, dater                   main.py       servir
 pool.py     renouveler, évincer
             par famille : chronique,
             fiche du référentiel

 Hub'Eau ──▶ la donnée source ──▶ le calcul ──▶ client
```
