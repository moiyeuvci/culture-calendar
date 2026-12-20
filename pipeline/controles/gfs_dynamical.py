"""Pluie prévue GFS de référence pour les contrôles : archive dynamical.org, source d'apprentissage.

Même lecture que code/complements/telecharger_gfs_dynamical.py du dépôt du mémoire (runs de 00 h
UTC, point de grille le plus proche, jour j = pas qui finissent dans ]24(j-1) h ; 24j h]), pour
les runs du 25 février au 31 juillet 2026 et du 5 au 17 décembre 2026.
Dépendances en plus : icechunk, xarray, zarr.
Sortie : pipeline/controles/cache/gfs_dynamical_2026.csv
Exécution : python pipeline/controles/gfs_dynamical.py
"""

from pathlib import Path

import icechunk
import numpy as np
import pandas as pd
import xarray as xr

ICI = Path(__file__).resolve().parent
URL = 'https://dynamical-noaa-gfs.s3.us-west-2.amazonaws.com/noaa-gfs-forecast/v0.2.7.icechunk'
VILLES = {'Bouake': (7.69, -5.03), 'Korhogo': (9.46, -5.63)}

repo = icechunk.Repository.open(icechunk.http_storage(URL))
ds = xr.open_zarr(repo.readonly_session('main').store, chunks=None)
pr = ds['precipitation_surface'].sel(lead_time=slice(None, np.timedelta64(16, 'D')))
lt = pr.lead_time.values / np.timedelta64(1, 's')
dt = np.diff(np.concatenate([[0.0], lt]))
jour = np.ceil(lt / 86400).astype(int)
ilat = {p: int(np.abs(ds.latitude.values - la).argmin()) for p, (la, lo) in VILLES.items()}
ilon = {p: int(np.abs(ds.longitude.values - lo).argmin()) for p, (la, lo) in VILLES.items()}
inits = pd.DatetimeIndex(ds.init_time.values)
voulus = pd.DatetimeIndex(
    list(pd.date_range('2026-02-25', '2026-07-31'))
    + list(pd.date_range('2026-12-05', '2026-12-17'))
)
presents = voulus[voulus.isin(inits)]
lignes = []
for k0 in range(0, len(presents), 20):
    sous = presents[k0 : k0 + 20]
    x = (
        pr.sel(init_time=sous)
        .isel(latitude=sorted(set(ilat.values())), longitude=sorted(set(ilon.values())))
        .load()
    )
    for p in VILLES:
        v = x.sel(
            latitude=ds.latitude.values[ilat[p]], longitude=ds.longitude.values[ilon[p]]
        ).values
        mm, ok = np.nan_to_num(v) * dt, ~np.isnan(v)
        for k, d in enumerate(sous):
            for j in range(1, 17):
                sel = jour == j
                if ok[k, sel].all():
                    lignes.append([p, d.strftime('%Y-%m-%d'), j, round(float(mm[k, sel].sum()), 3)])
(ICI / 'cache').mkdir(exist_ok=True)
pd.DataFrame(lignes, columns=['ville', 'date_emission', 'echeance_j', 'pluie_prevue_mm']).to_csv(
    ICI / 'cache/gfs_dynamical_2026.csv', index=False
)
