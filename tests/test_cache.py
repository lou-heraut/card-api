"""Le disque du service : fraîcheur, aller-retour, écriture atomique.

Ces tests ne touchent pas au réseau : `cache.py` ne connaît que des
fichiers.
"""

import os
import threading
import time

import numpy as np
import pandas as pd

from card_api import cache


def _copie(tmp_path, station="K0550010", contenu=b"x"):
    """Une copie en cache, posée là où le cache l'attend.

    Le nom se demande à `cache.chronicle_path` et ne se fabrique pas ici :
    il porte une marque de format, et un test qui recopierait la règle
    cesserait de vérifier le vrai chemin le jour où elle change.
    """
    f = cache.chronicle_path(station)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(contenu)
    return f


def test_la_fraicheur_respecte_la_duree_de_vie(monkeypatch, tmp_path):
    """Un seul critère de fraîcheur, posé à un seul endroit.

    Le routage des demandes et le téléchargement appellent tous les deux
    `is_fresh` : s'ils jugeaient chacun de leur côté, une demande annoncée
    immédiate pourrait partir pour une minute de téléchargements.
    """
    monkeypatch.setenv("CARD_API_DATA", str(tmp_path))
    f = _copie(tmp_path)
    assert cache.is_fresh("K0550010")
    vieux = time.time() - cache.MAX_AGE_DAYS * 86400 - 10
    os.utime(f, (vieux, vieux))
    assert not cache.is_fresh("K0550010")
    assert not cache.is_fresh("K9999999")           # jamais téléchargée


def test_la_requete_peut_exiger_plus_frais(monkeypatch, tmp_path):
    """`max_age` est un nombre de JOURS, et `0` n'est pas l'absence.

    Confondre les deux servirait une copie à qui demande explicitement une
    lecture neuve, ce qui est exactement le contraire de ce qu'il demande.
    """
    monkeypatch.setenv("CARD_API_DATA", str(tmp_path))
    f = _copie(tmp_path)
    vieux = time.time() - 10 * 86400                # copie de dix jours
    os.utime(f, (vieux, vieux))
    assert cache.is_fresh("K0550010")               # défaut : plus large
    assert cache.is_fresh("K0550010", max_age=30)
    assert not cache.is_fresh("K0550010", max_age=2)

    os.utime(f, None)                               # copie de l'instant
    assert cache.is_fresh("K0550010", max_age=1)
    assert not cache.is_fresh("K0550010", max_age=0)


def test_la_date_de_collecte_est_celle_du_fichier(monkeypatch, tmp_path):
    """C'est ce que le service publie sous `data_fetched_at` : quand la
    donnée a été lue CHEZ HUB'EAU, pas quand le calcul a tourné."""
    monkeypatch.setenv("CARD_API_DATA", str(tmp_path))
    assert cache.collected_at("K0550010") is None
    f = _copie(tmp_path)
    instant = time.time() - 3600
    os.utime(f, (instant, instant))
    date = cache.collected_at("K0550010")
    assert date.endswith("+00:00")
    assert abs(pd.Timestamp(date).timestamp() - instant) < 1


def test_l_aller_retour_garde_les_types(monkeypatch, tmp_path):
    """Un code de station tout-numérique relu en int64 ne serait plus
    détecté comme identifiant de série, la détection se faisant par
    type : la chronique perdrait son identité en passant par le cache."""
    monkeypatch.setenv("CARD_API_DATA", str(tmp_path))
    df = pd.DataFrame({
        "code_station": "0123456789",
        "date": pd.date_range("2020-01-01", periods=5, freq="D"),
        "Q": [1.5, 2.5, 3.5, 4.5, 5.5],
    })
    cache.store_chronicle("0123456789", df)
    relu = cache.load_chronicle("0123456789")
    assert not pd.api.types.is_integer_dtype(relu["code_station"])
    assert relu["code_station"].iloc[0] == "0123456789"
    assert pd.api.types.is_datetime64_any_dtype(relu["date"])
    assert relu["Q"].tolist() == df["Q"].tolist()


def test_l_ecriture_est_atomique_et_dans_le_bon_format(monkeypatch, tmp_path):
    """Deux demandes simultanées sur la même station peuvent télécharger
    deux fois, c'est du gaspillage acceptable ; lire un fichier à moitié
    écrit ne l'est pas. D'où le temporaire puis le renommage, et la
    vérification qu'il ne reste rien derrière.

    La signature du fichier est vérifiée parce qu'un format qui change sans
    que la marque du nom change serait une régression invisible : les copies
    resteraient trouvées, et relues de travers.
    """
    monkeypatch.setenv("CARD_API_DATA", str(tmp_path))
    df = pd.DataFrame({"code_station": "K0550010",
                       "date": pd.date_range("2020-01-01", periods=3),
                       "Q": [1.0, 2.0, 3.0]})
    cache.store_chronicle("K0550010", df)

    assert cache.chronicle_path("K0550010").read_bytes()[:4] == b"PAR1"
    assert sorted(p.name for p in cache.chronicles_dir().iterdir()) \
        == [cache.chronicle_path("K0550010").name]


def test_l_empreinte_survit_a_l_aller_retour_par_le_cache(monkeypatch,
                                                          tmp_path):
    """**Le défaut que le passage en Parquet corrige**, trouvé le
    2026-09-19.

    L'empreinte hache les octets des colonnes : elle identifie l'état de la
    source, et c'est sur elle que reposent la citabilité d'un export et la
    clé du second étage. Or l'aller-retour par un CSV perdait le dernier
    bit de 16 % des valeurs (1 ulp, 2,5e-16), si bien que la MÊME chronique
    portait deux empreintes selon qu'elle venait du réseau ou du disque.
    Trois conséquences : un client voyait deux empreintes pour une donnée
    identique, la clé du second étage changeait après chaque
    rafraîchissement, et un résultat n'était pas reproductible au bit près
    selon l'état du cache.
    """
    monkeypatch.setenv("CARD_API_DATA", str(tmp_path))
    from card_api import hubeau

    rng = np.random.default_rng(0)
    dates = pd.date_range("1990-01-01", periods=3000, freq="D")
    frais = pd.DataFrame({"code_station": "K0550010", "date": dates,
                          "Q": rng.lognormal(2, 0.4, len(dates))})

    cache.store_chronicle("K0550010", frais)
    relu = cache.load_chronicle("K0550010")

    assert hubeau.fingerprint(relu) == hubeau.fingerprint(frais)
    assert relu["Q"].to_numpy().tobytes() == frais["Q"].to_numpy().tobytes()
    assert relu.equals(frais)


def test_le_pied_porte_l_empreinte_qu_on_recalculerait(monkeypatch,
                                                       tmp_path):
    """**Ce sur quoi repose une demande tout en cache.**

    Elle ne relit plus la chronique : elle prend l'empreinte écrite dans
    le pied du fichier au téléchargement (`pipeline._deja_servies`). Si
    celle-ci différait de l'empreinte de la chronique relue, la même
    donnée porterait deux empreintes selon le chemin, et deux clés de
    série : le défaut corrigé le 2026-09-19 reviendrait par une autre
    porte. On passe par le vrai téléchargement, valeurs absentes et
    flottants quelconques compris.
    """
    monkeypatch.setenv("CARD_API_DATA", str(tmp_path))
    from card_api import hubeau

    rng = np.random.default_rng(1)
    dates = pd.date_range("1970-01-01", periods=20_000, freq="D")
    lignes = [{"code_station": "K0550010",
               "date_obs_elab": d.strftime("%Y-%m-%d"),
               "resultat_obs_elab": None if i % 97 == 0 else float(v)}
              for i, (d, v) in enumerate(
                  zip(dates, rng.lognormal(8, 1.2, len(dates))))]
    monkeypatch.setattr(hubeau, "_fetch_all", lambda url, params: lignes)

    servie = hubeau.fetch_chronicle("K0550010")
    gardee = hubeau.stored_fingerprint("K0550010")

    assert gardee is not None
    assert gardee == hubeau.fingerprint(servie)
    assert gardee == hubeau.fingerprint(cache.load_chronicle("K0550010"))


def test_une_empreinte_d_une_autre_version_est_ignoree(monkeypatch,
                                                       tmp_path):
    """Si l'algorithme change, son préfixe change (`FINGERPRINT_VERSION`) :
    l'empreinte gardée n'est plus servie, et la demande relit et signe."""
    monkeypatch.setenv("CARD_API_DATA", str(tmp_path))
    from card_api import hubeau

    df = pd.DataFrame({"code_station": "K0550010",
                       "date": pd.date_range("2020-01-01", periods=3),
                       "Q": [1.0, 2.0, 3.0]})
    cache.store_chronicle("K0550010", df, hubeau.fingerprint(df))
    assert hubeau.stored_fingerprint("K0550010") == hubeau.fingerprint(df)

    monkeypatch.setattr(hubeau, "FINGERPRINT_VERSION", "v9")
    assert hubeau.stored_fingerprint("K0550010") is None
    cache.store_chronicle("K0550011", df)                  # sans empreinte
    assert cache.chronicle_fingerprint("K0550011") is None


def test_le_registre_avance_la_date_et_compte_les_lectures(monkeypatch,
                                                          tmp_path):
    """Trois faits par entrée, dont deux qu'un fichier seul ne porterait pas.

    Le compte est la raison d'être de la table : le journal d'usage
    enregistre le NOMBRE de stations d'une requête, jamais leurs codes,
    donc « quelles entrées sont les plus consultées » ne se dérive de rien
    d'autre.
    """
    monkeypatch.setenv("CARD_API_DATA", str(tmp_path))
    assert cache.last_read("K0550010") is None
    assert cache.read_age("K0550010") is None
    assert cache.read_count("K0550010") == 0

    cache.mark_read("K0550010")
    date1, n1 = cache._ligne("K0550010")
    assert n1 == 1
    assert cache.read_age("K0550010") < 5
    assert cache.last_read("K0550010").endswith("+00:00")
    assert (tmp_path / "cache.db").exists()

    time.sleep(0.01)                                # horloge, pas patience
    cache.mark_read("K0550010")
    date2, n2 = cache._ligne("K0550010")
    assert date2 > date1                            # la date avance
    assert n2 == 2                                  # et le compte monte

    cache.forget("K0550010")                        # la copie est évincée
    assert cache.last_read("K0550010") is None      # le registre la suit
    assert cache.read_count("K0550010") == 0


def test_une_demande_marque_la_lecture_un_rafraichissement_non(monkeypatch,
                                                              tmp_path):
    """La distinction sur laquelle repose toute l'éviction.

    Le rafraîchissement périodique réécrit les copies, donc écrase leur
    date de collecte. S'il marquait aussi les lectures, toutes les entrées
    paraîtraient consultées en permanence et rien ne sortirait jamais du
    cache : la station que personne n'a jamais redemandée resterait là
    pour toujours.
    """
    monkeypatch.setenv("CARD_API_DATA", str(tmp_path))
    from card_api import hubeau

    brut = [{"code_station": "K0550010", "date_obs_elab": "1990-01-01",
             "resultat_obs_elab": 272000.0}]
    monkeypatch.setattr(hubeau, "_fetch_all", lambda url, params: brut)

    hubeau.fetch_chronicle("K0550010", refresh=True)
    assert cache.is_fresh("K0550010")                 # la copie est là
    assert cache.last_read("K0550010") is None        # personne ne l'a lue

    hubeau.fetch_chronicle("K0550010")                # servie depuis le cache
    assert cache.last_read("K0550010") is not None
    # Et la comptabilité ne salit pas les données : `chroniques/` garde une
    # entrée par fichier, le registre vit dans `cache.db`.
    assert [p.name for p in cache.chronicles_dir().iterdir()] \
        == [cache.chronicle_path("K0550010").name]

    # Une demande qui doit télécharger marque aussi : on vient de la
    # payer, elle ne doit pas passer pour jamais lue.
    cache.chronicle_path("K0550010").unlink()
    cache.forget("K0550010")
    hubeau.fetch_chronicle("K0550010")
    assert cache.last_read("K0550010") is not None


def test_une_copie_au_format_perime_est_traitee_comme_absente(monkeypatch,
                                                              tmp_path):
    """Le cas n'est pas théorique : des copies d'avant le renommage
    `id` → `code_station` du 2026-07-28 existent encore sur des disques.

    Servie telle quelle, une telle copie ne donne pas une erreur claire
    mais un 422 sur des « dates dupliquées », le moteur ne reconnaissant
    aucune colonne identifiante et prenant deux cents stations pour une
    seule série. Tant que les copies vivaient un jour, le cas s'effaçait de
    lui-même ; l'âge accepté étant passé au mois, il peut durer.
    """
    monkeypatch.setenv("CARD_API_DATA", str(tmp_path))
    ancienne = pd.DataFrame({"id": ["K0550010"] * 3,
                             "date": pd.date_range("1990-01-01", periods=3),
                             "Q": [1.0, 2.0, 3.0]})
    ancienne.to_csv(cache.chronicle_path("K0550010"), index=False,
                    compression="gzip")
    assert cache.is_fresh("K0550010")                  # elle est là, fraîche
    assert cache.load_chronicle("K0550010") is None    # et inutilisable
    assert not cache.chronicle_path("K0550010").exists()

    # ... donc une demande la retélécharge au lieu d'échouer
    from card_api import hubeau
    monkeypatch.setattr(hubeau, "_fetch_all", lambda url, params: [
        {"code_station": "K0550010", "date_obs_elab": "1990-01-01",
         "resultat_obs_elab": 272000.0}])
    df = hubeau.fetch_chronicle("K0550010")
    assert list(df.columns) == ["code_station", "date", "Q"]


def test_une_copie_d_un_format_plus_ancien_n_est_pas_servie(monkeypatch,
                                                            tmp_path):
    """La marque de format est dans le NOM, donc une copie écrite par un
    client plus ancien n'est même pas trouvée : inoffensive par
    construction, là où un contrôle de contenu attraperait un cas et
    laisserait passer le suivant.

    L'éviction la ramasse sans attendre le délai de lecture : elle ne peut
    plus être servie, donc la garder ne fait que prendre de la place.
    """
    monkeypatch.setenv("CARD_API_DATA", str(tmp_path))
    ancienne = cache.chronicles_dir() / "K0550010.csv.gz"
    ancienne.write_bytes(b"x")

    assert not cache.is_fresh("K0550010")            # pas trouvée
    assert cache.cached_stations() == ["K0550010"]   # mais à rafraîchir
    assert cache.evict(10_000)["chroniques"] == 1    # et effacée d'office
    assert not ancienne.exists()


def test_deux_fils_n_ecrivent_pas_dans_le_meme_temporaire(monkeypatch,
                                                          tmp_path):
    """Le sémaphore de calcul laisse passer deux demandes à la fois, et
    elles peuvent porter sur la même entrée.

    Avec un temporaire nommé du seul processus, les deux fils ouvraient le
    même fichier, donc le tronquaient l'un pour l'autre, et la cible
    pouvait recevoir un parquet illisible. Aucune réponse n'en serait
    fausse, un fichier abîmé se relisant comme une absence, mais on aurait
    payé un calcul pour rien.
    """
    monkeypatch.setenv("CARD_API_DATA", str(tmp_path))
    cible = cache.series_path("meme-cle")
    noms = []
    # Les quatre fils doivent être VIVANTS en même temps : l'identifiant de
    # fil est unique parmi les vivants et se recycle ensuite, ce qui est
    # exactement la garantie dont l'écriture a besoin. Sans barrière, les
    # fils mouraient trop vite et deux d'entre eux recevaient le même
    # identifiant, ce qui ne prouvait rien.
    barriere = threading.Barrier(4)

    def prend_un_nom():
        barriere.wait()
        noms.append(cache._temporaire(cible).name)

    fils = [threading.Thread(target=prend_un_nom) for _ in range(4)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    assert len(set(noms)) == 4                  # un par fil vivant
    assert all(n.endswith(".tmp") for n in noms)
