"""Contrôle : la forêt lue par la mise à jour (Python sans scikit-learn) redonne les probabilités
de scikit-learn sur les 2 420 matins par culture de controle_proba_python.json.
Exécution : python pipeline/controles/controle_foret.py
"""

import json
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI.parent))
import calcul  # noqa: E402

foret = calcul.charger_foret()
ref = json.loads((ICI / 'controle_proba_python.json').read_text())
ok = True
for c, r in ref.items():
    p = [calcul.proba_foret(foret[c], x) for x in r['X']]
    ecart = max(abs(a - b) for a, b in zip(p, r['p']))
    dec = sum((a >= r['seuil']) != (b >= r['seuil']) for a, b in zip(p, r['p']))
    print(f'{c} : {len(p)} matins, écart max {ecart:.2e}, décisions différentes {dec}')
    ok &= ecart < 1e-6 and dec == 0
print('Contrôle réussi' if ok else 'ÉCHEC')
sys.exit(0 if ok else 1)
