"""Export des matins rejoués pour la démonstration web (saisons de semis 2021-2025).

Rôle : reproduire le modèle retenu par l'essai final (forêt aléatoire avec prévision, TAMSAT,
structure et seuil choisis sur 2015-2020), calculer ses probabilités sur les jours des saisons de
semis 2021-2025, contrôler le F1 contre essai_final_scores_test.csv, puis écrire un JSON par site et
culture. Aucun réglage n'est fait ici : le code d'essai_final.py est repris tel quel (sections 1 à 6
et fonctions ajuster_famille, predire), sans ses sorties.
Autonomie du sol : bilan hydrique de 4.4 (code/complements/bilan_hydrique.py), paramètres appris
sur 1983-2020 (Kc initial, rapport de biais GFS 2015-2020, ETP climatologique 1983-2014).
Entrées : celles d'essai_final.py ; data/outputs/results/bilan_hydrique_kc_ini_fao56.csv et
          exploratoire_t3c_risque_suite_seche_quinzaine.csv (lecture seule).
Sorties : site/donnees/donnees.js et foret.js, pipeline/parametres.json (paramètres figés lus par
          la mise à jour quotidienne), pipeline/controles/controle_f1.csv et
          controle_proba_python.json (contrôle des calculs Python et navigateur).
Exécution, avec l'environnement Python du dépôt du mémoire (scikit-learn, interpret, aplr) :
    python pipeline/exporter.py --memoire CHEMIN_DU_DEPOT_DU_MEMOIRE [--donnees DOSSIER]
--donnees : dossier où chercher les CSV de pluie et de prévision s'ils ne sont pas sous data/raw/.
"""

import argparse
import ast
import json
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

ICI = Path(__file__).resolve().parent
_arg = argparse.ArgumentParser()
_arg.add_argument('--memoire', type=Path, default=ICI.parents[2])
_arg.add_argument('--donnees', type=Path, default=None)
_args = _arg.parse_args()
ROOT = _args.memoire.resolve()
DONNEES = _args.donnees.resolve() if _args.donnees else None
ESSAI = ROOT / 'code/complements/essai_final.py'
BILAN = ROOT / 'code/complements/bilan_hydrique.py'
RES = ROOT / 'data/outputs/results'
SORTIE = ICI.parent / 'site/donnees'
CONTROLES = ICI / 'controles'
CONTROLES.mkdir(exist_ok=True)
SORTIE.mkdir(parents=True, exist_ok=True)


def chemin(publie):
    """Fichier de données : chemin du dépôt du mémoire, sinon même nom dans --donnees."""
    p = ROOT / publie
    return p if p.exists() or DONNEES is None else DONNEES / Path(publie).name


TAMSAT = chemin('data/raw/tamsat_v31/tamsat_v31_journalier.csv')
CHIRPS = chemin('data/raw/chirps_v2/chirps_v2_journalier.csv')
GFS = chemin('data/raw/gfs/gfs_pluie_prevue_2015_2025.csv')

# 1. Code d'essai_final.py jusqu'à la boucle d'apprentissage (section 7), sorties redirigées
src = ESSAI.read_text(encoding='utf-8')
COUPE = '\n# %%\nFITS, REGLES, CLIM_SEUIL'
assert src.count(COUPE) == 1
src = src[: src.index(COUPE)]
TMP = Path(tempfile.mkdtemp(prefix='essai_demo_'))
for avant, apres in (
    ("ROOT / 'data/raw/tamsat_v31/tamsat_v31_journalier.csv'", repr(str(TAMSAT))),
    ("ROOT / 'data/raw/chirps_v2/chirps_v2_journalier.csv'", repr(str(CHIRPS))),
    ("ROOT / 'data/raw/gfs/gfs_pluie_prevue_2015_2025.csv'", f'Path({str(GFS)!r})'),
    ("SORTIE = ROOT / 'data/outputs/results'", f'SORTIE = Path({str(TMP)!r})'),
):
    assert src.count(avant) == 1, avant
    src = src.replace(avant, apres)
E = {'__file__': str(ESSAI), '__name__': 'essai_final_repris'}
exec(compile(src, str(ESSAI), 'exec'), E)
assert E['ANNEES_APP'] == list(range(2015, 2021)) and E['ANNEES_TEST'] == list(range(2021, 2026))
print('saisons :', E['SAISON'])

# 2. Modèle retenu : forêt aléatoire avec prévision (choix d'essai_final_protocole.txt), TAMSAT
FAMILLE = 'Forêt aléatoire'
MODELES, TESTS = {}, {}
for c in E['CULTURES']:
    app = E['JEUX'][('TAMSAT', c, 'app')]
    r = E['ajuster_famille'](app, c, FAMILLE, True)
    test = E['JEUX'][('TAMSAT', c, 'test')].copy()
    p, s = E['predire'](r, test)
    test['proba'], test['seuil'] = p, s
    MODELES[c], TESTS[c] = r, test
    print(c, 'structure', r['structure'], 'seuil', np.unique(s).round(4))

# 3. Contrôle du F1 contre les scores publiés (saison admissible)
ref = pd.read_csv(RES / 'essai_final_scores_test.csv')
ref = ref[
    (ref.Source == 'TAMSAT')
    & (ref['Périmètre'] == 'saison')
    & (ref.Approche == f'(f) {FAMILLE} avec prévision')
]
ctrl = []
for c, test in TESTS.items():
    ks = np.zeros(len(test), bool)
    for v in E['VILLES']:
        ks |= (test['ville'] == v).to_numpy() & E['dans_saison'](test['date'], v, c)
    for v in E['VILLES'] + ['Deux sites']:
        k = ks & ((test['ville'] == v).to_numpy() if v != 'Deux sites' else True)
        y = test.loc[k, f'cible_{c}'].to_numpy(int)
        f1 = f1_score(y, test.loc[k, 'proba'] >= test.loc[k, 'seuil'], zero_division=0)
        att = ref[(ref.Culture == c) & (ref.Ville == v)].iloc[0]
        ctrl.append(
            {
                'culture': c,
                'ville': v,
                'jours': int(k.sum()),
                'jours attendus': int(att['jours']),
                'F1 export': round(f1, 4),
                'F1 publié': round(att['F1'], 4),
                'écart': round(abs(f1 - att['F1']), 4),
            }
        )
ctrl = pd.DataFrame(ctrl)
ctrl.to_csv(CONTROLES / 'controle_f1.csv', index=False)
print(ctrl.to_string())
assert (ctrl['écart'] <= 0.01).all() and (ctrl['jours'] == ctrl['jours attendus']).all()

# 4. Autonomie du sol (bilan hydrique de 4.4), paramètres fixés hors test
B = {}
arbre = ast.parse(BILAN.read_text(encoding='utf-8'))
for n in arbre.body:
    if isinstance(n, ast.FunctionDef) and n.name in ('seau', 'simuler_avant'):
        exec(ast.get_source_segment(BILAN.read_text(encoding='utf-8'), n), {'np': np}, B)
CAP, P_EPUISE, H_PREV, PLAFOND = 40.0, {'mais': 0.55, 'riz': 0.50}, E['H_PREV'], 60
kci = pd.read_csv(RES / 'bilan_hydrique_kc_ini_fao56.csv')
KC = {(r['ville'], r['culture']): r['Kc ini'] for _, r in kci.iterrows()}
JOURS = E['JOURS']
RAPPORT, ETP_CLIM, RESERVE = {}, {}, {}
for v in E['VILLES']:
    d = E['TAB'][('TAMSAT', v)]
    o9 = pd.Series(d['pluie_obs']).rolling(H_PREV).sum().shift(-(H_PREV - 1))
    k = (
        (d['bloc'] == 'app')
        & d['pp_9j'].notna()
        & o9.notna()
        & (d['doy'] >= E['DEBUT_DECISION'])
        & (d['doy'] <= E['FIN_DECISION'])
    )
    RAPPORT[v] = o9[k].sum() / d.loc[k, 'pp_9j'].sum()
    e = E['ETAT'][v]['et0_fao_evapotranspiration']
    e = e[e.index.year <= E['ANNEE_FIN_HIST']]
    ETP_CLIM[v] = e.groupby(e.index.dayofyear).mean().reindex(range(1, 367)).ffill()
    for c in E['CULTURES']:
        RESERVE[(v, c)] = B['seau'](
            E['PLUIE'][('TAMSAT', v)],
            E['ETAT'][v]['et0_fao_evapotranspiration'],
            CAP,
            KC[(v, c)],
            P_EPUISE[c],
        )
print('rapport TAMSAT / GFS 2015-2020 :', {v: round(x, 3) for v, x in RAPPORT.items()})
assert abs(RAPPORT['Bouaké'] - 0.82) < 0.005 and abs(RAPPORT['Korhogo'] - 0.61) < 0.005


def autonomie(v, c, J):
    """Jours depuis J où la réserve reste au-dessus du seuil : prévision corrigée J..J+8, puis 0 pluie."""
    pv = E['PREV_LARGE'][v]
    prev = None
    for age, e0 in ((1, 2), (2, 3)):
        r = pv.reindex([J - pd.Timedelta(days=age)])
        x = r[list(range(e0, e0 + H_PREV))].to_numpy(float).ravel()
        if not np.isnan(x).any():
            prev = x * RAPPORT[v]
            break
    i = JOURS.get_loc(J)
    w0 = RESERVE[(v, c)][i - 1]
    if prev is None:
        return None, w0
    doys = [min((J + pd.Timedelta(days=t)).dayofyear, 366) for t in range(PLAFOND)]
    pl = np.concatenate([prev, np.zeros(PLAFOND - H_PREV)])
    traj = B['simuler_avant'](
        w0, pl, ETP_CLIM[v].reindex(doys).to_numpy(), CAP, KC[(v, c)], P_EPUISE[c]
    )
    sous = np.flatnonzero(traj < (1 - P_EPUISE[c]) * CAP)
    return (int(sous[0]) if len(sous) else PLAFOND), w0


# Contrôle : même autonomie que l'exemple publié (maïs, Bouaké, 2018, variante zéro pluie)
ex = pd.read_csv(
    RES / 'bilan_hydrique_autonomie_exemple_bouake_mais_2018.csv', parse_dates=['date']
)
ex = ex[ex.variante == 'zero']
mien = [autonomie('Bouaké', 'mais', J)[0] for J in ex['date']]
assert np.array_equal(np.array(mien, float), ex['autonomie (jours)'].to_numpy(float))
print('autonomie identique à l’exemple publié de 2018 :', len(ex), 'jours')

# 5. Risque de période sèche par quinzaine, 1983-2020 (Tableau 14)
risque = pd.read_csv(RES / 'exploratoire_t3c_risque_suite_seche_quinzaine.csv')
risque = risque[risque.source == 'TAMSAT']

# 6. Climatologie et règle sur prévision brute (b), décisions de test reprises de l'essai
CLIM_SEUIL = {}
for c, test in TESTS.items():
    app = E['JEUX'][('TAMSAT', c, 'app')]
    CLIM_SEUIL[c] = E['meilleur_seuil'](
        app[f'cible_{c}'].to_numpy(int), app[f'clim_cible_{c}'].to_numpy()
    )
    test['dec_a'] = (test[f'clim_cible_{c}'] >= CLIM_SEUIL[c]).astype(int)
    test['dec_b'] = (test[f'regle_brute_{c}'] >= 0.5).astype(int)
    test['dec_f'] = (test['proba'] >= test['seuil']).astype(int)
for nom, col in (('(a) Climatologie', 'dec_a'), ('(b) Règle sur prévision brute', 'dec_b')):
    r = pd.read_csv(RES / 'essai_final_scores_test.csv')
    r = r[(r.Source == 'TAMSAT') & (r['Périmètre'] == 'saison') & (r.Approche == nom)]
    for c, test in TESTS.items():
        for v in E['VILLES']:
            k = (test['ville'] == v).to_numpy() & E['dans_saison'](test['date'], v, c)
            f1 = f1_score(
                test.loc[k, f'cible_{c}'].to_numpy(int), test.loc[k, col], zero_division=0
            )
            att = r[(r.Culture == c) & (r.Ville == v)]['F1'].iloc[0]
            assert abs(f1 - att) < 1e-9, (nom, c, v, f1, att)
print('climatologie et règle (b) : F1 identiques aux scores publiés')


# 7. Forêt aléatoire figée, au format lu par le navigateur
def f32(x):
    """Plus courte écriture décimale qui redonne le même float32."""
    return float(np.format_float_positional(np.float32(x), unique=True, trim='-'))


def seuil32(t):
    """Plus grand float32 <= t : x32 <= t et x32 <= seuil32(t) donnent la même réponse."""
    f = np.float32(t)
    if float(f) > t:
        f = np.nextafter(f, np.float32(-np.inf), dtype=np.float32)
    return f32(f)


FORET, F_NOMS = {}, {}
for c, r in MODELES.items():
    assert r['structure'] == 'commun'
    m, seuil, F = r['commun']
    F_NOMS[c] = F
    feat, val, droite, debut = [], [], [], []
    for arbre in m.estimators_:
        t = arbre.tree_
        debut.append(len(feat))
        for i in range(t.node_count):
            if t.children_left[i] == -1:
                v = t.value[i][0]
                feat.append(-1)
                val.append(round(float(v[1] / v.sum()), 8))
                droite.append(0)
            else:
                assert t.children_left[i] == i + 1
                feat.append(int(t.feature[i]))
                val.append(seuil32(t.threshold[i]))
                droite.append(int(t.children_right[i]))
    FORET[c] = {
        'variables': F,
        'seuil': float(seuil),
        'debut': debut,
        'f': feat,
        'v': val,
        'd': droite,
    }
    print(
        c,
        'forêt :',
        len(m.estimators_),
        'arbres,',
        len(feat),
        'noeuds,',
        m.get_params()['max_depth'],
        'de profondeur max,',
        m.get_params()['min_samples_leaf'],
        'par feuille au moins',
    )


def proba_export(c, X):
    """Probabilité recalculée avec le format exporté (même calcul que le navigateur)."""
    fo = FORET[c]
    f, v, d = np.array(fo['f']), np.array(fo['v']), np.array(fo['d'])
    X = np.asarray(X, np.float32).astype(np.float64)
    out = np.zeros(len(X))
    for k in range(len(X)):
        s = 0.0
        for b in fo['debut']:
            i = b
            while f[i] >= 0:
                i = i + 1 if np.float32(X[k, f[i]]) <= np.float32(v[i]) else b + d[i]
            s += v[i]
        out[k] = s / len(fo['debut'])
    return out


CONTROLE_JS = {}
for c, test in TESTS.items():
    X = test[F_NOMS[c]].to_numpy(float)
    px = proba_export(c, X)
    ecart = np.abs(px - test['proba'].to_numpy()).max()
    print(c, 'écart max format exporté / scikit-learn :', ecart)
    assert ecart < 1e-6
    assert ((px >= test['seuil'].to_numpy()) == (test['dec_f'] == 1).to_numpy()).all()
    CONTROLE_JS[c] = {
        'X': [[f32(z) for z in ligne] for ligne in X],
        'p': [float(z) for z in test['proba']],
        'seuil': float(test['seuil'].iloc[0]),
    }

# 8. Bornes réalistes des curseurs (2015-2025, 2 février au 1er octobre)
BORNES = {}
for v in E['VILLES']:
    d = E['TAB'][('TAMSAT', v)]
    k = (
        (d['date'].dt.year >= 2015)
        & (d['doy'] >= E['DEBUT_DECISION'])
        & (d['doy'] <= E['FIN_DECISION'])
    )
    kp = k & d['pp_j'].notna()
    ka = kp & (d['bloc'] == 'app') & (d['pp_j'] >= 1)
    BORNES[v] = {
        'pluie_max': float(np.ceil(d.loc[k, 'pluie_obs'].max())),
        'prevue_max': float(np.ceil(d.loc[kp, 'pp_j'].max())),
        'prevue_pluie_moy': round(float(d.loc[ka, 'pp_j'].mean()), 1),
    }
print('bornes des curseurs :', BORNES)

# 9. Export JSON
TOUT = {}
PARAM = E['PARAM']
r1 = lambda x: None if pd.isna(x) else round(float(x), 1)  # noqa: E731
r2 = lambda x: None if pd.isna(x) else round(float(x), 2)  # noqa: E731
for c, test in TESTS.items():
    q = PARAM[c]
    nfen = q['fenetre'] - 1  # jours déjà connus de la fenêtre : J-2..J-1 ou J-4..J-1
    for v in E['VILLES']:
        d = E['TAB'][('TAMSAT', v)].set_index('date')
        pobs = d['pluie_obs']
        pv = E['PREV_LARGE'][v]
        t = test[(test['ville'] == v).to_numpy() & E['dans_saison'](test['date'], v, c)]
        lignes = []
        for idx, x in t.iterrows():
            J = x['date']
            passe = [float(pobs.get(J - pd.Timedelta(days=k))) for k in range(nfen, 0, -1)]
            apres = pobs[(pobs.index > J) & (pobs.index <= J + pd.Timedelta(days=30))]
            auto, w0 = autonomie(v, c, J)
            age = int(x['pp_age_run'])
            prev9 = pv.loc[J - pd.Timedelta(days=age), list(range(age + 1, age + 1 + H_PREV))]
            jdp_avant = d['jours_depuis_pluie'].get(J - pd.Timedelta(days=nfen))
            lignes.append(
                {
                    'd': J.strftime('%Y-%m-%d'),
                    'passe': [r2(p) for p in passe],
                    'njp': int(x[f'nj_obs_{c}']),
                    'pp': r1(x['pp_j']),
                    'prev9': [r2(p) for p in prev9],
                    'sec9': int(x['pp_jours_secs_9j']),
                    'proba': round(float(x['proba']), 4),
                    'dec': int(x['dec_f']),
                    'b': int(x['dec_b']),
                    'a': int(x['dec_a']),
                    'fav': int(x[f'cible_{c}']),
                    'R': int(x[f'R_{c}']),
                    'S': int(x[f'S_{c}']),
                    'pj': r1(x['pluie_obs']),
                    'p30': r1(apres.sum()),
                    'suite': int(x[f'suite_{c}']),
                    'auto': auto,
                    'res': r1(w0),
                    'x': [f32(z) for z in x[F_NOMS[c]].to_numpy(float)],
                    'jdp0': int(min(99, nfen + jdp_avant)),
                }
            )
        rq = risque[(risque.ville == v) & (risque.culture == c)]
        lo, hi = E['SAISON'][(v, c)]
        sortie = {
            'site': v,
            'culture': c,
            'seuil': round(float(t['seuil'].iloc[0]), 4),
            'clim_seuil': round(float(CLIM_SEUIL[c]), 4),
            'saison_doy': [int(lo), int(hi)],
            'critere': {
                'fenetre': q['fenetre'],
                'seuil_mm': q['seuil_mm'],
                'jours_pluie': q['n_jours_pluie'],
                'suite_max': q['suite_max'],
            },
            'autonomie': {
                'capacite_mm': CAP,
                'seuil_mm': round((1 - P_EPUISE[c]) * CAP, 1),
                'plafond': PLAFOND,
            },
            'bornes': BORNES[v],
            'risque_quinzaine': [
                {
                    'mois': int(r.mois),
                    'moitie': int(r.moitie),
                    'risque': r1(r.risque_suite_seche_pct),
                }
                for r in rq.itertuples()
            ],
            'variables': F_NOMS[c],
            'jours': lignes,
        }
        nom = f'{"bouake" if v == "Bouaké" else "korhogo"}_{c}'
        TOUT[nom] = sortie
        print(nom, len(lignes), 'jours')

# 10. Scripts JS (la page marche aussi ouverte comme fichier local) et contrôle navigateur
(SORTIE / 'donnees.js').write_text(
    'window.DONNEES=' + json.dumps(TOUT, ensure_ascii=False, separators=(',', ':')) + ';\n',
    encoding='utf-8',
)
(SORTIE / 'foret.js').write_text(
    'window.FORET=' + json.dumps(FORET, separators=(',', ':')) + ';\n', encoding='utf-8'
)
(CONTROLES / 'controle_proba_python.json').write_text(json.dumps(CONTROLE_JS), encoding='utf-8')
for nom in ('donnees.js', 'foret.js'):
    print(nom, round((SORTIE / nom).stat().st_size / 1024, 1), 'Ko')

# 11. Paramètres figés de la mise à jour quotidienne (aucun n'est réglé ici)
OUTILS = ROOT / 'code/complements/outils_cible.py'
_o = {}
for n in ast.parse(OUTILS.read_text(encoding='utf-8')).body:
    if isinstance(n, ast.Assign) and any(getattr(t, 'id', '') == 'SITES' for t in n.targets):
        exec(ast.get_source_segment(OUTILS.read_text(encoding='utf-8'), n), {}, _o)
NOTEBOOK = json.loads((ROOT / 'code/01_acquisition_donnees.ipynb').read_text(encoding='utf-8'))
_n = {}
for cell in NOTEBOOK['cells']:
    t = ''.join(cell['source'])
    if cell['cell_type'] == 'code' and t.lstrip().startswith('# Sites d'):
        exec(t.split('# Période')[0], {}, _n)
POINT_GFS = {'Bouaké': (7.69, -5.03), 'Korhogo': (9.46, -5.63)}  # scripts GFS de code/complements
PARAMS = {
    'sec_mm': E['SEC_MM'],
    'h_prev': H_PREV,
    'capacite_mm': CAP,
    'plafond': PLAFOND,
    'cultures': {},
    'sites': {},
}
for c in E['CULTURES']:
    q = PARAM[c]
    PARAMS['cultures'][c] = {
        'variables': F_NOMS[c],
        'seuil': FORET[c]['seuil'],
        'clim_seuil': float(CLIM_SEUIL[c]),
        'p_epuise': P_EPUISE[c],
        'fenetre': q['fenetre'],
        'seuil_mm': q['seuil_mm'],
        'jours_pluie': q['n_jours_pluie'],
        'suite_max': q['suite_max'],
    }
for v in E['VILLES']:
    d = E['TAB'][('TAMSAT', v)]
    doy = np.minimum(d['doy'].to_numpy(), 365)
    site = {
        'cle': 'bouake' if v == 'Bouaké' else 'korhogo',
        'openmeteo': list(_n['SITES'][v].values()),
        'tamsat_maille': list(_o['SITES'][v]['era5']),
        'gfs': list(POINT_GFS[v]),
        'rapport_gfs': float(RAPPORT[v]),
        'etp_clim': [float(x) for x in ETP_CLIM[v].reindex(range(1, 367)).to_numpy()],
        'cultures': {},
    }
    for c in E['CULTURES']:
        clim = {}
        for nom in ('cible', 'S'):
            t = pd.Series(d[f'clim_{nom}_{c}'].to_numpy()).groupby(doy).agg(['min', 'max'])
            assert (t['max'] - t['min']).abs().max() == 0 and list(t.index) == list(range(1, 366))
            clim[nom] = [float(x) for x in t['min']]
        site['cultures'][c] = {
            'saison_doy': [int(x) for x in E['SAISON'][(v, c)]],
            'kc': float(KC[(v, c)]),
            'clim_cible': clim['cible'],
            'clim_S': clim['S'],
        }
    PARAMS['sites'][v] = site
(ICI / 'parametres.json').write_text(
    json.dumps(PARAMS, ensure_ascii=False, indent=1), encoding='utf-8'
)
print('parametres.json écrit')
