# Copyright 2021-2026 Louis Héraut <louis.heraut@inrae.fr>*1
#
# *1 INRAE, UR RiverLy, Villeurbanne, France
#
# This file is part of the card-api service.
#
# card-api is free software: you can redistribute it and/or modify it
# under the terms of the license in the LICENSE file of this repository.

"""Résout CARD_REF et STASE_REF en identifiants de commit, à la
construction de l'image.

Le numéro de version d'un paquet ne suffit pas à dire ce qui tourne :
quand la ref est une branche, quinze commits successifs annoncent tous
le même numéro. L'identifiant de commit, lui, désigne un état et un
seul. Le service le publie à côté du numéro, si bien qu'un résultat
reste reproductible même si l'image a été construite depuis `main`.

On garde le hash COMPLET, et pas une version abrégée : pour un dépôt
git, l'identifiant pérenne Software Heritage d'une révision est
`swh:1:rev:` suivi de ce hash exact (SWH calcule ses identifiants de
révision comme git). Le service peut donc publier un SWHID citable sans
appeler la moindre API, il suffit que le dépôt ait été archivé une fois
pour que le lien résolve.

Le commit de card-api lui-même ne se résout pas ainsi : son code vient
du dossier de construction, pas de GitHub. Celui qui construit le donne
par `API_COMMIT` (`make refs`), et seulement si ce dossier est
exactement ce commit. Il n'est retenu que s'il a la forme d'un hash
complet.

Écrit un JSON sur la sortie standard. Une résolution qui échoue (réseau,
quota GitHub) donne `null` : le service démarre quand même, il annoncera
seulement le numéro de version.
"""

import datetime as dt
import json
import os
import re
import urllib.request

OWNER = "lou-heraut"
TIMEOUT = 15


def resolve(repo, ref):
    if not ref:
        return None
    url = f"https://api.github.com/repos/{OWNER}/{repo}/commits/{ref}"
    try:
        req = urllib.request.Request(
            url, headers={"Accept": "application/vnd.github+json",
                          "User-Agent": "card-api-build"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.load(r)["sha"]
    except Exception:
        return None


def main():
    out = {}
    for key, repo in (("card", "card"), ("stase", "stase")):
        ref = os.environ.get(f"{key.upper()}_REF")
        out[key] = {"ref": ref, "commit": resolve(repo, ref)}
    commit = os.environ.get("API_COMMIT", "")
    out["api"] = {"commit": commit if re.fullmatch(r"[0-9a-f]{40}", commit)
                  else None}
    # L'instant de construction identifie l'image ENTIÈRE, dépendances
    # comprises, sans avoir à les énumérer : une reconstruction tire
    # peut-être un numpy plus récent, ou change la valeur d'une bascule
    # d'environnement, deux choses qui modifient un résultat sans
    # modifier un commit. C'est ce qui entre dans la clé du second étage
    # de cache, et c'est aussi le seul ingrédient d'identité qui ne
    # peut pas échouer : il s'écrit localement, sans réseau, là où la
    # résolution des commits peut rendre `null`.
    out["built_at"] = (dt.datetime.now(dt.timezone.utc)
                       .replace(microsecond=0).isoformat())
    print(json.dumps(out))


if __name__ == "__main__":
    main()
