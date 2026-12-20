// Évaluation de la forêt aléatoire exportée (scikit-learn compare les variables en float32).
(function (w) {
  'use strict';
  w.preparerForet = function (fo) {
    return {
      variables: fo.variables,
      seuil: fo.seuil,
      debut: Int32Array.from(fo.debut),
      f: Int16Array.from(fo.f),
      t: Float32Array.from(fo.v),
      v: Float64Array.from(fo.v),
      d: Int32Array.from(fo.d)
    };
  };
  w.probaForet = function (m, x) {
    var x32 = Float32Array.from(x);
    var s = 0;
    for (var a = 0; a < m.debut.length; a++) {
      var b = m.debut[a], i = b;
      while (m.f[i] >= 0) i = x32[m.f[i]] <= m.t[i] ? i + 1 : b + m.d[i];
      s += m.v[i];
    }
    return s / m.debut.length;
  };
})(typeof window !== 'undefined' ? window : this);
