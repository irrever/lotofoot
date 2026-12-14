"""Fiche de qualité du modèle de la saison en cours, recalculée avec le même code que le modèle.
Méthode pas à pas dans le temps : pour chaque date de la saison, à partir du moment où le modèle dispose d’au moins
MIN_ENTRAINEMENT matchs joués, il est entraîné sur les matchs joués avant cette date, puis prédit les matchs de ce jour.
Référence : les fréquences des issues (1, N, 2) des matchs d’entraînement.
Modèle : 24 variables, sans Elo, saison en cours seule (features2.SAISON_MODELE)."""
import math

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

LABELS = ['H', 'D', 'A']
MIN_ENTRAINEMENT = 1000   # matchs joués de la saison avant la première date évaluée


def perte(P, y):
    """Erreur de log-vraisemblance moyenne : plus elle est basse, mieux c’est."""
    idx = {c: i for i, c in enumerate(LABELS)}
    return -float(np.mean([math.log(max(float(P[i][idx[c]]), 1e-12)) for i, c in enumerate(y)]))


def precision(P, y):
    pred = [LABELS[int(np.argmax(p))] for p in P]
    return float(np.mean([a == b for a, b in zip(pred, y)]))


def modele(tr, te):
    Xtr = np.array([r['x'] for r in tr], dtype=float)
    Xte = np.array([r['x'] for r in te], dtype=float)
    sc = StandardScaler().fit(Xtr)
    m = LogisticRegression(C=0.5, max_iter=5000).fit(sc.transform(Xtr), [r['y'] for r in tr])
    cls = list(m.classes_)
    P = np.array(m.predict_proba(sc.transform(Xte)))
    return P[:, [cls.index(c) for c in LABELS]]


def fiche(rows, minimum=MIN_ENTRAINEMENT):
    """rows : matchs de la saison avec leurs variables (features2.build). Retourne la fiche de qualité."""
    ys, P_mod, P_freq, dates = [], [], [], []
    for d in sorted(set(r['date'] for r in rows)):
        tr = [r for r in rows if r['date'] < d]
        te = [r for r in rows if r['date'] == d]
        if len(tr) < minimum:
            continue
        freq = [sum(1 for r in tr if r['y'] == c) / len(tr) for c in LABELS]
        P_mod += modele(tr, te).tolist()
        P_freq += [freq] * len(te)
        ys += [r['y'] for r in te]
        dates.append(d)
    return {'n': len(ys), 'premiere_date': dates[0] if dates else None,
            'moyenne': perte(P_freq, ys), 'modele': perte(P_mod, ys),
            'modele_precision': precision(P_mod, ys)}
