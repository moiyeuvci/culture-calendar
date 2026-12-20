"""Mise à jour quotidienne du conseil de semis (maïs et riz pluvial, Bouaké et Korhogo).

Calcule, pour le jour J, les variables du modèle de l'essai final avec des sources disponibles le
matin même, puis la probabilité de la forêt aléatoire figée, la règle de pluie et l'autonomie du
sol, et écrit site/donnees/aujourdhui.json (et aujourdhui.js pour une page ouverte comme fichier).
Hors des saisons de semis du mémoire, aucune probabilité n'est calculée.

Sources de remplacement (non validées dans le mémoire, données provisoires) :
- pluie tombée : TAMSAT v3.2 journalière (publiée vers 10 h UTC pour la veille) ;
- pluie prévue : GFS 0,25 degré, run de 00 h UTC de la veille (bucket public NOAA sur AWS) ;
- sol, air, ETP : Open-Meteo, modèle ecmwf_ifs (jours passés de l'API de prévision).
Si une source manque, le fichier existant n'est pas modifié (aucun conseil avec des données trouées).

Exécution (une fois par jour vers 11 h UTC ; relancer plus tard ne refait rien si le jour est fait) :
    python pipeline/mise_a_jour.py
    python pipeline/mise_a_jour.py --date 2026-04-15   # rejeu de test, écrit aujourdhui_essai.json
"""

import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import calcul
import sources

ICI = Path(__file__).resolve().parent
# Dossier des fichiers du jour (volume partagé dans Docker), site/donnees par défaut
DONNEES = Path(os.environ.get('DOSSIER_JOUR', ICI.parent / 'site/donnees'))
CACHE = ICI / 'cache'
P = calcul.PARAMS
VILLES = list(P['sites'])
CULTURES = list(P['cultures'])


class SourceManquante(Exception):
    pass


def conseil(J, mode_etat, runs=None, cache=CACHE, version_tamsat='3.2', etat_fourni=None):
    """Résultat du jour J pour les deux sites et les deux cultures."""
    statut = {(v, c): calcul.saison(J, v, c) for v in VILLES for c in CULTURES}
    en_saison = any(s[0] for s in statut.values())
    hier = J - timedelta(days=1)
    debut_pluie = calcul.besoin_pluie(J) if en_saison else J - timedelta(days=10)
    debut_bilan = J - timedelta(days=92)
    debut_pluie = min(debut_pluie, debut_bilan) if en_saison else debut_pluie
    mailles = {v: P['sites'][v]['tamsat_maille'] for v in VILLES}
    pluie = sources.pluie_tamsat(debut_pluie, hier, version_tamsat, mailles, cache)

    def trous(fin, n):
        return [
            d
            for v in VILLES
            for d in calcul.jours_avant(fin + timedelta(days=1), n)
            if d not in pluie[v] or pluie[v][d] != pluie[v][d]
        ]

    # En saison, aucun jour ne doit manquer. Hors saison, aucun conseil n'est calculé :
    # la pluie récente peut s'arrêter un ou deux jours avant la veille, avec sa date.
    connue = hier
    if en_saison:
        trou = trous(hier, (J - debut_pluie).days)
    else:
        while trous(connue, 7) and connue > hier - timedelta(days=2):
            connue -= timedelta(days=1)
        trou = trous(connue, 7)
    if trou:
        raise SourceManquante(
            f'TAMSAT v{version_tamsat} : {len(trou)} jour(s) manquant(s), dernier {max(trou)}'
        )
    points = {v: P['sites'][v]['gfs'] for v in VILLES}
    prev, emission = sources.prevision_9j(J, points, cache, runs)
    if prev is None:
        raise SourceManquante('GFS : runs de 00 h UTC de J-1 et J-2 indisponibles')
    etat = {}
    if en_saison:
        for v in VILLES:
            if etat_fourni:
                etat[v] = etat_fourni[v]
            else:
                la, lo = P['sites'][v]['openmeteo']
                etat[v] = sources.etat_openmeteo(la, lo, debut_bilan, hier, mode_etat)
            trou = [d for d in calcul.jours_avant(J, 92) if d not in etat[v]]
            if trou:
                raise SourceManquante(
                    f'Open-Meteo {v} : {len(trou)} jour(s) incomplet(s), dernier {trou[-1]}'
                )
    foret = calcul.charger_foret()
    sortie = {}
    for v in VILLES:
        site = P['sites'][v]
        recente = [
            {'d': d.isoformat(), 'mm': round(pluie[v][d], 1)}
            for d in calcul.jours_avant(connue + timedelta(days=1), 7)
        ]
        for c in CULTURES:
            ouvert, ouv, ferm = statut[(v, c)]
            q = P['cultures'][c]
            r = {
                'en_saison': ouvert,
                'ouverture': ouv.isoformat(),
                'fermeture': ferm.isoformat(),
                'pluie_recente': recente,
                'prev9': [round(x, 2) for x in prev[v]],
            }
            if ouvert:
                x = calcul.variables_du_jour(J, v, c, pluie[v], etat[v], prev[v])
                xv = [x[n] for n in q['variables']]
                p = calcul.proba_foret(foret[c], xv)
                etp = {d: e['et0_fao_evapotranspiration'] for d, e in etat[v].items()}
                auto, reserve = calcul.autonomie(J, v, c, pluie[v], etp, debut_bilan, prev[v])
                nfen = q['fenetre'] - 1
                r.update(
                    proba=round(p, 4),
                    seuil=round(q['seuil'], 4),
                    dec=int(p >= q['seuil']),
                    regle=calcul.regle_pluie(x, c),
                    passe=[round(pluie[v][d], 2) for d in calcul.jours_avant(J, nfen)],
                    njp=int(x['jours_pluie_2j' if nfen == 2 else 'jours_pluie_4j']),
                    pp=round(x['pp_j'], 1),
                    sec9=int(x['pp_jours_secs_9j']),
                    auto=auto,
                    reserve=round(reserve, 1),
                    x=[calcul.f32(z) for z in xv],
                )
            sortie[f'{site["cle"]}_{c}'] = r
    return {
        'jour': J.isoformat(),
        'pluie_jusqu_au': connue.isoformat(),
        'complet': connue == hier,
        'run_gfs': f'{emission.isoformat()} 00 h UTC',
        'calcule_le': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
        'sources': {
            'pluie': f'TAMSAT v{version_tamsat}',
            'prevision': 'GFS 0,25 degré (NOAA)',
            'etat': 'Open-Meteo ecmwf_ifs'
            if mode_etat != 'era5'
            else 'Open-Meteo ERA5 / ERA5-Land',
        },
        'series': sortie,
    }


def ecrire(res, nom):
    DONNEES.mkdir(parents=True, exist_ok=True)
    texte = json.dumps(res, ensure_ascii=False, separators=(',', ':'))
    # Écriture puis renommage : le site ne lit jamais un fichier à moitié écrit
    for fichier, contenu in (
        (f'{nom}.json', texte),
        (f'{nom}.js', f'window.AUJOURDHUI={texte};\n'),
    ):
        tmp = DONNEES / f'.{fichier}.tmp'
        tmp.write_text(contenu, encoding='utf-8')
        os.replace(tmp, DONNEES / fichier)


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--date', type=date.fromisoformat, help='rejeu de test pour une date passée')
    a.add_argument('--force', action='store_true', help='refaire le jour même s’il est déjà fait')
    args = a.parse_args()
    J = args.date or datetime.now(timezone.utc).date()
    nom = 'aujourdhui_essai' if args.date else 'aujourdhui'
    actuel = DONNEES / f'{nom}.json'
    if not args.force and not args.date and actuel.exists():
        fait = json.loads(actuel.read_text(encoding='utf-8'))
        if fait.get('jour') == J.isoformat() and fait.get('complet', True):
            print(J, ': déjà à jour')
            return 0
    try:
        res = conseil(J, 'historique' if args.date else 'prevision')
    except SourceManquante as e:
        print(J, ': source manquante, fichier conservé.', e)
        return 1
    res['essai'] = bool(args.date)
    ecrire(res, nom)
    for k, r in res['series'].items():
        if r['en_saison']:
            print(
                J,
                k,
                'proba',
                r['proba'],
                'semer' if r['dec'] else 'attendre',
                'autonomie',
                r['auto'],
            )
        else:
            print(J, k, 'hors saison, ouverture', r['ouverture'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
