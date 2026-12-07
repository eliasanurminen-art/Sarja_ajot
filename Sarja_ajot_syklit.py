"""
Sarja_ajot_syklit.py – syklien määrän vaikutus laskenta-aikoihin
================================================================
Ajaa SA:n (Kandi4.0) ja EPANETin (EPyT_malli) vertailun 20 satunnaisverkolle
(siemenluvut 1–20) jokaisella syklimäärällä 40, 60, 80, 100 ja 120, eli yhteensä 100 ajoa.

Samalla siemenluvulla PI luo aina saman puumallin (sama linkkien ja solmujen määrä),
joten syklimäärien välinen ero johtuu vain lisättyjen SML:ien määrästä.
Tulokset tallennetaan tiedostoon vertailuajot_syklit.pkl; Excel-taulukko tehdään erikseen.
Yksittäisen ajon laskenta tehdään Sarja_ajot.py:n funktiolla yksi_ajo.
"""
import os
import time

import pandas as pd

import Sarja_ajot as S

SYKLIMAARAT = [40, 60, 80, 100, 120]
SIEMENET = range(1, 21)


def main():
    os.chdir(S.KANSIO)
    tulokset, virheet = [], []
    t0 = time.perf_counter()
    for n_sykli in SYKLIMAARAT:
        for s in SIEMENET:
            try:
                r = S.yksi_ajo(s, n_sykli)
                r = {"Syklejä": n_sykli, **r}
                tulokset.append(r)
                print(f"{n_sykli:3d} sykliä, siemen {s:2d}: {r['Solmuja']:4d} solmua, {r['SA iteraatiot']} it., "
                      f"Q-ero ka {r['Verkko Q-ero keskiarvo [%]']:.4f} %, SA {r['SA laskenta-aika [ms]']:.1f} ms, "
                      f"EPANET {r['EPANET laskenta-aika [ms]']:.1f} ms")
            except Exception as e:               # kirjataan ja jatketaan
                virheet.append({"Syklejä": n_sykli, "Siemen": s, "Virhe": f"{type(e).__name__}: {e}"})
                print(f"{n_sykli:3d} sykliä, siemen {s:2d}: VIRHE {type(e).__name__}: {e}")
    print(f"\nAjoja {len(tulokset)} onnistui, {len(virheet)} epäonnistui, kesto {time.perf_counter() - t0:.0f} s")
    df = pd.DataFrame(tulokset)
    print("\nKeskiarvot syklimäärittäin:\n",
          df.groupby("Syklejä")[["SA iteraatiot", "Verkko Q-ero keskiarvo [%]", "SA laskenta-aika [ms]",
                                 "EPANET laskenta-aika [ms]"]].mean().to_string())
    df.to_pickle(os.path.join(S.KANSIO, "vertailuajot_syklit.pkl"))
    pd.DataFrame(virheet).to_pickle(os.path.join(S.KANSIO, "vertailuajot_syklit_virheet.pkl"))


if __name__ == "__main__":
    main()
