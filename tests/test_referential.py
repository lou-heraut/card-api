"""Le référentiel des stations : gardé comme une chronique, servi daté,
jamais au prix du calcul (dev/decisions.md, « Le référentiel accompagne
le calcul, il ne le conditionne pas »).

Hub'Eau est simulé à deux crans : la chronique comme dans
test_extract.py, et le référentiel au niveau de `fetch_referential`, ce
qui laisse vrais le cache, la chaîne de calcul et les routes. Le dernier
test descend jusqu'aux appels HTTP, pour la fusion de la station et de
son site.
"""

import datetime as dt
import os
import time

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from card_api import cache, hubeau, pool, stats
from card_api.main import app

client = TestClient(app)
STATIONS = ("K0550010", "F7000001")


@pytest.fixture(autouse=True)
def fake_chronique(monkeypatch):
    def fake_fetch(station, refresh=False, max_age=None):
        dates = pd.date_range("1990-01-01", "2019-12-31", freq="D")
        q = 10 + np.random.default_rng(1).lognormal(0, 0.3, len(dates))
        return pd.DataFrame({"code_station": station, "date": dates, "Q": q})
    monkeypatch.setattr(hubeau, "fetch_chronicle", fake_fetch)


def _fiche(code):
    return {**{k: None for k in hubeau.REFERENTIAL_FIELDS},
            "code_station": code, "libelle_station": f"station {code}",
            "surface_bv": 850.0}


class Referentiel:
    """Le référentiel simulé : il compte ses appels, et peut tomber."""

    def __init__(self, connus=STATIONS):
        self.connus, self.appels, self.en_panne = set(connus), [], False

    def __call__(self, codes):
        self.appels.append(list(codes))
        if self.en_panne:
            raise hubeau.HubEauIndisponible("Hub'Eau ne répond pas")
        return {c: _fiche(c) for c in codes if c in self.connus}


@pytest.fixture
def ref(monkeypatch):
    r = Referentiel()
    monkeypatch.setattr(hubeau, "fetch_referential", r)
    return r


def _trend(**extra):
    r = client.get("/v1/trend", params={
        "stations": ",".join(STATIONS), "cards": "QA",
        "stations_meta": "true", **extra})
    assert r.status_code == 200, r.text
    return r.json()


def _vieillir(code, jours):
    p = cache.entry_path(code, cache.REFERENTIAL)
    quand = time.time() - jours * 86400
    os.utime(p, (quand, quand))


def test_une_fiche_assez_fraiche_ne_coute_aucun_appel(ref):
    """Le gain demandé par MAKAHO : le référentiel ne repart plus chez
    Hub'Eau à chaque demande."""
    _trend()
    body = _trend()
    assert len(ref.appels) == 1
    assert [f["code_station"] for f in body["stations_meta"]] \
        == list(STATIONS)                          # l'ordre de la demande
    assert body["stations_meta"][0]["surface_bv"] == 850.0
    assert body["stations_meta_missing"] == []
    assert cache.read_count(STATIONS[0], cache.REFERENTIAL) == 2


def test_max_age_vaut_aussi_pour_le_referentiel(ref):
    """Une seule question de fraîcheur, la même pour toutes les familles :
    `max_age=0` relit les fiches comme il relit les chroniques."""
    _trend()
    _trend(max_age=0)
    assert len(ref.appels) == 2


def test_hubeau_en_panne_sert_la_derniere_copie_datee(ref):
    """Le cas du 2026-11-12 : Hub'Eau traîne, la tendance est calculée.
    On rend ce qu'on a, plus vieux que `max_age`, en disant de quand."""
    _trend()
    for code in STATIONS:
        _vieillir(code, 40)
    ref.en_panne = True

    body = _trend()
    assert len(ref.appels) == 2                    # la relecture est tentée
    assert body["data"]["QA"]                      # le calcul est rendu
    assert [f["code_station"] for f in body["stations_meta"]] == list(STATIONS)
    assert body["stations_meta_missing"] == []
    lue = dt.datetime.fromisoformat(body["stations_meta_fetched_at"])
    assert dt.datetime.now(dt.timezone.utc) - lue > dt.timedelta(days=39)
    pannes = [e for e in stats._journal()
              if e.get("event") == "referential_unavailable"]
    assert len(pannes) == 1 and pannes[0]["stations"] == 2


def test_sans_aucune_copie_la_reponse_part_et_nomme_les_stations(ref):
    """Plus jamais de 504 pour une fiche : le calcul part, et la réponse dit
    quelles fiches manquent et pourquoi."""
    ref.en_panne = True
    body = _trend()
    assert body["data"]["QA"]
    assert body["stations_meta"] == []
    assert body["stations_meta_fetched_at"] is None
    assert body["stations_meta_missing"] == [
        {"code_station": c, "reason": "unavailable"} for c in STATIONS]


def test_un_code_inconnu_est_nomme_et_jamais_garde(ref):
    """Garder l'absence ferait un cache faux le jour où Hub'Eau publierait
    la station : elle est redemandée, seule, à la demande suivante."""
    ref.connus = {STATIONS[0]}
    body = _trend()
    assert body["stations_meta_missing"] == [
        {"code_station": STATIONS[1], "reason": "unknown"}]
    assert not cache.entry_path(STATIONS[1], cache.REFERENTIAL).exists()
    _trend()
    assert ref.appels[-1] == [STATIONS[1]]


def test_une_fiche_d_une_autre_liste_de_champs_est_relue(ref):
    """Ajouter un champ à la liste ne doit pas laisser servir des fiches
    qui ne l'ont pas, jusqu'à leur expiration."""
    cache.store_referential(STATIONS[0], {"code_station": STATIONS[0]})
    cache.store_referential(STATIONS[1], _fiche(STATIONS[1]))
    _trend()
    assert ref.appels == [[STATIONS[0]]]


def test_le_pool_renouvelle_les_fiches_par_lots_sans_marquer_de_lecture(
        monkeypatch):
    """Cent fiches par appel : renouveler 150 stations coûte deux appels,
    et non 150. Comme pour les chroniques, aucune lecture n'est notée,
    sans quoi plus rien ne sortirait jamais du cache."""
    codes = [f"K{i:07d}" for i in range(150)]
    for code in codes:
        cache.store_referential(code, _fiche(code))
        _vieillir(code, 40)
    r = Referentiel(connus=codes)
    monkeypatch.setattr(hubeau, "fetch_referential", r)

    bilan = pool.passe(espacement=0)
    assert [len(lot) for lot in r.appels] == [100, 50]
    assert bilan["rafraichies"] == 150 and bilan["echecs"] == 0
    assert all(cache.is_fresh(c, None, cache.REFERENTIAL) for c in codes)
    assert all(cache.read_count(c, cache.REFERENTIAL) == 0 for c in codes)


def test_l_eviction_ramasse_les_fiches_que_personne_ne_lit():
    cache.store_referential("K0550010", _fiche("K0550010"))
    _vieillir("K0550010", 200)
    assert cache.evict(90)["referentiel"] == 1
    assert not cache.entry_path("K0550010", cache.REFERENTIAL).exists()


def test_la_fiche_reunit_la_station_et_son_site(monkeypatch):
    """La superficie et l'altitude sont des données du SITE : un appel aux
    stations, puis un aux sites trouvés, par lots de cent. Un texte qui
    n'a pas la forme d'un code ne part pas chez Hub'Eau."""
    class Reponse:
        def __init__(self, data):
            self._data = data

        def json(self):
            return {"data": self._data}

    vus = []

    def faux_get(client, url, params=None, attempts=3):
        vus.append((url.rsplit("/", 1)[-1], params))
        if url.endswith("/stations"):
            return Reponse([
                {"code_station": c, "code_site": c[:8],
                 "libelle_station": f"st {c}"}
                for c in params["code_station"].split(",")])
        return Reponse([{"code_site": s, "surface_bv": 850.0,
                         "altitude_site": 324.0}
                        for s in params["code_site"].split(",")])
    monkeypatch.setattr(hubeau, "_get_retry", faux_get)

    codes = [f"K{i:07d}02" for i in range(150)] + ["pas un code"]
    fiches = hubeau.fetch_referential(codes)
    assert [ep for ep, _ in vus] == ["stations", "sites", "stations", "sites"]
    assert len(vus[0][1]["code_station"].split(",")) == 100
    assert "surface_bv" in vus[1][1]["fields"]
    assert len(fiches) == 150 and "pas un code" not in fiches
    f = fiches["K000000002"]
    assert set(f) == set(hubeau.REFERENTIAL_FIELDS)
    assert f["libelle_station"] == "st K000000002"
    assert (f["surface_bv"], f["altitude_site"]) == (850.0, 324.0)
    assert f["x_lambert93"] is None        # pas de position, rien à calculer


# Quatre stations du RRSE aux extrémités du réseau, telles que Hub'Eau les
# publie en Lambert 93 (code_projection 26), lues le 2026-12-02.
REPERES_L93 = [
    # Bretagne : l'Aber Wrac'h au Drennec
    ("J320571001", -4.361625222, 48.531278249, 157265.0, 6850989.0),
    # Corse : le Bevinco à Olmeta-di-Tuda
    ("Y731000301", 9.379983664, 42.603210511, 1223690.0, 6188224.0),
    # Pas-de-Calais : la Hem à Tournehem-sur-la-Hem
    ("E430601001", 2.029735836, 50.800549828, 631468.7462248, 7078651.9376619),
    # Pyrénées-Orientales : le Mondony à Amélie-les-Bains-Palalda
    ("Y024521001", 2.668843141, 42.468298184, 672725.1, 6152105.572),
]


@pytest.mark.parametrize("code, lon, lat, x, y", REPERES_L93)
def test_le_lambert_93_retrouve_celui_de_hubeau(code, lon, lat, x, y):
    """Le Lambert 93 que le service calcule depuis la longitude et la
    latitude est celui que Hub'Eau publie, au centimètre : vérifié sur
    les 227 stations du RRSE en code 26 (5 mm d'écart au plus), et tenu
    ici sur les quatre coins du réseau."""
    cx, cy = hubeau.lambert93(lon, lat)
    assert abs(cx - x) < 0.02 and abs(cy - y) < 0.02, code


def test_le_lambert_93_ne_relaie_pas_un_autre_systeme():
    """`O347000101` est publiée par Hub'Eau en Lambert II étendu
    (code_projection 5, y = 1 896 653). Calculé depuis sa longitude et sa
    latitude, son Lambert 93 la remet dans l'Aveyron. L'origine de la
    projection retombe exactement sur ses coordonnées décalées."""
    assert hubeau.lambert93(3.0, 46.5) == (700000.0, 6600000.0)
    x, y = hubeau.lambert93(2.8099986, 44.070217218)
    assert (round(x), round(y)) == (684780, 6330153)

