# Copyright 2026      Louis Héraut <louis.heraut@inrae.fr>*1
#
# *1 INRAE, UR RiverLy, Villeurbanne, France
#
# This file is part of the card-api service.
#
# card-api is free software: you can redistribute it and/or modify it
# under the terms of the license in the LICENSE file of this repository.

"""La chaîne de calcul, écrite UNE fois, et l'identité qu'elle publie.

Ce module existe à cause d'un bug. La chaîne extract/trend était écrite
deux fois : dans `main.py` pour les réponses immédiates, dans `jobs.py`
pour la file de calcul, cette seconde copie n'ayant d'autre raison d'être
que l'affichage de la progression. Une correction faite d'un côté
n'atteignait pas l'autre, et rien ne le signalait. Le 2026-07-29, les
stations sans série ont cessé d'être fatales en synchrone et sont restées
fatales en job, ce que l'utilisateur a découvert avant nous. En mesurant,
trois autres divergences sont apparues, dont une fenêtre temporelle
différente selon la porte employée : plus grave que la panne, puisqu'un
résultat faux ne se voit pas.

Le module ne connaît donc RIEN de HTTP. Il lève des exceptions neutres
que `main.py` traduit en codes, et que `jobs.py` enregistre telles
quelles. C'est ce qui permet aux deux portes d'appeler le même code.

Deux fonctions portent tout :

- `normalise` applique les défauts et les validations AVANT que la
  demande ne bifurque vers l'une ou l'autre porte. C'est là que se règle
  la classe de bug « selon par où l'on entre, la réponse diffère ».
- `compute` fait le calcul et assemble le résultat commun. Ce que `jobs`
  ajoute par-dessus (bloc de provenance, empreintes par station) est ce
  qui distingue légitimement un artefact gelé d'une réponse immédiate.

Le garde-fou est dans les tests : `test_les_deux_portes_rendent_le_meme_
contrat` compare les enveloppes, pas seulement les données. Il aurait
attrapé les quatre divergences.
"""

import datetime as dt
import hashlib
import json
import os
import re

import pandas as pd

import card
from importlib.metadata import version as _pkg_version

from . import cache, hubeau, sources, usage
from .serialize import serialize

# La provenance de card ET du moteur vient de card, qui répond de
# lui-même depuis sa 0.4.0. Le service ne déclare pas card en dépendance
# (l'image l'installe depuis GitHub à une ref choisie), donc rien ne
# vérifie la version à l'installation : autant que l'exigence soit dite
# ici, en une phrase, plutôt que sous la forme d'un AttributeError.
try:
    _card_provenance = card.provenance
except AttributeError as e:                             # card < 0.4.0
    raise RuntimeError(
        "card-api exige card >= 0.4.0, qui publie la provenance logicielle "
        f"(card.provenance). Version installée : {card.__version__}. "
        "Reconstruire l'image avec un CARD_REF plus récent."
    ) from e

# La phrase de Hub'Eau, gardée sous ce nom : la source par défaut.
SOURCE = sources.HUBEAU.title

_SAMPLING_RE = re.compile(r"^(preferred|\d{2}-\d{2})$")

# Le LTP départage les ex-æquo au hasard (choix documenté dans le tools.R
# d'origine). Sans graine, deux appels identiques rendent des p-values
# différentes : le service en fixe donc une, en dur. Elle n'est pas
# réglable par déploiement, ce qui ne servirait personne ; si un jour on
# veut tester la sensibilité d'un verdict au tirage, c'est un paramètre
# de REQUÊTE qu'il faudra, pas une variable d'environnement.
LTP_SEED = 0

# Début de la fenêtre d'analyse quand la demande n'en donne pas. Ce n'est
# PAS « toute la chronique » : 1968 est la borne d'analyse du projet,
# celle des validations MAKAHO, et le point à partir duquel le réseau
# hydrométrique français est assez fourni pour que des stations se
# comparent entre elles. Laisser courir jusqu'aux plus anciennes séries
# donnerait, sans que personne ne l'ait demandé, des périodes de
# longueurs très différentes d'une station à l'autre.
#
# Conséquence assumée : les mesures antérieures à 1968 ne sont pas
# reprises par défaut. Elles restent accessibles en donnant `start`
# explicitement, et la période effective est publiée dans chaque réponse
# (bloc `period`) : le résultat dit toujours sur quoi il porte.
#
# Pas de borne de fin symétrique : on veut suivre la chronique jusqu'à
# son dernier jour disponible, donc ne pas en poser.
START_DEFAUT = "1968-01-01"

# Plafond de stations d'un export de chronique. BAS, et pour une raison
# qui n'est pas celle des autres plafonds : une chronique pèse des dizaines
# de milliers de lignes, donc ce n'est pas un calcul à sérialiser mais un
# gros transfert à borner.
CHRONICLE_STATIONS = int(os.environ.get("CARD_API_CHRONICLE_STATIONS", 5))

MK_DEFAUT = "AR1"
LEVEL_DEFAUT = 0.1
ORIENT_DEFAUT = "records"

# Second étage de cache : les séries déjà agrégées. Coupable sans
# reconstruire l'image, parce que le test le plus important du chantier en
# a besoin (cache actif et cache éteint doivent rendre le même résultat)
# et qu'un exploitant doit pouvoir le fermer si le disque déborde.
SERIES_CACHE = os.environ.get(
    "CARD_API_SERIES_CACHE", "1").lower() not in ("0", "false", "no", "off")


# ── Identité du calcul ─────────────────────────────────────────────────

# Commits résolus à la construction de l'image (scripts/resolve_refs.py).
# C'est la SEULE chose que card ne peut pas observer lui-même : l'image
# installe des ARCHIVES (`.../archive/main.tar.gz`), qui ne portent aucune
# trace de leur commit, là où une installation `git+…` l'enregistre (PEP
# 610). Celui qui a construit l'image est donc le seul à le savoir, et il
# le dit à card par `CARD_COMMIT` / `STASE_COMMIT`, que la résolution de
# card lit en premier. Une seule règle de résolution existe donc, la
# sienne, et le service n'apporte que ce que lui seul sait.
def _build_refs() -> dict:
    path = os.environ.get("CARD_API_BUILD_REFS", "/app/build_refs.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


_REFS = _build_refs()

for _cle, _nom in (("CARD", "card"), ("STASE", "stase")):
    _commit = _REFS.get(_nom, {}).get("commit")
    if _commit and not os.environ.get(f"{_cle}_COMMIT"):
        os.environ[f"{_cle}_COMMIT"] = _commit

# card répond de lui-même et du moteur depuis card 0.4.0 : versions ET
# commits, quel que soit le mode d'installation (docstring de
# `card/provenance.py`). Le service ne le refait donc pas, il consomme.
# Deux méthodes divergentes pour le même fait finiraient par se
# contredire, et c'était déjà à moitié le cas : le numéro lu ici venait
# des métadonnées d'installation, qui périment en installation éditable.
_CARD = _card_provenance()

CARD_VERSION = _CARD.get("card_version") or "dev"
STASE_VERSION = _CARD.get("stase_version") or "dev"
CARD_COMMIT = _CARD.get("card_commit")
STASE_COMMIT = _CARD.get("stase_commit")

try:
    API_VERSION = _pkg_version("card-api")
except Exception:                                    # exécution hors install
    API_VERSION = "dev"

# Le commit du service lui-même. Le numéro ne change qu'avec le contrat :
# entre deux versions, seul le commit dit quel code a répondu. Donné par
# celui qui construit l'image (`make refs`, `scripts/resolve_refs.py`),
# et absent quand le dossier de construction n'était pas ce commit.
API_COMMIT = _REFS.get("api", {}).get("commit")

# Identité de la CONSTRUCTION de l'image, ingrédient de la clé du second
# étage de cache. Deux choses changent un résultat sans changer un
# commit : la bascule `CARD_ROLL_COMPAT`, documentée dans le
# `dev/r-origin.md` de card, qui modifie la moyenne mobile donc VCN10 et tout ce qui en
# découle ; et une reconstruction qui tire un numpy ou un pandas plus
# récent. L'instant de construction les couvre toutes les deux d'un coup,
# sans rien avoir à énumérer, et il s'écrit sans réseau donc ne peut pas
# manquer dans une image.
#
# ABSENT, le second étage est DÉSACTIVÉ, jamais dégradé : une clé amputée
# d'un ingrédient ferait collisionner deux états différents du code, ce
# qui rendrait des résultats faux sans que personne ne le voie. C'est le
# cas en développement, où il n'y a pas d'image du tout.
_BUILT_AT = _REFS.get("built_at")
BUILD_ID = (None if not _BUILT_AT
            else f"{_BUILT_AT}|{CARD_COMMIT}|{STASE_COMMIT}")

# SWHID des fiches employées, mémorisé : le corpus ne bouge pas pendant
# la vie du processus, l'image installant une révision de card et une
# seule.
_swhids: dict[str, str] = {}


def swhid_de_fiche(fiche: str) -> str:
    """Le SWHID du FICHIER de fiche, qui identifie sa définition exacte.

    Une version de fiche se bosse à la main, un SWHID non : c'est le hash
    du contenu du YAML, donc deux définitions différentes ne peuvent pas
    le partager. Il voyage déjà dans les métadonnées, colonne `swhid`, et
    s'obtient sans données.
    """
    if fiche not in _swhids:
        meta = card.extract(None, cards=[fiche], metadata_only=True,
                            verbose=False)["meta"]
        _swhids[fiche] = str(meta["swhid"].iloc[0])
    return _swhids[fiche]


def cle_serie(station: str, empreinte: str, fiche: str,
              start, end, sampling, build: str) -> str:
    """La clé d'une série dans le second étage de cache.

    **La règle qui commande tout** : une clé trop complète ne coûte que
    des recalculs, une clé incomplète rend des résultats faux, en
    silence, et personne ne le voit. On énumère donc tout ce qui peut
    influencer une valeur, et dans le doute on ajoute. Tout paramètre
    ajouté un jour à l'extraction entre dans la clé le même jour.

    Les ingrédients, et pourquoi chacun :

    - `station`, parce que l'extraction est indépendante d'une station à
      l'autre, ce qui est mesuré et ce qui rend une entrée par station
      légitime ;
    - `empreinte`, la révision Hub'Eau de CETTE chronique : Hub'Eau
      révise n'importe quel point de l'historique, pas seulement la queue
      récente ;
    - `fiche` et son `swhid`, la définition exacte du calcul ;
    - `start` et `end` **tels que demandés**, parce que 21 fiches
      `output: series` sur 99 ont une valeur qui dépend de la fenêtre
      entière (les seuils d'étiage, pris sur toute la période). Tels que
      DEMANDÉS et non tels qu'appliqués : une fin absente devient la
      dernière date du LOT, si bien qu'une clé prise sur la valeur
      effective dépendrait des autres stations de la demande. Une fin
      absente est donc gardée absente, et la fin réelle est celle de la
      chronique, déjà identifiée par son empreinte ;
    - `sampling` tel que demandé, **jamais normalisé** : absent,
      `preferred` et `MM-JJ` sont trois choses différentes pour une fiche
      à fenêtre adaptative. Mesuré, `dtLF` rend 42 lignes sans paramètre
      et 41 avec `preferred` ;
    - `build`, l'identité de construction de l'image (cf. `BUILD_ID`) ;
    - **la bascule `CARD_ROLL_COMPAT`, lue à chaque appel**, parce qu'elle
      est le seul réglage documenté qui change un résultat sans changer
      l'image : card la lit au moment du calcul (`functions/aggregation.py`)
      et elle modifie la moyenne mobile, donc VCN10 et tout ce qui en
      découle. L'identité de construction ne la couvre pas, une image
      pouvant être redémarrée avec une autre valeur. Trouvée à l'audit du
      2026-09-19, et c'est exactement le cas que la règle de la clé
      vise : sans elle, deux valeurs différentes se partageraient une
      entrée, en silence.

    Ce qui reste DEHORS, et c'est tout l'intérêt : `level`, `mk`,
    `series`, `orient`, `stations_meta`. Ils ne touchent que le test ou
    la mise en forme, si bien que déplacer le curseur de signification
    devient gratuit alors qu'il relançait toute l'agrégation.

    Le nom porte la fiche et la station en clair devant l'empreinte : ce
    ne sont pas des secrets, et `ls data/series` devient lisible au lieu
    d'être un mur de hachages. L'empreinte, elle, couvre TOUT, y compris
    ces deux-là.
    """
    brut = "\n".join([
        f"station={station}",
        f"empreinte={empreinte}",
        f"fiche={fiche}",
        f"swhid={swhid_de_fiche(fiche)}",
        f"start={start}",
        f"end={end}",
        f"sampling={sampling}",
        f"build={build}",
        f"roll={os.environ.get('CARD_ROLL_COMPAT') or ''}",
    ])
    return f"{fiche}-{station}-{hashlib.sha256(brut.encode()).hexdigest()}"


def versions():
    """Identité du calcul, telle qu'elle part chez l'utilisateur.

    Le numéro dit la version publiée, le commit dit l'état exact. Les
    versions des FICHES employées voyagent à part, dans les métadonnées :
    une par variable, puisque deux fiches d'une même réponse peuvent
    avoir des versions différentes.
    """
    v = {"card_version": CARD_VERSION, "stase_version": STASE_VERSION,
         "api_version": API_VERSION}
    # Pour un dépôt git, l'identifiant Software Heritage d'une révision
    # est swh:1:rev: suivi du hash du commit : citable tel quel, sans
    # appel d'API, dès lors que le dépôt a été archivé une fois.
    if CARD_COMMIT:
        v["card_commit"] = CARD_COMMIT
        v["card_swhid"] = f"swh:1:rev:{CARD_COMMIT}"
    if STASE_COMMIT:
        v["stase_commit"] = STASE_COMMIT
        v["stase_swhid"] = f"swh:1:rev:{STASE_COMMIT}"
    if API_COMMIT:
        v["api_commit"] = API_COMMIT
        v["api_swhid"] = f"swh:1:rev:{API_COMMIT}"
    return v


def rights(source=None):
    """Droits sur un résultat : il combine des données (celles de la
    source, Hub'Eau par défaut) et des définitions GPL (fiches CARD). Les
    énoncer, c'est le rendre réutilisable sans zone grise (FAIR, le R de
    Reusable). La licence des données est celle que la source déclare :
    elle n'est plus la même partout (FYRE Hydro est sous CC BY-SA 4.0)."""
    return {
        "data": dict((source or sources.HUBEAU).data_rights),
        "definitions": {
            "source": "fiches CARD",
            "license": "GPL-3.0-or-later",
            "url": "https://github.com/lou-heraut/card",
        },
        "cite": "https://github.com/lou-heraut/card/blob/main/CITATION.cff",
    }


def fetched_at(stations, family=cache.CHRONICLES):
    """Date de lecture des copies employées, la plus ancienne.

    Hub'Eau révise ses données : sans cette date, deux résultats
    identiques en apparence ne sont pas comparables. On prend la plus
    ancienne des chroniques du lot, qui borne l'âge de l'ensemble.

    À défaut d'information (chronique jamais mise en cache), on rend
    l'instant courant : la donnée a forcément été lue au plus tard
    maintenant, c'est une borne vraie, simplement moins précise.
    """
    dates = [d for d in (cache.collected_at(s, family) for s in stations)
             if d]
    if dates:
        return min(dates)
    return (dt.datetime.now(dt.timezone.utc)
            .replace(microsecond=0).isoformat())


def stations_meta(stations, max_age=None) -> dict:
    """Le référentiel des stations demandées, à joindre à la réponse.

    Les trois champs, présents ensemble dès que `stations_meta` est
    demandé : `stations_meta`, une fiche par station connue, dans l'ordre
    de la demande ; `stations_meta_fetched_at`, la lecture chez Hub'Eau de
    la plus ancienne fiche servie ; `stations_meta_missing`, les stations
    sans fiche et pourquoi, vide quand tout va bien.

    Le référentiel ACCOMPAGNE le calcul, il ne le conditionne pas
    (dev/decisions.md) : il ne change aucun chiffre du résultat, si bien
    qu'une panne de Hub'Eau ne doit jamais coûter la réponse. Une fiche
    assez fraîche se lit sur le disque ; sinon elle est relue chez
    Hub'Eau ; et si Hub'Eau ne répond pas, la dernière copie est servie
    quel que soit son âge, sa date le disant. C'est le contraire de la
    règle des chroniques, qui ne servent jamais plus vieux que ce que le
    client accepte, et il ne faut pas l'y étendre : une chronique trop
    vieille changerait les chiffres.

    Écrite une fois pour les deux portes : la réponse immédiate et la file
    appelaient chacune le référentiel de leur côté.
    """
    demandees = list(dict.fromkeys(stations))
    champs = hubeau.REFERENTIAL_FIELDS
    fiches, a_lire = {}, []
    for s in demandees:
        fiche = (cache.load_referential(s, champs)
                 if cache.is_fresh(s, max_age, cache.REFERENTIAL) else None)
        if fiche is None:
            a_lire.append(s)
        else:
            fiches[s] = fiche

    panne = False
    if a_lire:
        try:
            lues = hubeau.fetch_referential(a_lire)
        except Exception as exc:
            # TOUTE erreur, pas seulement une panne réseau : une réponse de
            # Hub'Eau mal formée ne doit pas davantage coûter le calcul. Le
            # journal la garde, sans quoi elle passerait inaperçue.
            panne = True
            lues = {}
            usage.log_event("referential_unavailable", stations=len(a_lire),
                            error=f"{type(exc).__name__}: {exc}")
            for s in a_lire:
                fiche = cache.load_referential(s, champs)
                if fiche is not None:
                    fiches[s] = fiche
        for s, fiche in lues.items():
            cache.store_referential(s, fiche)
            fiches[s] = fiche

    servies = [s for s in demandees if s in fiches]
    for s in servies:
        cache.mark_read(s, cache.REFERENTIAL)
    return {
        "stations_meta": [fiches[s] for s in servies],
        "stations_meta_fetched_at": (fetched_at(servies, cache.REFERENTIAL)
                                     if servies else None),
        # `unknown` : Hub'Eau a répondu et ne connaît pas le code.
        # `unavailable` : Hub'Eau n'a pas répondu, et aucune copie n'existe.
        # L'absence ne se garde pas : un cache d'absence deviendrait faux le
        # jour où Hub'Eau publierait la station.
        "stations_meta_missing": [
            {"code_station": s,
             "reason": "unavailable" if panne else "unknown"}
            for s in demandees if s not in fiches],
    }


# ── Paramètres : normalisés une fois, pour les deux portes ─────────────

class ParametresInvalides(ValueError):
    """Demande refusable sans rien télécharger. `main.py` en fait un 422."""


def normalise(params: dict) -> dict:
    """Les défauts et les validations, AVANT la bifurcation sync/job.

    C'est ici que se règle la classe de bug « selon la porte employée, la
    réponse diffère ». `START_DEFAUT` était appliqué dans les endpoints
    synchrones seulement : un `POST /v1/jobs` sans `start` calculait donc
    sur toute la chronique là où `GET /v1/extract` partait de 1968, sans
    que rien ne le dise. Le paramètre résolu ICI part ensuite partout, y
    compris dans les paramètres GELÉS d'un job, si bien qu'une demande et
    le job qu'elle engendre portent la même fenêtre.
    """
    p = dict(params)
    try:
        src = sources.get(p.get("source"))
    except sources.SourceInconnue as e:
        raise ParametresInvalides(e.args[0]) from None
    p["source"] = src.name
    if src.members:
        raise ParametresInvalides(
            f"la source {src.name} est un ensemble ({len(src.members)} "
            "membres) : pas encore servie, stase ne réunit pas encore "
            "plusieurs colonnes d'identifiant à l'extraction")
    if p.get("stations_meta") and not src.live:
        raise ParametresInvalides(
            f"stations_meta décrit les stations Hub'Eau : pas encore "
            f"disponible pour la source {src.name}")
    p["start"] = p.get("start") or START_DEFAUT
    p.setdefault("end", None)
    p.setdefault("sampling", None)
    # L'âge accepté d'une copie : la requête décide, la configuration donne
    # le défaut. Résolu ICI, donc le routage et le calcul lisent la même
    # valeur et ne peuvent plus se contredire, et un job gèle celle de la
    # demande qui l'a créé. `0` est légitime, « rien que du frais », donc
    # on teste l'absence et non la fausseté.
    if p.get("max_age") is None:
        p["max_age"] = cache.MAX_AGE_DAYS
    else:
        p["max_age"] = float(p["max_age"])
        if p["max_age"] < 0:
            raise ParametresInvalides(
                f"max_age invalide : {p['max_age']}. C'est un nombre de "
                "jours, donc positif ou nul ; 0 exige une lecture neuve "
                "chez Hub'Eau")
    p["orient"] = p.get("orient") or ORIENT_DEFAUT
    if p.get("endpoint") == "trend":
        p["mk"] = p.get("mk") or MK_DEFAUT
        p["level"] = LEVEL_DEFAUT if p.get("level") is None else p["level"]
    sampling = p.get("sampling")
    if sampling is not None and not _SAMPLING_RE.match(sampling):
        raise ParametresInvalides(
            f"sampling invalide : {sampling!r}. Valeurs acceptées : "
            "'preferred' (fenêtre fixe déclarée par chaque fiche) "
            "ou 'MM-JJ' (ex. '09-01')")
    return p


# ── La chaîne, écrite une fois ─────────────────────────────────────────

def _omission(station: str, reason: str, detail) -> dict:
    """Une station écartée du calcul, dite en clair ET en code.

    `reason` se teste par un programme, `detail` se lit par un humain.
    Le nom de colonne est `code_station`, celui de Hub'Eau, pour que le
    bloc se joigne au référentiel sans traduction (règle du service).
    """
    return {"code_station": station, "reason": reason, "detail": str(detail)}


class RienACalculer(ValueError):
    """Toutes les stations écartées. `main.py` en fait un 404."""


def chroniques(stations, start, end, progress=None, max_age=None,
               sures=None, source=None):
    """Les chroniques utilisables, et le compte rendu de ce qui a sauté.

    Rend (data, empreintes, retenues, omises). `sures` vient de
    `_deja_servies` : ces stations sont retenues avec leur empreinte, sans
    que leur chronique soit relue, et `data` ne contient que les autres
    (None s'il n'y en a aucune). Les chroniques sont
    transmises ENTIÈRES : la période est un paramètre du moteur, pas un
    découpage du service (cf. `compute`). L'empreinte porte donc, elle
    aussi, sur la chronique entière : la période demandée figure déjà
    dans la provenance, et ce qu'on identifie ici c'est la source.

    Une station sans série exploitable est OMISE, pas fatale. Le contraire
    a longtemps été vrai et c'était trop raide : une seule station muette
    sur vingt annulait les dix-neuf autres, et le travail déjà fait était
    perdu. Or il n'existe aucun moyen de le savoir d'avance, le référentiel
    Hub'Eau ne portant pas l'information (ni `type_station` ni `en_service`
    ne disent si une série de débit existe : vérifié le 2026-07-29, une
    station en service peut n'avoir aucun QmnJ, une station fermée peut
    avoir vingt ans d'historique). Demander la série EST le seul test.

    La ligne de partage n'est donc pas la gravité mais la REPRODUCTIBILITÉ :
    ce qui est vrai de la station elle-même (elle ne publie pas de débit,
    son code est un site ambigu, il n'y a rien dans la période demandée)
    est un fait stable, qui se rapporte ; ce qui tient à l'instant de
    l'appel (Hub'Eau injoignable) remonte tel quel. Sauter le second
    fabriquerait des résultats silencieusement plus petits les jours de
    panne, ce qu'aucun lecteur ne remarquerait.
    """
    sures = sures or {}
    src = sources.get(source)
    frames, empreintes, retenues, omises = [], {}, [], []
    total = len(stations)
    for i, s in enumerate(stations):
        if progress:
            progress(i, total, f"chronique {s}")
        if s in sures:
            # Lue comme on la lirait, sans ses données : la lecture est
            # notée, l'empreinte vient du pied du fichier. La période n'a
            # pas à être vérifiée, la série gardée en répond (cf.
            # `_deja_servies`). Une source du magasin n'a pas de copie
            # dans le cache des chroniques, donc rien à marquer.
            if src.live:
                cache.mark_read(s)
            empreintes[s] = sures[s]
            retenues.append(s)
            continue
        try:
            df = src.read(s, max_age)
        except (hubeau.StationInconnue, sources.PasDeSerie) as e:
            omises.append(_omission(s, "no_series", e))
            continue
        except hubeau.SiteAmbigu as e:
            omises.append(_omission(s, "ambiguous_site", e))
            continue
        # Pour le magasin, l'empreinte est celle que son producteur a
        # écrite : la même que `_deja_servies` lit, comme le pied d'une
        # chronique Hub'Eau vaut l'empreinte recalculée.
        empreintes[s] = (hubeau.fingerprint(df) if src.live
                         else src.stored_fingerprint(s))
        # La période ne SERT PAS à découper ici : elle est un paramètre du
        # moteur, qui l'applique dans son ordre (grille, max_na_years,
        # coupe, fenêtre adaptative). Découper en amont privait
        # max_na_years de la chronique entière, c'est-à-dire de ce sur
        # quoi il est censé travailler. Elle ne sert donc qu'à écarter
        # proprement une station qui n'a rien à dire dans la fenêtre.
        dedans = df["date"].between(start or df["date"].min(),
                                    end or df["date"].max())
        if not dedans.any():
            del empreintes[s]        # rien n'a servi, rien n'est à identifier
            omises.append(_omission(
                s, "no_data_in_period",
                f"chronique présente, mais aucune mesure entre "
                f"{start or 'le début'} et {end or 'la fin'}"))
            continue
        retenues.append(s)
        frames.append(df)
    if not retenues:
        # Toutes omises : il n'y a rien à calculer. Un 200 portant zéro
        # ligne serait un mensonge poli, du genre qu'un script avale sans
        # broncher. On refuse en nommant chaque station et son motif.
        detail = " ; ".join(f"{o['code_station']} ({o['detail']})"
                            for o in omises)
        raise RienACalculer(
            f"aucune des {total} stations demandées n'a de série "
            f"exploitable : {detail}")
    # None plutôt qu'un cadre vide quand tout est servi du cache : un
    # calcul qui le recevrait par erreur échouerait bruyamment au lieu de
    # rendre un résultat vide.
    data = pd.concat(frames, ignore_index=True) if frames else None
    return data, empreintes, retenues, omises


def _deja_servies(params: dict) -> dict:
    """Les stations dont la demande n'a pas à relire la chronique, avec
    leur empreinte : `{station: empreinte}`.

    Sur une demande tout en cache, relire et signer chaque chronique
    était le plus gros terme (mesuré le 2026-12-03, 45 % d'une tendance
    QA, `dev/plans/2026-09-19_cache-followup.md`, B2b), alors qu'elle n'y
    sert qu'à deux choses : son empreinte, qui entre dans la clé des
    séries, et la vérification qu'elle a des mesures dans la période.

    Une station est sûre quand sa copie est assez fraîche pour la
    demande, que son pied porte une empreinte de la version courante, et
    que CHAQUE série demandée est gardée sous la clé faite de cette
    empreinte. La période se vérifie alors d'elle-même : une série n'est
    rangée que pour une station retenue sur la même donnée (l'empreinte)
    et la même période (`start` et `end`, dans la clé), et la
    vérification ne dépend que de ces deux-là.

    Rien n'est sûr quand le second étage est éteint : il n'y a pas de
    séries gardées, donc rien qui réponde de la période.
    """
    if BUILD_ID is None or not SERIES_CACHE:
        return {}
    src = sources.get(params.get("source"))
    sures = {}
    for s in params["stations"]:
        empreinte = src.stored_fingerprint(s)
        if empreinte is None or not src.is_fresh(s, params.get("max_age")):
            continue
        if all(cache.series_path(cle_serie(
                s, empreinte, f, params["start"], params["end"],
                params.get("sampling"), BUILD_ID)).exists()
               for f in params["cards"]):
            sures[s] = empreinte
    return sures


class _SerieDisparue(RuntimeError):
    """Une série vue par `_deja_servies` manquait à la relecture."""


def _extrait(data, fiches, params):
    """Un appel à `card.extract`, sous la forme que le reste consomme.

    UN SEUL appel pour toutes les stations et toutes les fiches données :
    mesuré le 2026-09-19, une extraction station par station coûte 6,6
    fois plus cher (80 ms contre 12 ms par station sur `QA`), le coût fixe
    d'un appel étant amorti par le lot. Le découpage par station se fait
    donc APRÈS, pour le rangement en cache, et c'est légitime parce que la
    série d'une station ne dépend pas des autres stations de la demande.
    """
    fiches = list(fiches)
    # Borne haute absente : la dernière date disponible, sans effet
    # puisque le filtre est `date <= fin`, mais `stase` veut deux bornes
    # et une date inventée se lirait dans les traces.
    res = card.extract(data, cards=fiches,
                       default_period=[params["start"],
                                       params["end"] or data["date"].max()],
                       sampling_period=params.get("sampling"),
                       verbose=False)
    out = res["data"]
    if not isinstance(out, dict):
        out = {fiches[0]: out}
    return out, res["meta"]


def extraction(data, retenues, empreintes, params, sures=()):
    """Les séries extraites, servies par le second étage de cache.

    Rend `(données par fiche, méta, compteurs)`. L'agrégation était
    repayée à chaque demande, même tout en cache, et derrière le
    sémaphore : mesuré à l'échelle d'une vue MAKAHO de 200 stations, 2,4 s
    pour `QA` et 35 s pour `dtLF`.

    Les stations `sures` (cf. `_deja_servies`) ne sont pas dans `data` :
    leurs séries doivent toutes se relire. Si l'une manque (évincée, ou
    fichier abîmé, entre la vérification et la relecture), rien ne
    permettrait de la calculer : `_SerieDisparue` fait reprendre la
    demande par le chemin complet.

    Les garanties sur lesquelles tout repose sont mesurées, pas supposées
    (cf. `dev/plans/2026-09-18_cache.md`, A5) : la série d'une station est la
    même seule et dans un lot, y compris quand la fin de période est
    absente et que la borne haute vient donc du lot ; une fiche rend la
    même chose seule ou avec d'autres ; et `meta` ne dépend pas des
    stations.

    L'ordre des lignes est le seul point où une mesure trop gentille m'a
    trompé : le moteur groupe ses stations dans l'ordre TRIÉ, pas dans
    celui de la demande, ce qu'une première vérification n'a pas vu parce
    que ses stations d'essai étaient déjà triées. Le recollage suit donc
    `sorted`, et c'est le test « cache actif contre cache éteint » qui l'a
    rattrapé : un cas qui ne discrimine pas ne prouve rien.
    """
    cd = list(params["cards"])
    if BUILD_ID is None or not SERIES_CACHE:
        # Étage éteint : le chemin d'origine, à l'octet près. Sans identité
        # de construction, une clé serait amputée d'un ingrédient et deux
        # états différents du code se confondraient : mieux vaut ne rien
        # garder que garder sous une clé qui ment.
        donnees, meta = _extrait(data, cd, params)
        return donnees, meta, {"actif": False, "hits": 0, "miss": 0}

    cles = {(st, f): cle_serie(st, empreintes[st], f, params["start"],
                               params["end"], params.get("sampling"),
                               BUILD_ID)
            for st in retenues for f in cd}
    parts, manquants = {}, {}
    for (st, f), cle in cles.items():
        deja = cache.load_series(cle)
        if deja is None:
            if st in sures:
                raise _SerieDisparue(cle)
            manquants.setdefault(f, []).append(st)
        else:
            parts[(st, f)] = deja

    # Les fiches qui manquent pour le MÊME ensemble de stations partent
    # ensemble : c'est le cas courant (tout froid, ou une station nouvelle
    # pour toutes les fiches), et ça garde un seul appel au moteur.
    groupes = {}
    for f, sts in manquants.items():
        groupes.setdefault(tuple(sts), []).append(f)
    for sts, fiches in groupes.items():
        calcule, _ = _extrait(data[data["code_station"].isin(sts)],
                              fiches, params)
        for f in fiches:
            frame = calcule[f]
            if "code_station" not in frame.columns:
                # Rien ne permet d'attribuer ces lignes à une station,
                # donc rien ne peut être rangé par station : cette fiche
                # passe à côté du cache plutôt que d'être rangée au hasard.
                parts[(None, f)] = frame
                continue
            for st, part in frame.groupby("code_station", observed=True):
                st = str(st)
                parts[(st, f)] = part.reset_index(drop=True)
                if (st, f) in cles:
                    cache.store_series(cles[(st, f)], parts[(st, f)])

    donnees = {}
    for f in cd:
        if (None, f) in parts:
            donnees[f] = parts[(None, f)]
            continue
        # Trié, comme le moteur le fait, et non dans l'ordre de la
        # demande : sinon les lignes sortent dans un autre ordre et le
        # résultat servi diffère de celui d'un calcul complet.
        morceaux = [parts[(st, f)] for st in sorted(retenues)
                    if (st, f) in parts]
        if not morceaux:
            # Aucune station pour cette fiche. Deviner la forme d'un cadre
            # vide serait inventer un résultat : on recalcule tout sans
            # cache, ce qui est toujours juste.
            donnees, meta = _extrait(data, cd, params)
            return donnees, meta, {"actif": True, "hits": 0,
                                   "miss": len(cles)}
        donnees[f] = pd.concat(morceaux, ignore_index=True)

    # La méta ne dépend pas des stations, et elle doit couvrir TOUTES les
    # fiches demandées, y compris celles qu'on n'a pas eu à calculer :
    # elle se prend donc sans données.
    meta = card.extract(None, cards=cd, metadata_only=True,
                        verbose=False)["meta"]
    miss = sum(len(v) for v in manquants.values())
    return donnees, meta, {"actif": True, "hits": len(cles) - miss,
                           "miss": miss}


def chronicles_export(params: dict) -> dict:
    """La chronique journalière elle-même, telle que le service l'a lue.

    **Pourquoi le service la rend**, alors qu'elle vient de Hub'Eau et que
    n'importe qui peut l'y demander : la PROVENANCE, et le coût évité n'est
    qu'un bonus. Un client qui tracerait la chronique en interrogeant
    Hub'Eau lui-même afficherait sur la même page deux choses qui ne
    viennent pas du même endroit : une carte calculée sur une copie lue il
    y a trois semaines, et un graphe lu à l'instant, éventuellement révisé
    entre-temps. Les deux peuvent diverger sans que rien ne le signale, et
    aucune ne porte l'empreinte de l'autre. En passant par ici, les deux
    lisent la MÊME copie, avec la même `data_fetched_at` et la même
    `data_fingerprint` : c'est ce qui rend un export citable, et c'est ce
    que le service est fait pour garantir.

    C'est aussi le premier point de sortie qui rend de la donnée SOURCE
    plutôt qu'un résultat calculé : le service devient un miroir partiel de
    Hub'Eau. C'est défendable, les droits Etalab étant déjà publiés dans
    chaque réponse, et c'est dit dans `dev/decisions.md` plutôt que laissé à
    découvrir.

    L'empreinte porte sur la chronique ENTIÈRE, comme partout ailleurs,
    même quand la réponse n'en montre qu'une fenêtre : elle identifie
    l'état de la SOURCE, pas la tranche servie.
    """
    st = params["stations"]
    src = sources.get(params.get("source"))
    data, empreintes, retenues, omises = chroniques(
        st, params["start"], params["end"], max_age=params.get("max_age"),
        source=src.name)
    fenetre = data[data["date"].between(
        params["start"] or data["date"].min(),
        params["end"] or data["date"].max())].reset_index(drop=True)
    return {
        **versions(),
        "rights": rights(src),
        "stations": retenues,
        "stations_requested": list(st),
        "stations_omitted": omises,
        "period": {"start": params["start"], "end": params["end"]},
        "source": src.title,
        "data_fetched_at": src.fetched_at(retenues) or fetched_at(retenues),
        "data_fingerprint": hubeau.combine_fingerprints(empreintes),
        "orient": params["orient"],
        "data": serialize(fenetre, params["orient"]),
    }


def compute(params: dict, progress=None, verrou=None) -> dict:
    """Le calcul et le résultat COMMUN aux deux portes.

    `params` sort de `normalise`. `progress(fait, total, phase)` est
    optionnel : c'est la seule chose que la file avait de plus, et c'est
    devenu un paramètre au lieu d'une seconde implémentation. `verrou`
    est le sémaphore qui sérialise les calculs lourds, passé de
    l'extérieur pour que ce module ignore la file.

    Rend le dictionnaire de résultat, plus les objets intermédiaires dont
    les appelants ont besoin (`_extracted`, `_trend`, `_empreintes`),
    préfixés d'un souligné : ils ne partent pas chez l'utilisateur, c'est
    l'appelant qui les retire.

    Une station dont tout est déjà en cache n'a pas sa chronique relue
    (`_deja_servies`). Si l'une de ses séries a disparu en route, la
    demande reprend par le chemin complet, qui ne suppose rien : un cas
    rare, qui coûte du temps et jamais la justesse.
    """
    try:
        return _compute(params, progress, verrou, _deja_servies(params))
    except _SerieDisparue:
        return _compute(params, progress, verrou, {})


def _compute(params: dict, progress, verrou, sures: dict) -> dict:
    st, cd = params["stations"], params["cards"]
    src = sources.get(params.get("source"))
    data, empreintes, retenues, omises = chroniques(
        st, params["start"], params["end"], progress,
        max_age=params.get("max_age"), sures=sures, source=src.name)

    total = len(st)
    if progress:
        progress(total, total, "extraction")
    ctx = verrou if verrou is not None else _sans_verrou()
    with ctx:
        extracted, meta, etage2 = extraction(data, retenues, empreintes,
                                             params, sures)
        tr = None
        if params.get("endpoint") == "trend":
            if progress:
                progress(total, total, "tendance")
            tr = card.trend({"data": extracted, "meta": meta},
                            level=params["level"],
                            dependency=params["mk"], seed=LTP_SEED)

    sortie = tr["data"] if tr is not None else extracted
    orient = params["orient"]
    out = {
        **versions(),
        "rights": rights(src),
        # `stations` décrit les DONNÉES, pas la demande : ce sont les
        # stations que `data` contient réellement. Recopier la demande
        # annoncerait vingt stations pour dix-neuf séries, et toute
        # jointure faite sur cette liste porterait à faux.
        "stations": retenues,
        "stations_requested": list(st),
        "stations_omitted": omises,
        "cards": list(cd),
        "period": {"start": params["start"], "end": params["end"]},
        "sampling": params.get("sampling"),
        "source": src.title,
        "data_fetched_at": src.fetched_at(retenues) or fetched_at(retenues),
        "data_fingerprint": hubeau.combine_fingerprints(empreintes),
        "orient": orient,
        "meta": serialize(meta),
        "data": {k: serialize(v, orient) for k, v in sortie.items()},
    }
    if params.get("endpoint") == "trend":
        out["mk"] = params["mk"]
        out["level"] = params["level"]
        if params.get("series"):
            out["series"] = {k: serialize(v, orient)
                             for k, v in extracted.items()}
    return {**out, "_extracted": extracted, "_trend": tr,
            "_empreintes": empreintes, "_cache": etage2}


class _sans_verrou:
    """Aucun sémaphore fourni (tests, appel direct) : on n'en invente pas."""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def sans_prives(out: dict) -> dict:
    """Le résultat débarrassé des objets de travail (`_extracted`...)."""
    return {k: v for k, v in out.items() if not k.startswith("_")}
