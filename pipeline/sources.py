"""Sources du conseil du jour : pluie TAMSAT, pluie prévue GFS, état du sol et de l'air (Open-Meteo).

Traitements repris du dépôt du mémoire : fenêtre « maille » de TAMSAT (pixels dont le centre est à
moins de 0,125 degré du point de grille ERA5, telecharger_tamsat.py), point de grille GFS le plus
proche et jour j du run = cumul de [24(j-1) h ; 24j h] (telecharger_gfs_dynamical.py), variables
horaires Open-Meteo agrégées au jour civil local, moyenne ou somme (notebook 01).
"""

import io
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import h5py
import numpy as np
import requests

from grib2 import cumul_pluie

SESSION = requests.Session()
SESSION.headers['User-Agent'] = 'culture-calendar (conseil de semis, usage non commercial)'

URL_TAMSAT = 'https://gws-access.jasmin.ac.uk/public/tamsat/rfe/data/v{v}/daily/{a}/{m:02d}/rfe{a}_{m:02d}_{j:02d}.v{v}.nc'
# Estimation brute, puis valeur remplie par TAMSAT si le jour manque (même usage que l'essai final)
VARIABLES_TAMSAT = {'3.1': ('rfe', 'rfe_filled'), '3.2': ('rfe_unfilled', 'rfe')}
URL_GFS = (
    'https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{d:%Y%m%d}/00/atmos/gfs.t00z.pgrb2.0p25.f{h:03d}'
)
URL_OM = {
    'prevision': 'https://api.open-meteo.com/v1/forecast',
    'historique': 'https://historical-forecast-api.open-meteo.com/v1/forecast',
    'era5': 'https://archive-api.open-meteo.com/v1/archive',
}
ETAT = [
    'temperature_2m',
    'soil_moisture_0_to_7cm',
    'soil_temperature_0_to_7cm',
    'et0_fao_evapotranspiration',
]
SOMME = {'et0_fao_evapotranspiration'}


def telecharger(url, essais=4, **kw):
    """Contenu de l'URL, None si elle n'existe pas (404)."""
    for k in range(essais):
        try:
            r = SESSION.get(url, timeout=120, **kw)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.content
        except requests.RequestException:
            if k == essais - 1:
                raise
            time.sleep(5 * (k + 1))


# Pluie TAMSAT ----------------------------------------------------------------------------------


def tamsat_jour(jour, version, mailles):
    """{ville: pluie (mm)} pour un jour, moyenne des pixels de la maille ; None si le fichier manque."""
    brut = telecharger(URL_TAMSAT.format(v=version, a=jour.year, m=jour.month, j=jour.day))
    if brut is None:
        return None
    out = {}
    with h5py.File(io.BytesIO(brut), 'r') as f:
        lat, lon = f['lat'][:], f['lon'][:]
        for ville, (la, lo) in mailles.items():
            il = np.flatnonzero(np.abs(lat - la) <= 0.125)
            jl = np.flatnonzero(np.abs(lon - lo) <= 0.125)
            sl, sc = slice(il.min(), il.max() + 1), slice(jl.min(), jl.max() + 1)
            val = np.nan
            for var in VARIABLES_TAMSAT[version]:
                v = f[var][0, sl, sc].astype(float)
                v[v < -1] = np.nan
                if np.isfinite(v).any():
                    val = float(np.nanmean(v))
                    break
            out[ville] = val
    return out


def pluie_tamsat(debut, fin, version, mailles, cache):
    """{ville: {date: mm}} de debut à fin ; les jours déjà lus sont gardés dans un petit cache CSV."""
    fichier = Path(cache) / f'tamsat_v{version}.csv'
    serie = {v: {} for v in mailles}
    if fichier.exists():
        for ligne in fichier.read_text().splitlines()[1:]:
            d, v, mm = ligne.split(',')
            if v in serie:
                serie[v][date.fromisoformat(d)] = float(mm)
    jours = [debut + timedelta(days=k) for k in range((fin - debut).days + 1)]
    manque = [d for d in jours if any(d not in serie[v] for v in mailles)]
    if manque:
        with ThreadPoolExecutor(8) as ex:
            lus = list(ex.map(lambda d: tamsat_jour(d, version, mailles), manque))
        for d, res in zip(manque, lus):
            if res:
                for v, mm in res.items():
                    serie[v][d] = mm
        fichier.parent.mkdir(parents=True, exist_ok=True)
        lignes = ['date,ville,mm'] + [
            f'{d.isoformat()},{v},{mm!r}' for v in serie for d, mm in sorted(serie[v].items())
        ]
        fichier.write_text('\n'.join(lignes) + '\n')
    return {v: {d: serie[v][d] for d in jours if d in serie[v]} for v in mailles}


# Pluie prévue GFS ------------------------------------------------------------------------------


def run_gfs(emission, points, cache):
    """{ville: pluie prévue des jours 1 à 11 du run de 00 h UTC} ; None si le run est incomplet."""
    fichier = Path(cache) / 'gfs' / f'{emission:%Y%m%d}.json'
    if fichier.exists():
        return json.loads(fichier.read_text())

    def cumul(h):
        url = URL_GFS.format(d=emission, h=h)
        idx = telecharger(url + '.idx')
        if idx is None:
            return None
        lignes = idx.decode().splitlines()
        k = next(i for i, x in enumerate(lignes) if ':APCP:surface:0-' in x)
        debut = int(lignes[k].split(':')[1])
        fin = int(lignes[k + 1].split(':')[1]) - 1 if k + 1 < len(lignes) else ''
        brut = telecharger(url, headers={'Range': f'bytes={debut}-{fin}'})
        return None if brut is None else cumul_pluie(brut, list(points.values()), h)

    heures = list(range(24, 24 * 11 + 1, 24))
    with ThreadPoolExecutor(6) as ex:
        acc = list(ex.map(cumul, heures))
    if any(a is None for a in acc):
        return None
    out = {}
    for i, ville in enumerate(points):
        a = [0.0] + [x[i] for x in acc]
        out[ville] = [round(max(0.0, a[j] - a[j - 1]), 2) for j in range(1, 12)]
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text(json.dumps(out))
    return out


def prevision_9j(jour, points, cache, runs=None):
    """Pluie prévue pour J..J+8 : run de 00 h UTC émis la veille (échéances 2 à 10), sinon celui de J-2."""
    for age in (1, 2):
        em = jour - timedelta(days=age)
        r = runs(em) if runs else run_gfs(em, points, cache)
        if r:
            return {v: r[v][age : age + 9] for v in points}, em
    return None, None


# État du sol et de l'air (Open-Meteo) ----------------------------------------------------------


def _om(mode, lat, lon, modele, variables, debut, fin):
    p = {
        'latitude': lat,
        'longitude': lon,
        'hourly': ','.join(variables),
        'timezone': 'auto',
        'models': modele,
    }
    if mode == 'prevision':
        p.update(past_days=92, forecast_days=1)
    else:
        p.update(start_date=debut.isoformat(), end_date=fin.isoformat())
    h = json.loads(telecharger(URL_OM[mode], params=p))['hourly']
    return h


def etat_openmeteo(lat, lon, debut, fin, mode='prevision'):
    """{date: {variable: valeur journalière}} pour les jours complets (24 heures) de debut à fin.

    prevision / historique : modèle ecmwf_ifs (source de remplacement) ;
    era5 : ERA5-Land pour l'air et le sol, ERA5 pour l'ETP, comme le fichier d'apprentissage.
    """
    if mode == 'era5':
        groupes = [('era5_land', ETAT[:3]), ('era5', ETAT[3:])]
    else:
        groupes = [('ecmwf_ifs', ETAT)]
    heures = {}
    for modele, variables in groupes:
        h = _om(mode, lat, lon, modele, variables, debut, fin)
        for i, t in enumerate(h['time']):
            heures.setdefault(t, {}).update({v: h[v][i] for v in variables})
    jours = {}
    for t, val in heures.items():
        d = date.fromisoformat(t[:10])
        if debut <= d <= fin:
            jours.setdefault(d, []).append(val)
    out = {}
    for d, liste in jours.items():
        if len(liste) != 24 or any(x.get(v) is None for x in liste for v in ETAT):
            continue
        out[d] = {
            v: (sum(x[v] for x in liste) if v in SOMME else sum(x[v] for x in liste) / 24)
            for v in ETAT
        }
    return out
