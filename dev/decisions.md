> **Statut : repères en vigueur.** Les choix qui engagent encore le
> service, chacun avec sa date et sa raison : on les suit tant qu'ils
> servent, et leur raison dit quand l'un d'eux ne tient plus. Ce que le
> service FAIT aujourd'hui se lit dans le README ; ce qui a changé et
> quand, dans `CHANGELOG.md` ; les raisons propres à un module, dans sa
> docstring.

# Décisions du service card-api

> Réflexion du 2026-07-16, **arbitrée le jour même** : repo `card-api`,
> service full public sans clé (modèle Hub'Eau) avec quota par IP,
> file d'attente bornée + motif job pour les grosses demandes, clés de
> priorité gratuites à la demande pour les besoins massifs ; extract
> ET trend en v1, multi-stations + plage temporelle + liste de fiches ;
> données utilisateur (POST) reportées. Aspect commercial écarté (les
> statistiques d'usage valent plus, comme preuve d'impact pour les
> financements, que des recettes de niche).

## Où ranger quoi : la carte de l'écosystème

Principe : **card reste une bibliothèque de calcul pure** (installable,
légère, sans dépendance service). Tout ce qui est *service* (réseau,
cache, clés, déploiement) vit dans un dépôt séparé, comme stase et card
sont déjà séparés par nature (moteur / fiches). Carte redessinée le
2026-11-06 ; celle du 2026-07-16 ne comptait que trois dépôts.

```
stase        le moteur : agrégation, Mann-Kendall, Sen
  ▲
card         les fiches, leur classification, les fonctions hydro
  ▲            (catalogue et export SKOS générés dans son dépôt)
  ├─ card4r    front R : appelle card par reticulate
  │
card-api     le service web FastAPI, sur la VM, derrière son Apache
  ▲            client Hub'Eau, cache, chaîne de calcul, file, quotas, clés
  │
MAKAHO       client de référence, en préparation
               (../../MAKAHO_project/MAKAHO-next/)
```

Pourquoi un dépôt séparé :
- cycles de vie différents (une fiche corrigée ≠ un redéploiement ;
  une évolution d'endpoint ≠ une release card) ;
- dépendances contenues : card garde numpy/pandas/yaml ; l'API ajoute
  fastapi/uvicorn/httpx sans alourdir les utilisateurs de la
  bibliothèque ;
- le déploiement (Docker, secrets, logs) ne pollue pas le package
  scientifique ;
- même logique de frontière que stase/card : la donnée nationale et le
  réseau sont un métier, le calcul en est un autre.

## Modèle de l'API v1

Toutes les réponses JSON portent l'identité du calcul (`versions()` :
numéros, commits et SWHID de card et de stase) et la version et le SWHID
de chaque fiche utilisée. Préfixe `/v1` dès le départ.

### Découverte

- `GET /v1/cards` : le catalogue des fiches. Filtres = les facettes de
  la classification, désignées par leur **slug** (listes fermées
  annoncées dans l'OpenAPI, donc rendues en menus déroulants) :
  `?phenomenon=low-flows&output=series`, `&statistic=change`,
  `&function=baseflow`, `&search=étiage`. La langue ne filtre pas, elle
  s'affiche : les libellés fr/en sont dans le résultat, dans
  `/v1/vocabulary`, et `lang=` choisit celle du rendu. La bibliothèque
  `card.list_cards()` reste plus permissive et accepte les libellés.
- `GET /v1/cards/{id}` : détail d'une fiche (info + lien vers le YAML
  source sur GitHub).
- `GET /v1/stations?dept=07&river=Ardèche&bbox=...` : recherche de
  stations (proxy du référentiel Hub'Eau) pour ne pas obliger à
  connaître les codes à l'avance.

### Calcul

- `GET /v1/extract?stations=H5920010,K0550010&cards=QA,VCN10&start=1970-09-01&end=2020-08-31`
  : télécharge les chroniques journalières Hub'Eau
  (`hydrometrie/obs_elab`, QmnJ), exécute card, renvoie
  `{data, meta}`. Le CSV était prévu ici en `&format=csv` ; il est servi
  par `/v1/extract.csv`, cf. « Une représentation, une URL ». `stations` est
  une liste (plafonnée en public, déplafonnée avec clé de priorité) ;
  `start`/`end` optionnels (défaut : chronique complète).
- `GET /v1/trend?stations=...&cards=QA,VCN10&mk=INDE` : enchaîne
  extraction + `stase.trend` (Mann-Kendall/Sen) : le diagnostic de
  stationnarité complet, à la MAKAHO. Mêmes paramètres qu'extract.
- Grosses demandes (au-delà d'un seuil stations×fiches) : motif
  **job** : la requête renvoie `{job_id}`, résultat sur
  `GET /v1/jobs/{id}` quand il est prêt.
- (reporté) `POST /v1/extract` sur données fournies par l'utilisateur.

### Infrastructure : accès en trois étages (modèle Hub'Eau)

1. **Public sans clé** (défaut) : quota par IP (requêtes/minute) et
   plafond de stations par appel : zéro friction.
2. **File d'attente bornée** avec travailleurs pour les endpoints de
   calcul : en saturation le service fait patienter (429 +
   Retry-After, ou motif job), il ne s'écroule pas.
3. **Clés de priorité** gratuites, attribuées à la demande (manuel au
   début) : passage devant dans la file + plafonds levés, pour les
   besoins massifs (en-tête `X-API-Key`). Pas d'inscription pour
   l'usage normal.

**Où porte réellement la protection (revu le 2026-07-29).** Le quota par
IP a d'abord été posé bas, par prudence. C'est l'étage 2 qui protège
vraiment : le sémaphore de calcul sérialise les traitements lourds et la
bascule en job absorbe les grosses demandes, quel que soit le rythme des
appels. Le compteur par minute, lui, compte des requêtes et non leur
coût, alors qu'une requête de 10 stations et 20 fiches pèse cent fois
une requête d'une station. Serré, il ne réduit donc pas la charge de
manière fiable, mais il gêne deux innocents : un établissement entier
derrière une seule IP publique, où le plafond se partage entre collègues
sans que personne n'aille vite, et la boucle station par station, premier
script que tout le monde écrit. D'où des plafonds larges, et surtout le
choix de les rendre MESURABLES : un refus est journalisé comme événement
(jamais comme usage) et `make stats` affiche combien d'IP distinctes sont
repoussées. Une personne bloquée trente fois est un script à qui il faut
expliquer la liste ; trente personnes bloquées une fois est un plafond
trop bas. Les valeurs se règlent désormais sur cette observation.

- **Journal d'usage** anonymisé (IP hachée, endpoint, stations,
  fiches, date) → la matière première des bilans d'impact pour les
  dossiers de financement, sans gestion de comptes.
- **Cache à deux étages**, livré le 2026-09-19 : les chroniques par
  station (âge accepté réglable, cf. plus haut) et les séries déjà
  agrégées par (station, fiche). La clé de ce second étage ne porte PAS
  la version de fiche, comme prévu à l'origine, mais le **SWHID** de son
  fichier, plus la période, la fenêtre d'échantillonnage telle que
  demandée et l'identité de construction de l'image : une version se
  bosse à la main, un hash de contenu non. L'invalidation est alors
  gratuite, une clé qui change cessant simplement d'être demandée.
  Détail, mesures et preuves dans `dev/plans/2026-09-18_cache.md` (A5).
- Respecter la politique de débit Hub'Eau (taille de page, pauses) ;
  bannière de provenance des données (Licence Ouverte, eaufrance).
- **Formats de réponse (arbitré 2026-07-16)** : JSON `records` par
  défaut (convention de l'écosystème, Hub'Eau compris) + option
  `orient=columns` (colonnaire, compact, rechargeable en DataFrame) ;
  gzip systématique. Le caractère FAIR vient de l'auto-description
  (métadonnées avec unités et labels bilingues, source, licence,
  versions dans chaque réponse), pas de l'orientation. Évolution possible si une
  demande d'interopérabilité géo/climat se présente : **CoverageJSON**
  via le patron OGC API-EDR (le standard des séries temporelles
  environnementales) : non prioritaire.

## La fraîcheur est un besoin du client (arbitré 2026-09-18)

Le service garde une copie locale de chaque chronique Hub'Eau. La question
« cette copie est-elle assez fraîche ? » **se pose à un seul endroit**,
`cache.is_fresh`, et la réponse dépend de ce que la REQUÊTE accepte :
`max_age`, un nombre de jours, dont le défaut est dans `.env` et la valeur
publiée par `/v1` sous `limits.cache`.

Pourquoi le besoin plutôt que l'action. Un `refresh=true` dirait à quoi le
service doit s'occuper et finirait dans une boucle qui tape sur Hub'Eau à
travers lui ; `max_age` dit ce que l'appelant accepte de lire, ce qui est
une information vraie, stable, et qui se satisfait avec le cache quand
c'est possible. C'est aussi la sémantique de `Cache-Control: max-age`,
donc rien à inventer.

Pourquoi un seul endroit. Le service décide AVANT de calculer si une
demande part en réponse immédiate ou en file, en comptant les stations à
télécharger. Quand cette décision jugeait la fraîcheur avec la durée de
vie du service pendant que le calcul la jugeait avec ce que la requête
accepte, les deux pouvaient se contredire : une demande annoncée immédiate
partait pour une minute de téléchargements, sans rien renvoyer ni montrer
d'avancement. (Corrigé le 2026-11-06 : ce paragraphe ajoutait qu'elle
bloquait tous ceux qui attendaient derrière le sémaphore. C'est faux, les
téléchargements se font avant de le prendre.) Les deux appellent désormais la même
fonction avec la même valeur, résolue une fois par `pipeline.normalise`,
et un job gèle celle de la demande qui l'a créé.

Conséquence à connaître : abaisser `max_age` fait basculer plus de
demandes en file, puisqu'elles comptent alors des stations à télécharger.
Ce n'est pas un effet de bord, c'est le coût réel qui redevient visible.

## Une chronique se télécharge entière (arbitré 2026-09-18)

**Jamais par morceaux recollés.** Hub'Eau révise n'importe quel point de
l'historique, pas seulement la queue récente. Un rafraîchissement partiel
ne donnerait donc pas une donnée « un peu périmée » : il donnerait une
chronique qui n'a jamais existé chez Hub'Eau, un corps historique d'une
révision recollé à une queue d'une autre. Et `data_fingerprint`, calculée
sur les octets des colonnes, signerait cet assemblage : une empreinte
stable, reproductible, qui ne désigne aucun état réel de la source. C'est
le contraire de ce à quoi elle sert.

Ce n'est pas une optimisation à instruire plus tard, c'est une règle
écrite **pour que personne ne la retrouve** : l'idée de ne rafraîchir que
la queue revient dès qu'on regarde une facture de bande passante. Le code
ne permet déjà pas de faire autrement, et un test le tient, en vérifiant
que la demande envoyée à Hub'Eau ne porte aucune borne de date.

## La chronique journalière est servie par le service (arbitré 2026-09-19)

`/v1/chronicles` rend le débit journalier tel que le service l'a lu, et son
jumeau `.csv` le même contenu pour un tableur. **La raison est la
provenance, et le coût évité n'est qu'un bonus.**

Un client qui tracerait la chronique en interrogeant Hub'Eau lui-même
afficherait, sur la même page, deux choses qui ne viennent pas du même
endroit : une carte calculée sur une copie lue il y a trois semaines, et un
graphe lu à l'instant, éventuellement révisé entre-temps. Les deux peuvent
diverger sans que rien ne le signale, et aucune ne porte l'empreinte de
l'autre. En passant par le service, les deux lisent la MÊME copie, avec la
même `data_fetched_at` et la même `data_fingerprint`. C'est ce que le
service est fait pour garantir, et c'est ce qui rend un export citable. Un
test le vérifie en comparant l'empreinte d'un export et celle d'un calcul.

Deux conséquences à assumer.

**Le service devient un miroir partiel de Hub'Eau**, puisque c'est le
premier point de sortie qui rend de la donnée SOURCE plutôt qu'un résultat
calculé. C'est défendable, les droits Etalab étant déjà publiés dans chaque
réponse, mais cela se dit ici plutôt que de se découvrir plus tard.

**Le plafond de stations est bas, et il ne borne pas la même chose que les
autres.** Ailleurs un plafond borne un CALCUL, et la bascule en file
rattrape la demande au-delà. Ici il borne un TRANSFERT, une chronique de
cinquante ans pesant des dizaines de milliers de lignes par station, et
aucune file ne viendra le rattraper : le refus est donc franc, et le
plafond est publié par `/v1` (`limits.chronicles`). Ce n'est pas un calcul,
donc pas le sémaphore.

L'empreinte porte sur la chronique ENTIÈRE même quand la réponse n'en
montre qu'une fenêtre : elle identifie l'état de la source, pas la tranche
servie.

## Une station muette n'annule pas le lot (arbitré 2026-07-29)

Une demande de vingt stations échouait entièrement dès que l'une d'elles
n'avait pas de série, le travail déjà fait compris. Le cas rencontré :
`U430003001`, la Saône à Dracé, échelle aval de Mâcon. Le référentiel la
donne `en_service: true`, jamais fermée, fiche mise à jour cinq mois plus
tôt, et Hub'Eau ne publie aucun QmnJ pour elle, ni pour son site. C'est
une échelle limnimétrique : elle mesure une hauteur, et sans courbe de
tarage une hauteur ne devient pas un débit.

**On ne peut pas l'éviter en amont.** `/v1/stations` proxie
`referentiel/stations`, un registre administratif des stations qui
existent, pas un catalogue des séries disponibles. Les deux champs qui
sembleraient servir n'en disent rien :

| station | `type_station` | `en_service` | QmnJ |
|---|---|---|---|
| K066331001 | STD | true | 20435 |
| U430003001 | STD | true | **0** |
| U471001001 | STD | **false** | 20437 |

`type_station` ne discrimine pas, et `en_service` est à contre-emploi :
une station fermée garde son historique, ce qu'une étude de tendance veut
précisément. Demander la série est le seul test. Sonder chaque code avant
le calcul a été envisagé puis écarté : cela double les appels à Hub'Eau et
ne fait qu'anticiper un refus, sans régler le fond, qui est qu'une station
muette ne devrait pas coûter les dix-neuf autres.

**La ligne de partage retenue n'est pas la gravité, c'est la
reproductibilité.** Ce qui est vrai de la station elle-même (pas de série
publiée, rien dans la période, code de site ambigu) est un fait stable :
il se rapporte dans `stations_omitted` et le calcul continue. Ce qui tient
à l'instant de l'appel (Hub'Eau injoignable) reste une erreur `504`.
Sauter le second fabriquerait, les jours de panne, des résultats
silencieusement plus petits, noyés au milieu d'omissions d'apparence
banale : personne ne le remarquerait.

Trois conséquences tenues comme des règles. `stations` décrit désormais
les DONNÉES et non la demande, sans quoi une jointure faite sur cette
liste porte à faux ; `stations_requested` garde la demande. Le bloc
`stations_omitted` est toujours présent, vide quand tout va bien : une
clé qui n'apparaît qu'en cas de problème oblige chaque client à tester sa
présence et laisse croire à celui qui l'ignore que le cas n'existe pas.
Et l'omission voyage dans TOUTES les représentations, lignes `#` du CSV
et figure comprises : c'est la leçon du ticket de job, qui ne sortait
qu'en JSON et rendait un 500 partout ailleurs.

Reste une piste, écartée pour l'instant : mémoriser qu'une station n'a
pas de QmnJ permettrait à `/v1/stations` d'annoncer la disponibilité sans
appel supplémentaire, et le catalogue se corrigerait à l'usage. Écarté
parce qu'un cache de cette nature devient faux le jour où Hub'Eau publie
enfin la série, et qu'un état explicite au moment de la demande vaut
mieux qu'une prédiction qui vieillit.

## Le référentiel accompagne le calcul, il ne le conditionne pas (arbitré 2026-12-02)

La règle de la section précédente, « une panne de Hub'Eau reste une
erreur », vaut pour les CHRONIQUES, et sa raison est la
reproductibilité : sauter une chronique un jour de panne rendrait un
résultat plus petit sans que personne le voie.

Le référentiel des stations (`stations_meta` : libellé, position,
bassin) ne change aucun chiffre du résultat. Le traiter comme une
chronique faisait l'inverse de ce que la règle protège : le 2026-11-12,
deux chargements de la page de MAKAHO sur treize ont reçu un 504 pour
des libellés, sur une tendance déjà calculée
(`dev/messages/2026-11-12_makaho.md`).

D'où, pour le référentiel, choix de l'utilisateur : **rendre ce qu'on a,
daté et dit**.

- Il est gardé en cache comme une chronique : mêmes deux dates, même
  fraîcheur (`max_age`), même pool, même éviction.
- Quand Hub'Eau ne répond pas, la copie qu'on a est servie même plus
  vieille que `max_age`, et la réponse dit sa date
  (`stations_meta_fetched_at`).
- Sans aucune copie, la réponse part quand même et nomme les stations
  dont la fiche manque (`stations_meta_missing`), bloc toujours présent
  pour la raison qui vaut pour `stations_omitted`.

**À ne pas étendre aux chroniques.** Pour elles, une copie plus vieille
que ce que le client accepte changerait les chiffres sans qu'il l'ait
voulu. Et l'absence d'une station du référentiel ne se met pas en cache,
pour la raison de la section précédente : un cache d'absence devient
faux le jour où Hub'Eau publie la station.

## Le cache et le pool par familles (arbitré 2026-12-02)

Le cache gardait une sorte de donnée source, la chronique, et le
référentiel en fait une seconde. Plutôt qu'un second pool et un second
jeu de dates, le cache et le pool travaillent par **famille** : ce qui
est commun (les deux dates, la fraîcheur, le renouvellement,
l'éviction) s'écrit une fois, et chaque famille déclare ce qui lui est
propre (comment la lire chez Hub'Eau, par lots de quelle taille, que
faire en cas de panne). Choix de l'utilisateur, qui veut un pool unique
et robuste pour toutes les données du service.

Les séries du second étage ne sont pas une famille de donnée source :
elles ne se renouvellent pas, leur clé change. Elles partagent
l'éviction, rien d'autre.

Ce découpage trace une frontière. D'un côté la donnée source :
`hubeau.py` la lit, `cache.py` la garde et la date, `pool.py`
l'entretient. De l'autre le calcul : `pipeline.py`, `main.py`. C'est la
forme que l'audit du 2026-10-11 (section 4) recommande pour un composant
d'agrégation à part, que card-api lirait comme il lit Hub'Eau. Le sortir
n'est pas décidé (`ROADMAP.md`, le projet d'agrégation), et la frontière
garde la porte ouverte sans rien coûter aujourd'hui.

## Ce que la fiche du référentiel relaie (arbitré 2026-12-02)

Principe, choix de l'utilisateur : tout ce qui peut servir
scientifiquement, ou épargner une jointure à un humain, tant que le
poids reste raisonnable. Il l'est. Mesuré sur les 228 stations du RRSE,
une fiche complète pèse ~2,4 Kio contre ~100 Kio pour une chronique, et
les fiches du réseau entier une soixantaine de Kio compressées dans une
réponse. Le poids ne départage donc pas.

Ce qui départage, c'est le contrat. La liste est **déclarée**
(`hubeau.STATION_FIELDS`, `SITE_FIELDS`), et non « tout ce que Hub'Eau
publie » : un champ qu'il ajoute ou renomme ne change pas la réponse
sans commit, et chaque champ peut se décrire. Les champs relayés gardent
le nom de Hub'Eau (règle des colonnes relayées).

Écarté parce que redit ou sans usage scientifique : la position du site
et la géométrie GeoJSON (la même position), l'entité hydrographique (le
cours d'eau, redit), le tronçon, les codes de lois statistiques, la
finalité, le statut et le type du site, et `altitude_ref_alti_station`
(d'après son nom et ses dates, le zéro de l'échelle, utile aux hauteurs
et non aux débits, à confirmer). Les groupes retenus :
`dev/plans/2026-12-02_referential.md`, étape 4.

**Le Lambert 93 est calculé, pas relayé.** Hub'Eau donne x et y dans le
système que dit `code_projection`, et ce système change d'une station à
l'autre : une station du RRSE sur 228 est en Lambert II étendu, à 4 400
km de sa place pour qui la lit en Lambert 93. Relayés, ils tendent le
piège des conversions. La longitude et la latitude restent relayées,
pour les cartes web. Le service y ajoute `x_lambert93` et `y_lambert93`,
calculés depuis elles (`hubeau.lambert93`, à 5 mm près des valeurs de
Hub'Eau sur les 227 autres), pour qui veut des coordonnées traçables.

Les codes Sandre (influence, régime, qualification, système d'altitude)
passent tels quels. Les décoder en libellés est une étape à part.

Ajouter un champ revient à l'ajouter à la liste : une fiche gardée qui
n'a pas exactement les champs de la liste n'est pas servie, elle est
relue. C'est un changement de contrat, donc une version.

## Une représentation, une URL (arbitré 2026-07-28)

Question posée par la tendance dessinée : sous-endpoint ou paramètre
`format` ? Elle revient à chaque fois qu'un résultat peut se lire de
plusieurs façons, la règle est donc écrite une fois pour toutes.

> **Le critère : l'information change-t-elle, ou seulement son encodage ?**
>
> - Seulement l'encodage → **extension de chemin** (`/v1/trend.csv`).
> - L'information change (on retire, on ajoute, on interprète) →
>   **sous-ressource** (`/v1/trend/figure`).
>
> Dans les deux cas, une représentation a **son URL**. Jamais un
> paramètre de requête.

Ce qui interdit le paramètre `format` n'est pas une préférence de style,
c'est le contrat : **OpenAPI ne sait pas dire « `text/plain` quand
`format=text` »**. Une opération déclare son type de média, point. Un
`format=text` fait donc annoncer du JSON à une réponse en texte, et
aucune précaution ne le rattrape. C'est une limite du format, pas du
code. Essayé le 2026-07-28, retiré le jour même.

Application :

| Représentation | Forme | Pourquoi |
|---|---|---|
| tendance, résultat complet | `/v1/trend` | l'URL nue rend du JSON |
| tendance, lecture humaine | `/v1/trend/figure` | retire les intervalles et les métadonnées, **ajoute** un verdict déduit de `h` : autre objet |
| fiche, détail | `/v1/cards/{id}` | |
| fiche, chaîne de calcul | `/v1/cards/{id}/figure` | même raisonnement |
| tabulaire | `/v1/trend.csv`, `/v1/extract.csv` | mêmes lignes, mêmes colonnes, autre écriture : encodage |

Deux conséquences assumées :

- **`extract` n'a pas de figure.** La règle est « un dessin existe là où
  il aide », pas « tout endpoint a son dessin » : cinquante ans de série
  ne se lisent pas en table.
- **Les paramètres se déclarent une fois.** Deux endpoints qui partagent
  neuf paramètres les recopieraient et divergeraient au premier ajout.
  FastAPI accepte un modèle Pydantic comme paramètres de requête
  (`Annotated[TrendParams, Query()]`) et les deux opérations produisent
  des `parameters` identiques dans le contrat. Sans cela, le
  sous-endpoint coûtait plus cher qu'il ne valait, et c'est ce coût
  supposé qui avait fait choisir `format` en premier lieu.

Précédent dans l'écosystème : l'API écoulement de Hub'Eau sert
`/observations` en JSON et `/observations.csv` en `text/csv`, avec un
`Content-Disposition` qui donne son nom au fichier enregistré. Leurs
autres API (hydrométrie, qualité, piézométrie) refusent `format=csv` :
c'est l'extension qui est leur convention, pas le paramètre.

## Le CSV : provenance et nom de fichier (arbitré 2026-07-28)

Un CSV ne sait pas porter de bloc `versions`, de SWHID, d'empreinte ni
de droits. Livré nu, il devient en trois copies un tableau de chiffres
dont plus personne ne sait d'où il vient, c'est-à-dire exactement ce que
ce service existe pour éviter. Hub'Eau ne résout pas ce point, son CSV
n'a qu'une ligne d'en-tête.

**La provenance part en lignes de commentaire `#`**, avant la ligne de
colonnes : versions et SWHID de card et de stase, stations, fiches,
période demandée, échantillonnage, test et seuil pour la tendance,
source, date de lecture, empreinte des données, droits, référence de
citation. `pandas.read_csv(comment="#")` et `read.csv(comment.char="#")`
les sautent d'eux-mêmes, et elles survivent à l'enregistrement du
fichier, contrairement à un en-tête HTTP.

**Virgule et point décimal**, pas le point-virgule de Hub'Eau : les deux
clients documentés dans le README sont pandas et R, où la virgule est la
norme. Le `;` sert Excel français, au prix d'un fichier que `read_csv` ne
lit pas sans réglage.

### Le nom du fichier

```
card-api_trend_F700000103_QA-VCN10_AR1_2005-2026_ac9c7eed.csv
└ producteur
        └ analyse
                └ stations
                            └ variables
                                       └ test (tendance seulement)
                                           └ période  └ empreinte
```

Les champs sont séparés par `_`, les valeurs d'un même champ par `-`.

L'ordre va **du plus général au plus particulier**, pour que deux
analyses voisines se rangent côte à côte dans un dossier trié par nom.
C'est le principe des conventions de nommage climatiques (CMIP et
consorts), et il vaut ici pour la même raison.

Quatre décisions valent d'être notées :

- **La période vient de la DONNÉE, pas de la demande.** Demander
  « depuis 1970 » sur une station ouverte en 2005 donnerait un nom qui
  ment sur son contenu.
- **L'empreinte termine le nom, et non une date de génération.** Deux
  fichiers de même nom ont la même source ; deux extractions du même jour
  séparées par une révision Hub'Eau ne s'écrasent pas l'une l'autre. Une
  date, elle, changerait sans que rien ne change.
- **Au-delà de trois valeurs, une liste est comptée** (`12stations`,
  `8variables`). Sans ce garde-fou, douze stations donnent un nom de
  150 caractères que personne ne lit et que certains systèmes de fichiers
  refusent.
- **Ce nom se lit, il ne se parse pas.** Un identifiant de fiche peut
  contenir `_` (`QMNA_summer`), ce qui casse la séparation des champs. Ce
  qui se parse est l'en-tête `#`, exhaustif et sans ambiguïté.

`Content-Disposition: attachment; filename=...` accompagne la réponse,
comme chez Hub'Eau : le navigateur enregistre un fichier nommé au lieu
d'afficher du texte.

### Le nom des colonnes (arbitré 2026-07-28)

> Une colonne porte un nom **anglais snake_case**, sauf lorsqu'elle
> **relaie telle quelle** une donnée d'une source extérieure : elle garde
> alors le nom de la source, pour qu'une jointure se fasse sans
> traduction.

D'où `code_station` et non `station` ni `station_code` : ce code n'est
pas une valeur que le service calcule, c'est une valeur que Hub'Eau
donne et que le service transporte. Quelqu'un qui joint son `trend.csv`
au référentiel obtenu par `stations_meta=true` ou par `/v1/stations`
écrit alors `pd.merge(trend, meta)`, sans `left_on`/`right_on`. C'est le
geste le plus fréquent, et il vaut le seul nom français du schéma.

`station` seul aurait été une métonymie : une station a un libellé, des
coordonnées, une date d'ouverture ; la colonne n'en porte que
l'identifiant.

La règle explique aussi pourquoi tout le reste est anglais
(`period_start`, `mean_period`, `a_relative`, `value`) : ce sont des
grandeurs que le service produit, elles n'existent nulle part ailleurs.
Et pourquoi `ids` et `codes`, les listes prêtes à coller, restent en
anglais : ce sont des chaînes que le service fabrique, pas des relais.

### La forme du tableau

`trend.csv` est direct, une ligne par station et par variable, toutes les
colonnes du test. **Rien n'est retiré**, contrairement à la figure : le
CSV est le même résultat autrement écrit, intervalles de pente compris.

`extract.csv` est en forme **longue** (`code_station, date, variable, value`) et
non une colonne par variable : deux fiches n'ont ni le même pas de temps
ni les mêmes années, les mettre côte à côte fabriquerait des trous qui ne
sont pas dans la donnée. `pandas.pivot` et `tidyr::pivot_wider` remettent
en large quand c'est voulu.

## Déploiement : Docker (arbitré 2026-07-16)

`docker compose` à deux services sur la VM :
- **api** : image card-api (uvicorn+FastAPI) qui installe card et
  stase depuis GitHub à la révision de `CARD_REF` / `STASE_REF`,
  aujourd'hui `main` (cf. « La production suit main » plus bas). Le
  projet du 2026-07-16 épinglait des tags, ce n'est plus le cas ;
  concurrence bornée en-process (sémaphore sur les calculs) : pas de
  Redis ni de worker externe ;
- volume persistant pour le cache des chroniques et le journal d'usage.

**Révision du 2026-07-17** : le frontal n'est pas Caddy mais l'**Apache
déjà en place sur la VM**, qui sert d'autres services. Le conteneur api
n'écoute que sur `127.0.0.1`, `make apache` génère le vhost
reverse-proxy, et Caddy est devenu un profil compose optionnel pour le
cas d'une VM nue. Chemin détaillé : INSTALL.md.

## Articulation avec l'export SKOS

Le SKOS n'est **pas** un service : c'est un artefact de publication de
la classification, qui vit dans card (source de vérité :
`src/card/topics.yaml` + les blocs classification).

La conception de l'export (generate_skos.py, concept schemes par
facette, publication `docs/card.ttl` sur GitHub Pages, URIs w3id.org,
Skosmos optionnel) était décrite ici par accident de rangement. Elle a
été rapatriée le 2026-07-20 dans le dépôt card, avec le reste du sujet.

Ce qui reste du ressort du service : l'API pourrait exposer un
`GET /v1/concepts` renvoyant vers ces URIs. C'est un renvoi, pas une
source, et rien ne presse tant que l'export n'est pas publié : il est
construit depuis card 0.12.0, sa base d'URI attend la réponse de Theia
(cf. la feuille de route de card).

## Arbitrages (rendus le 2026-07-16)

1. Nom du repo : **card-api**.
2. `POST /v1/extract` (données utilisateur) : **reporté**.
3. `/v1/trend` : **en v1** avec extract ; multi-stations, plage
   temporelle et liste de fiches sur les deux.
4. Accès : **full public sans clé** (quota IP bas, relevé le 2026-07-29,
   cf. « Où porte réellement la protection ») + file d'attente
   bornée/motif job en cas de charge + **clés de priorité gratuites à
   la demande** pour les besoins massifs (attribution manuelle).
5. w3id.org pour les URIs SKOS : à confirmer le moment venu, question
   qui relève désormais de card.

## Exploitation, diffusion et versions

Ces repères étaient portés par le `CLAUDE.md` et le registre des
chantiers ; ils sont réunis ici le 2026-11-06.

- **La production suit `main`** (`CARD_REF` / `STASE_REF` dans `.env`) :
  une fiche corrigée part en ligne au `make update` suivant, sans geste
  intermédiaire. Ce qui rend un résultat traçable n'est pas une ref figée
  mais le **commit** résolu à la construction (`scripts/resolve_refs.py`),
  publié par `versions()` dans chaque réponse. Un numéro de version ne
  s'écrit jamais à la main dans une réponse. Doctrine des numéros : en
  tête de `CHANGELOG.md`.
- **Le déploiement ne part jamais du CI** (arbitré au plus tard le
  2026-07-29, réserve explicite de l'utilisateur). La production suit
  `main`, mais c'est l'auteur qui décide du moment : `make update` reste un
  geste conscient, suivi d'un coup d'œil à `/docs` (`INSTALL.md`). Le CI ne
  fait que les tests et le lint. À ne pas reproposer comme une évidence.
- **Les clés de priorité se demandent par courriel**, jamais par une issue
  du dépôt (2026-07-29) : une issue est publique, et le jeton ne peut pas
  en revenir. Le gabarit d'issue a été retiré pour cette raison ; ne pas le
  réintroduire.
- **Depuis la première clé distribuée, le 2026-11-10 (celle de MAKAHO),
  les versions sont des engagements** : `FINGERPRINT_VERSION`
  s'incrémente à tout changement du calcul d'empreinte, et un renommage
  de colonne devient une rupture d'API.
- **1.0.0 le 2026-12-03 : le contrat est déclaré stable.** Le repère du
  2026-11-10 attendait, pour y passer, que MAKAHO-next éprouve le
  contrat. Son client a tourné dessus le 2026-11-11, en accès public et
  avec sa clé (`dev/messages/2026-11-11_makaho.md`, "Pour information"),
  et ses demandes de fond sont livrées (0.10.0, 0.11.0). Ce qui reste
  prévu ajoute sans rien retirer. Le service est présenté aux chercheurs
  la semaine du 7 décembre, et MAKAHO, son premier client, en sera sans
  doute le plus gros.
  Depuis, SemVer rapporté à l'API documentée, avec un numéro majeur
  rare (règle en tête de `CHANGELOG.md`). Demandé par l'utilisateur le
  même jour : le service se construit encore, et le numéro ne doit pas
  changer de tête chaque semaine. Une règle "au sens strict", qui faisait
  passer au majeur tout ce qui peut gêner un client, aurait donné trois
  versions majeures entre septembre et décembre (0.9.0, 0.9.1, 0.10.0).
- **Pas de sauvegarde du volume** (écartée le 2026-07-22) : les clés sont
  réémissibles, les jobs éphémères, le journal petit.
- **Citer passe par Software Heritage et HAL**, avec `CITATION.cff` et
  `codemeta.json` ; **pas de dépôt Zenodo**, choix de l'utilisateur
  (2026-07-18). Les trois dépôts sont archivés sur Software Heritage
  depuis le 2026-07-22, et SWH revisite seul ensuite, à son propre
  rythme. Depuis le 2026-12-03, un webhook GitHub sur chacun des trois
  dépôts demande l'archivage à chaque push (SWH en programme au plus une
  visite par heure : une seconde demande attend l'heure suivante), pour
  que les SWHID que chaque réponse publie (`api_swhid`, `card_swhid`,
  `stase_swhid`) résolvent sans attendre une revisite.
