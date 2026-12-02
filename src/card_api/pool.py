# Copyright 2026      Louis Héraut <louis.heraut@inrae.fr>*1
#
# *1 INRAE, UR RiverLy, Villeurbanne, France
#
# This file is part of the card-api service.
#
# card-api is free software: you can redistribute it and/or modify it
# under the terms of the license in the LICENSE file of this repository.

"""Le pool : garder chaud ce qu'on consulte, effacer ce qu'on ne lit plus.

**L'ensemble de travail se définit de lui-même.** Le pool rafraîchit ce qui
est DÉJÀ dans le cache, c'est-à-dire ce que des gens ont demandé. Le
service n'a donc besoin d'aucune liste de stations appartenant à un client,
et continue d'ignorer ce qu'est le RRSE ou un réseau de référence : c'est
voulu, et c'est précisément pour l'éviter que le pool existe sous cette
forme.

Deux gestes par passe, et ils ne répondent pas à la même question.

- **Évincer** ce que personne n'a lu depuis longtemps, dans les deux étages
  du cache, par la même règle et sur la même date de dernière lecture. La
  question est celle de la place.
- **Rafraîchir** les copies qui vieillissent, entières (jamais par morceaux
  recollés, cf. `dev/decisions.md`). La question est celle de la fraîcheur :
  le pool renouvelle chaque copie un peu AVANT l'âge que le service
  accepte, pour qu'aucune requête n'ait à la retélécharger elle-même.

**Une passe pour toutes les familles** de donnée source (`cache.FAMILIES`).
Chacune dit ici, et seulement ici, comment se relire chez Hub'Eau et par
lots de quelle taille (`_renouvellements`) : le pool est le seul module
qui connaisse à la fois le disque et la source. Une famille de plus ne
change pas la passe.

**Poli, par construction.** Les téléchargements s'étalent sur la moitié de
la période de passe, si bien que rien ne part en rafale et qu'une passe
finit toujours avant la suivante. L'espacement se déduit du nombre à faire,
ce n'est donc pas un réglage de plus à tenir. Et le pool attend avant sa
première passe : au démarrage, le service a des requêtes à servir, et
Hub'Eau n'a pas à recevoir deux cents téléchargements à la seconde où
l'image redémarre.

**Le pool ne marque AUCUNE lecture**, et c'est la règle sur laquelle repose
toute l'éviction. Il réécrit les copies, donc écrase leur date de collecte ;
s'il marquait aussi les lectures, toutes les entrées paraîtraient
consultées en permanence et rien ne sortirait jamais du cache. Il relit
chaque famille par un chemin qui ne marque rien (`refresh=True` pour une
chronique).
"""

import os
import threading
import time
from datetime import datetime, timezone

from . import cache, hubeau, usage

ENABLED = os.environ.get(
    "CARD_API_POOL", "1").lower() not in ("0", "false", "no", "off")

# Période entre deux passes.
PASSE_HEURES = float(os.environ.get("CARD_API_POOL_HOURS", 6))

# Part de l'âge accepté gardée en marge : une copie est rafraîchie dès
# qu'elle a dépassé les cinq sixièmes de cet âge (25 jours pour 30). Le
# seuil se DÉDUIT de l'âge accepté et n'est pas un réglage : le pool existe
# pour qu'aucune requête ne rencontre une copie trop vieille, il doit donc
# passer un peu avant, jamais ailleurs. La marge couvre l'écart entre deux
# passes et une panne de Hub'Eau de quelques jours.
# Cf. dev/plans/2026-09-19_cache-followup.md (B6).
MARGE = 1 / 6

# Sans lecture depuis ce délai, une entrée sort du cache. Généreux à
# dessein : une station consultée une fois par trimestre ne doit pas être
# évincée la veille du jour où on la redemande, et se tromper ne coûte
# qu'un téléchargement.
EVICTION_JOURS = float(os.environ.get("CARD_API_EVICT_DAYS", 90))

# Attente avant la première passe. Constante et non réglable : personne
# n'aurait de raison de la tourner, et un réglage de plus est un réglage de
# plus à tenir, à documenter et à déclarer dans compose.yaml.
DEPART_S = 300.0

_demarre = False
_verrou = threading.Lock()

# Ce que /v1/health publie du pool (cf. `etat`). En mémoire : le pool vit
# dans le processus du service, et un redémarrage repart de son départ.
_derniere_passe: float | None = None
_echeance: float | None = None


def _repousse_echeance(attente_s: float):
    """La prochaine passe doit être finie dans `attente_s`, plus une
    période entière pour la passe elle-même : elle étale ses
    téléchargements sur la moitié de la période, l'autre moitié couvre
    leur durée. Une passe plus longue est un pool qui ne tient plus son
    rythme, et cela aussi mérite d'être signalé."""
    global _echeance
    _echeance = time.time() + attente_s + PASSE_HEURES * 3600


def _iso(t: float | None) -> str | None:
    if t is None:
        return None
    return (datetime.fromtimestamp(t, timezone.utc)
            .isoformat(timespec="seconds"))


def etat() -> dict:
    """Le pool vu de l'extérieur, pour une sonde qui ne lit pas le journal.

    `next_pass_by` est l'heure avant laquelle la prochaine passe doit être
    finie. La sonde n'a qu'à la comparer à l'heure qu'il est : le rythme
    reste écrit ici, et une sonde n'a pas à le connaître. Passé cette
    heure, le pool est arrêté, bloqué, ou ses passes échouent (une passe
    qui échoue ne repousse pas l'échéance). Coupé, il le dit : plus rien
    n'est alors évincé, et le disque grossit.
    """
    if not ENABLED:
        return {"enabled": False}
    return {"enabled": True, "last_pass": _iso(_derniere_passe),
            "next_pass_by": _iso(_echeance)}


def seuil_jours() -> float:
    """Âge au-delà duquel une copie est rafraîchie, en jours.

    Lu à chaque passe et non figé à l'import : il suit l'âge accepté tel
    qu'il est à cet instant, ce que les tests vérifient en le changeant.
    """
    return cache.MAX_AGE_DAYS * (1 - MARGE)


def _renouvellements():
    """Chaque famille, la taille d'un de ses lots, et comment relire un lot
    chez Hub'Eau SANS marquer de lecture.

    Le module `hubeau` est lu au moment de la passe, et non retenu à
    l'import : les tests le remplacent.
    """
    return (
        (cache.CHRONICLES, 1,
         lambda lot: hubeau.fetch_chronicle(lot[0], refresh=True)),
        (cache.REFERENTIAL, hubeau.REFERENTIAL_BATCH, _relire_referentiel),
    )


def _relire_referentiel(lot):
    """Un lot de fiches relu chez Hub'Eau et gardé, sans marquer de lecture.

    Une station que Hub'Eau ne connaît plus garde sa copie : elle sortira
    par l'éviction quand plus personne ne la demandera.
    """
    for code, fiche in hubeau.fetch_referential(lot).items():
        cache.store_referential(code, fiche)


def _signee(station: str, famille) -> bool:
    """Une chronique sans empreinte dans son pied est renouvelée, même
    fraîche, comme une copie d'un format périmé : écrite avant le
    2026-12-03 ou par une autre version de l'empreinte. Une demande la
    sert quand même, mais doit la relire et la signer chaque fois
    (`pipeline._deja_servies`). Le renouvellement la réécrit signée, une
    fois."""
    return (famille is not cache.CHRONICLES
            or hubeau.stored_fingerprint(station) is not None)


def passe(espacement: float | None = None) -> dict:
    """Une passe complète : évincer, puis rafraîchir en s'étalant.

    `espacement` est en secondes, entre deux lots ; `None` étale les lots
    de toutes les familles sur la moitié de la période de passe. Les tests
    le mettent à 0, faute de quoi ils attendraient des heures.

    Le bilan compte des COPIES (rafraîchies, en échec, candidates), toutes
    familles ensemble : un lot de cent fiches qui échoue fait cent échecs.
    """
    try:
        bilan = cache.evict(EVICTION_JOURS)
    except cache.RegistreIndisponible as e:
        # L'éviction s'abstient, le rafraîchissement continue : les deux
        # gestes d'une passe répondent à deux questions, et l'un n'a pas
        # besoin de l'autre.
        bilan = {**{f.name: 0 for f in cache.FAMILIES}, "series": 0,
                 "eviction": f"abandon ({e})"}
    lots = []
    for famille, taille, relire in _renouvellements():
        a_faire = [s for s in cache.cached_stations(famille)
                   if not cache.is_fresh(s, seuil_jours(), famille)
                   or not _signee(s, famille)]
        lots += [(relire, a_faire[i:i + taille])
                 for i in range(0, len(a_faire), taille)]
    if espacement is None:
        espacement = (PASSE_HEURES * 3600 * 0.5) / max(len(lots), 1)

    faites, echecs = 0, 0
    for i, (relire, lot) in enumerate(lots):
        if i and espacement:
            time.sleep(espacement)
        try:
            # Entière, et sans marquer de lecture : les deux garde-fous.
            relire(lot)
            faites += len(lot)
        except Exception:
            # Un lot qui ne répond pas ne doit pas arrêter la passe : le pool
            # repassera, et le service sert la copie en place en attendant.
            # Le compte des échecs suffit à le voir.
            echecs += len(lot)
    bilan.update(rafraichies=faites, echecs=echecs,
                 candidates=sum(len(lot) for _, lot in lots))
    global _derniere_passe
    _derniere_passe = time.time()
    _repousse_echeance(PASSE_HEURES * 3600)     # le sommeil de `_boucle`
    usage.log_event("pool", **bilan)
    return bilan


def _boucle():
    time.sleep(DEPART_S)
    while True:
        try:
            passe()
        except Exception as exc:
            # Un pool qui meurt en silence laisserait le disque grossir
            # sans que rien ne le dise : l'échec est journalisé, et la
            # boucle continue.
            usage.log_event("pool_failed",
                            error=f"{type(exc).__name__}: {exc}")
        time.sleep(PASSE_HEURES * 3600)


def ensure_pool() -> bool:
    """Démarre le pool une fois. Rend True s'il tourne désormais."""
    global _demarre
    if not ENABLED:
        return False
    with _verrou:
        if _demarre:
            return True
        _demarre = True
        _repousse_echeance(DEPART_S)
        threading.Thread(target=_boucle, daemon=True,
                         name="pool").start()
        return True
