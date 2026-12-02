# Copyright 2026      Louis Héraut <louis.heraut@inrae.fr>*1
#
# *1 INRAE, UR RiverLy, Villeurbanne, France
#
# This file is part of the card-api service.
#
# card-api is free software: you can redistribute it and/or modify it
# under the terms of the license in the LICENSE file of this repository.

"""Le disque du service, et son seul propriétaire.

Ici vivent les chemins, l'âge d'une copie, la question « est-elle assez
fraîche ? », la lecture et l'écriture des fichiers, et le registre de ce
qui a été demandé. `hubeau.py` est un client Hub'Eau : il sait parler à
l'API, il ne sait plus où les octets atterrissent.

**Pourquoi un propriétaire unique.** « L'âge d'une copie » est une
question de politique, et elle se pose à trois endroits : la décision de
router une demande en réponse immédiate ou en file, le téléchargement
lui-même, et le rafraîchissement périodique. Tant qu'ils la posent
chacun de leur côté, ils peuvent se contredire, et un service qui se
contredit sur la fraîcheur de ses données est une boîte noire. Un seul
appel, un seul critère, une seule valeur.

**Deux dates par entrée, et il ne faut jamais les confondre.**

- la date de **collecte** est celle du fichier lui-même (son mtime),
  c'est-à-dire l'instant où la donnée a été lue chez Hub'Eau. C'est elle
  que le service publie sous `data_fetched_at`, et elle seule dit si une
  copie est périmée ;
- la date de **dernière lecture** dit quand quelqu'un a demandé cette
  entrée. Elle vit dans le registre décrit plus bas.

La seconde ne peut pas se déduire de la première : un rafraîchissement
écrit le fichier, donc écrase sa date de collecte. Après un passage du
rafraîchissement périodique, toutes les copies ont le même âge et plus
rien ne distingue celle que personne ne relit jamais de celle qu'on
consulte tous les jours. C'est cette distinction que l'éviction attend.
D'où la règle : une DEMANDE marque une lecture, un rafraîchissement
JAMAIS.

**Le registre des lectures est une table SQLite**, `cache.db`, une ligne
par entrée : sa clé, la date de sa dernière lecture, et le nombre de fois
qu'elle a été demandée.

Le choix s'est posé contre un fichier témoin vide par entrée, dont la date
aurait porté l'information. Les deux se valent sur la robustesse de CETTE
donnée, et le témoin ne demande aucune coordination ; ce qui a tranché est
la pérennité. Un témoin ne peut porter qu'UN fait, et il en manquait déjà
un : le journal d'usage enregistre le NOMBRE de stations d'une requête et
non leurs codes, si bien que « quelles entrées sont les plus consultées »
ne se dérive de rien. Le registre le donne sans rien ajouter, et une
question future s'y répond par une colonne plutôt que par un second
mécanisme. Un registre JSON, en revanche, reste le plus mauvais des trois
choix : il aurait le problème de coordination d'un magasin partagé sans
aucune de ses garanties, puisqu'il se réécrit en entier à chaque lecture
et qu'une coupure au mauvais moment le perd tout entier.

Ce que la base coûte, dit franchement : un schéma, donc une migration le
jour où il bouge, et un mode de panne qui n'existait pas, l'écriture
concurrente refusée (`database is locked`). Il est contenu : le registre
est en WAL, une transaction porte une ligne, et `mark_read` avale son
échec. La direction de l'erreur est la bonne, une date perdue faisant
évincer trop tôt, donc retélécharger, jamais rendre un résultat faux.

**Le cache ne fait jamais échouer une demande.** C'est LA règle du module,
et elle passe avant tout le reste : il est une accélération, jamais une
dépendance. Disque plein, système de fichiers en lecture seule, droits
changés, registre corrompu, fichier tronqué par un arrêt brutal : chaque
fois, on renonce à garder ou à relire l'entrée, et on sert le résultat. On
perd du temps, on ne perd ni la réponse ni sa justesse.

Ce n'est pas une précaution abstraite : l'audit du 2026-09-19 a montré
qu'un dossier non inscriptible faisait remonter une `PermissionError`
jusqu'au client, sur chaque calcul. Le second étage écrit six cents entrées
là où le premier en écrivait quelques-unes, si bien qu'une faute de ce
genre est passée d'un incident rare à une panne générale.

**L'écriture est atomique** : fichier temporaire puis renommage. Deux
demandes simultanées sur la même entrée peuvent la calculer deux fois,
c'est du gaspillage acceptable ; lire un fichier à moitié écrit ne l'est
pas.

**Des familles de donnée source.** La chronique est une famille : une
copie par station, lue chez Hub'Eau, qui vieillit et se renouvelle. La
fiche du référentiel des stations en est une autre. Tout
ce qui vaut pour elle (les deux dates, la fraîcheur, l'ensemble de
travail, l'éviction) s'écrit une fois pour toutes les familles, et une
famille ne déclare que ce qui la distingue sur le disque (`Family`).
Raison : `dev/decisions.md`, « Le cache et le pool par familles ».

**Deux étages.** Le premier garde la matière première, la chronique
journalière ; le second garde le PRODUIT, la série annuelle déjà agrégée,
sous une clé qui énumère tout ce qui a pu influencer sa valeur (cf.
`pipeline.cle_serie`). L'agrégation était repayée à chaque demande, même
tout en cache, et derrière le sémaphore : mesuré le 2026-09-19 sur 200
stations, 2,4 s pour `QA` et 35 s pour `dtLF`.

Les séries sont en **Parquet**, et c'est un choix mesuré contre le CSV
compressé : seul Parquet rend le cadre IDENTIQUE, types compris. Un CSV
relu perd le dernier bit des flottants, et surtout il ne sait pas qu'une
variable de DATE est une date : `tQJXA` part en `Int64` et revient en
`float64`, si bien qu'une réponse servie par le cache différerait d'une
réponse calculée, en silence. Le prix est connu et assumé : un paquet de
plus (~150 Mo dans l'image) et des fichiers de 4 Kio au lieu de 700
octets, soit moins d'un mégaoctet pour une vue MAKAHO entière.
"""

import datetime as dt
import json
import os
import pathlib
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# Âge maximal accepté par défaut pour une copie, en JOURS, comme le
# paramètre de requête qui peut l'écraser : une seule unité sur tout le
# chemin, donc aucune conversion à retenir. Les séries Hub'Eau sont de la
# donnée VALIDÉE, ce qui bouge est une révision ponctuelle et non un flux ;
# qui a besoin de frais le demande, et le pool repassera de toute façon
# plus souvent que ce défaut.
MAX_AGE_DAYS = float(os.environ.get("CARD_API_MAX_AGE_DAYS", 30))

# Plafond de PLACE du cache, les deux étages ensemble. Absolu et non
# relatif à la place libre du disque : la VM est partagée, et un plafond en
# pourcentage ferait évincer le cache parce qu'un AUTRE service a rempli le
# disque, donc pour une raison qui ne le regarde pas et que personne ne
# pourrait relier à la cause. Mesuré, une chronique pèse ~100 Kio et une
# série ~4 Kio : quelques gigaoctets tiennent très au-delà de tout usage
# plausible. Ce plafond n'arbitre pas une place rare, il donne une borne à
# une dérive. Raisonnement complet : dev/plans/2026-09-19_cache-followup.md (B1).
MAX_GO = float(os.environ.get("CARD_API_CACHE_MAX_GB", 5))

# Préfixe de clé des séries dans le registre. Chaque famille de donnée
# source a le sien (`Family.prefix`) : toutes les entrées cohabitent dans
# la même table sans pouvoir se confondre, et l'éviction les traite de la
# même façon puisque c'est la même question.
_SERIE = "serie:"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS lectures (
    cle            TEXT PRIMARY KEY,
    dernier_acces  REAL NOT NULL,
    n_acces        INTEGER NOT NULL
)
"""

class RegistreIndisponible(RuntimeError):
    """Le registre des lectures ne répond pas.

    L'éviction s'abstient alors, au lieu de se rabattre sur les dates de
    fichier : effacer sur une information absente est la seule faute de ce
    module qui coûterait plus qu'un recalcul.
    """


_verrou = threading.Lock()
_con: sqlite3.Connection | None = None
_con_chemin: Path | None = None


def data_dir() -> Path:
    """Racine des données du service (cache, registre, file, journal)."""
    d = Path(os.environ.get("CARD_API_DATA", "./data"))
    d.mkdir(parents=True, exist_ok=True)
    return d


# ── Les familles de donnée source ────────────────────────────────────────────

@dataclass(frozen=True)
class Family:
    """Une sorte de donnée source, gardée en une copie par station.

    Ce qui la distingue sur le disque, et rien d'autre. Ce qui la distingue
    chez Hub'Eau (comment la relire, par lots de quelle taille) est dans
    `pool.py`, seul module qui connaît les deux côtés.
    """

    name: str      # son dossier, et sa clé dans le bilan d'éviction
    prefix: str    # le préfixe de ses clés dans le registre des lectures
    format: str    # la marque de format, dans le nom des copies
    suffix: str    # l'extension des copies


# Marque de format dans le NOM des copies de chronique, à incrémenter dès
# que le client écrit autre chose : un nom de colonne, une unité, ou une
# règle de nettoyage. Le mécanisme est celui de la clé du second étage : une
# marque qui change est un autre nom de fichier, donc les copies d'avant
# cessent d'être trouvées, donc d'être servies, et l'éviction les ramasse.
#
# Sans elle, une copie écrite par un client plus ancien reste servie jusqu'à
# son expiration, et le symptôme n'est pas une erreur claire. Vécu deux fois
# sur un cache de juillet : des colonnes `id` au lieu de `code_station`, et
# des dates dupliquées que le client filtre depuis (un code de SITE dont
# deux stations mesurent en parallèle). Dans les deux cas, un 422 sur des
# « dates dupliquées » que rien ne rattache à sa cause. Tant que les copies
# vivaient un jour, le cas s'effaçait de lui-même ; l'âge accepté étant passé
# au mois, il peut durer des semaines.
CHRONICLES = Family(name="chroniques", prefix="chronique:", format="v3",
                    suffix=".parquet")

# La fiche du référentiel d'une station (station et site fusionnés), en
# JSON : quelques dizaines de champs de types mêlés, listes comprises, et
# aucune question d'exactitude des flottants comme pour une chronique. Une
# fiche qui n'a pas exactement les champs attendus n'est pas servie
# (`load_referential`), si bien qu'ajouter un champ ne demande pas de
# toucher à cette marque.
REFERENTIAL = Family(name="referentiel", prefix="referentiel:", format="v1",
                     suffix=".json")

# Toutes les familles, dans l'ordre où l'éviction les parcourt.
FAMILIES = (CHRONICLES, REFERENTIAL)

# Le préfixe des chroniques sous son ancien nom, que les tests lisent.
_CHRONIQUE = CHRONICLES.prefix


def family_dir(family: Family) -> Path:
    """Dossier d'une famille, créé au besoin."""
    d = data_dir() / family.name
    d.mkdir(parents=True, exist_ok=True)
    return d


def chronicles_dir() -> Path:
    """Dossier des chroniques journalières en cache."""
    return family_dir(CHRONICLES)


def entry_path(station: str, family: Family = CHRONICLES) -> Path:
    """Emplacement de la copie locale d'une station dans une famille.

    Le nom porte la marque de format : une copie écrite par un client plus
    ancien n'est donc même pas trouvée, ce qui la rend inoffensive. Les
    codes de station n'ont pas de point, si bien que ce qui précède le
    premier point est toujours la station, quel que soit le format.
    """
    return family_dir(family) / f"{station}.{family.format}{family.suffix}"


def chronicle_path(station: str) -> Path:
    """Emplacement de la copie locale d'une chronique."""
    return entry_path(station, CHRONICLES)


def collected_at(station: str, family: Family = CHRONICLES) -> str | None:
    """Date de collecte RÉELLE de la copie en cache (UTC ISO).

    Hub'Eau révise ses données : deux appels identiques à quelques
    semaines d'écart ne donnent pas les mêmes nombres. Un résultat doit
    donc dire quand la donnée a été LUE CHEZ HUB'EAU, et pas quand le
    calcul a tourné : avec une copie qui peut vivre un jour, les deux
    diffèrent d'autant. C'est ce que le service publie sous
    `data_fetched_at`.
    """
    p = entry_path(station, family)
    if not p.exists():
        return None
    return (dt.datetime.fromtimestamp(p.stat().st_mtime, dt.timezone.utc)
            .replace(microsecond=0).isoformat())


def is_fresh(station: str, max_age: float | None = None,
             family: Family = CHRONICLES) -> bool:
    """Cette copie est-elle assez fraîche POUR CE QUI EST DEMANDÉ ?

    `max_age` est un nombre de JOURS, celui que la requête accepte ;
    `None` prend le défaut de la configuration. `0` est une valeur
    légitime et veut dire « rien d'autre que du frais », donc il ne doit
    jamais être confondu avec l'absence.

    Lecture d'une date de fichier, aucun réseau : la question doit rester
    assez peu coûteuse pour qu'on la pose avant CHAQUE demande, afin de
    décider si elle tient dans une réponse immédiate.

    C'est LA question de fraîcheur du service, écrite une fois. Elle
    était posée à deux endroits avec deux critères, et les deux pouvaient
    se contredire : le routage comparait l'âge à la durée de vie du
    service pendant que le calcul le comparait à ce que la requête
    acceptait. Une demande annoncée immédiate partait alors pour une
    minute de téléchargements, sans rien renvoyer ni montrer
    d'avancement.
    """
    jours = MAX_AGE_DAYS if max_age is None else max_age
    p = entry_path(station, family)
    return p.exists() and time.time() - p.stat().st_mtime < jours * 86400


# ── Le registre des lectures ─────────────────────────────────────────────────

def _connexion() -> sqlite3.Connection:
    """La connexion au registre, ouverte une fois puis réutilisée.

    Elle est mémorisée AVEC son chemin : `CARD_API_DATA` peut changer
    entre deux appels, ce que fait chaque test, et une connexion gardée
    sans son chemin écrirait dans la base précédente.

    `synchronous=NORMAL` avec WAL : un arrêt brutal de la machine peut
    perdre les dernières lectures notées, jamais la base. C'est le bon
    compromis pour une comptabilité dont la perte coûte un
    téléchargement, et il évite un fsync par ligne.

    À appeler sous `_verrou`.
    """
    global _con, _con_chemin
    chemin = data_dir() / "cache.db"
    if _con is None or _con_chemin != chemin:
        if _con is not None:
            _con.close()
        _con = sqlite3.connect(chemin, check_same_thread=False, timeout=5.0)
        _con.execute("PRAGMA journal_mode=WAL")
        _con.execute("PRAGMA synchronous=NORMAL")
        _con.execute(_SCHEMA)
        _con.commit()
        _con_chemin = chemin
    return _con


def _marque_cle(cle: str) -> None:
    """Note qu'une entrée du registre vient d'être servie.

    L'échec est avalé, et la direction de l'erreur est la bonne : sans
    date, l'entrée passe pour n'avoir jamais été lue, donc sort du cache
    plus tôt. On repaie un calcul, on ne rend rien de faux.
    """
    try:
        with _verrou:
            con = _connexion()
            con.execute(
                "INSERT INTO lectures (cle, dernier_acces, n_acces) "
                "VALUES (?, ?, 1) "
                "ON CONFLICT(cle) DO UPDATE SET "
                "  dernier_acces = excluded.dernier_acces, "
                "  n_acces = n_acces + 1",
                (cle, time.time()))
            con.commit()
    except sqlite3.Error:
        pass


def _ligne_cle(cle: str) -> tuple[float, int] | None:
    with _verrou:
        cur = _connexion().execute(
            "SELECT dernier_acces, n_acces FROM lectures WHERE cle = ?",
            (cle,))
        return cur.fetchone()


def _oublie_cle(cle: str) -> None:
    try:
        with _verrou:
            con = _connexion()
            con.execute("DELETE FROM lectures WHERE cle = ?", (cle,))
            con.commit()
    except sqlite3.Error:
        pass


def mark_read(station: str, family: Family = CHRONICLES) -> None:
    """Note que quelqu'un vient de DEMANDER cette copie.

    À appeler sur le chemin d'une demande, jamais sur celui du
    rafraîchissement périodique : c'est toute la raison d'être de cette
    date. Le pool réécrit les copies, donc écrase leur date de collecte ;
    s'il marquait aussi les lectures, rien ne serait plus jamais évincé.

    L'échec est avalé, et la direction de l'erreur est la bonne : sans
    date, l'entrée passe pour n'avoir jamais été lue, donc sort du cache
    plus tôt. On repaie un téléchargement, on ne rend rien de faux.
    """
    _marque_cle(family.prefix + station)


def _ligne(station: str,
           family: Family = CHRONICLES) -> tuple[float, int] | None:
    return _ligne_sure(family.prefix + station)


def _ligne_sure(cle: str) -> tuple[float, int] | None:
    """Comme `_ligne_cle`, mais un registre muet se lit comme une absence.

    Pour de la consultation (une date, un décompte), c'est le bon
    comportement : personne ne doit tomber parce que le registre a un
    problème. L'éviction, elle, passe par `_ligne_cle` et s'abstient.
    """
    try:
        return _ligne_cle(cle)
    except sqlite3.Error:
        return None


def last_read(station: str, family: Family = CHRONICLES) -> str | None:
    """Date de dernière lecture (UTC ISO), ou None si jamais demandée."""
    ligne = _ligne(station, family)
    if ligne is None:
        return None
    return (dt.datetime.fromtimestamp(ligne[0], dt.timezone.utc)
            .replace(microsecond=0).isoformat())


def read_age(station: str, family: Family = CHRONICLES) -> float | None:
    """Secondes écoulées depuis la dernière demande, None si jamais.

    C'est la question de l'éviction, qui efface ce que personne ne lit
    plus. `None` s'y lit comme « jamais lue », donc comme la première à
    partir.
    """
    ligne = _ligne(station, family)
    return None if ligne is None else time.time() - ligne[0]


def read_count(station: str, family: Family = CHRONICLES) -> int:
    """Nombre de fois que la copie a été demandée.

    Ce que le journal d'usage ne peut pas dire : il enregistre le NOMBRE
    de stations d'une requête, pas leurs codes.
    """
    ligne = _ligne(station, family)
    return 0 if ligne is None else ligne[1]


def forget(station: str, family: Family = CHRONICLES) -> None:
    """Oublie une entrée du registre, une fois sa copie évincée.

    Sans cela le registre garderait la trace d'entrées qui n'existent
    plus, et son décompte cesserait de décrire le cache.
    """
    _oublie_cle(family.prefix + station)


# ── Le second étage : les séries déjà agrégées ───────────────────────────────

def series_dir() -> Path:
    """Dossier des séries annuelles déjà calculées."""
    d = data_dir() / "series"
    d.mkdir(parents=True, exist_ok=True)
    return d


def series_path(cle: str) -> Path:
    """Emplacement d'une série, nommée par sa clé.

    La clé étant une empreinte de tout ce qui a pu influencer la valeur,
    un changement d'ingrédient donne un autre nom de fichier : l'ancienne
    entrée n'est plus demandée, donc plus lue. L'invalidation ne demande
    aucun code, c'est l'éviction qui ramasse (`read_age`).
    """
    return series_dir() / f"{cle}.parquet"


def load_series(cle: str) -> pd.DataFrame | None:
    """La série déjà calculée pour cette clé, ou None si elle manque.

    Une lecture est NOTÉE au registre, comme pour une chronique : c'est ce
    que l'éviction attend. Un fichier illisible (écriture interrompue par
    un arrêt brutal, disque abîmé) est traité comme absent et EFFACÉ,
    sans quoi il serait relu éternellement : la série se recalcule, ce qui
    coûte du temps et non de la justesse.
    """
    try:
        p = series_path(cle)
        if not p.exists():
            return None
        df = pd.read_parquet(p)
    except Exception:
        # Fichier tronqué, illisible, ou dossier inaccessible : comme s'il
        # n'était pas là. On efface ce qu'on peut effacer, sans quoi un
        # fichier abîmé serait relu éternellement.
        try:
            series_path(cle).unlink(missing_ok=True)
        except OSError:
            pass
        _oublie_cle(_SERIE + cle)
        return None
    _marque_cle(_SERIE + cle)
    return df


def store_series(cle: str, df: pd.DataFrame) -> None:
    """Garde une série calculée, de façon atomique.

    L'écriture note aussi une lecture : la série vient d'être calculée
    POUR quelqu'un, et sans cette note elle passerait pour n'avoir jamais
    été demandée, donc sortirait du cache avant d'avoir servi. Rien ne
    réécrit une série dans le dos d'une demande, contrairement aux
    chroniques que le pool rafraîchit, donc il n'y a pas ici de second
    chemin à distinguer.

    L'index n'est pas conservé : une série s'identifie par sa clé et se
    lit par ses colonnes, un index de tranche n'aurait aucun sens au
    retour.
    """
    tmp = None
    try:
        cible = series_path(cle)
        tmp = _temporaire(cible)
        df.reset_index(drop=True).to_parquet(tmp, index=False)
        os.replace(tmp, cible)
        _marque_cle(_SERIE + cle)
    except Exception:
        # Disque plein, lecture seule, droits changés : on renonce à garder
        # cette entrée et la demande est servie quand même. Le cache est
        # une accélération, pas une dépendance.
        pass
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


# ── Les chroniques elles-mêmes ───────────────────────────────────────────────

# Ce qu'une copie de chronique doit contenir pour être utilisable. La
# colonne de station porte le nom de Hub'Eau, et elle s'est déjà appelée
# autrement : `id` jusqu'au 2026-07-28.
_COLONNES = ("code_station", "date", "Q")


def load_chronicle(station: str) -> pd.DataFrame | None:
    """Relit une chronique en cache, types compris, ou None.

    `None` veut dire « comme si elle n'était pas là » : fichier tronqué par
    un arrêt brutal, ou écrit dans une forme que le service ne comprend
    plus. Le cas n'est pas théorique, une copie d'avant le renommage
    `id` → `code_station` du 2026-07-28 existe encore sur des disques ; et
    servie telle quelle, elle ne produit pas une erreur claire mais un 422
    sur des « dates dupliquées », le moteur ne reconnaissant aucune colonne
    identifiante et prenant deux cents stations pour une seule série.

    Tant que les copies vivaient un jour, le cas s'effaçait de lui-même.
    L'âge accepté étant passé au mois, il peut durer : la copie est donc
    effacée et retéléchargée. On perd un téléchargement, jamais la
    justesse.
    """
    p = chronicle_path(station)
    try:
        df = pd.read_parquet(p)
    except Exception:
        p.unlink(missing_ok=True)
        return None
    if not set(_COLONNES).issubset(df.columns):
        p.unlink(missing_ok=True)
        return None
    return df


# La clé de l'empreinte dans le pied d'une copie de chronique.
_EMPREINTE = b"card_api.fingerprint"


def chronicle_fingerprint(station: str) -> str | None:
    """L'empreinte écrite dans le pied de la copie, SANS lire ses données.

    Mesuré le 2026-12-03 : 0,07 ms, contre 3 ms pour relire la chronique
    et 3 ms pour la signer. `None` quand la copie manque, est illisible,
    ou a été écrite sans empreinte. Ne juge ni la fraîcheur (`is_fresh`)
    ni la version de l'algorithme (`hubeau.stored_fingerprint`).
    """
    try:
        pied = pq.read_schema(chronicle_path(station)).metadata or {}
    except Exception:
        return None
    valeur = pied.get(_EMPREINTE)
    return valeur.decode() if valeur else None


def _temporaire(cible: Path) -> Path:
    """Le fichier temporaire d'une écriture atomique, dans le MÊME dossier
    que sa cible : un renommage ne traverse pas deux systèmes de fichiers.

    Le nom porte le processus ET le fil. Avec le seul processus, deux fils
    qui écrivent la même clé en même temps ouvraient le même temporaire,
    donc le tronquaient l'un pour l'autre, et la cible pouvait recevoir un
    fichier illisible. Le sémaphore de calcul en laisse passer deux à la
    fois, ce cas n'est donc pas théorique. Aucune réponse n'en serait
    fausse, la relecture d'un fichier abîmé valant une absence, mais on
    aurait payé un calcul pour rien et laissé une saleté sur le disque.
    """
    return cible.with_name(
        f".{cible.name}.{os.getpid()}-{threading.get_ident()}.tmp")


def cached_stations(family: Family = CHRONICLES) -> list[str]:
    """Les stations dont une copie locale existe dans la famille, triées.

    C'est l'ensemble de travail du service, et il se définit de lui-même :
    ce qui est là est ce que des gens ont demandé. Aucune liste de stations
    appartenant à un client n'a donc à exister ici.
    """
    # Les copies d'un format périmé comptent : la station EST dans
    # l'ensemble de travail, et le rafraîchissement la réécrira au format
    # courant, ce qui la soigne. D'où un balayage de TOUT le dossier plutôt
    # que d'un motif : un motif ne connaîtrait qu'un format à la fois, et
    # c'est exactement la copie d'un autre format qu'il faut voir ici.
    return sorted({_station_du_fichier(p)
                   for p in family_dir(family).iterdir()
                   if not p.name.startswith(".")})


def _station_du_fichier(chemin: Path) -> str:
    """La station d'un fichier de famille, quel que soit son format.

    Un code de station est alphanumérique, sans point : ce qui précède le
    premier point est donc la station, hier comme demain.
    """
    return chemin.name.split(".")[0]


def store_chronicle(station: str, df: pd.DataFrame,
                    empreinte: str | None = None) -> None:
    """Écrit une chronique en cache, de façon atomique.

    Le temporaire est dans le MÊME dossier que sa cible, sans quoi le
    renommage ne serait plus atomique (deux systèmes de fichiers).

    `empreinte`, celle de `hubeau.fingerprint`, s'écrit dans le PIED du
    fichier Parquet, la zone de métadonnées qui se lit sans lire les
    données (`chronicle_fingerprint`). Elle part dans la même écriture
    que les données, si bien qu'elle ne peut pas diverger d'elles : un
    fichier qui change est un fichier réécrit, empreinte comprise. C'est
    ce qui la distingue d'un état dérivé gardé À CÔTÉ du fichier, que
    `dev/plans/2026-09-19_cache-followup.md` (B2b) refusait.
    """
    tmp = None
    try:
        cible = chronicle_path(station)
        tmp = _temporaire(cible)
        # Ce que fait `df.to_parquet(index=False)`, plus le pied.
        table = pa.Table.from_pandas(df, preserve_index=False)
        if empreinte is not None:
            table = table.replace_schema_metadata(
                {**(table.schema.metadata or {}),
                 _EMPREINTE: empreinte.encode()})
        pq.write_table(table, tmp)
        os.replace(tmp, cible)
    except Exception:
        # Même règle que pour les séries : ne pas pouvoir garder la copie
        # n'empêche pas de servir la chronique qu'on a déjà en mémoire.
        # Elle sera simplement retéléchargée la prochaine fois.
        pass
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


# ── Les fiches du référentiel ────────────────────────────────────────────────

def load_referential(station: str, fields) -> dict | None:
    """La fiche gardée d'une station, quel que soit son âge, ou None.

    L'âge ne se juge pas ici : `is_fresh` répond, et l'appelant peut
    vouloir une copie trop vieille faute de mieux, quand Hub'Eau ne répond
    pas. `fields` est la liste des champs que le service relaie
    aujourd'hui : une fiche qui n'a pas exactement ceux-là a été écrite
    sous une autre liste, et vaut une absence, comme une chronique dont
    les colonnes ont changé. Un fichier illisible vaut une absence et part.
    """
    p = entry_path(station, REFERENTIAL)
    try:
        if not p.exists():
            return None
        fiche = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass
        return None
    if not isinstance(fiche, dict) or set(fiche) != set(fields):
        return None
    return fiche


def store_referential(station: str, fiche: dict) -> None:
    """Garde la fiche d'une station, de façon atomique.

    Ne note AUCUNE lecture : le pool passe par ici pour renouveler, et
    c'est la demande qui marque ce qu'elle sert (`mark_read`). Ne pas
    pouvoir écrire n'empêche pas de servir la fiche qu'on a en mémoire.
    """
    tmp = None
    try:
        cible = entry_path(station, REFERENTIAL)
        tmp = _temporaire(cible)
        tmp.write_text(json.dumps(fiche, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, cible)
    except Exception:
        pass
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


# ── L'éviction ───────────────────────────────────────────────────────────────

def evict(jours: float) -> dict:
    """Efface ce que personne n'a LU depuis `jours`, dans les deux étages.

    **Une seule règle les ramasse toutes**, orphelines comprises. Quand une
    clé change (une fiche corrigée, une image reconstruite), l'ancienne
    entrée cesse d'être demandée, donc cesse d'être lue, donc tombe ici. Il
    n'y a aucune liste à tenir de ce qu'un changement a périmé, et donc
    aucun code qui puisse se tromper en la tenant.

    L'invalidation et l'éviction sont bien deux choses : la première est
    gratuite et automatique, la seconde est une question de place.

    Sans date de lecture, on se rabat sur la date du FICHIER : une entrée
    tout juste écrite dont le marquage a échoué ne doit pas partir dans la
    seconde qui suit. La direction de l'erreur reste la bonne, on garde un
    peu trop plutôt que d'effacer ce qui sert.
    """
    try:
        _ligne_cle("sonde")
    except sqlite3.Error as e:
        # Sans registre, l'éviction n'a plus d'information sur les lectures
        # et se rabattrait sur les dates de fichier, c'est-à-dire
        # effacerait ce qui sert. Elle s'abstient et le dit.
        raise RegistreIndisponible(str(e)) from e

    seuil = jours * 86400
    bilan = {**{f.name: 0 for f in FAMILIES}, "series": 0, "place": 0}
    for fichier, nom, cle, perime in _fichiers():
        if perime:
            # Format périmé : cette copie ne peut plus être servie, donc la
            # garder ne fait que prendre de la place. Elle part sans
            # attendre le délai de lecture.
            fichier.unlink(missing_ok=True)
            bilan[nom] += 1
            continue
        ligne = _ligne_cle(cle)
        quand = ligne[0] if ligne else fichier.stat().st_mtime
        if time.time() - quand > seuil:
            fichier.unlink(missing_ok=True)
            _oublie_cle(cle)
            bilan[nom] += 1

    _par_la_place(bilan)
    return bilan


def _fichiers():
    """Chaque fichier du cache, familles et séries : (fichier, nom dans le
    bilan, clé de registre, format périmé).

    Un seul parcours pour l'éviction par le temps et par la place, qui en
    avaient chacune un, à tenir d'accord à chaque famille ajoutée. Une
    copie de famille d'un format que le service ne sert plus est signalée
    périmée : tout le dossier est parcouru, et non un motif, parce que
    c'est justement la copie d'un autre format qu'il faut voir.
    """
    for famille in FAMILIES:
        for fichier in sorted(family_dir(famille).iterdir()):
            if fichier.name.startswith("."):       # un temporaire en cours
                continue
            station = _station_du_fichier(fichier)
            yield (fichier, famille.name, famille.prefix + station,
                   fichier != entry_path(station, famille))
    for fichier in sorted(series_dir().glob("*.parquet")):
        if fichier.name.startswith("."):
            continue
        yield (fichier, "series",
               _SERIE + fichier.name.removesuffix(".parquet"), False)


def _entrees() -> list[tuple[float, int, pathlib.Path, str, str]]:
    """Tout ce que le cache contient : (dernière lecture, taille, fichier,
    clé de registre, nom dans le bilan), familles et séries.

    La date est celle de la lecture quand le registre la connaît, sinon
    celle du fichier : même repli que l'éviction par le temps, et pour la
    même raison, on ne jette pas ce dont on ne sait rien.
    """
    out = []
    for fichier, nom, cle, _ in _fichiers():
        ligne = _ligne_cle(cle)
        try:
            taille = fichier.stat().st_size
        except OSError:
            continue
        quand = ligne[0] if ligne else fichier.stat().st_mtime
        out.append((quand, taille, fichier, cle, nom))
    return out


def _par_la_place(bilan: dict) -> None:
    """Sous le plafond de place, en effaçant les MOINS RÉCEMMENT LUES.

    Même information que l'éviction par le temps, dans le même registre :
    une seule question posée deux fois, avec deux réponses différentes
    (« plus personne ne veut de ça » et « je n'ai plus la place »).

    Ce que ça coûte quand on se trompe : un téléchargement pour une
    chronique, un calcul pour une série. Jamais une réponse fausse.
    """
    plafond = MAX_GO * 1e9
    entrees = _entrees()
    total = sum(taille for _, taille, _, _, _ in entrees)
    if total <= plafond:
        return
    for quand, taille, fichier, cle, nom in sorted(entrees):
        if total <= plafond:
            break
        fichier.unlink(missing_ok=True)
        _oublie_cle(cle)
        total -= taille
        bilan["place"] += taille
        bilan[nom] += 1
