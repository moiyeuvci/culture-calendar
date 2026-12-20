"""Contrôle : calcul.py redonne les variables, probabilités et autonomies de l'essai final.

Recalcule, avec les fonctions de la mise à jour quotidienne et les données brutes du mémoire
(TAMSAT v3.1, fichier ERA5 du notebook 01, prévisions GFS 2015-2025), les matins exportés dans
site/donnees/donnees.js, puis compare variable par variable.
Exécution (dépôt du mémoire disponible) :
    python pipeline/controles/controle_variables.py --memoire CHEMIN_DU_DEPOT_DU_MEMOIRE
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI.parent))
import calcul  # noqa: E402

arg = argparse.ArgumentParser()
arg.add_argument('--memoire', type=Path, default=ICI.parents[3])
arg.add_argument('--donnees', type=Path, default=None)
_args = arg.parse_args()
ROOT = _args.memoire.resolve()
DONNEES = _args.donnees.resolve() if _args.donnees else None


def chemin(publie):
    p = ROOT / publie
    return p if p.exists() or DONNEES is None else DONNEES / Path(publie).name


tam = pd.read_csv(
    chemin('data/raw/tamsat_v31/tamsat_v31_journalier.csv'),
    parse_dates=['date'],
)
tam = tam[tam.echelle == 'maille']
era = pd.read_csv(ROOT / 'data/raw/data_era5_complet.csv', parse_dates=['date'])
gfs = pd.read_csv(
    chemin('data/raw/gfs/gfs_pluie_prevue_2015_2025.csv'),
    parse_dates=['date_emission'],
)
gfs['ville'] = gfs['ville'].replace({'Bouake': 'Bouaké'})
D = json.loads(
    (ICI.parents[1] / 'site/donnees/donnees.js').read_text(encoding='utf-8')[
        len('window.DONNEES=') : -2
    ]
)
foret = calcul.charger_foret()

PLUIE, ETAT, ETP, RUNS = {}, {}, {}, {}
for v in ('Bouaké', 'Korhogo'):
    t = tam[tam.ville == v].set_index('date').sort_index()
    s = t['rfe'].fillna(t['rfe_filled'])
    PLUIE[v] = {d.date(): float(x) for d, x in s.items()}
    e = era[era.ville == v].set_index('date')
    ETAT[v] = {
        d.date(): r
        for d, r in e[
            [
                'temperature_2m',
                'soil_moisture_0_to_7cm',
                'soil_temperature_0_to_7cm',
                'et0_fao_evapotranspiration',
            ]
        ]
        .to_dict('index')
        .items()
    }
    ETP[v] = {d: r['et0_fao_evapotranspiration'] for d, r in ETAT[v].items()}
    g = gfs[gfs.ville == v].pivot(
        index='date_emission', columns='echeance_j', values='pluie_prevue_mm'
    )
    RUNS[v] = {d.date(): r for d, r in g.iterrows()}


def runs(em):
    out = {}
    for v in RUNS:
        r = RUNS[v].get(em)
        if r is None:
            return None
        vals = [r.get(j, np.nan) for j in range(1, 12)]
        out[v] = vals
    return out


lignes = []
for cle, s in D.items():
    v, c = s['site'], s['culture']
    noms = calcul.PARAMS['cultures'][c]['variables']
    for j in s['jours']:
        J = date.fromisoformat(j['d'])
        prev, em = None, None
        for age in (1, 2):
            r = runs(date.fromordinal(J.toordinal() - age))
            if r and not np.isnan(r[v][age : age + 9]).any():
                prev, em = r[v][age : age + 9], age
                break
        x = calcul.variables_du_jour(J, v, c, PLUIE[v], ETAT[v], prev)
        xv = np.array([x[n] for n in noms])
        ecart = np.abs(np.float32(xv) - np.float32(j['x']))
        p = calcul.proba_foret(foret[c], xv)
        auto, _ = calcul.autonomie(J, v, c, PLUIE[v], ETP[v], date(1983, 1, 1), prev)
        lignes.append(
            {
                'serie': cle,
                'jour': j['d'],
                'ecart_variables_max': float(ecart.max()),
                'variable_max': noms[int(ecart.argmax())],
                'ecart_proba': abs(p - j['proba']),
                'decision_differente': int((p >= foret[c]['seuil']) != bool(j['dec'])),
                'regle_differente': int(calcul.regle_pluie(x, c) != j['b']),
                'autonomie_differente': int(auto != j['auto']),
            }
        )
res = pd.DataFrame(lignes)
bilan = res.groupby('serie').agg(
    jours=('jour', 'size'),
    ecart_variables_max=('ecart_variables_max', 'max'),
    ecart_proba_max=('ecart_proba', 'max'),
    decisions_differentes=('decision_differente', 'sum'),
    regles_differentes=('regle_differente', 'sum'),
    autonomies_differentes=('autonomie_differente', 'sum'),
)
print(bilan.to_string())
print(
    'variable de plus grand écart :',
    res.loc[
        res.ecart_variables_max.idxmax(), ['serie', 'jour', 'variable_max', 'ecart_variables_max']
    ].to_dict(),
)
bilan.to_csv(ICI / 'controle_variables.csv')
