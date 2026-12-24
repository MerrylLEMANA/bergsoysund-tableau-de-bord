"""
06. Maquette du tableau de bord (figure 2 de la proposition), construite avec les VRAIES données
de la table jointe (sorties/bergsoysund_jointe.csv), filtrées comme le ferait le tableau de bord.
Seule la disposition est provisoire : les courbes, nuages, taux et alertes sont calculés.

Filtres globaux (bandeau bleu) : seuls période, durée et direction du vent du pont sont appliqués dans ce script ; les autres sont affichés à pleine étendue.
Filtres locaux (boîtes grises dans chaque panneau) : ne changent que leur panneau.
Écrit sorties/figures/fig_maquette_berg.png et sorties/maquette_etat.json (chiffres affichés).
"""
import json
import numpy as np
import pandas as pd
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
from scipy.cluster.vq import kmeans2
from commun import FIGURES, SORTIES, TABLE_JOINTE, preparer_dossiers
from commun import lire_table

# ---------- données et filtres globaux ----------
d = lire_table(TABLE_JOINTE)
F = dict(debut='2015-03-25', fin='2017-05-30', duree_min=25, dir=(180, 270))
d['debut'] = pd.to_datetime(d['debut'], utc=True, format='ISO8601')
m = ((d.debut >= pd.Timestamp(F['debut'], tz='UTC')) & (d.debut < pd.Timestamp(F['fin'], tz='UTC') + pd.Timedelta(days=1))
     & (d.duree_min >= F['duree_min']) & d.dir_pont.between(*F['dir']))
f = d[m].copy()
f['mois'] = f.debut.dt.tz_localize(None).dt.to_period('M')
f['trim'] = f.debut.dt.tz_localize(None).dt.to_period('Q')
etat = dict(filtres_globaux={k: (list(v) if isinstance(v, tuple) else v) for k, v in F.items()},
            n=int(len(f)), heures=round(float(f.duree_min.sum() / 60), 0),
            pct_vibration_valide=round(float(f.vibration.notna().mean() * 100), 1))

NAVY = '#1f4e79'; BL = '#0072B2'; OR = '#E69F00'; VM = '#D55E00'; GR = '#6b6b6b'; BG = '#009E73'
CTRL_FC, CTRL_EC = '#eeeeee', '#9a9a9a'
W, H = 7.4, 5.72
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 5.2, 'axes.linewidth': .4})
fig = plt.figure(figsize=(W, H), facecolor='white')
bg = fig.add_axes([0, 0, 1, 1]); bg.set_xlim(0, W); bg.set_ylim(0, H); bg.axis('off')


def card(x, y, w, h, title, fc='white', ec='#c9d3e0', lw=.6):
    bg.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0,rounding_size=.07', fc=fc, ec=ec, lw=lw))
    if title: bg.text(x + .09, y + h - .12, title, fontsize=6.4, fontweight='bold', color=NAVY, va='center')


def sub(x, y, w, h):
    a = fig.add_axes([x / W, y / H, w / W, h / H]); a.patch.set_alpha(0)
    a.tick_params(length=1.5, width=.3, labelsize=4.5, pad=1)
    for s in ('top', 'right'): a.spines[s].set_visible(False)
    return a


def ctrl(x, y, w, txt):
    """Boîte grise = filtre local."""
    bg.add_patch(FancyBboxPatch((x, y), w, .13, boxstyle='round,pad=0,rounding_size=.035', fc=CTRL_FC, ec=CTRL_EC, lw=.45))
    bg.text(x + .04, y + .065, txt, fontsize=4.2, color='#222', va='center')


bg.add_patch(Rectangle((0, 0), W, H, fc='#f6f8fb', ec='none'))
# ---------- 1. filtres globaux ----------
card(.08, H - .66, W - .16, .58, None, fc='#dbe8f6', ec=NAVY, lw=.9)
bg.text(.18, H - .2, '1. Filtres globaux', fontsize=6.8, fontweight='bold', color=NAVY, va='center')
bg.text(1.5, H - .2, '(appliqués à tous les panneaux)', fontsize=5.4, color='#33557a', va='center')
labs = ['Période', 'Durée', 'Direction du vent (pont)', 'Hs (m)', 'Vent du pont (m/s)', 'Niveau d\'eau (cm)', 'Pluie']
vals = ['25 mars 2015 à 30 mai 2017', '≥ 25 min', '180° à 270°', '0 à 0,8', '0 à 18', '-123 à 161', 'toutes']
wds = [1.35, .7, 1.35, .75, 1.0, 1.0, .6]
xx = .18
for l, v, w in zip(labs, vals, wds):
    bg.text(xx, H - .37, l, fontsize=4.5, color='#33557a', va='center')
    bg.add_patch(FancyBboxPatch((xx, H - .57), w - .05, .14, boxstyle='round,pad=0,rounding_size=.04', fc='white', ec='#6f93bb', lw=.5))
    bg.text(xx + .05, H - .5, v + '  ▾', fontsize=4.4, color='#222', va='center')
    xx += w
cw, ch, gx, gy = 2.37, 1.52, .09, .07
x0, ytop = .08, H - .74


def pos(i):
    r, c = divmod(i, 3); return x0 + c * (cw + gx), ytop - (r + 1) * ch - r * gy


T = ['2. Aperçu des données', '3. Conditions (vent, vagues)', '4. Vibrations des pontons', '5. Qualité des données',
     '6. Réponse aux vagues et au vent', '7. Profil le long du pont', '8. Regroupement', '9. Alertes']
for i, t in enumerate(T):
    x, y = pos(i); card(x, y, (2 * cw + gx) if i == 7 else cw, ch, t)   # alertes : deux colonnes

# ---------- 2. aperçu ----------
x, y = pos(0)
k = [('Période', 'mars 2015 à mai 2017'), ('Enregistrements', f"{etat['n']:,}".replace(',', ' ')),
     ('Heures enregistrées', f"{int(etat['heures']):,}".replace(',', ' ')), ('Vibration valide', f"{etat['pct_vibration_valide']:.1f} %".replace('.', ','))]
for j, (l, v) in enumerate(k):
    xx = x + .1 + (j % 2) * 1.14; yy = y + .72 - (j // 2) * .6
    bg.add_patch(FancyBboxPatch((xx, yy), 1.06, .5, boxstyle='round,pad=0,rounding_size=.05', fc='#f1f5fa', ec='#c9d3e0', lw=.5))
    bg.text(xx + .53, yy + .38, l, fontsize=4.5, color=GR, ha='center'); bg.text(xx + .53, yy + .15, v, fontsize=(5.2 if j == 0 else 7), fontweight='bold', color=NAVY, ha='center')

# ---------- 3. conditions ----------
x, y = pos(1)
ctrl(x + .09, y + ch - .33, .8, 'Résolution : mois  ▾'); ctrl(x + .95, y + ch - .33, 1.32, 'Variables : vent du pont, Hs  ▾')
mm = f.groupby('mois').agg(U=('vent_pont', 'median'), Hs=('Hs', 'median'))
xs = np.arange(len(mm)); a = sub(x + .3, y + .22, cw - .65, ch - .8)
a.plot(xs, mm.U, color=GR, lw=.9, marker='o', ms=1.6); a.set_ylabel('Vent du pont (m/s)', fontsize=4.5, labelpad=1)
b = a.twinx(); b.plot(xs, mm.Hs, color=BL, lw=.9, ls='--', marker='s', ms=1.6); b.tick_params(length=1.5, width=.3, labelsize=4.5, pad=1)
b.set_ylabel('Hs (m)', fontsize=4.5, labelpad=1); b.spines['top'].set_visible(False)
a.set_xticks(xs[::6]); a.set_xticklabels([str(p) for p in mm.index[::6]], fontsize=4.2)
a.legend(handles=[plt.Line2D([], [], color=GR, lw=1, marker='o', ms=2), plt.Line2D([], [], color=BL, lw=1, ls='--', marker='s', ms=2)],
         labels=['Vent du pont (médiane mensuelle)', 'Hs (médiane mensuelle)'], fontsize=4.0, frameon=False, ncol=2, loc='lower left', bbox_to_anchor=(-.05, 1.0), columnspacing=.8)

# ---------- 4. vibrations des pontons ----------
x, y = pos(2)
ctrl(x + .09, y + ch - .33, .85, 'Pontons : 2, 4, 6  ▾'); ctrl(x + 1.0, y + ch - .33, .55, 'Côté : S  ▾'); ctrl(x + 1.61, y + ch - .33, .65, 'Axe : y  ▾')
a = sub(x + .38, y + .22, cw - .5, ch - .8)
for p, col, ls in zip([2, 4, 6], [BL, VM, BG], ['-', '--', ':']):
    s = f[f'acc_{p}S_y_std'].groupby(f.mois).median()
    a.plot(np.arange(len(s)), s.values, color=col, lw=.9, ls=ls, label=f'Ponton {p} S')
a.set_ylabel('Vibration (m/s²)', fontsize=4.5, labelpad=1); mi = f.groupby('mois').size().index
a.set_xticks(np.arange(len(mi))[::6]); a.set_xticklabels([str(p) for p in mi[::6]], fontsize=4.2)
a.legend(fontsize=4.0, frameon=False, ncol=3, loc='lower left', bbox_to_anchor=(-.05, 1.0), handlelength=1.6, columnspacing=.8)

# ---------- 5. qualité ----------
x, y = pos(3)
ctrl(x + .09, y + ch - .33, 1.05, 'Pas de temps : trimestre  ▾'); ctrl(x + 1.2, y + ch - .33, 1.07, 'Affichage : % présent  ▾')
rows = [('Vibration', f.vibration.notna()), ('Vagues (Hs)', f.Hs.notna()), ('Vent du pont', f.vent_pont.notna()),
        ('Vent Kristiansund', f.vent_station.notna()), ('Pluie', f.pluie_mm_h_tingvoll.notna()), ('GNSS', f.gnss_disponible.astype(bool))]
trs = sorted(f.trim.unique())
M = np.array([[100 * s[f.trim == q].mean() for q in trs] for _, s in rows])
a = sub(x + .72, y + .3, cw - .85, ch - .8)
im = a.imshow(M, aspect='auto', cmap='Blues', vmin=0, vmax=100)
for i in range(M.shape[0]):
    for j in range(M.shape[1]):
        a.text(j, i, f'{M[i, j]:.0f}', ha='center', va='center', fontsize=3.7, color='white' if M[i, j] > 55 else '#222')
a.set_yticks(range(len(rows))); a.set_yticklabels([r[0] for r in rows], fontsize=4.3)
a.set_xticks(range(len(trs))); a.set_xticklabels([f"{str(q)[2:4]}-T{q.quarter}" for q in trs], fontsize=3.9)
for s in a.spines.values(): s.set_visible(False)
bg.text(x + .1, y + .08, 'Pourcentage d\'enregistrements où la variable est présente, par trimestre', fontsize=4.1, color=GR)

# ---------- 6. réponse ----------
x, y = pos(4)
ctrl(x + .09, y + ch - .33, .8, 'x : Hs  ▾'); ctrl(x + .95, y + ch - .33, 1.32, 'Couleur : vent du pont  ▾')
g = f.dropna(subset=['vibration', 'Hs', 'vent_pont'])
a = sub(x + .38, y + .24, cw - .6, ch - .74)
sc = a.scatter(g.Hs, g.vibration, c=g.vent_pont, s=2.2, cmap='viridis', alpha=.75, lw=0)
co = np.polyfit(g.Hs, g.vibration, 1); xs_ = np.linspace(0, g.Hs.max(), 20); a.plot(xs_, np.polyval(co, xs_), color='#222', lw=.8)
a.set_xlabel('Hs (m)', fontsize=4.5, labelpad=1); a.set_ylabel('Vibration (m/s²)', fontsize=4.5, labelpad=1)
cb = fig.colorbar(sc, ax=a, pad=.01, fraction=.05, shrink=.8); cb.ax.tick_params(labelsize=3.8, length=1, width=.3, pad=1); cb.outline.set_linewidth(.3)
cb.set_label('m/s', fontsize=3.9, labelpad=1)
r_ = float(np.corrcoef(g.Hs, g.vibration)[0, 1]); bg.text(x + 1.3, y + .33, f'r = {r_:.2f}'.replace('.', ',') + f' (n = {len(g):,})'.replace(',', ' '), fontsize=4.5, color='#222')

# ---------- 7. profil ----------
x, y = pos(5)
ctrl(x + .09, y + ch - .33, .95, 'Axe : y (transversal)  ▾'); ctrl(x + 1.1, y + ch - .33, .75, 'Statistique : médiane  ▾')
a = sub(x + .38, y + .24, cw - .5, ch - .82)
pn = np.arange(1, 8)
vN = [float(f[f'acc_{p}N_y_std'].median()) for p in pn]; vS = [float(f[f'acc_{p}S_y_std'].median()) for p in pn]
a.bar(pn - .19, vN, .36, color=BL, label='Côté nord'); a.bar(pn + .19, vS, .36, color=OR, label='Côté sud', hatch='////', ec='white', lw=0)
a.set_xlabel('Ponton', fontsize=4.5, labelpad=1); a.set_ylabel('Vibration (m/s²)', fontsize=4.5, labelpad=1)
a.legend(fontsize=4.0, frameon=False, ncol=2, loc='lower left', bbox_to_anchor=(-.05, 1.0))

# ---------- 8. regroupement ----------
x, y = pos(6)
KK = 3
ctrl(x + .09, y + ch - .33, .5, f'k : {KK}  ▾'); ctrl(x + .65, y + ch - .33, 1.62, 'Variables : vent, Hs, vibration  ▾')
g8 = f.dropna(subset=['vibration', 'Hs', 'vent_pont']).copy()
Z = g8[['vent_pont', 'Hs', 'vibration']]; Z = (Z - Z.mean()) / Z.std()
_meilleur = None
for _graine in range(10):           # 10 initialisations k-means++, on garde la meilleure (inertie minimale)
    _c, _lab = kmeans2(Z.to_numpy(), KK, minit='++', seed=_graine)
    _in = float(((Z.to_numpy() - _c[_lab]) ** 2).sum())
    if _meilleur is None or _in < _meilleur[0]: _meilleur = (_in, _lab)
g8['grp'] = _meilleur[1]
ordre = g8.groupby('grp').Hs.median().sort_values().index.tolist()
g8['grp'] = g8.grp.map({o: i for i, o in enumerate(ordre)})
a = sub(x + .38, y + .24, cw - .5, ch - .74)
for gi, (col, mk) in enumerate(zip([BL, OR, VM], ['o', 's', '^'])):
    s = g8[g8.grp == gi]
    a.scatter(s.vent_pont, s.Hs, s=3, color=col, marker=mk, alpha=.7, lw=0, label=f'Groupe {gi + 1} (n = {len(s)}, Hs méd. {s.Hs.median():.2f} m)'.replace('.', ','))
a.set_xlabel('Vent du pont (m/s)', fontsize=4.5, labelpad=1); a.set_ylabel('Hs (m)', fontsize=4.5, labelpad=1)
a.legend(fontsize=3.8, frameon=False, loc='upper left', bbox_to_anchor=(0, 1.06), handletextpad=.1, labelspacing=.25, markerscale=1.5)
etat['groupes'] = [dict(groupe=i + 1, n=int((g8.grp == i).sum()), Hs_mediane=round(float(g8[g8.grp == i].Hs.median()), 3),
                        vent_median=round(float(g8[g8.grp == i].vent_pont.median()), 2)) for i in range(KK)]

# ---------- 9. alertes ----------
x, y = pos(7)
SEUIL = 3.0
ctrl(x + .09, y + ch - .33, .6, f'Seuil : {SEUIL:.0f} σ  ▾'); ctrl(x + .75, y + ch - .33, .8, 'Référence : vagues  ▾'); ctrl(x + 1.62, y + ch - .33, .62, 'Hs min : 0,05  ▾'); ctrl(x + 2.31, y + ch - .33, .26, 'CSV')
g9 = f.dropna(subset=['vibration', 'Hs']).copy(); g9 = g9[(g9.vibration > 0) & (g9.Hs >= 0.05)]
cf = np.polyfit(np.log(g9.Hs), np.log(g9.vibration), 1)
res = np.log(g9.vibration) - np.polyval(cf, np.log(g9.Hs)); g9['z'] = res / res.std()
al = g9[g9.z.abs() > SEUIL].copy(); al = al.reindex(al.z.abs().sort_values(ascending=False).index)
etat['alertes'] = dict(seuil_sigma=SEUIL, n_alertes=int(len(al)), n_evalues=int(len(g9)), modele='log(vibration) ~ log(Hs), vagues seules, Hs >= 0,05 m')
bg.text(x + .1, y + ch - .52, f'{len(al)} alertes sur {len(g9)} enregistrements (Hs ≥ 0,05 m, échelle log)', fontsize=4.4, color=GR)
hdr = ('Date (UTC)', 'Hs (m)', 'Vib. (m/s²)', 'Écart')
cx = [.1, 1.2, 2.0, 3.0]
for j, t in enumerate(hdr): bg.text(x + cx[j], y + ch - .68, t, fontsize=4.5, color=NAVY, fontweight='bold', va='center')
for r, (_, row) in enumerate(al.head(4).iterrows()):
    yy = y + ch - .85 - r * .16
    vals_ = (row.debut.strftime('%Y-%m-%d %H:%M'), f'{row.Hs:.2f}'.replace('.', ','), f'{row.vibration:.4f}'.replace('.', ','), f'{row.z:+.1f} σ'.replace('.', ','))
    for j, t in enumerate(vals_): bg.text(x + cx[j], yy, t, fontsize=4.4, color='#222', va='center')
    bg.plot([x + .08, x + 2 * cw + gx - .1], [yy - .085, yy - .085], color='#dde4ee', lw=.4)
etat['alertes']['premieres'] = [dict(debut=str(r.debut), Hs=round(float(r.Hs), 3), vibration=round(float(r.vibration), 5), z=round(float(r.z), 2)) for _, r in al.head(4).iterrows()]

bg.text(x + .1, y + .03, 'Un écart atypique n\'est pas un dommage : à interpréter. Un Hs faible est proche du bruit de mesure.', fontsize=4.2, color=GR)

bg.text(.1, .17, 'Bandeau bleu : filtres globaux, appliqués à tous les panneaux.  Boîtes grises : filtres locaux, qui ne changent que leur panneau.  '
        'Données réelles de Bergsøysund, filtrées comme indiqué ci-dessus.', fontsize=4.2, color=GR, va='center')

preparer_dossiers()
fig.savefig(FIGURES / 'fig_maquette_berg.png', dpi=250, facecolor='white')
(SORTIES / 'maquette_etat.json').write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding='utf-8')
print('Maquette ->', FIGURES / 'fig_maquette_berg.png')
print(json.dumps(etat, ensure_ascii=False, indent=1))
