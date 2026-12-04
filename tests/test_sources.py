"""Les sources du magasin, à côté de Hub'Eau (essai de la branche
`lab/sources`, préparé dans `../card-api-lab/`).

Un magasin minuscule est écrit dans un dossier temporaire, sous la forme
que décrit `card_api.sources` : un manifeste, un référentiel, une série
par station, leurs empreintes. Hub'Eau n'est pas appelé : une demande sur
une source du magasin ne doit jamais le toucher, ce que le premier test
vérifie en le faisant échouer s'il l'est.
"""

import json

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from card_api import hubeau, jobs, pipeline, sources
from card_api.main import app

client = TestClient(app)
PRODUIT = "2026-12-04T10:00:00+00:00"


def _ecrire(racine, nom, membres=None):
    out = racine / nom / "v1"
    (out / "series").mkdir(parents=True)
    codes = ["A000000001", "B000000002"]
    dates = pd.date_range("1990-01-01", "2019-12-31", freq="D")
    rng = np.random.default_rng(0)
    for code in codes:
        doy = dates.dayofyear.to_numpy()
        pluie = rng.gamma(0.6, 4.0, len(dates)).astype("float32")
        temp = (11 + 8 * np.sin(2 * np.pi * (doy - 110) / 365.25)).astype("float32")
        pq.write_table(pa.table({"date": pa.array(dates.date, type=pa.date32()),
                                 "R": pluie, "T": temp}),
                       out / "series" / f"{code}.parquet")
    pd.DataFrame({"code": codes, "code_station": codes}).to_parquet(
        out / "stations.parquet", index=False)
    pd.DataFrame({"code": codes,
                  "fingerprint": [f"sha256:{c.lower()}" for c in codes]}
                 ).to_parquet(out / "fingerprints.parquet", index=False)
    manifeste = {"source": nom, "title": f"Pluie d'essai ({nom})",
                 "kind": "frozen", "license": "etalab-2.0",
                 "period": ["1990-01-01", "2019-12-31"],
                 "variables": {"R": {"unit": "mm"}, "T": {"unit": "°C"}},
                 "members": membres, "produced_at": PRODUIT}
    (out / "manifest.json").write_text(json.dumps(manifeste))


@pytest.fixture(autouse=True)
def magasin(monkeypatch, tmp_path):
    racine = tmp_path / "store"
    _ecrire(racine, "pluie-test")
    _ecrire(racine, "ensemble-test", {"names": ["m01", "m02"]})
    monkeypatch.setenv("CARD_API_STORE", str(racine))

    def interdit(*a, **k):
        raise AssertionError("une source du magasin ne doit pas appeler Hub'Eau")
    monkeypatch.setattr(hubeau, "fetch_chronicle", interdit)
    return racine


def test_sources_liste_hubeau_puis_le_magasin():
    r = client.get("/v1/sources")
    assert r.status_code == 200
    noms = [s["name"] for s in r.json()["sources"]]
    assert noms[0] == "hubeau"
    assert {"pluie-test", "ensemble-test"} <= set(noms)
    pluie = next(s for s in r.json()["sources"] if s["name"] == "pluie-test")
    assert pluie["variables"] == ["R", "T"]
    assert pluie["produced_at"] == PRODUIT


def test_extract_sur_une_source_du_magasin():
    r = client.get("/v1/extract", params={
        "source": "pluie-test", "stations": "A000000001,B000000002",
        "cards": "RA,TA"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "Pluie d'essai (pluie-test)"
    assert body["rights"]["data"]["license"] == "etalab-2.0"
    assert body["data_fetched_at"] == PRODUIT
    assert body["stations"] == ["A000000001", "B000000002"]
    assert body["stations_omitted"] == []
    assert {row["code_station"] for row in body["data"]["RA"]} == {
        "A000000001", "B000000002"}
    assert all(row["RA"] > 0 for row in body["data"]["RA"]
               if row["RA"] is not None)


def test_tendance_sur_une_source_du_magasin():
    r = client.get("/v1/trend", params={
        "source": "pluie-test", "stations": "A000000001", "cards": "RA"})
    assert r.status_code == 200, r.text
    assert r.json()["source"] == "Pluie d'essai (pluie-test)"


def test_une_station_hors_de_la_source_est_omise():
    r = client.get("/v1/extract", params={
        "source": "pluie-test", "stations": "A000000001,Z999999999",
        "cards": "RA"})
    assert r.status_code == 200
    omises = r.json()["stations_omitted"]
    assert [(o["code_station"], o["reason"]) for o in omises] == [
        ("Z999999999", "no_series")]


def test_une_fiche_dont_la_source_ne_fournit_pas_les_entrees_est_refusee():
    r = client.get("/v1/extract", params={
        "source": "pluie-test", "stations": "A000000001", "cards": "QA"})
    assert r.status_code == 422
    assert "pluie-test" in r.json()["detail"]


def test_hubeau_refuse_toujours_les_fiches_sans_debit():
    r = client.get("/v1/extract", params={"stations": "K0550010", "cards": "RA"})
    assert r.status_code == 422
    assert "hubeau" in r.json()["detail"]


def test_une_source_inconnue_est_refusee_en_nommant_les_autres():
    r = client.get("/v1/extract", params={
        "source": "inconnue", "stations": "A000000001", "cards": "RA"})
    assert r.status_code == 422
    assert "hubeau" in r.json()["detail"]


def test_une_source_d_ensemble_est_refusee_pour_l_instant():
    r = client.get("/v1/extract", params={
        "source": "ensemble-test", "stations": "A000000001", "cards": "RA"})
    assert r.status_code == 422
    assert "ensemble" in r.json()["detail"]


def test_la_source_par_defaut_reste_hubeau():
    p = pipeline.normalise({"stations": ["K0550010"], "cards": ["QA"]})
    assert p["source"] == "hubeau"
    assert pipeline.rights()["data"] == sources.HUBEAU.data_rights


def test_un_job_gele_la_source_de_sa_demande(monkeypatch):
    vu = {}

    def submit(params, **kw):
        vu.update(params)
        return {"id": "j1", "status": "queued", "created": PRODUIT,
                "params": params}
    monkeypatch.setattr(jobs, "submit", submit)
    client.post("/v1/jobs", json={
        "endpoint": "extract", "source": "pluie-test",
        "stations": ["A000000001"], "cards": ["RA"]})
    assert vu.get("source") == "pluie-test"
