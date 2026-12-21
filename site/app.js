(function () {
  'use strict';

  var D = window.DONNEES;
  if (!D) return;
  var SITES = { bouake: 'Bouaké', korhogo: 'Korhogo' };
  var CULTURES = { mais: 'maïs', riz: 'riz pluvial' };
  var MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
  var JSEM = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];
  var JSEM_COURT = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];
  var APPROCHES = { f: { cle: 'dec', nom: 'Modèle' }, b: { cle: 'b', nom: 'Règle de pluie' }, a: { cle: 'a', nom: 'Climatologie' } };
  var ISSUES = {
    bon: { nom: 'Bon conseil', pl: 'Bons conseils', classe: 'issue--bon' },
    alerte: { nom: 'Fausse alerte', pl: 'Fausses alertes', classe: 'issue--alerte' },
    manque: { nom: 'Jour manqué', pl: 'Jours manqués', classe: 'issue--manque' },
    juste: { nom: 'Attente justifiée', pl: 'Attentes justifiées', classe: 'issue--juste' }
  };
  var NS = 'http://www.w3.org/2000/svg';
  var reduit = window.matchMedia('(prefers-reduced-motion: reduce)');
  var $ = function (id) { return document.getElementById(id); };

  var etat = { page: 'aujourdhui', site: 'bouake', culture: 'mais', annee: '2023', jour: null, approche: 'f' };
  var AUJ = null;
  var AUJ_CHARGE = false;

  // ---------- outils
  function nb(x, dec) { return x.toFixed(dec === undefined ? 1 : dec).replace('.', ','); }
  function mm(x) { return nb(x) + '\u202Fmm'; }
  function pct(p) { return Math.round(p * 100) + '\u202F%'; }
  function parse(s) { var p = s.split('-'); return new Date(+p[0], +p[1] - 1, +p[2]); }
  function iso(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function numJ(d) { return d.getDate() === 1 ? '1er' : String(d.getDate()); }
  function dCourte(d) { return numJ(d) + ' ' + MOIS[d.getMonth()]; }
  function dLongue(d) { return JSEM[d.getDay()] + ' ' + dCourte(d) + ' ' + d.getFullYear(); }
  function majuscule(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function decaler(d, n) { var x = new Date(d); x.setDate(x.getDate() + n); return x; }
  function pluriel(n, mot) { return n + ' ' + mot + (n > 1 ? 's' : ''); }
  function somme(a) { return a.reduce(function (s, v) { return s + v; }, 0); }
  function suiteSeche(v) { var r = 0, m = 0; v.forEach(function (x) { r = x < 1 ? r + 1 : 0; if (r > m) m = r; }); return m; }
  function svg(nom, attrs, parent) {
    var n = document.createElementNS(NS, nom);
    for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function vider(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function ico(c) { return '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">' + c + '</svg>'; }
  var I_OUI = ico('<path d="M5 12.5l4.5 4.5L19 7.5"/>');
  var I_NON = ico('<circle cx="12" cy="12" r="8.5"/><path d="M8.5 12h7"/>');
  var I_CURSEURS = ico('<path d="M5 6h14M5 12h14M5 18h14"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="8" cy="18" r="2"/>');
  var I_PLUIE = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 15a4 4 0 0 1 .5-8 5 5 0 0 1 9.5 1.5A3.5 3.5 0 0 1 17 15z"/><path d="M9 18l-1 2M13 18l-1 2M17 18l-1 2"/></svg>';
  var I_SOLEIL = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4"/></svg>';
  function issue(conseil, fav) { return conseil ? (fav ? 'bon' : 'alerte') : (fav ? 'manque' : 'juste'); }
  function defiler(el) { window.scrollTo({ top: el.getBoundingClientRect().top + window.pageYOffset - 70, behavior: reduit.matches ? 'auto' : 'smooth' }); }

  // ---------- données
  function cle() { return etat.site + '_' + etat.culture; }
  function serie() { return D[cle()]; }
  function joursAnnee(a) { return serie().jours.filter(function (j) { return j.d.slice(0, 4) === String(a); }); }
  function jourPasse() { var s = serie().jours; for (var i = 0; i < s.length; i++) if (s[i].d === etat.jour) return s[i]; return null; }
  function recaler() {
    if (!etat.jour) return;
    var l = joursAnnee(etat.annee), md = etat.jour.slice(4);
    for (var i = 0; i < l.length; i++) if (l[i].d.slice(4) === md) { etat.jour = l[i].d; return; }
    etat.jour = l[0].d;
  }

  // ---------- chargements
  function charger(src, fin) {
    var s = document.createElement('script');
    s.src = src;
    s.onload = function () { fin(true); };
    s.onerror = function () { fin(false); };
    document.body.appendChild(s);
  }
  function chargerAujourdhui() {
    var essai = /[?&]essai\b/.test(location.search);
    charger('donnees/' + (essai ? 'aujourdhui_essai' : 'aujourdhui') + '.js?t=' + Date.now(), function () {
      AUJ = window.AUJOURDHUI || null;
      AUJ_CHARGE = true;
      if (etat.page === 'aujourdhui') rendreAujourdhui();
    });
  }
  var foretPrete = [];
  var foretEtat = 'non';
  function avecForet(fin) {
    if (window.FORET) { fin(); return; }
    foretPrete.push(fin);
    if (foretEtat !== 'non') return;
    foretEtat = 'en cours';
    charger('donnees/foret.js', function (ok) {
      foretEtat = ok ? 'pret' : 'non';
      var l = foretPrete; foretPrete = [];
      if (ok) l.forEach(function (f) { f(); });
    });
  }
  var foretsPreparees = {};
  function modele(c) {
    if (!foretsPreparees[c]) foretsPreparees[c] = window.preparerForet(window.FORET[c]);
    return foretsPreparees[c];
  }

  // ---------- choix culture et zone
  function majChoix() {
    document.querySelectorAll('input[name="culture"]').forEach(function (r) { r.checked = r.value === etat.culture; });
    document.querySelectorAll('input[name="site"]').forEach(function (r) { r.checked = r.value === etat.site; });
    document.querySelectorAll('input[name="approche"]').forEach(function (r) { r.checked = r.value === etat.approche; });
    ['aujourdhui', 'passe'].forEach(function (p) {
      var a = $('n-' + p);
      if (p === etat.page) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
      $('p-' + p).hidden = p !== etat.page;
    });
  }

  // ---------- histogrammes de pluie
  function histo(boite, valeurs, dates, echelle, classe, etiquette) {
    vider(boite);
    boite.setAttribute('role', 'img');
    boite.setAttribute('aria-label', etiquette + ' : ' + valeurs.map(function (v, k) { return dCourte(dates[k]) + ' ' + mm(v); }).join(', '));
    valeurs.forEach(function (v, k) {
      var col = document.createElement('div');
      col.className = 'histo__col';
      var h = Math.max(v > 0 ? 3 : 0, Math.min(100, v / echelle * 100));
      col.innerHTML = '<span class="histo__val">' + (v >= 1 ? nb(v, v >= 10 ? 0 : 1) : v > 0 ? '<1' : '0') + '</span>'
        + '<span class="histo__piste"><span class="histo__barre ' + classe + '" style="height:' + h + '%"></span></span>'
        + '<span class="histo__jour">' + JSEM_COURT[dates[k].getDay()].slice(0, 2) + '<br>' + dates[k].getDate() + '</span>';
      boite.appendChild(col);
    });
  }

  // ---------- simulation : seule la prévision change
  function creerSimu(boite, prefixe, base, ctx) {
    var bornes = D[ctx.cle].bornes;
    var sim = { pp: base.prev9[0], fut: base.prev9.slice(1) };
    var t = prefixe + '-simu-t';
    boite.innerHTML = '<section class="simu" aria-labelledby="' + t + '">'
      + '<h2 class="simu__titre" id="' + t + '">Et si la prévision change&nbsp;?</h2>'
      + '<p class="avertissement">' + I_CURSEURS + 'Simulation : seule la pluie annoncée change. La pluie tombée et le sol restent ceux mesurés.</p>'
      + '<div class="resultat" aria-live="polite">'
      + '<div class="resultat__bloc"><p class="resultat__lib"><i class="pastille-coul pastille-coul--f"></i>Modèle</p><p class="resultat__mot" data-r="mot"></p><p class="resultat__proba" data-r="proba"></p>'
      + '<div class="barre barre--fine" aria-hidden="true"><div class="barre__piste"><div class="barre__rempli" data-r="barre"></div><div class="barre__seuil" data-r="seuil"></div></div></div></div>'
      + '<div class="resultat__bloc"><p class="resultat__lib"><i class="pastille-coul pastille-coul--b"></i>Règle de pluie</p><p class="resultat__mot" data-r="regle"></p><p class="resultat__proba" data-r="regle-sous"></p></div>'
      + '</div>'
      + '<div class="curseur"><div class="curseur__tete"><label class="curseur__lib" for="' + prefixe + '-pp">Pluie annoncée pour ce jour</label><span class="curseur__val" data-r="ppv"></span></div>'
      + '<input type="range" id="' + prefixe + '-pp" min="0" max="' + bornes.prevue_max + '" step="0.5">'
      + '<p class="curseur__orig">Prévision du matin : ' + mm(base.prev9[0]) + '</p></div>'
      + '<div class="prev9"><p class="prev9__titre">Pluie annoncée les 8 jours suivants</p><p class="prev9__aide">Touchez un jour pour le rendre sec ou pluvieux.</p><div class="prev9__jours" data-r="jours"></div></div>'
      + '<button class="bouton bouton--trait" type="button" data-r="retour">' + ico('<path d="M4 12a8 8 0 1 0 2.5-5.8M4 4v4h4"/>') + 'Revenir à la prévision du matin</button>'
      + '</section>';
    var q = function (k) { return boite.querySelector('[data-r="' + k + '"]'); };
    var V = D[ctx.cle].variables, c = ctx.culture, crit = D[ctx.cle].critere;
    var ix = function (n) { return V.indexOf(n); };
    var d0 = ctx.date;
    var pluvieux = base.prev9.slice(1).filter(function (v) { return v >= 1; });
    var defaut = pluvieux.length ? Math.round(somme(pluvieux) / pluvieux.length * 10) / 10 : bornes.prevue_pluie_moy;
    var curseur = boite.querySelector('input[type="range"]');

    function calculer() {
      var E = [sim.pp].concat(sim.fut);
      var modifie = E.some(function (v, k) { return v !== base.prev9[k]; });
      if (modifie && !window.FORET) { avecForet(calculer); return; }
      var p = base.proba, semer = !!base.dec, regle = !!base.regle;
      var tombe = somme(base.passe), suite = suiteSeche(sim.fut);
      if (modifie) {
        var x = base.x.slice();
        x[ix('pp_j')] = E[0];
        x[ix('pp_j1')] = E[1];
        x[ix('pp_5j')] = somme(E.slice(0, 5));
        x[ix('pp_9j')] = somme(E);
        x[ix('pp_jours_secs_9j')] = E.filter(function (v) { return v < 1; }).length;
        x[ix('pp_suite_seche')] = suite;
        x[ix('cum_obs_prev_' + c)] = x[ix(c === 'mais' ? 'pluie_2j' : 'pluie_4j')] + E[0];
        var m = modele(c);
        p = window.probaForet(m, x);
        semer = p >= m.seuil;
        var nj = base.njp + (E[0] >= 1 ? 1 : 0);
        regle = tombe + E[0] >= crit.seuil_mm && nj >= crit.jours_pluie && suite <= crit.suite_max;
      }
      var avant = q('mot').textContent;
      q('mot').textContent = semer ? 'Semer' : 'Attendre';
      q('proba').textContent = pct(p) + ' de chances';
      q('barre').style.width = (p * 100) + '%';
      q('seuil').style.left = 'calc(' + (ctx.seuil * 100) + '% - 1.5px)';
      q('regle').textContent = regle ? 'Semer' : 'Attendre';
      q('regle-sous').innerHTML = 'Pluie : ' + mm(tombe + E[0]) + ' sur ' + crit.seuil_mm + '<br>Sec de suite annoncé : ' + pluriel(suite, 'jour') + ' (' + crit.suite_max + ' au plus)';
      var r = boite.querySelector('.resultat');
      if (avant && avant !== q('mot').textContent && !reduit.matches) { r.classList.remove('change'); void r.offsetWidth; r.classList.add('change'); }
      q('ppv').textContent = mm(sim.pp);
      q('ppv').classList.toggle('modifie', sim.pp !== base.prev9[0]);
      curseur.setAttribute('aria-valuetext', mm(sim.pp));
    }

    function jours() {
      var zone = q('jours');
      vider(zone);
      sim.fut.forEach(function (v, k) {
        var b = document.createElement('button');
        b.type = 'button';
        var val = sim.fut[k], pl = val >= 1, dk = decaler(d0, k + 1);
        b.className = 'pj ' + (pl ? 'pj--pluie' : 'pj--sec') + (val !== base.prev9[k + 1] ? ' modifie' : '');
        b.setAttribute('aria-pressed', pl ? 'true' : 'false');
        b.innerHTML = '<span>' + dk.getDate() + '</span><span class="visuellement-cache"> ' + MOIS[dk.getMonth()] + ', pluie annoncée </span>'
          + (pl ? I_PLUIE : I_SOLEIL) + '<span class="pj__mm">' + (pl ? nb(val, val >= 10 ? 0 : 1) : '0') + '</span><span class="visuellement-cache"> mm' + (pl ? '' : ', jour sec') + '</span>';
        b.addEventListener('click', function () {
          var orig = base.prev9[k + 1], cur = sim.fut[k];
          sim.fut[k] = (cur >= 1) === (orig >= 1) ? (orig >= 1 ? 0 : defaut) : orig;
          jours();
          calculer();
          zone.children[k].focus();
        });
        zone.appendChild(b);
      });
    }

    curseur.value = Math.min(bornes.prevue_max, sim.pp);
    curseur.addEventListener('input', function () { sim.pp = parseFloat(curseur.value); calculer(); });
    q('retour').addEventListener('click', function () {
      sim.pp = base.prev9[0]; sim.fut = base.prev9.slice(1);
      curseur.value = Math.min(bornes.prevue_max, sim.pp);
      jours(); calculer();
    });
    jours();
    calculer();
  }

  // ---------- page 1 : aujourd'hui
  function rendreAujourdhui() {
    var vide = $('a-vide'), hors = $('a-hors'), sais = $('a-saison');
    if (!AUJ_CHARGE) { $('a-maj').textContent = 'Chargement du conseil du jour…'; return; }
    if (!AUJ || !AUJ.series || !AUJ.series[cle()]) {
      vide.hidden = false; hors.hidden = true; sais.hidden = true;
      $('a-maj').textContent = ''; $('a-simu').innerHTML = '';
      document.querySelector('.barres-pluie').hidden = true;
      return;
    }
    vide.hidden = true;
    document.querySelector('.barres-pluie').hidden = false;
    var s = AUJ.series[cle()], J = parse(AUJ.jour);
    var t = AUJ.calcule_le.slice(11, 16).replace(':', '\u202Fh\u202F');
    $('a-maj').innerHTML = '<strong>' + majuscule(dLongue(J)) + '</strong><span>Conseil pour 6&nbsp;h du matin, publié vers 11&nbsp;h, quand la pluie de la veille est disponible. Dernier calcul : ' + dCourte(parse(AUJ.calcule_le.slice(0, 10))) + ', ' + t + ' (heure d\'Abidjan).</span>';
    $('a-essai').hidden = !AUJ.essai;
    if (AUJ.essai) $('a-essai').textContent = 'Rejeu de test du ' + dCourte(J) + ' ' + J.getFullYear() + ', avec les sources de remplacement.';
    var auj = new Date();
    var enRetard = !AUJ.essai && AUJ.jour < iso(auj);
    $('a-retard').hidden = !enRetard;
    if (enRetard) $('a-retard').textContent = 'La mise à jour d\'aujourd\'hui n\'est pas encore disponible : voici le conseil du ' + dCourte(J) + '.';

    var recDates = s.pluie_recente.map(function (r) { return parse(r.d); });
    var recVals = s.pluie_recente.map(function (r) { return r.mm; });
    var prevDates = s.prev9.map(function (v, k) { return decaler(J, k); });
    var echelle = Math.max(20, Math.max.apply(null, recVals.concat(s.prev9)));
    var jusqu = AUJ.pluie_jusqu_au ? parse(AUJ.pluie_jusqu_au) : decaler(J, -1);
    $('a-recente-titre').textContent = AUJ.complet === false
      ? 'Pluie tombée, connue jusqu\'au ' + dCourte(jusqu) : 'Pluie tombée, 7 derniers jours';
    histo($('a-recente'), recVals, recDates, echelle, 'histo__barre--tombee', 'Pluie tombée');
    histo($('a-prevue'), s.prev9, prevDates, echelle, 'histo__barre--prevue', 'Pluie annoncée');

    if (!s.en_saison) {
      hors.hidden = false; sais.hidden = true;
      $('a-simu').innerHTML = '';
      var ouv = parse(s.ouverture), ferm = parse(s.fermeture);
      $('a-hors-mot').textContent = 'Pas de conseil aujourd\'hui';
      $('a-ouverture').textContent = 'La saison de semis du ' + CULTURES[etat.culture] + ' à ' + SITES[etat.site] + ' ouvre le ' + dCourte(ouv) + ' ' + ouv.getFullYear() + '.';
      $('a-hors-sous').textContent = 'Elle ferme le ' + dCourte(ferm) + '. Le modèle n\'a appris que sur les jours de cette saison.';
      return;
    }
    hors.hidden = true; sais.hidden = false;
    $('a-quand').textContent = 'Ce matin, ' + SITES[etat.site] + ', ' + CULTURES[etat.culture];
    $('a-mot').innerHTML = '<small>Le modèle dit :</small>' + (s.dec ? 'Semer' : 'Attendre');
    $('a-barre').style.width = (s.proba * 100) + '%';
    $('a-seuil').style.left = 'calc(' + (s.seuil * 100) + '% - 1.5px)';
    $('a-proba').textContent = pct(s.proba);
    var tombe = somme(s.passe);
    $('a-tombe').innerHTML = nb(tombe) + '<small>mm</small>';
    $('a-tombe-sous').textContent = s.passe.length === 2 ? 'hier et avant-hier' : 'les 4 derniers jours';
    $('a-annonce').innerHTML = nb(s.prev9[0]) + '<small>mm</small>';
    $('a-secs').innerHTML = s.sec9 + '<small>sur 9</small>';
    $('a-auto').innerHTML = autonomieTexte(s.auto);
    creerSimu($('a-simu'), 'a', { prev9: s.prev9, x: s.x, passe: s.passe, njp: s.njp, proba: s.proba, dec: s.dec, regle: s.regle },
      { cle: cle(), culture: etat.culture, seuil: s.seuil, date: J });
  }
  function autonomieTexte(a) {
    var plafond = serie().autonomie.plafond;
    if (a === null || a === undefined) return '?';
    return (a >= plafond ? plafond + '+' : a) + '<small>' + (a > 1 ? 'jours' : 'jour') + '</small>';
  }

  // ---------- page 2 : saisons passées
  function compter(liste, k) {
    var c = { bon: 0, alerte: 0, manque: 0, juste: 0 };
    liste.forEach(function (j) { c[issue(j[k], j.fav)]++; });
    return c;
  }
  function f1(c) { return 2 * c.bon / Math.max(1, 2 * c.bon + c.alerte + c.manque); }

  function rendrePasse() {
    var box = $('annees');
    vider(box);
    ['2021', '2022', '2023', '2024', '2025'].forEach(function (a) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'puce-annee';
      b.textContent = a;
      b.setAttribute('aria-pressed', a === etat.annee ? 'true' : 'false');
      b.addEventListener('click', function () { etat.annee = a; recaler(); allerA(); });
      box.appendChild(b);
    });
    var liste = joursAnnee(etat.annee), ap = APPROCHES[etat.approche];
    var c = compter(liste, ap.cle);
    var coul = { f: 'var(--modele)', b: 'var(--regle)', a: 'var(--clim)' }[etat.approche];
    document.documentElement.style.setProperty('--approche', coul);
    var tuiles = [
      ['bon', 'semer, et favorable', '<i style="background:' + coul + '"></i><i style="background:var(--fav)"></i>'],
      ['alerte', 'semer, mais pas favorable', '<i style="background:' + coul + '"></i><i style="background:var(--sec)"></i>'],
      ['manque', 'attendre, mais favorable', '<i style="background:var(--fond)"></i><i style="background:var(--fav)"></i>'],
      ['juste', 'attendre, et pas favorable', '<i style="background:var(--fond)"></i><i style="background:var(--sec)"></i>']
    ];
    $('s-comptes').innerHTML = tuiles.map(function (t) {
      return '<div class="compte"><p class="compte__val">' + c[t[0]] + '</p><p class="compte__lib"><span class="tuile-mini" aria-hidden="true">' + t[2] + '</span>'
        + (c[t[0]] > 1 ? ISSUES[t[0]].pl : ISSUES[t[0]].nom) + '</p><p class="compte__sous">' + ap.nom + ' : ' + t[1] + '</p></div>';
    }).join('');

    var cal = $('s-cal');
    vider(cal);
    var parMois = {};
    liste.forEach(function (j) { var m = j.d.slice(5, 7); (parMois[m] = parMois[m] || []).push(j); });
    Object.keys(parMois).sort().forEach(function (m) {
      var jours = parMois[m], d0 = parse(jours[0].d);
      var bloc = document.createElement('div');
      bloc.className = 'mois';
      bloc.innerHTML = '<p class="mois__nom">' + MOIS[d0.getMonth()] + ' ' + d0.getFullYear() + '</p>'
        + '<div class="mois__sem" aria-hidden="true"><span>L</span><span>M</span><span>M</span><span>J</span><span>V</span><span>S</span><span>D</span></div>';
      var grille = document.createElement('div');
      grille.className = 'mois__grille';
      var decal = (d0.getDay() + 6) % 7;
      for (var k = 0; k < decal; k++) { var v = document.createElement('span'); v.className = 'jour jour--vide'; grille.appendChild(v); }
      jours.forEach(function (j) {
        var dj = parse(j.d), cons = j[ap.cle];
        var b = document.createElement('button');
        b.type = 'button';
        b.className = 'jour' + (cons ? ' jour--semer' : '') + (j.fav ? ' jour--fav' : '') + (j.d === etat.jour ? ' jour--actif' : '');
        b.setAttribute('aria-label', dj.getDate() + ' ' + MOIS[dj.getMonth()] + ' : ' + ap.nom.toLowerCase() + ' ' + (cons ? 'semer' : 'attendre') + ', verdict ' + (j.fav ? 'favorable' : 'non favorable') + ' (' + ISSUES[issue(cons, j.fav)].nom.toLowerCase() + ')');
        b.innerHTML = '<span class="jour__c"></span><span class="jour__v"></span><span class="jour__n"><b>' + dj.getDate() + '</b></span>';
        b.addEventListener('click', function () { etat.jour = j.d; allerA(); defiler($('m-bloc')); });
        grille.appendChild(b);
      });
      bloc.appendChild(grille);
      cal.appendChild(bloc);
    });

    var tous = serie().jours, lignes = '', f1s = [];
    ['f', 'b', 'a'].forEach(function (a) {
      var cc = compter(tous, APPROCHES[a].cle);
      f1s.push(APPROCHES[a].nom.toLowerCase() + ' ' + nb(f1(cc), 2));
      lignes += '<tr' + (a === etat.approche ? ' class="actif"' : '') + '><td><i class="pastille-coul pastille-coul--' + a + '"></i> ' + APPROCHES[a].nom + '</td><td>' + cc.bon + '</td><td>' + cc.alerte + '</td><td>' + cc.manque + '</td></tr>';
    });
    $('s-bilan').innerHTML = lignes;
    $('s-f1').textContent = 'Sur ces 5 saisons (' + SITES[etat.site] + ', ' + CULTURES[etat.culture] + ') : score F1 ' + f1s.join(', ') + '. Le score F1 va de 0 à 1 et combine bons conseils, fausses alertes et jours manqués. Ce sont les valeurs du mémoire.';

    rendreMatin();
  }

  function rendreMatin() {
    var bloc = $('m-bloc'), j = etat.jour ? jourPasse() : null;
    if (!j) { bloc.hidden = true; $('m-simu').innerHTML = ''; return; }
    bloc.hidden = false;
    var s = serie(), d = parse(j.d);
    var sel = $('m-jour');
    vider(sel);
    var liste = joursAnnee(etat.annee);
    liste.forEach(function (k) {
      var o = document.createElement('option'), dk = parse(k.d);
      o.value = k.d;
      o.textContent = JSEM_COURT[dk.getDay()] + ' ' + dCourte(dk) + ' ' + dk.getFullYear();
      sel.appendChild(o);
    });
    sel.value = j.d;
    var i = liste.indexOf(j);
    $('m-prec').disabled = i <= 0;
    $('m-suiv').disabled = i >= liste.length - 1;
    $('m-quand').textContent = majuscule(dLongue(d)) + ', 6 h, ' + SITES[etat.site] + ', ' + CULTURES[etat.culture];
    $('m-mot').innerHTML = '<small>Le modèle a dit :</small>' + (j.dec ? 'Semer' : 'Attendre');
    $('m-barre').style.width = (j.proba * 100) + '%';
    $('m-seuil').style.left = 'calc(' + (s.seuil * 100) + '% - 1.5px)';
    $('m-proba').textContent = pct(j.proba);
    var tombe = somme(j.passe);
    $('m-tombe').innerHTML = nb(tombe) + '<small>mm</small>';
    $('m-tombe-sous').textContent = j.passe.length === 2 ? 'les 2 jours d\'avant' : 'les 4 jours d\'avant';
    $('m-annonce').innerHTML = nb(j.pp) + '<small>mm</small>';
    $('m-secs').innerHTML = j.sec9 + '<small>sur 9</small>';
    $('m-auto').innerHTML = autonomieTexte(j.auto);

    var c = s.critere, nj = j.njp + (j.pp >= 1 ? 1 : 0);
    var acquis = tombe >= c.seuil_mm && j.njp >= c.jours_pluie;
    var avec = tombe + j.pp >= c.seuil_mm && nj >= c.jours_pluie;
    var t = $('m-cond-titre');
    t.className = 'condition__titre' + (acquis || avec ? ' condition__titre--oui' : '');
    t.innerHTML = (acquis || avec ? I_OUI : I_NON) + '<span>' + (acquis ? 'Assez de pluie déjà tombée' : avec ? 'Assez de pluie si la pluie annoncée tombe' : 'Pas encore assez de pluie') + '</span>';
    var regle = etat.culture === 'mais' ? 'Il faut 20 mm en 3 jours, ce jour compris' : 'Il faut 25 mm en 5 jours, ce jour compris, avec 3 jours de pluie';
    $('m-cond-texte').textContent = regle + ' : ' + mm(tombe) + ' tombés et ' + mm(j.pp) + ' annoncés' + (etat.culture === 'riz' ? ' ; ' + pluriel(nj, 'jour') + ' de pluie en tout.' : '.');
    dessinerTube(j.passe, j.pp, c.seuil_mm);
    cacherVerdict();
    creerSimu($('m-simu'), 'm', { prev9: j.prev9, x: j.x, passe: j.passe, njp: j.njp, proba: j.proba, dec: j.dec, regle: j.b },
      { cle: cle(), culture: etat.culture, seuil: s.seuil, date: d });
  }

  function dessinerTube(passe, pp, seuil) {
    var fig = $('m-tube');
    vider(fig);
    var total = somme(passe) + pp;
    var haut = Math.max(seuil * 1.5, total * 1.12);
    var X = 22, L = 30, Y0 = 118, H = 110;
    var y = function (v) { return Y0 - (v / haut) * H; };
    var s = svg('svg', { viewBox: '0 0 64 124' }, fig);
    var defs = svg('defs', {}, s);
    var motif = svg('pattern', { id: 'hach', width: 5, height: 5, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' }, defs);
    svg('rect', { width: 5, height: 5, fill: '#dcebf6' }, motif);
    svg('rect', { width: 2.2, height: 5, fill: '#2e86c1' }, motif);
    var cp = svg('clipPath', { id: 'tube-c' }, defs);
    svg('rect', { x: X, y: Y0 - H, width: L, height: H, rx: 7 }, cp);
    svg('rect', { x: X, y: Y0 - H, width: L, height: H, rx: 7, fill: '#eef1ec' }, s);
    var g = svg('g', { 'clip-path': 'url(#tube-c)', class: 'remplissage' }, s);
    var b = 0;
    passe.forEach(function (v) {
      if (v <= 0) return;
      svg('rect', { x: X, y: y(b + v), width: L, height: y(b) - y(b + v), fill: '#1d5f8c', stroke: '#fff', 'stroke-width': 1.2 }, g);
      b += v;
    });
    if (pp > 0) svg('rect', { x: X, y: y(b + pp), width: L, height: y(b) - y(b + pp), fill: 'url(#hach)', stroke: '#2e86c1', 'stroke-width': 1 }, g);
    svg('rect', { x: X, y: Y0 - H, width: L, height: H, rx: 7, fill: 'none', stroke: '#9aa39c', 'stroke-width': 1.5 }, s);
    svg('line', { x1: X - 5, x2: X + L + 5, y1: y(seuil), y2: y(seuil), stroke: '#1c211d', 'stroke-width': 2.2, 'stroke-dasharray': '4 3' }, s);
    var tx = svg('text', { x: X - 7, y: y(seuil) + 4, 'text-anchor': 'end', 'font-size': 10, 'font-weight': 700, fill: '#1c211d', 'font-family': 'Lexend, sans-serif' }, s);
    tx.textContent = seuil;
    fig.classList.remove('anime');
    if (!reduit.matches) { void fig.offsetWidth; fig.classList.add('anime'); }
  }

  function cacherVerdict() {
    $('m-verdict').hidden = true;
    var b = $('m-reveler');
    b.setAttribute('aria-expanded', 'false');
    b.querySelector('span').textContent = 'Voir ce qui s\'est passé';
  }
  function basculerVerdict() {
    var v = $('m-verdict'), b = $('m-reveler');
    if (!v.hidden) { cacherVerdict(); return; }
    var s = serie(), j = jourPasse(), is = issue(j.dec, j.fav);
    v.className = 'verdict' + (j.fav ? '' : ' verdict--non');
    $('v-mot').textContent = j.fav ? 'Jour favorable' : 'Jour non favorable';
    var p = $('v-issue');
    p.className = 'pastille ' + ISSUES[is].classe;
    p.textContent = 'Le modèle : ' + ISSUES[is].nom.toLowerCase();
    $('v-jour').innerHTML = nb(j.pj) + '<small>mm</small>';
    $('v-mois').innerHTML = Math.round(j.p30) + '<small>mm</small>';
    $('v-sec').innerHTML = j.suite + '<small>' + (j.suite > 1 ? 'jours' : 'jour') + '</small>';
    $('v-sec-sous').textContent = s.critere.suite_max + ' au plus pour le ' + (etat.culture === 'mais' ? 'maïs' : 'riz');
    v.hidden = false;
    v.classList.remove('revele');
    void v.offsetWidth;
    v.classList.add('revele');
    b.setAttribute('aria-expanded', 'true');
    b.querySelector('span').textContent = 'Cacher le verdict';
  }

  // ---------- adresse et rendu
  function ancre() {
    var p = new URLSearchParams();
    p.set('page', etat.page);
    p.set('site', etat.site);
    p.set('culture', etat.culture);
    if (etat.page === 'passe') {
      p.set('annee', etat.annee);
      if (etat.jour) p.set('jour', etat.jour);
    }
    return '#' + p.toString();
  }
  function lireAncre() {
    var p = new URLSearchParams(location.hash.slice(1));
    if (p.get('page') === 'passe' || p.get('page') === 'aujourdhui') etat.page = p.get('page');
    if (SITES[p.get('site')]) etat.site = p.get('site');
    if (CULTURES[p.get('culture')]) etat.culture = p.get('culture');
    if (/^20(2[1-5])$/.test(p.get('annee') || '')) etat.annee = p.get('annee');
    var j = p.get('jour');
    etat.jour = null;
    if (j && D[cle()].jours.some(function (k) { return k.d === j; })) { etat.jour = j; etat.annee = j.slice(0, 4); }
  }
  function rendre() {
    majChoix();
    if (etat.page === 'aujourdhui') rendreAujourdhui(); else rendrePasse();
  }
  function allerA() {
    var h = ancre();
    if (location.hash !== h) history.replaceState(null, '', h);
    rendre();
  }

  function init() {
    lireAncre();
    rendre();
    if (location.hash !== ancre()) history.replaceState(null, '', ancre());
    chargerAujourdhui();
    document.querySelectorAll('input[name="culture"], input[name="site"]').forEach(function (r) {
      r.addEventListener('change', function () { etat[r.name] = r.value; recaler(); allerA(); });
    });
    ['aujourdhui', 'passe'].forEach(function (p) {
      $('n-' + p).addEventListener('click', function (e) { e.preventDefault(); etat.page = p; allerA(); });
    });
    document.querySelector('.marque').addEventListener('click', function (e) { e.preventDefault(); etat.page = 'aujourdhui'; allerA(); window.scrollTo(0, 0); });
    $('m-jour').addEventListener('change', function () { etat.jour = this.value; allerA(); });
    $('m-prec').addEventListener('click', function () { pas(-1); });
    $('m-suiv').addEventListener('click', function () { pas(1); });
    $('m-reveler').addEventListener('click', basculerVerdict);
    $('m-fermer').addEventListener('click', function () { etat.jour = null; allerA(); defiler($('s-cal')); });
    document.querySelectorAll('input[name="approche"]').forEach(function (r) {
      r.addEventListener('change', function () { etat.approche = r.value; rendrePasse(); });
    });
    document.querySelectorAll('.info').forEach(function (b) {
      b.addEventListener('click', function () {
        var cible = $(b.getAttribute('aria-controls')), ouvert = b.getAttribute('aria-expanded') === 'true';
        b.setAttribute('aria-expanded', ouvert ? 'false' : 'true');
        cible.hidden = ouvert;
      });
    });
    window.addEventListener('hashchange', function () { lireAncre(); rendre(); });
  }
  function pas(n) {
    var l = joursAnnee(etat.annee), i = l.indexOf(jourPasse()) + n;
    if (i < 0 || i >= l.length) return;
    etat.jour = l[i].d;
    allerA();
  }

  init();
})();
