"""Probabilités d’un match entre deux équipes d’un même championnat, comme l’application (standalone/app.html :
vecteurX, probMatch, calculMatch) : le modèle de la saison en cours, sans Elo.
Entre deux championnats, et pour les équipes hors des 16 championnats suivis (sélections nationales comprises) :
aucune prévision n’est calculée, le choix reste manuel. Les constantes et l’ordre des variables doivent rester identiques
à ceux de l’application : src/test_croise.py le vérifie.
"""
import json
import math
import pathlib
import unicodedata

ORDRE = ['H', 'D', 'A']

# Facteurs qui expliquent une prévision : indices (0 à 23) des variables du modèle, dans l’ordre de model_doc.json.
GROUPES_VARIABLES = [
    ('bilan_dom', [0, 1, 2]), ('bilan_ext', [3, 4, 5]),
    ('forme_dom', [6]), ('forme_ext', [7]),
    ('attaque_dom', [8]), ('defense_dom', [9]), ('attaque_ext', [10]), ('defense_ext', [11]),
    ('repos_dom', [12]), ('repos_ext', [13]), ('charge_dom', [14]), ('charge_ext', [15]),
    ('tirs_dom', [16]), ('tirs_encaisses_dom', [17]), ('tirs_ext', [18]), ('tirs_encaisses_ext', [19]),
    ('corners_dom', [20]), ('corners_ext', [21]), ('cartons_dom', [22]), ('cartons_ext', [23]),
]

# Alias des noms d’équipes : data/alias_equipes.json, la même source que l’application (construire.py l’y met).
ALIAS_EQUIPES = json.loads((pathlib.Path(__file__).resolve().parent.parent / 'data' / 'alias_equipes.json').read_text(encoding='utf-8'))
# Noms de la page de résultats Pronosoft (clés normalisées) vers les noms de l’application.
ALIAS_PRONOSOFT = {'bod/glimt': 'Bodø/Glimt', 'atl madrid': 'Ath Madrid', 'psg': 'Paris SG',
                   'fc barcelone': 'Barcelona', 'inter milan': 'Inter', 'as rome': 'Roma',
                   'aek athnes': 'AEK', 'betis sville': 'Betis', 'como 1907': 'Como', 'club bruges': 'Club Brugge',
                   'fc porto': 'Porto', 'naples': 'Napoli', 'parme': 'Parma', 'la corogne': 'La Coruna',
                   'juventus turin': 'Juventus', 'celta vigo': 'Celta', 'saint-gilloise': 'St. Gilloise',
                   'brighton hove': 'Brighton',
                   'fc sville': 'Sevilla', 'cf valence': 'Valencia', 'werder brme': 'Werder Bremen',
                   'bologne': 'Bologna', 'ath bilbao': 'Ath Bilbao', 'espanyol': 'Espanol',
                   'nottingham f': "Nott'm Forest", 'queens park r': 'QPR', 'nec nimgue': 'Nijmegen',
                   'fribourg': 'Freiburg', 'hambourg': 'Hamburg'}


def norm(texte):
    """Minuscules, sans accents."""
    return ''.join(c for c in unicodedata.normalize('NFD', texte.lower()) if unicodedata.category(c) != 'Mn')


def cle(texte):
    """Clé de comparaison d’un nom d’équipe : sans accents, sans points, espaces réduits."""
    return ' '.join(norm(texte).replace('.', '').split())


def canon_pronosoft(nom):
    """Nom Pronosoft ramené au nom utilisé par l’application."""
    return ALIAS_PRONOSOFT.get(cle(nom), nom)


def vecteur_match(v, w):
    """Les 24 variables du modèle pour « v reçoit w », dans l’ordre du modèle. v et w : statistiques des équipes."""
    return [v['dW'], v['dD'], v['dL'], w['eW'], w['eD'], w['eL'], v['forme'], w['forme'],
            v['gf'], v['ga'], w['gf'], w['ga'], v['rest'], w['rest'], v['load'], w['load'],
            v['cadF'], v['cadA'], w['cadF'], w['cadA'], v['cor'], w['cor'], v['car'], w['car']]


def probas_x(x, modele):
    """Probabilités 1 / N / 2 à partir du vecteur des 24 variables : formule de l’application."""
    z = {c: modele['ordonnee'][c] + sum(modele['coef'][c][j] * (x[j] - modele['moyenne'][j]) / modele['echelle'][j]
                                       for j in range(len(x)))
         for c in ORDRE}
    haut = max(z.values())
    e = {c: math.exp(z[c] - haut) for c in ORDRE}
    total = sum(e.values())
    return {c: e[c] / total for c in ORDRE}


def proba_match(h, a, modele):
    """Probabilités 1 / N / 2 : même calcul que l’application (les 24 variables du modèle, dans son ordre)."""
    return probas_x(vecteur_match(h['vec'], a['vec']), modele)


def contributions_match(x, modele):
    """Effet de chaque facteur sur la probabilité de chaque issue, en points de probabilité : probabilité du match moins
    probabilité si ce facteur était neutre (variables du facteur ramenées à leur moyenne, les autres inchangées)."""
    p = probas_x(x, modele)

    def effet(xv):
        q = probas_x(xv, modele)
        return {c: round(100 * (p[c] - q[c]), 1) for c in ORDRE}

    out = {}
    for code, indices in GROUPES_VARIABLES:
        xv = list(x)
        for j in indices:
            xv[j] = modele['moyenne'][j]
        out[code] = effet(xv)
    return out


def trouver_equipe(donnees, nom):
    """L’équipe d’un nom de grille parmi les 16 championnats suivis (alias compris) ; sinon None."""
    k = cle(nom)
    if not k:
        return None
    cibles = [k] + ([cle(ALIAS_EQUIPES[k])] if k in ALIAS_EQUIPES else [])
    for c in cibles:
        for t in donnees['equipes']:
            if cle(t['equipe']) == c:
                return t
    return None


def calcul_match(donnees, h, a):
    """Probabilités 1 / N / 2 du match « h reçoit a ». Renvoie None si les deux équipes ne sont pas du même
    championnat, ou si l’une d’elles n’a pas de statistiques : aucune prévision n’est alors calculée."""
    if h['ligue'] != a['ligue'] or not h.get('vec') or not a.get('vec'):
        return None
    x = vecteur_match(h['vec'], a['vec'])
    return {'p': probas_x(x, donnees['modele']), 'methode': 'meme_championnat',
            'contributions': contributions_match(x, donnees['modele'])}
