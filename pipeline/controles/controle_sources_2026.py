"""Contrôle des sources de remplacement sur la saison 2026, postérieure au mémoire.

Pour chaque jour des saisons de semis 2026, le conseil est calculé deux fois avec la même prévision
GFS (archive dynamical.org, source d'apprentissage) :
- sources du mémoire : TAMSAT v3.1, ERA5-Land et ERA5 (archive Open-Meteo, comme le notebook 01) ;
- sources de remplacement : TAMSAT v3.2, Open-Meteo ecmwf_ifs (archive des prévisions).
Deux variantes mixtes isolent l'effet de la pluie et celui de l'état du sol et de l'air.
Les années 2021-2025 ne sont pas utilisées ; rien n'est réglé d'après ces chiffres.
Le même script compare aussi la pluie prévue lue par la mise à jour (fichiers GRIB2 de la NOAA)
à la référence dynamical.org, run par run.

Entrées : pipeline/controles/cache/gfs_dynamical_2026.csv (gfs_dynamical.py) ; le reste est
          téléchargé (cache dans pipeline/controles/cache/).
Sorties : pipeline/controles/controle_sources_2026.csv (bilan), controle_sources_2026_jours.csv,
          controle_gfs_2026.csv.
Exécution : python pipeline/controles/controle_sources_2026.py
"""

import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI.parent))
import calcul  # noqa: E402
import sources  # noqa: E402
from mise_a_jour import CULTURES, VILLES  # noqa: E402

CACHE = ICI / 'cache'
P = calcul.PARAMS
foret = calcul.charger_foret()

# Jours de décision : saisons de semis 2026 des deux sites
JOURS = {
    (v, c): [
        date(2026, 1, 1) + timedelta(days=k - 1)
        for k in range(
            P['sites'][v]['cultures'][c]['saison_doy'][0],
            P['sites'][v]['cultures'][c]['saison_doy'][1] + 1,
        )
    ]
    for v in VILLES
    for c in CULTURES
}
tous = sorted({d for j in JOURS.values() for d in j})
debut = min(calcul.besoin_pluie(tous[0]), tous[0] - timedelta(days=92))
fin = tous[-1] - timedelta(days=1)
print('jours de décision', tous[0], '->', tous[-1], '| données', debut, '->', fin, flush=True)

mailles = {v: P['sites'][v]['tamsat_maille'] for v in VILLES}
PLUIE = {ver: sources.pluie_tamsat(debut, fin, ver, mailles, CACHE) for ver in ('3.1', '3.2')}
ETAT = {}
for mode in ('era5', 'historique'):
    ETAT[mode] = {}
    for v in VILLES:
        la, lo = P['sites'][v]['openmeteo']
        ETAT[mode][v] = sources.etat_openmeteo(la, lo, debut, fin, mode)
print('données lues', flush=True)

ref = pd.read_csv(CACHE / 'gfs_dynamical_2026.csv', parse_dates=['date_emission'])
ref['ville'] = ref['ville'].replace({'Bouake': 'Bouaké'})
ref['pluie_prevue_mm'] = ref['pluie_prevue_mm'].clip(lower=0).round(2)  # comme assembler_gfs.py
RUNS = {
    (v, d.date()): g.set_index('echeance_j')['pluie_prevue_mm'].reindex(range(1, 12)).tolist()
    for (v, d), g in ref.groupby(['ville', 'date_emission'])
}


def runs(em):
    r = {v: RUNS.get((v, em)) for v in VILLES}
    return r if all(x is not None and not np.isnan(x).any() for x in r.values()) else None


BRAS = {
    'memoire': ('3.1', 'era5'),
    'remplacement': ('3.2', 'historique'),
    'pluie_seule': ('3.2', 'era5'),
    'etat_seul': ('3.1', 'historique'),
}
lignes = []
for (v, c), jours in JOURS.items():
    q = P['cultures'][c]
    for J in jours:
        prev, em = sources.prevision_9j(J, {v: None for v in VILLES}, CACHE, runs)
        ligne = {'site': v, 'culture': c, 'jour': J}
        for bras, (ver, mode) in BRAS.items():
            try:
                x = calcul.variables_du_jour(J, v, c, PLUIE[ver][v], ETAT[mode][v], prev[v])
            except KeyError:
                ligne[f'p_{bras}'] = np.nan
                continue
            p = calcul.proba_foret(foret[c], [x[n] for n in q['variables']])
            etp = {d: e['et0_fao_evapotranspiration'] for d, e in ETAT[mode][v].items()}
            auto, _ = calcul.autonomie(J, v, c, PLUIE[ver][v], etp, J - timedelta(days=92), prev[v])
            ligne.update(
                {
                    f'p_{bras}': p,
                    f'dec_{bras}': int(p >= q['seuil']),
                    f'regle_{bras}': calcul.regle_pluie(x, c),
                    f'auto_{bras}': auto,
                }
            )
        lignes.append(ligne)
d = pd.DataFrame(lignes)
d.to_csv(ICI / 'controle_sources_2026_jours.csv', index=False)

bilan = []
for (v, c), g in list(d.groupby(['site', 'culture'], sort=False)) + [(('deux sites', 'toutes'), d)]:
    for bras in ('remplacement', 'pluie_seule', 'etat_seul'):
        k = g[f'p_{bras}'].notna() & g['p_memoire'].notna()
        e = (g.loc[k, f'p_{bras}'] - g.loc[k, 'p_memoire']).abs()
        bilan.append(
            {
                'site': v,
                'culture': c,
                'comparaison': bras,
                'jours': int(k.sum()),
                'ecart_moyen_proba': round(e.mean(), 4),
                'ecart_max_proba': round(e.max(), 4),
                'decisions_differentes': int(
                    (g.loc[k, f'dec_{bras}'] != g.loc[k, 'dec_memoire']).sum()
                ),
                'semer_memoire': int(g.loc[k, 'dec_memoire'].sum()),
                'semer_remplacement': int(g.loc[k, f'dec_{bras}'].sum()),
                'regles_differentes': int(
                    (g.loc[k, f'regle_{bras}'] != g.loc[k, 'regle_memoire']).sum()
                ),
                'ecart_moyen_autonomie_jours': round(
                    (g.loc[k, f'auto_{bras}'] - g.loc[k, 'auto_memoire']).abs().mean(), 1
                ),
            }
        )
bilan = pd.DataFrame(bilan)
bilan.to_csv(ICI / 'controle_sources_2026.csv', index=False)
print(bilan.to_string(index=False), flush=True)

# Pluie prévue : GRIB2 NOAA lus par la mise à jour contre la référence dynamical.org
points = {v: P['sites'][v]['gfs'] for v in VILLES}
g_lignes = []
for em in pd.date_range('2026-03-01', '2026-07-05', freq='7D').date:
    r = sources.run_gfs(em, points, CACHE)
    for v in VILLES:
        for j in range(2, 11):
            g_lignes.append(
                {
                    'run': em,
                    'site': v,
                    'echeance': j,
                    'noaa': r[v][j - 1],
                    'reference': RUNS[(v, em)][j - 1],
                }
            )
g = pd.DataFrame(g_lignes)
g['ecart'] = (g['noaa'] - g['reference']).abs()
g.to_csv(ICI / 'controle_gfs_2026.csv', index=False)
print(
    'GFS NOAA / dynamical.org :',
    len(g),
    'valeurs,',
    g.run.nunique(),
    'runs, écart moyen',
    round(g.ecart.mean(), 3),
    'mm, max',
    round(g.ecart.max(), 2),
    'mm, corrélation',
    round(np.corrcoef(g.noaa, g.reference)[0, 1], 4),
)
