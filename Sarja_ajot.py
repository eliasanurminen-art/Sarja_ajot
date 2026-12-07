"""
Sarja_ajot.py – 100 satunnaisverkon vertailuajo: Sykli-Analysoija (Kandi4.0) vs. EPANET (EPyT_malli)
=====================================================================================================
Ohjelma
  1) luo Puun_istutus1.0:lla (PI) verkon jokaisella siemenluvulla (oletus 1–100),
  2) ratkaisee verkon EPANETilla EPyT_mallin (Em) kautta,
  3) ratkaisee saman verkon Kandi4.0:lla (SA),
  4) vertaa tilavuusvirtoja (SML:t ja koko verkko) sekä kirjaa laskenta-ajat,
  5) tallentaa ajot ja keskiarvot Excel-tiedostoon.

Painekorkeuksia ja painehäviöitä ei vertailla (ero johtuu kitkakertoimen laskentatavasta, luku 3.5).
Kaikki kolme ohjelmaa on oltava samassa kansiossa tämän tiedoston kanssa.
"""
import contextlib
import importlib.util
import io
import os
import sys
import time

import numpy as np
import pandas as pd

KANSIO = os.path.dirname(os.path.abspath(__file__))
SIEMENET = range(1, 101)              # ajettavat siemenluvut
EXCEL = os.path.join(KANSIO, "Vertailuajot_100.xlsx")
TOISTOT = 5                           # aikamittauksen toistot, ajaksi mediaani
TULOSTA_SA = False                    # SA:n välitulostukset (False = mitataan pelkkä laskenta)


def lataa_moduuli(nimi: str, tiedosto: str):
    """Lataa Python-tiedoston moduuliksi (tiedostonimissä on pisteitä, joten tavallinen import ei toimi)."""
    spec = importlib.util.spec_from_file_location(nimi, os.path.join(KANSIO, tiedosto))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nimi] = mod               # dataclassit vaativat moduulin rekisteröinnin
    spec.loader.exec_module(mod)
    return mod


PI = lataa_moduuli("puun_istutus", "Puun_istutus1.0.py")
EM = lataa_moduuli("epyt_malli", "EPyT_malli.py")
K4 = lataa_moduuli("kandi4", "Kandi4.0.py")
# Alkuperäiset funktiot talteen, koska ne korvataan jokaisessa ajossa saman verkon parametreilla
_K4_LUE, _K4_ALKU, _K4_VESI = K4.lue_verkko, K4.Alkuarvaus, K4.veden_ominaisuudet


def aja_sa(a: dict):
    """Ajaa Kandi4.0:n (SA) Em:n alkutiedoilla (sama kulutus, lämpötila, paine ja ξ kuin EPANETissa).
    Palauttaa tilavuusvirrat, iteraatioiden määrän, max|F|:n ja laskenta-ajan [ms]."""
    q = float(a["kulutus"][a["kulutus"] > 0][0])
    K4.TULOSTA = TULOSTA_SA                       # välitulostukset pois aikamittauksesta
    K4.Q_KULUTUS = q; K4.P_JUURI = a["P_juuri"]; K4.T_VESI = a["T_C"] + 273.15; K4.XI_PAIKALLIS = a["xi"]
    K4.lue_verkko = lambda: _K4_LUE(a["tiedosto"])
    K4.Alkuarvaus = lambda e, n, kul_, q_kulutus=None: _K4_ALKU(e, n, kul_, q)
    K4.veden_ominaisuudet = lambda T=None, P=None: _K4_VESI(a["T_C"] + 273.15, a["P_juuri"])
    loki = io.StringIO()
    with contextlib.redirect_stdout(loki):          # SA:n välitulostukset lokiin
        Q_features, _, _ = K4.main()
    rivit = loki.getvalue().splitlines()
    supp = next(r for r in rivit if r.startswith("Suppeni"))      # "Suppeni n iteraatiolla: max|F| = x m ..."
    n_iter = int(supp.split()[1])
    max_F = float(supp.split("=")[1].split()[0])
    aika = float(next(r for r in rivit if r.startswith("Laskenta-aika")).split(":")[1].split()[0])
    return Q_features[:, 6], n_iter, max_F, aika


def yksi_ajo(siemen: int, sml_maara: int | None = None) -> dict:
    """Luo verkon siemenluvulla, ratkaisee sen molemmilla malleilla ja palauttaa vertailun tunnusluvut.
    sml_maara = syklien määrä (None = PI:n oletus SML_MAARA)."""
    with contextlib.redirect_stdout(io.StringIO()):
        PI.luo_verkko(seed=siemen, tallenna=True, sml_maara=sml_maara or PI.SML_MAARA)    # kirjoittaa network_data.npz
        a = EM.lue_alkutiedot(EM.TIEDOSTO)
        inp = EM.kirjoita_inp(a, EM.INP_TIEDOSTO)
    # Ajat ovat lyhyitä ja vaihtelevat ajosta toiseen, joten molemmat mallit ajetaan
    # TOISTOT kertaa ja laskenta-ajaksi otetaan mediaani.
    ep_ajot = [EM.aja_epyt_simulointi(a, inp) for _ in range(TOISTOT)]
    sa_ajot = [aja_sa(a) for _ in range(TOISTOT)]
    ep = ep_ajot[0]
    Q_sa, n_iter, max_F, _ = sa_ajot[0]
    aika_sa = float(np.median([r[3] for r in sa_ajot]))
    ep_aika_sim = float(np.median([r["aika_sim"] for r in ep_ajot]))
    ep_aika = float(np.median([r["aika"] for r in ep_ajot]))

    Q_ep = ep["Q"]
    dQ = np.abs(Q_sa - Q_ep)
    mukana = np.abs(Q_ep) >= EM.Q_RAJA               # lähes virrattomat linkit pois suhteellisesta erosta
    rel = np.where(mukana, dQ / np.maximum(np.abs(Q_ep), 1e-12), 0.0) * 100
    sml = np.asarray(a["sml"])
    rel_sml = dQ[sml] / np.abs(Q_ep[sml]) * 100

    return {
        "Siemen": siemen,
        "Solmuja": a["n_solmut"],
        "Linkkejä": len(a["edges"]),
        "SML:iä": len(sml),
        "Kuluttajia": int((a["kulutus"] > 0).sum()),
        "SA iteraatiot": n_iter,
        "SA max|F| [m]": max_F,
        "Q SML keskiarvo SA [m3/s]": Q_sa[sml].mean(),
        "Q SML keskiarvo EPANET [m3/s]": Q_ep[sml].mean(),
        "SML Q-ero keskiarvo [%]": rel_sml.mean(),
        "SML Q-ero suurin [%]": rel_sml.max(),
        "Verkko Q-ero keskiarvo [%]": rel[mukana].mean(),
        "Verkko Q-ero suurin [%]": rel.max(),
        "Verkko Q suurin abs. ero [m3/s]": dQ.max(),
        "Lähes virrattomia linkkejä": int((~mukana).sum()),
        "SA laskenta-aika [ms]": aika_sa,
        "EPANET laskenta-aika [ms]": ep_aika_sim * 1000,
        "EPANET + lataus [ms]": ep_aika * 1000,
    }


def main():
    os.chdir(KANSIO)
    tulokset, virheet = [], []
    t0 = time.perf_counter()
    for s in SIEMENET:
        try:
            r = yksi_ajo(s)
            tulokset.append(r)
            print(f"siemen {s:3d}: {r['Solmuja']:4d} solmua, {r['SML:iä']} SML, {r['SA iteraatiot']} it., "
                  f"Q-ero ka {r['Verkko Q-ero keskiarvo [%]']:.4f} %, SA {r['SA laskenta-aika [ms]']:.1f} ms, "
                  f"EPANET {r['EPANET laskenta-aika [ms]']:.1f} ms")
        except Exception as e:                       # esim. iteraatio ei suppene -> kirjataan ja jatketaan
            virheet.append({"Siemen": s, "Virhe": f"{type(e).__name__}: {e}"})
            print(f"siemen {s:3d}: VIRHE {type(e).__name__}: {e}")
    print(f"\nAjoja {len(tulokset)} onnistui, {len(virheet)} epäonnistui, kesto {time.perf_counter() - t0:.0f} s")

    df = pd.DataFrame(tulokset)
    yhteenveto = df.drop(columns="Siemen").agg(["mean", "min", "max", "std"]).T
    yhteenveto.columns = ["Keskiarvo", "Pienin", "Suurin", "Keskihajonta"]
    print("\nKeskiarvot:\n", yhteenveto["Keskiarvo"].to_string())
    df.to_pickle(os.path.join(KANSIO, "vertailuajot.pkl"))
    pd.DataFrame(virheet).to_pickle(os.path.join(KANSIO, "vertailuajot_virheet.pkl"))
    with pd.ExcelWriter(EXCEL) as xw:                # yksinkertainen tallennus; muotoiltu versio tehdään erikseen
        df.to_excel(xw, sheet_name="Ajot", index=False)
        yhteenveto.to_excel(xw, sheet_name="Yhteenveto")
        if virheet:
            pd.DataFrame(virheet).to_excel(xw, sheet_name="Virheet", index=False)
    print(f"Tallennettu {EXCEL}")


if __name__ == "__main__":
    main()
