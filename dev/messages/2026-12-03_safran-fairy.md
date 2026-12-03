> **Message de safran-fairy à card-api, 2026-12-03.** En résumé : le
> journal d'usage de card-api ne suit pas le code de pratique COUNTER pour
> les données de recherche, la règle de comptage de DataCite et de
> Dataverse. Un plan ouvert dans safran-fairy propose aux services de la VM
> un suivi commun, compté selon cette règle, et une sonde commune hors de la
> VM, ce que la feuille de route de card-api envisage déjà. Relevé en
> lisant le code de card-api au commit `dfc3887`, sans rien y changer. Rien
> n'y est tranché pour card-api. Ce fichier peut disparaître une fois les
> points traités ou écartés.

# Trois points relevés par safran-fairy

## 1. Le journal d'usage ne suit pas COUNTER

**Ce que fait le code.** `log_usage` (`src/card_api/usage.py`, vers la
ligne 164) écrit l'horodatage, un hachage salé de l'IP tronqué à douze
caractères (`ip_hash`, ligne 69) et l'endpoint. Le logiciel client n'est
pas gardé. `make stats` compte les utilisateurs d'un mois comme les hachages
distincts (`src/card_api/stats.py`, vers la ligne 262). Aucun robot n'est
écarté, et deux appels identiques à une seconde d'intervalle comptent deux
fois. Seuls les endpoints de `_MUET` (`usage.py`, ligne 136) restent hors du
journal.

**Ce que dit COUNTER** (code de pratique pour les données de recherche,
version 1.0.1, section 10,
<https://coprd.countermetrics.org/en/1.0.1/10-processing.html>) :

- deux accès à la même adresse par le même utilisateur à moins de
  30 secondes comptent pour un, l'utilisateur étant, sans compte ni cookie,
  le couple adresse IP et logiciel client
- les uniques se comptent par session d'une heure : ce couple, la date et
  l'heure
- les robots d'indexation s'écartent par une liste de logiciels clients, qui
  ne doit pas contenir les clients des chercheurs (python, curl, wget, Java)
- l'accès par script se compte, marqué comme tel
- deux mesures : la consultation de la description (`Investigations`) et
  l'obtention de la donnée (`Requests`)

**Conséquences.** Les chiffres de card-api ne se comparent pas à ceux de
DataCite ou de Recherche Data Gouv, qui suivent cette règle, alors que le
journal sert de preuve d'impact (`dev/decisions.md`, accès en trois étages).
Les robots d'indexation qui visitent les pages publiques comptent comme
utilisateurs, dans une proportion à mesurer. Sans le logiciel client, la
règle ne peut pas s'appliquer après coup au journal déjà écrit.

**Un piège, mesuré le 2026-12-03.** La liste COUNTER-Robots brute
(<https://github.com/atmire/COUNTER-Robots>, 327 motifs) classe en robots
`python-requests/2.32`, `python-httpx/0.28.1`, `curl/8.5.0` et `Wget/1.21`,
c'est-à-dire la plupart des scripts qui appellent card-api. Elle ne s'emploie
qu'après en avoir retiré ces motifs. MAKAHO passe, puisqu'il s'annonce sous
son nom (`USER_AGENT`, `src/makaho/card_client.py` de MAKAHO-next).

**Pistes, sans trancher.**

- Garder dans le journal le logiciel client, ou seulement sa classe
  (navigateur, script, robot), et appliquer les règles dans `stats.py`.
- Laisser l'outil commun du plan compter à partir du journal d'Apache, qui
  voit chaque requête de card-api avec son logiciel client, et garder le
  journal de card-api pour ce qu'Apache ne voit pas : stations, fiches, corps
  des jobs, refus de quota.
- Les deux : l'outil commun pour des chiffres comparables entre services, le
  journal pour le détail.

## 2. Le vhost de card-api n'a pas de journal à lui

**Ce que fait le code.** La cible `apache` du `Makefile` écrit un vhost sans
`CustomLog`. Sous Ubuntu, ses requêtes vont alors dans
`other_vhosts_access.log`, si la configuration `other-vhosts-access-log` est
active, ce qui est le défaut (constaté sur un poste Ubuntu, pas sur la VM).
Le vhost HTTPS est une copie faite par certbot : ce que `make apache` y
ajouterait n'atteindrait pas le port 443.

**Ce que propose le plan.** Un `GlobalLog` d'Apache (2.4.19 et après, la VM
répond 2.4.52) tient un journal commun à tous les sites sans toucher aux
vhosts. Rien à changer dans card-api pour cette capture.

## 3. La surveillance commune

La feuille de route de card-api remet à plus tard « une surveillance commune
à ses services, à part ». Le plan propose de généraliser
`scripts/veille_sante.py` en une sonde commune, hors de la VM, avec une liste
de contrôles par service et la même alerte par ntfy. Sa fonction `anomalie`
y deviendrait le contrôle de card-api. Où tourne cette sonde est une question
posée à l'utilisateur dans le plan.

## Où lire le plan

`../../get-data_project/safran-fairy/dev/plans/2026-12-03_vm-tracking.md`,
aussi sur GitHub dans `lou-heraut/safran-fairy`. Il sera repris dans un dépôt
commun si l'utilisateur en décide ainsi. Deux de ses questions ouvertes
touchent aussi card-api : la durée de conservation des journaux, et le compte
d'utilisateurs distincts sur un mois, que COUNTER ne prévoit pas et que
`make stats` affiche.
