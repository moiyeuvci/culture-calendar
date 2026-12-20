// Contrôle : probabilités de la forêt calculées en JavaScript (même code que la page)
// contre celles de scikit-learn, sur tous les jours de test 2021-2025.
// Exécution : node pipeline/controles/controle_js.js
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ici = __dirname;
const ctx = { window: {} };
vm.runInNewContext(fs.readFileSync(path.join(ici, '../../site/donnees/foret.js'), 'utf8'), ctx);
vm.runInNewContext(fs.readFileSync(path.join(ici, '../../site/foret_calcul.js'), 'utf8'), ctx);
const ref = JSON.parse(fs.readFileSync(path.join(ici, 'controle_proba_python.json'), 'utf8'));

let ok = true;
for (const c of Object.keys(ref)) {
  const modele = ctx.window.preparerForet(ctx.window.FORET[c]);
  let ecart = 0, desaccords = 0;
  ref[c].X.forEach((x, k) => {
    const p = ctx.window.probaForet(modele, x);
    ecart = Math.max(ecart, Math.abs(p - ref[c].p[k]));
    if ((p >= ref[c].seuil) !== (ref[c].p[k] >= ref[c].seuil)) desaccords++;
  });
  console.log(`${c} : ${ref[c].X.length} jours, écart max ${ecart.toExponential(2)}, décisions différentes ${desaccords}`);
  if (ecart >= 1e-6 || desaccords) ok = false;
}
console.log(ok ? 'Contrôle réussi' : 'Contrôle échoué');
process.exit(ok ? 0 : 1);
