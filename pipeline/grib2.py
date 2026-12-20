"""Lecture minimale de messages GRIB2 du GFS (grille latitude-longitude, compactage simple ou complexe).

Couvre ce que la mise à jour lit : le cumul de pluie APCP « 0-N heures » des fichiers pgrb2.0p25,
compactés par le NCEP avec le gabarit 5.3 (compactage complexe et différences spatiales) ou, pour
un champ constant, le gabarit 5.0. Référence : WMO, Manual on Codes, FM 92 GRIB édition 2.
"""

import struct

import numpy as np

UNITE_H = {0: 1 / 60, 1: 1, 2: 24, 10: 3, 11: 6, 12: 12, 13: 1 / 3600}


def _signe(octets):
    """Entier GRIB2 signé (bit de signe puis valeur absolue)."""
    v = int.from_bytes(octets, 'big')
    n = 8 * len(octets) - 1
    return -(v & ((1 << n) - 1)) if v >> n else v


def _bits(buf, pos, largeur):
    """Entiers non signés de largeurs variables (<= 32 bits) lus aux positions pos (en bits)."""
    pos = np.asarray(pos, np.int64)
    largeur = np.asarray(largeur, np.int64)
    out = np.zeros(len(pos), np.int64)
    k = largeur > 0
    if not k.any():
        return out
    b = np.frombuffer(bytes(buf) + b'\0' * 8, np.uint8).astype(np.uint64)
    i = pos[k] >> 3
    mot = np.zeros(k.sum(), np.uint64)
    for d in range(5):
        mot = (mot << np.uint64(8)) | b[i + d]
    decal = (40 - (pos[k] & 7) - largeur[k]).astype(np.uint64)
    masque = (np.uint64(1) << largeur[k].astype(np.uint64)) - np.uint64(1)
    out[k] = ((mot >> decal) & masque).astype(np.int64)
    return out


def messages(donnees):
    """Découpe un fichier GRIB2 en messages : liste de dicts {section: octets}."""
    out, i = [], 0
    while i < len(donnees):
        assert donnees[i : i + 4] == b'GRIB' and donnees[i + 7] == 2, 'pas un message GRIB2'
        n = struct.unpack('>Q', donnees[i + 8 : i + 16])[0]
        j, sec = i + 16, {}
        while j < i + n - 4:
            ls, num = struct.unpack('>I', donnees[j : j + 4])[0], donnees[j + 4]
            sec[num] = donnees[j : j + ls]
            j += ls
        out.append(sec)
        i += n
    return out


def cumul_heures(sec4):
    """(début, fin) en heures du cumul décrit par le gabarit de produit 4.8."""
    s = sec4
    assert struct.unpack('>H', s[7:9])[0] == 8, 'gabarit de produit 4.8 attendu'
    debut = struct.unpack('>I', s[18:22])[0] * UNITE_H[s[17]]
    assert s[46] == 1, 'cumul attendu'
    duree = struct.unpack('>I', s[49:53])[0] * UNITE_H[s[48]]
    return debut, debut + duree


def grille(sec3):
    """Latitudes et longitudes (degrés) d'une grille régulière (gabarit 3.0)."""
    s = sec3
    assert struct.unpack('>H', s[12:14])[0] == 0, 'grille latitude-longitude attendue'
    ni, nj = struct.unpack('>II', s[30:38])
    la1, lo1 = _signe(s[46:50]) / 1e6, _signe(s[50:54]) / 1e6
    la2, lo2 = _signe(s[55:59]) / 1e6, _signe(s[59:63]) / 1e6
    assert s[71] & 0b10100000 == 0, 'balayage ouest-est par lignes attendu'
    lat = np.linspace(la1, la2, nj)
    lon = lo1 + (lo2 - lo1) / max(ni - 1, 1) * np.arange(ni) if lo2 >= lo1 else None
    if lon is None:  # grille qui franchit le méridien 0
        lon = (lo1 + ((lo2 + 360 - lo1) / (ni - 1)) * np.arange(ni)) % 360
    return lat, lon


def valeurs(sec5, sec6, sec7):
    """Valeurs du champ (ordre de la grille)."""
    s5, d = sec5, sec7[5:]
    assert sec6[5] == 255, 'masque de bits non pris en charge'
    n = struct.unpack('>I', s5[5:9])[0]
    gab = struct.unpack('>H', s5[9:11])[0]
    R = struct.unpack('>f', s5[11:15])[0]
    E, D = _signe(s5[15:17]), _signe(s5[17:19])
    nb = s5[19]
    if gab == 0:
        X = _bits(d, np.arange(n) * nb, np.full(n, nb)) if nb else np.zeros(n, np.int64)
    elif gab in (2, 3):
        assert s5[22] == 0, 'valeurs manquantes non prises en charge'
        ng = struct.unpack('>I', s5[31:35])[0]
        ref_l, nb_l = s5[35], s5[36]
        ref_n, inc_n = struct.unpack('>I', s5[37:41])[0], s5[41]
        dernier, nb_n = struct.unpack('>I', s5[42:46])[0], s5[46]
        pos = 0
        if gab == 3:
            ordre, no = s5[47], s5[48]
            ext = [_signe(d[k * no : (k + 1) * no]) for k in range(ordre + 1)]
            pos = 8 * no * (ordre + 1)

        def lire(nbits, nombre):
            nonlocal pos
            v = (
                _bits(d, pos + np.arange(nombre) * nbits, np.full(nombre, nbits))
                if nbits
                else np.zeros(nombre, np.int64)
            )
            pos += -(-(nbits * nombre) // 8) * 8
            return v

        ref = lire(nb, ng)
        larg = lire(nb_l, ng) + ref_l
        long_ = lire(nb_n, ng) * inc_n + ref_n
        long_[-1] = dernier
        assert long_.sum() == n, 'longueurs de groupes incohérentes'
        lg = np.repeat(larg, long_)
        debut = pos + np.concatenate([[0], np.cumsum(larg * long_)[:-1]])
        posv = (
            np.repeat(debut, long_)
            + (np.arange(n) - np.repeat(np.cumsum(long_) - long_, long_)) * lg
        )
        X = _bits(d, posv, lg) + np.repeat(ref, long_)
        if gab == 3:
            if ordre == 1:
                X[0] = ext[0]
                X[1:] += ext[1]
                X = np.cumsum(X)
            else:
                assert ordre == 2
                y = X[2:] + ext[2]
                g = np.concatenate([[ext[1] - ext[0]], (ext[1] - ext[0]) + np.cumsum(y)])
                X = np.concatenate([[ext[0]], ext[0] + np.cumsum(g)])
    else:
        raise ValueError(f'gabarit de compactage 5.{gab} non pris en charge')
    return (R + X.astype(np.float64) * 2.0**E) / 10.0**D


def cumul_pluie(donnees, points, fin_h):
    """Cumul APCP 0..fin_h (mm) au point de grille le plus proche de chaque (lat, lon)."""
    for sec in messages(donnees):
        if sec[4][9:11] != bytes([1, 8]):  # catégorie 1 (humidité), paramètre 8 (APCP)
            continue
        debut, fin = cumul_heures(sec[4])
        if debut != 0 or abs(fin - fin_h) > 1e-6:
            continue
        lat, lon = grille(sec[3])
        val = valeurs(sec[5], sec[6], sec[7]).reshape(len(lat), len(lon))
        out = []
        for la, lo in points:
            i = int(np.abs(lat - la).argmin())
            j = int(np.abs(((lon - lo % 360) + 180) % 360 - 180).argmin())
            out.append(max(0.0, float(val[i, j])))
        return out
    raise ValueError(f'cumul APCP 0-{fin_h} h absent')
