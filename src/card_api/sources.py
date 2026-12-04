# Copyright 2026      Louis Héraut <louis.heraut@inrae.fr>*1
#
# *1 INRAE, UR RiverLy, Villeurbanne, France
#
# This file is part of the card-api service.
#
# card-api is free software: you can redistribute it and/or modify it
# under the terms of the license in the LICENSE file of this repository.

"""Les sources de données, et ce que chacune dit d'elle-même.

**Essai de la branche `lab/sources`**, préparé dans `../card-api-lab/`
(`dev/plans/2026-12-04_architecture.md`). Rien ici n'est décidé.

Le service ne connaissait qu'une source, Hub'Eau, écrite en dur à quatre
endroits : la phrase `SOURCE`, les droits, la lecture dans
`pipeline.chroniques` et le refus des fiches qui ne prennent pas `Q`. Une
source rassemble ces quatre choses, et la chaîne demande à la source au
lieu de supposer Hub'Eau.

Deux sortes de sources :

- **Hub'Eau**, vivante : sa lecture, son cache, sa fraîcheur et son pool
  restent ceux du service, inchangés. `HUBEAU` ne fait que les nommer.
- **Le magasin**, des sources figées ou à fin révisée, écrites hors du
  service par un producteur, sous une forme commune : un dossier par
  source (`CARD_API_STORE/<source>/<version>/`) avec un manifeste, un
  référentiel, une série par station et son empreinte. Le service ne
  connaît aucune de ces sources par son nom : le manifeste dit tout. Ni
  cache de chroniques ni pool, la donnée est déjà sur le disque.

Les sources d'ensemble (un membre par colonne) sont refusées tant que
stase ne réunit pas plusieurs colonnes d'identifiant à l'extraction
(message de card-api-lab à stase, 2026-12-04).
"""

import json
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from . import cache, hubeau


class SourceInconnue(KeyError):
    """Le nom ne désigne aucune source."""


class PasDeSerie(ValueError):
    """La source ne couvre pas cette station. Fait stable : la station est
    omise, comme une station Hub'Eau sans débit publié."""


@dataclass(frozen=True)
class Source:
    """Ce que la chaîne demande à une source, et rien d'autre."""

    name: str
    title: str                 # la phrase `source` des réponses
    kind: str                  # live | frozen | revised-tail
    variables: tuple           # les entrées de card qu'elle fournit
    data_rights: dict          # le bloc `rights.data` des réponses
    members: tuple = ()        # vide : une série par station
    root: Path | None = field(default=None, compare=False)

    @property
    def live(self) -> bool:
        return self.kind == "live"

    # ── lecture ──────────────────────────────────────────────────────────

    def read(self, station: str, max_age: float | None) -> pd.DataFrame:
        """La chronique entière, `code_station, date` puis les variables."""
        if self.live:
            return hubeau.fetch_chronicle(station, max_age=max_age)
        code = self._code(station)
        if code is None:
            raise PasDeSerie(f"la source {self.name} ne couvre pas "
                             f"{station!r}")
        df = pq.read_table(self.root / "series" / f"{code}.parquet").to_pandas()
        df["date"] = pd.to_datetime(df["date"])
        df = df[["date", *self.variables]].astype(
            {v: "float64" for v in self.variables})
        df.insert(0, "code_station", station)
        return df

    def stored_fingerprint(self, station: str) -> str | None:
        """L'empreinte de la série gardée, sans la relire."""
        if self.live:
            return hubeau.stored_fingerprint(station)
        code = self._code(station)
        return None if code is None else _empreintes(self.root).get(code)

    def is_fresh(self, station: str, max_age: float | None) -> bool:
        """Une source du magasin est toujours à jour : c'est son producteur
        qui la remplace, pas le service qui la relit."""
        return cache.is_fresh(station, max_age) if self.live else True

    def fetched_at(self, stations) -> str | None:
        """La date de lecture de la donnée. Pour le magasin, celle de sa
        production, la même pour toutes les stations."""
        if self.live:
            return None          # la chaîne garde sa propre règle
        return _manifeste(self.root).get("produced_at")

    def describe(self) -> dict:
        """Ce que `/v1/sources` publie de la source."""
        out = {"name": self.name, "title": self.title, "kind": self.kind,
               "variables": list(self.variables),
               "members": list(self.members) or None,
               "rights": self.data_rights}
        if not self.live:
            m = _manifeste(self.root)
            out.update(period=m.get("period"), doi=m.get("doi"),
                       produced_at=m.get("produced_at"))
        return out

    def _code(self, station: str) -> str | None:
        return _codes(self.root).get(station)


HUBEAU = Source(
    name="hubeau",
    title="Hub'Eau hydrométrie (eaufrance, Licence Ouverte), QmnJ en m³/s",
    kind="live",
    variables=("Q",),
    data_rights={"source": "Hub'Eau (eaufrance)",
                 "license": "Licence Ouverte / Etalab 2.0",
                 "url": "https://hubeau.eaufrance.fr/"},
)


# ── Le magasin ─────────────────────────────────────────────────────────

def store_dir() -> Path | None:
    """Le magasin, s'il est configuré. Sans lui, Hub'Eau reste seul."""
    chemin = os.environ.get("CARD_API_STORE")
    return Path(chemin) if chemin else None


@lru_cache(maxsize=None)
def _manifeste(root: Path) -> dict:
    return json.loads((root / "manifest.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def _codes(root: Path) -> dict:
    """`code_station` (Hydro3) vers le nom du fichier de série. Une station
    que la source ne relie pas sûrement à un code Hydro3 n'y est pas."""
    st = pd.read_parquet(root / "stations.parquet")
    st = st[st["code_station"].notna() & (st["code_station"] != "")]
    if "resolution" in st:
        st = st[st["resolution"].isin(["explore2", "hubeau"])]
    return dict(zip(st["code_station"], st["code"]))


@lru_cache(maxsize=None)
def _empreintes(root: Path) -> dict:
    df = pd.read_parquet(root / "fingerprints.parquet")
    return dict(zip(df["code"], df["fingerprint"]))


def _du_magasin(root: Path) -> Source:
    m = _manifeste(root)
    membres = tuple((m.get("members") or {}).get("names") or ())
    data_rights = {"source": m.get("title"), "license": m.get("license")}
    if m.get("doi"):
        data_rights["url"] = f"https://doi.org/{m['doi']}"
    return Source(name=m["source"], title=m.get("title", m["source"]),
                  kind=m.get("kind", "frozen"),
                  variables=tuple(m["variables"]),
                  data_rights=data_rights, members=membres, root=root)


def available() -> dict[str, Source]:
    """Toutes les sources : Hub'Eau, puis celles du magasin, dans la
    dernière version de chacune (le nom de dossier le plus grand)."""
    out = {HUBEAU.name: HUBEAU}
    racine = store_dir()
    if racine is None or not racine.is_dir():
        return out
    for dossier in sorted(p for p in racine.iterdir() if p.is_dir()):
        versions = sorted(v for v in dossier.iterdir()
                          if (v / "manifest.json").is_file())
        if versions:
            s = _du_magasin(versions[-1])
            out.setdefault(s.name, s)
    return out


def get(name: str | None) -> Source:
    sources = available()
    try:
        return sources[name or HUBEAU.name]
    except KeyError:
        raise SourceInconnue(
            f"source inconnue : {name!r}. Sources disponibles : "
            f"{', '.join(sources)} (/v1/sources)") from None
