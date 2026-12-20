"""Variables du jour J, forêt aléatoire figée, règle de pluie et autonomie du sol.

Les variables suivent essai_final.py (fonctions variables_observees, variables_prevues et
construire ; Tableau 5 du mémoire) : pluie connue jusqu'à J-1, état de J-1, climatologies de la
date, pluie prévue pour J..J+8. La forêt est lue dans site/donnees/foret.js, le fichier évalué par
le navigateur, avec la même comparaison en simple précision que scikit-learn.
"""

import json
import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np

ICI = Path(__file__).resolve().parent
PARAMS = json.loads((ICI / 'parametres.json').read_text(encoding='utf-8'))
SEC = PARAMS['sec_mm']


def charger_foret(fichier=ICI.parent / 'site/donnees/foret.js'):
    texte = Path(fichier).read_text(encoding='utf-8').strip()
    assert texte.startswith('window.FORET=') and texte.endswith(';')
    brut = json.loads(texte[len('window.FORET=') : -1])
    return {
        c: {
            'variables': fo['variables'],
            'seuil': fo['seuil'],
            'debut': fo['debut'],
            'f': fo['f'],
            't': np.asarray(fo['v'], np.float32).tolist(),
            'v': fo['v'],
            'd': fo['d'],
        }
        for c, fo in brut.items()
    }


def proba_foret(m, x):
    """Moyenne des feuilles atteintes ; seuils et variables comparés en simple précision."""
    x32 = np.asarray(x, np.float32).tolist()
    f, t, v, d = m['f'], m['t'], m['v'], m['d']
    s = 0.0
    for b in m['debut']:
        i = b
        while f[i] >= 0:
            i = i + 1 if x32[f[i]] <= t[i] else b + d[i]
        s += v[i]
    return s / len(m['debut'])


def jours_avant(jour, n):
    return [jour - timedelta(days=k) for k in range(n, 0, -1)]  # J-n .. J-1


def suite_seche(v):
    run = best = 0
    for x in v:
        run = run + 1 if x < SEC else 0
        best = max(best, run)
    return best


def besoin_pluie(jour):
    """Premier jour de pluie nécessaire : 1er janvier ou J-99 (jours depuis la dernière pluie)."""
    return min(date(jour.year, 1, 1), jour - timedelta(days=99))


def variables_du_jour(jour, ville, culture, pluie, etat, prev9):
    """Dictionnaire des variables du modèle pour le jour J ; KeyError si une donnée manque."""
    site, cult = PARAMS['sites'][ville], PARAMS['cultures'][culture]
    p = lambda n: [pluie[d] for d in jours_avant(jour, n)]  # noqa: E731
    p30 = p(30)
    x = {
        'pluie_j1': p30[-1],
        'pluie_2j': sum(p30[-2:]),
        'pluie_4j': sum(p30[-4:]),
        'jours_pluie_2j': float(sum(v >= SEC for v in p30[-2:])),
        'jours_pluie_4j': float(sum(v >= SEC for v in p30[-4:])),
        'pluie_7j': sum(p30[-7:]),
        'pluie_30j': sum(p30),
        'jours_pluie_30j': float(sum(v >= SEC for v in p30)),
    }
    p99 = p(99)
    pluvieux = [k for k, v in enumerate(reversed(p99)) if v >= SEC]
    x['jours_depuis_pluie'] = float(min(pluvieux[0], 99) if pluvieux else 99)
    debut_an = date(jour.year, 1, 1)
    x['cumul_annee'] = sum(
        pluie[debut_an + timedelta(days=k)] for k in range((jour - debut_an).days)
    )
    e10 = [etat[d] for d in jours_avant(jour, 30)]
    sm = [e['soil_moisture_0_to_7cm'] for e in e10]
    t = [e['temperature_2m'] for e in e10]
    et0 = [e['et0_fao_evapotranspiration'] for e in e10]
    x['humidite_j1'] = sm[-1]
    x['humidite_10j'] = sum(sm[-10:]) / 10
    x['humidite_var3j'] = sm[-1] - sm[-4]
    x['t_air_j1'] = t[-1]
    x['t_sol_j1'] = e10[-1]['soil_temperature_0_to_7cm']
    x['gradient_j1'] = x['t_air_j1'] - x['t_sol_j1']
    x['etp_j1'] = et0[-1]
    x['etp_7j'] = sum(et0[-7:])
    x['chaleur_mais_30j'] = sum(max(0.0, v - 10) for v in t)
    x['chaleur_riz_30j'] = sum(max(0.0, v - 12) for v in t)
    doy = jour.timetuple().tm_yday
    x['jour_sin'] = math.sin(2 * math.pi * doy / 365.25)
    x['jour_cos'] = math.cos(2 * math.pi * doy / 365.25)
    c = site['cultures'][culture]
    x[f'clim_cible_{culture}'] = c['clim_cible'][min(doy, 365) - 1]
    x[f'clim_S_{culture}'] = c['clim_S'][min(doy, 365) - 1]
    E = list(prev9)
    assert len(E) == 9
    x['pp_j'], x['pp_j1'] = E[0], E[1]
    x['pp_5j'], x['pp_9j'] = sum(E[:5]), sum(E)
    x['pp_jours_secs_9j'] = float(sum(v < SEC for v in E))
    x['pp_suite_seche'] = float(suite_seche(E[1:]))
    obs = 'pluie_2j' if cult['fenetre'] == 3 else 'pluie_4j'
    nj = 'jours_pluie_2j' if cult['fenetre'] == 3 else 'jours_pluie_4j'
    x[f'cum_obs_prev_{culture}'] = x[obs] + x['pp_j']
    x['_nj_obs_prev'] = x[nj] + (1.0 if x['pp_j'] >= SEC else 0.0)
    x['site_korhogo'] = float(ville == 'Korhogo')
    return x


def regle_pluie(x, culture):
    """Règle de pluie sur la prévision brute (b) : condition de pluie complétée par la pluie prévue
    pour J, et pas de suite sèche éliminatoire prévue sur J+1..J+8."""
    q = PARAMS['cultures'][culture]
    R = x[f'cum_obs_prev_{culture}'] >= q['seuil_mm'] and x['_nj_obs_prev'] >= q['jours_pluie']
    return int(R and x['pp_suite_seche'] <= q['suite_max'])


def autonomie(jour, ville, culture, pluie, etp, debut, prev9):
    """Bilan hydrique de 4.4 : réserve de 40 mm calculée depuis debut (vide), puis jours depuis J où
    elle reste au-dessus du seuil de stress avec la prévision corrigée J..J+8 et 0 pluie ensuite."""
    site, cult = PARAMS['sites'][ville], PARAMS['cultures'][culture]
    cap, kc, pe = PARAMS['capacite_mm'], site['cultures'][culture]['kc'], cult['p_epuise']
    seuil = (1 - pe) * cap

    def pas(w, pj, ej):
        dispo = w + pj
        return min(cap, max(0.0, dispo - kc * ej * min(1.0, dispo / seuil)))

    w = 0.0
    for k in range((jour - debut).days):
        d = debut + timedelta(days=k)
        w = pas(w, pluie[d], etp[d])
    reserve = w
    plafond = PARAMS['plafond']
    pl = [v * site['rapport_gfs'] for v in prev9] + [0.0] * (plafond - 9)
    for t in range(plafond):
        doy = min((jour + timedelta(days=t)).timetuple().tm_yday, 366)
        w = pas(w, pl[t], site['etp_clim'][doy - 1])
        if w < seuil:
            return t, reserve
    return plafond, reserve


def saison(jour, ville, culture):
    """(en saison, date d'ouverture, date de fermeture) de la saison en cours ou de la prochaine."""
    lo, hi = PARAMS['sites'][ville]['cultures'][culture]['saison_doy']
    doy = min(jour.timetuple().tm_yday, 365)
    an = jour.year if doy <= hi else jour.year + 1
    ouv = date(an, 1, 1) + timedelta(days=lo - 1)
    ferm = date(an, 1, 1) + timedelta(days=hi - 1)
    return lo <= doy <= hi, ouv, ferm


def f32(v):
    """Plus courte écriture décimale du même float32 (format des fichiers du site)."""
    return float(np.format_float_positional(np.float32(v), unique=True, trim='-'))
