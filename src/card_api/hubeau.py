# Copyright 2026      Louis Héraut <louis.heraut@inrae.fr>*1
#
# *1 INRAE, UR RiverLy, Villeurbanne, France
#
# This file is part of the card-api service.
#
# card-api is free software: you can redistribute it and/or modify it
# under the terms of the license in the LICENSE file of this repository.

"""Client Hub'Eau hydrométrie (API v2).

Le cache local n'est plus ici : le disque appartient à `cache.py`, qui
possède les chemins, l'âge des copies et la question de fraîcheur. Ce
module sait parler à l'API et signer ce qu'elle a rendu, rien de plus.

Points vérifiés sur l'API réelle (2026-07-16) :
- endpoint obs_elab v2, grandeur QmnJ (débit moyen journalier) ;
- resultat_obs_elab est en L/s -> conversion en m3/s ;
- pagination par l'URL `next` ;
- depuis la refonte Hydro, les codes station ont changé (H5920010 ->
  F700000103) : le référentiel sert à retrouver les nouveaux codes.
"""

import re
import hashlib
import time

import httpx
import pandas as pd

from . import cache

BASE = "https://hubeau.eaufrance.fr/api/v2/hydrometrie"
PAGE_SIZE = 20000
# L'empreinte hache AUSSI le nom des colonnes : renommer une colonne la
# change, sur une donnée pourtant identique. C'est le cas prévu par ce
# préfixe. Il n'a pas été incrémenté au renommage `id` → `code_station`
# du 2026-07-28, DÉLIBÉRÉMENT : aucune empreinte n'avait encore été
# publiée à qui que ce soit, donc il n'y avait rien à départager, et
# brûler un numéro sur un changement que personne ne peut observer aurait
# affaibli le signal pour le jour où il servira vraiment.
#
# Il passe à v2 le 2026-09-19, et ce jour-là est arrivé. Les empreintes
# publiées jusqu'ici décrivaient la donnée telle que le CACHE la rendait,
# et l'aller-retour par un CSV perdait le dernier bit de 16 % des valeurs
# (1 ulp, 2,5e-16) : la même chronique portait donc deux empreintes selon
# qu'elle venait du réseau ou du disque. Les copies étant désormais en
# Parquet, l'aller-retour est exact et l'empreinte ne dépend plus du
# chemin. Vu du dehors, l'effet est celui d'un changement de règle, une
# donnée identique changeant de signature : c'est exactement ce que ce
# préfixe sert à départager, faute de quoi un client croirait que SA
# donnée a changé.
FINGERPRINT_VERSION = "v2"               # cf. fingerprint()
_STATION_RE = re.compile(r"^[A-Za-z0-9]{4,12}$")


class StationInconnue(ValueError):
    pass


class SiteAmbigu(ValueError):
    """Le code demandé donne plusieurs mesures concurrentes pour un même
    jour : c'est un code de SITE dont plusieurs stations mesurent en
    parallèle. Il n'y a pas de doublon à écarter, ce sont des mesures
    réelles et différentes ; choisir laquelle serait un arbitrage
    hydrologique, et le service n'a pas à le prendre à la place de qui
    l'interroge."""


class HubEauIndisponible(RuntimeError):
    """Hub'Eau ne répond pas (timeout ou 5xx persistant après retries)."""


def _get_retry(client, url, params=None, attempts=3):
    """GET avec réessais sur timeout/erreur réseau/5xx (Hub'Eau traîne
    parfois) : pause croissante, puis erreur propre plutôt qu'un
    timeout brut qui remonterait en 500."""
    last = None
    for attempt in range(attempts):
        if attempt:
            time.sleep(2 * attempt)
        try:
            r = client.get(url, params=params)
            r.raise_for_status()
            return r
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code < 500:
                raise
            last = exc
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last = exc
    raise HubEauIndisponible(
        f"Hub'Eau ne répond pas ({type(last).__name__}) : "
        "réessayez dans quelques minutes"
    )


def _fetch_all(url, params):
    """Suit la pagination `next` de Hub'Eau, renvoie la liste des lignes."""
    rows = []
    with httpx.Client(timeout=60) as client:
        r = _get_retry(client, url, params)
        while True:
            payload = r.json()
            rows.extend(payload.get("data") or [])
            nxt = payload.get("next")
            if not nxt:
                return rows
            r = _get_retry(client, nxt)


def fingerprint(df: pd.DataFrame) -> str:
    """Empreinte de la donnée d'une chronique.

    Répond à une question et une seule : deux résultats reposent-ils sur
    la même donnée ? Hub'Eau révise ses chroniques, et sans empreinte un
    écart entre deux calculs ne se distingue pas d'un changement de code.

    Calculée sur les octets bruts des colonnes (dates en entiers, valeurs
    en flottants), et non sur le fichier de cache : gzip inscrit un
    horodatage dans son en-tête, donc deux compressions d'une même donnée
    donnent des octets différents. Passer par les tableaux rend aussi
    l'empreinte indépendante du format CSV et des versions de pandas.

    Sur la chronique ENTIÈRE, avant tout filtre de période : la période
    demandée est déjà dans la provenance, et ce qu'on veut identifier
    ici, c'est la source.

    Préfixée par la version de l'algorithme. Cette empreinte est un jeton
    de COMPARAISON, pas une somme de contrôle recalculable de l'extérieur:
    deux valeurs se comparent, elles ne se vérifient pas. Si le calcul
    change un jour, le préfixe change avec lui, et personne ne comparera
    par erreur deux empreintes issues d'algorithmes différents.
    """
    h = hashlib.sha256()
    for col in sorted(df.columns):
        s = df[col]
        h.update(col.encode())
        if pd.api.types.is_datetime64_any_dtype(s):
            h.update(s.to_numpy(dtype="datetime64[ns]").astype("int64").tobytes())
        elif pd.api.types.is_numeric_dtype(s):
            h.update(s.to_numpy(dtype="float64").tobytes())
        else:
            h.update(s.astype(str).str.cat(sep="\x1f").encode())
    return f"{FINGERPRINT_VERSION}:{h.hexdigest()}"


def combine_fingerprints(par_station: dict) -> str:
    """Empreinte d'un lot de chroniques, indépendante de l'ordre de
    demande : c'est l'ensemble des données qui compte, pas la façon dont
    on l'a listé."""
    h = hashlib.sha256()
    for station in sorted(par_station):
        h.update(f"{station}:{par_station[station]}\n".encode())
    return f"{FINGERPRINT_VERSION}:{h.hexdigest()}"


def fetch_chronicle(station: str, refresh: bool = False,
                    max_age: float | None = None) -> pd.DataFrame:
    """Chronique journalière complète (id, date, Q en m3/s) d'une station,
    téléchargée si la copie locale manque ou n'est plus assez fraîche.

    La fraîcheur n'est pas jugée ici : `cache.is_fresh` répond, et le
    routage des demandes l'interroge avec le même critère et la même
    valeur de `max_age`, en jours.
    """
    if not _STATION_RE.match(station):
        raise StationInconnue(f"code de station invalide : {station!r}")
    if not refresh and cache.is_fresh(station, max_age):
        deja = cache.load_chronicle(station)
        if deja is not None:
            cache.mark_read(station)
            return deja
        # Copie inutilisable : elle a été effacée, on la retélécharge.

    rows = _fetch_all(f"{BASE}/obs_elab", {
        "code_entite": station,
        "grandeur_hydro_elab": "QmnJ",
        "size": PAGE_SIZE,
        "sort": "asc",
        "fields": "code_station,date_obs_elab,resultat_obs_elab",
    })
    if not rows:
        # DEUX causes, et le message ne doit pas trancher pour l'une.
        # Il accusait la refonte Hydro et renvoyait vers /v1/stations,
        # conseil qui tourne en rond quand le code est bon : U430003001
        # est à jour, en service, et n'a simplement aucun débit publié
        # (échelle limnimétrique, une hauteur sans courbe de tarage ne
        # devient pas un débit). Vérifié le 2026-07-29.
        raise StationInconnue(
            f"aucune chronique de débit journalier (QmnJ) pour {station!r}. "
            "Soit la station n'en publie pas, cas d'une échelle "
            "limnimétrique, que ni type_station ni en_service n'annoncent ; "
            "soit le code n'existe plus depuis la refonte Hydro. "
            "/v1/stations dit lequel des deux : s'il rend la station, le "
            "code est bon et c'est la série qui manque"
        )
    # Hub'Eau sert DEUX FOIS la même mesure quand le code demandé est un
    # code de SITE : une ligne étiquetée avec la station qui l'a produite,
    # une ligne sans étiquette de station. Vérifié sur K0114020 et
    # K0018723 : à une date donnée, les deux lignes ne diffèrent que par
    # `code_station` (rempli / vide) et par leur `date_prod` ; la valeur
    # est identique, sur 365 jours comparés, zéro écart.
    #
    # Ce n'est donc pas un choix entre deux séries, c'est un doublon. Non
    # filtré, il faisait échouer toute demande sur un code de site avec un
    # 422 « dates dupliquées » venu de card, dont le message conseillait
    # un paramètre Python inaccessible depuis HTTP. Or les anciens codes
    # Banque Hydro SONT des codes de site : la panne visait exactement les
    # gens que /v1/stations doit dépanner.
    #
    # Repli si le filtre ne laisse rien : mieux vaut la chronique telle
    # quelle qu'une station soudainement introuvable.
    etiquetees = [r for r in rows if r.get("code_station")]
    if etiquetees:
        rows = etiquetees
    df = pd.DataFrame({
        "code_station": station,
        "date": pd.to_datetime([r["date_obs_elab"] for r in rows]),
        "Q": [r["resultat_obs_elab"] / 1000.0        # L/s -> m3/s
              if r["resultat_obs_elab"] is not None else float("nan")
              for r in rows],
    }).sort_values("date").reset_index(drop=True)
    # Deux mesures pour un même jour APRÈS le filtre ci-dessus : ce n'est
    # plus le doublon site/station, ce sont deux stations du site qui
    # mesurent en parallèle et ne disent pas la même chose. On refuse en
    # nommant les stations, plutôt que de laisser card échouer plus loin
    # sur un message qui parle de paramètres Python.
    #
    # Des stations qui se SUCCÈDENT dans le temps ne déclenchent rien :
    # elles forment un enregistrement continu du même point, ce qui est
    # précisément ce qu'un site désigne.
    if df.duplicated(subset=["date"]).any():
        jours = df.loc[df.duplicated(subset=["date"], keep=False), "date"]
        stations = sorted({r["code_station"] for r in rows
                           if r.get("code_station")})
        raise SiteAmbigu(
            f"{station} est un code de site dont plusieurs stations "
            f"mesurent en parallèle ({', '.join(stations)}) : "
            f"{jours.nunique()} jours portent des valeurs différentes "
            f"selon la station, du {jours.min():%Y-%m-%d} au "
            f"{jours.max():%Y-%m-%d}. Choisir pour vous serait un "
            f"arbitrage. Donnez un code de station : "
            f"/v1/stations?code={station}")
    cache.store_chronicle(station, df)
    if not refresh:
        # Une entrée téléchargée POUR quelqu'un vient d'être demandée :
        # sans ce marquage elle passerait pour jamais lue et sortirait du
        # cache alors qu'on vient de la payer. `refresh=True` est le chemin
        # du rafraîchissement périodique, qui ne demande rien pour
        # personne : lui marquer une lecture rendrait l'éviction aveugle.
        cache.mark_read(station)
    return df


# ── Le référentiel des stations ──────────────────────────────────────────────

# Combien de codes un appel au référentiel porte au plus : le plafond de
# taille d'une page Hub'Eau. C'est aussi la taille d'un lot quand le pool
# renouvelle les fiches.
REFERENTIAL_BATCH = 100

# Les champs relayés sous `stations_meta`, sous le nom que leur donne
# Hub'Eau (règle des colonnes relayées, dev/decisions.md). La liste est
# DÉCLARÉE, et non « tout ce que Hub'Eau publie » : un champ qu'il ajoute
# ou renomme ne change pas la réponse sans commit, et chacun se décrit.
# Ce qui a été retenu, écarté, et pourquoi :
# dev/plans/2026-12-02_referential.md (étape 4).
STATION_FIELDS = (
    # identité
    "code_station", "libelle_station", "type_station", "code_site",
    "libelle_site",
    # position, et l'administratif qui épargne une jointure
    "longitude_station", "latitude_station", "code_commune_station",
    "libelle_commune", "code_departement", "libelle_departement",
    "code_region", "libelle_region",
    # rivière
    "code_cours_eau", "libelle_cours_eau", "uri_cours_eau",
    # influence et régime
    "influence_locale_station", "commentaire_influence_locale_station",
    "code_regime_station",
    # histoire
    "en_service", "date_ouverture_station", "date_fermeture_station",
    "commentaire_station", "descriptif_station",
    # qualité, réseaux, mise à jour de la fiche
    "qualification_donnees_station", "code_sandre_reseau_station",
    "date_maj_station",
)
# Ceux du SITE : la superficie du bassin et l'altitude sont des données du
# site, et un site peut porter plusieurs stations. Aucun ne porte le nom
# d'un champ de station, si bien que la fiche fusionnée reste plate.
SITE_FIELDS = (
    "code_zone_hydro_site", "surface_bv", "altitude_site",
    "code_systeme_alti_site", "influence_generale_site",
    "commentaire_influence_generale_site", "premier_mois_annee_hydro_site",
    "premier_mois_etiage_site", "commentaire_site", "date_maj_site",
)
REFERENTIAL_FIELDS = STATION_FIELDS + SITE_FIELDS


def fetch_referential(codes: list[str]) -> dict[str, dict]:
    """Les fiches du référentiel des stations demandées, par code.

    Une fiche réunit la station et son site, lus au même moment, par lots
    de `REFERENTIAL_BATCH` : un appel à `referentiel/stations`, puis un à
    `referentiel/sites` pour les sites trouvés.

    Un code que Hub'Eau ne connaît pas, ou qui n'a pas la forme d'un code,
    est absent du résultat. Une panne lève une exception (après les
    réessais de `_get_retry`) : servir une copie plus ancienne est la
    décision de l'appelant, pas d'un client réseau. Ne touche pas au
    disque, qui appartient à `cache.py`.
    """
    codes = [c for c in codes if _STATION_RE.match(c)]
    fiches = {}
    with httpx.Client(timeout=30) as client:
        for i in range(0, len(codes), REFERENTIAL_BATCH):
            lot = codes[i:i + REFERENTIAL_BATCH]
            stations = _get_retry(client, f"{BASE}/referentiel/stations", {
                "code_station": ",".join(lot), "size": REFERENTIAL_BATCH,
                "fields": ",".join(STATION_FIELDS),
            }).json().get("data") or []
            codes_site = sorted({s["code_site"] for s in stations
                                 if s.get("code_site")})
            sites = {}
            if codes_site:
                lus = _get_retry(client, f"{BASE}/referentiel/sites", {
                    "code_site": ",".join(codes_site),
                    "size": REFERENTIAL_BATCH,
                    "fields": ",".join(("code_site",) + SITE_FIELDS),
                }).json().get("data") or []
                sites = {s["code_site"]: s for s in lus}
            for s in stations:
                site = sites.get(s.get("code_site"), {})
                fiches[s["code_station"]] = {
                    **{k: s.get(k) for k in STATION_FIELDS},
                    **{k: site.get(k) for k in SITE_FIELDS},
                }
    return fiches


def search_stations(libelle=None, code=None, departement=None, size=20):
    """Recherche dans le référentiel des stations hydrométriques, pour
    `/v1/stations` : en direct, puisque c'est une recherche."""
    params = {"size": min(int(size), 100),
              "fields": ("code_station,libelle_station,code_departement,"
                         "en_service,date_ouverture_station,"
                         "longitude_station,latitude_station")}
    if libelle:
        params["libelle_station"] = libelle
    if code:
        params["code_station"] = code
    if departement:
        params["code_departement"] = departement
    with httpx.Client(timeout=30) as client:
        r = client.get(f"{BASE}/referentiel/stations", params=params)
        r.raise_for_status()
        return r.json().get("data") or []
