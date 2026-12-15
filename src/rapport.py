"""Résultats des grilles du Loto Foot : pronostic, résultat, verdict et raison, pour chaque match de grille.

- data/journal/grilles.jsonl : le pronostic de chaque match de grille, enregistré une fois, avant la clôture. Une ligne
  n’est jamais modifiée. Une prévision enregistrée après la clôture est « reconstituee » : affichée, elle ne compte pas
  dans le bilan. data/journal/exclusions.json liste les prévisions à ne pas compter du tout. Un match sans pronostic
  (équipe inconnue) est recalculé tant que sa grille n’est pas close ; une ligne n’est ajoutée que si son résultat change.
- Résultats : championnats suivis (football-data) ; pour les autres matchs, page « Résultats et rapports » de
  Pronosoft (data/resultats/pronosoft.json, alimenté par src/pronosoft.py collecter).
- Chaque match reçoit un verdict, une explication, et, quand le pronostic est faux, une raison. Les raisons sont comptées
  dans le bilan pour voir ce qui fait échouer le modèle.
- Chaque prévision garde aussi la contribution de chaque facteur (points de probabilité, src/croise.py) : la fiche d’un
  match cite les plus forts, pour le pronostic et pour le résultat réel.

Sortie : data/resultats.json, lu par l’onglet « Résultats ». Usage : python3 src/rapport.py (lancé par boucle.sh).
Les probabilités reprennent la formule de l’application (src/croise.py), à partir de data/donnees_publiees.json.
"""
import datetime as dt
import json
import math
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from croise import (ALIAS_EQUIPES, ALIAS_PRONOSOFT, calcul_match, canon_pronosoft, cle,  # noqa: E402
                    norm, trouver_equipe)

RACINE = pathlib.Path(__file__).resolve().parent.parent
DONNEES = RACINE / 'data'
GRILLES = RACINE / 'grilles'
JOURNAL_GRILLES = DONNEES / 'journal' / 'grilles.jsonl'
EXCLUSIONS_JOURNAL = DONNEES / 'journal' / 'exclusions.json'
PRONOSOFT = DONNEES / 'resultats' / 'pronosoft.json'
PRONOSOFT_GRILLES = DONNEES / 'resultats' / 'grilles_pronosoft.json'
SORTIE = DONNEES / 'resultats.json'
GRILLES_PRIVEES = {153}       # grille personnelle : exclue de toutes les sorties (demande initiale)
GRILLES_AFFICHEES = 12        # les grilles les plus récentes dans l’onglet
ORDRE = ['H', 'D', 'A']
ETIQ = {'H': '1', 'D': 'N', 'A': '2'}
NOM_ISSUE = {'1': 'victoire à domicile', 'N': 'match nul', '2': 'victoire à l’extérieur'}
FENETRE_JOURS = 3             # tolérance entre la date de clôture d’une grille et la date du match (football-data)
FENETRE_PRONOSOFT_JOURS = 14  # une page Pronosoft est relevée quelques jours après le match au plus tard
RELEVES_JOURS = 7             # résultats relevés par Pronosoft pour les grilles non suivies : sur ce nombre de jours
VERSION_METHODE = 3          # 3 : modèle de la saison en cours, sans Elo ni malus d’absences (les versions 1 et 2 ne sont plus bilancées)
SEUIL_FAVORI = 0.5            # au-dessus de cette probabilité, le pronostic désigne un favori net
PESEES_MAX = 3                # facteurs cités pour une prévision : les plus forts, dans un sens ou dans l’autre
PESEES_SEUIL = 1.0            # en points de probabilité : un facteur plus faible n’est pas cité
MIN_PESEES_CONCLUSION = 100   # prévisions résolues avec détail par facteur avant de conclure sur un facteur
FAMILLES = {
    'bilan':'bilan à domicile / à l’extérieur', 'forme': 'forme', 'attaque': 'buts marqués',
    'defense': 'buts encaissés', 'repos': 'repos', 'charge': 'nombre de matchs récents', 'tirs': 'tirs cadrés',
    'tirs_encaisses': 'tirs cadrés concédés', 'corners': 'corners', 'cartons': 'cartons',
}
LIBELLES_PESEES = {
    'bilan_dom': 'le bilan à domicile de {dom}',
    'bilan_ext': 'le bilan à l’extérieur de {ext}',
    'forme_dom': 'la forme de {dom}',
    'forme_ext': 'la forme de {ext}',
    'attaque_dom': 'les buts marqués par {dom}',
    'defense_dom': 'les buts encaissés par {dom}',
    'attaque_ext': 'les buts marqués par {ext}',
    'defense_ext': 'les buts encaissés par {ext}',
    'repos_dom': 'le repos de {dom}',
    'repos_ext': 'le repos de {ext}',
    'charge_dom': 'le nombre de matchs récents de {dom}',
    'charge_ext': 'le nombre de matchs récents de {ext}',
    'tirs_dom': 'les tirs cadrés de {dom}',
    'tirs_encaisses_dom': 'les tirs cadrés concédés par {dom}',
    'tirs_ext': 'les tirs cadrés de {ext}',
    'tirs_encaisses_ext': 'les tirs cadrés concédés par {ext}',
    'corners_dom': 'les corners de {dom}',
    'corners_ext': 'les corners de {ext}',
    'cartons_dom': 'les cartons de {dom}',
    'cartons_ext': 'les cartons de {ext}',
}
CAUSES = {
    'nul': 'Match nul, peu probable selon le modèle',
    'surprise': 'Favori battu',
    'serre': 'Match trop serré pour trancher',
}
# Aucun facteur signalé avant le match : les absences sont des alertes, sans effet sur les probabilités, et les matchs
# hors des 16 championnats n’ont pas de prévision.
FACTEURS = {}
TRANCHES = [(0.0, 0.45, 'pronostic à moins de 45 %'), (0.45, 0.6, 'pronostic de 45 à 60 %'),
            (0.6, 1.01, 'pronostic à 60 % et plus')]
MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août',
        'septembre', 'octobre', 'novembre', 'décembre']


def date_fr(d):
    return ('1er' if d.day == 1 else str(d.day)) + ' ' + MOIS[d.month - 1] + ' ' + str(d.year)


def pct(p):
    return str(round(p * 100))


def charger_jsonl(chemin):
    if not chemin.exists():
        return []
    with open(chemin, encoding='utf-8') as f:
        return [json.loads(l) for l in f if l.strip()]


def cle_entree(e):
    """Identifiant d’une prévision de grille : le format, le numéro de la grille et le match (clôture et équipes)."""
    return (e['format'], e['numero'], e['id'])


def derniere_par_grille(entrees):
    """Pour chaque prévision de grille, sa dernière ligne du journal (une ligne plus récente remplace l’ancienne)."""
    return {cle_entree(e): e for e in entrees}


def charger_exclusions():
    """Prévisions à ne pas compter ni afficher : data/journal/exclusions.json, par format, numéro et identifiant."""
    if not EXCLUSIONS_JOURNAL.exists():
        return set()
    contenu = json.loads(EXCLUSIONS_JOURNAL.read_text(encoding='utf-8'))
    return {(x['format'], x['numero'], x['id']) for x in contenu.get('entrees', [])}


def prevision_du_bilan(entrees, exclues):
    """Pour chaque match, la dernière prévision qui compte dans le bilan : ni reconstituée après la clôture, ni exclue.
    Un match qui figure dans deux grilles n’est compté qu’une fois."""
    retenues = {}
    for e in entrees:
        if e.get('reconstituee') or cle_entree(e) in exclues:
            continue
        retenues[e['id']] = e
    return retenues


def nom_application(nom):
    """Nom d’une équipe ramené au nom de l’application (alias Pronosoft, puis alias des grilles)."""
    cle_nom = cle(nom)
    return ALIAS_PRONOSOFT.get(cle_nom) or ALIAS_EQUIPES.get(cle_nom) or nom


def meme_equipe(a, b):
    """Deux noms désignent la même équipe s’ils ont un mot en commun (« Lazio » et « Lazio Rome », « Annecy » et « Annecy FC »)."""
    mots_a = {m for m in re.findall(r'[a-z0-9]+', norm(nom_application(a))) if len(m) >= 3}
    mots_b = {m for m in re.findall(r'[a-z0-9]+', norm(nom_application(b))) if len(m) >= 3}
    return bool(mots_a & mots_b)


def charger_grilles():
    """Toutes les grilles présentes dans grilles/ (sauf la grille privée) : format, numéro, clôture et matchs."""
    out = []
    for fichier in sorted(GRILLES.glob('loto-foot-*.json')):
        contenu = json.loads(fichier.read_text(encoding='utf-8'))
        for grille in contenu.get('grilles', []):
            if grille['numero'] in GRILLES_PRIVEES:
                continue
            out.append({'format': contenu['format'], 'numero': grille['numero'], 'cloture': grille['cloture'],
                        'matchs': grille['matchs']})
    return out


def pronostic_match(donnees, domicile, exterieur):
    """Champs du pronostic d’un match de grille, ou la raison pour laquelle il n’y en a pas."""
    h, a = trouver_equipe(donnees, domicile), trouver_equipe(donnees, exterieur)
    r = calcul_match(donnees, h, a) if h and a else None
    if r is None:
        if h and a:
            return {'non_prevu': 'match entre deux championnats'}
        return {'non_prevu': 'équipe hors des 16 championnats suivis'}
    p = r['p']
    out = {'proba': {ETIQ[c]: round(p[c], 6) for c in ORDRE},
           'pronostic': ETIQ[max(ORDRE, key=lambda c: p[c])],
           'methode': r['methode'], 'ligue': h['ligue']}
    out['contributions'] = {f: {ETIQ[c]: v[c] for c in ORDRE} for f, v in r['contributions'].items()}
    return out


def enregistrer_grilles(donnees, grilles, maintenant, aujourdhui, reconstituee=False):
    """Ajoute au journal le pronostic de chaque match de grille, avant le match. Une ligne existante n’est pas modifiée.
    Une prévision enregistrée après la clôture de sa grille est marquée « reconstituee » : elle ne compte pas dans le bilan."""
    instant = dt.datetime.fromisoformat(maintenant)
    actuelles = derniere_par_grille(charger_jsonl(JOURNAL_GRILLES))
    nouvelles = []
    for g in grilles:
        date_cloture = g['cloture'][:10]
        ouverte = instant < dt.datetime.fromisoformat(g['cloture'])
        for n, m in enumerate(g['matchs'], 1):
            cle_id = '%s|%s|%s' % (date_cloture, m['domicile'], m['exterieur'])
            cle_prevision = (g['format'], g['numero'], cle_id)
            ancienne = actuelles.get(cle_prevision)
            # Une prévision déjà enregistrée n’est refaite que si la méthode a changé et que la grille n’est pas close.
            # Un match sans prévision (équipe inconnue) est recalculé tant que la grille est ouverte, mais réécrit seulement
            # si son résultat change : sinon le journal s’allongerait à chaque passage.
            a_jour = ancienne is not None and 'proba' in ancienne and ancienne.get('version_methode', 1) == VERSION_METHODE
            if ancienne is not None and (a_jour or not ouverte):
                continue
            base = {'id': cle_id, 'enregistree_le': maintenant, 'format': g['format'], 'numero': g['numero'], 'n': n,
                    'cloture': g['cloture'], 'date': date_cloture, 'domicile': m['domicile'],
                    'exterieur': m['exterieur']}
            if reconstituee or not ouverte:
                base['reconstituee'] = True
            entree = {**base, **pronostic_match(donnees, m['domicile'], m['exterieur']), 'version_methode': VERSION_METHODE}
            # Toujours sans prévision, pour la même raison et dans la même version : rien de nouveau à écrire
            sans_changement = (ancienne is not None and 'non_prevu' in ancienne and 'non_prevu' in entree
                               and ancienne.get('version_methode', 1) == VERSION_METHODE
                               and ancienne['non_prevu'] == entree['non_prevu'])
            if sans_changement:
                continue
            if ancienne is not None and 'proba' in ancienne:
                entree['remplace'] = ancienne['enregistree_le']
            actuelles[cle_prevision] = entree
            nouvelles.append(entree)
    if nouvelles:
        JOURNAL_GRILLES.parent.mkdir(parents=True, exist_ok=True)
        with open(JOURNAL_GRILLES, 'a', encoding='utf-8') as f:
            for e in nouvelles:
                f.write(json.dumps(e, ensure_ascii=False) + '\n')
    return nouvelles


def charger_championnats():
    """Résultats des championnats suivis (football-data). Liste vide si indisponibles (exécution hors publication)."""
    try:
        from load import load_all
        return load_all() if (DONNEES / 'raw').exists() else []
    except Exception as e:  # sans ces données, seuls les résultats Pronosoft sont utilisés
        print('résultats des championnats indisponibles :', type(e).__name__)
        return []


def charger_pronosoft():
    if not PRONOSOFT.exists():
        return []
    return json.loads(PRONOSOFT.read_text(encoding='utf-8')).get('matchs', [])


def charger_grilles_pronosoft():
    """Résultats relevés par Pronosoft, par grille (« 7-138 »), avec l’ordre des matchs."""
    if not PRONOSOFT_GRILLES.exists():
        return {}
    return json.loads(PRONOSOFT_GRILLES.read_text(encoding='utf-8')).get('grilles', {})


def resultat_grille(e, grilles):
    """Résultat d’un match de grille, rapproché par les noms des deux équipes ; le numéro de grille et le format donnent
    la grille. Si le match porte ces noms à une autre position, c’est lui qui compte. Si aucun match de la grille, ou
    plusieurs, ne portent ces noms, il n’y a pas de résultat : mieux vaut aucun verdict qu’un verdict sur le mauvais match.
    Renvoie source, date du relevé, score et issue (1, N ou 2), ou None si le score n’est pas encore relevé."""
    g = grilles.get('%d-%d' % (e['format'], e['numero']))
    if g is None:
        return None
    candidats = [i for i, m in enumerate(g['matchs'])
                 if meme_equipe(m['domicile'], e['domicile']) and meme_equipe(m['exterieur'], e['exterieur'])]
    k = e['n'] - 1
    if k in candidats:
        i = k
    elif len(candidats) == 1:
        i = candidats[0]
    else:
        return None
    m = g['matchs'][i]
    if not m.get('score'):
        return None
    a, b = (int(x) for x in m['score'].split('-'))
    issue = '1' if a > b else ('N' if a == b else '2')
    return {'source': 'pronosoft', 'date': g['maj'], 'score': '%d – %d' % (a, b), 'issue': issue}


def explication_ok(e):
    prono, p = e['pronostic'], e['proba'][e['pronostic']]
    if prono == 'N':
        texte = 'Le match nul était l’issue la plus probable (%s %%) : il s’est produit.' % pct(p)
    elif p >= SEUIL_FAVORI:
        equipe = e['domicile'] if prono == '1' else e['exterieur']
        texte = '%s était favori à %s %%, et a gagné.' % (equipe, pct(p))
    else:
        texte = ('Pronostic « %s » le plus probable, mais sans favori net (%s %%) : il s’est confirmé.'
                 % (NOM_ISSUE[prono], pct(p)))
    return texte


def facteurs_de(e):
    """Facteurs signalés avant le match qui peuvent expliquer un échec. Aucun : le modèle ne tient pas compte des
    absences, et les matchs hors des 16 championnats n’ont pas de prévision (voir FACTEURS)."""
    return []


def raison_erreur(e, res):
    """Raison principale d’un pronostic faux (match nul, favori battu, match serré), explication et facteurs."""
    prono, issue = e['pronostic'], res['issue']
    pp, pi = e['proba'][prono], e['proba'][issue]
    equipe = e['domicile'] if prono == '1' else (e['exterieur'] if prono == '2' else None)
    if issue == 'N':
        cause = 'nul'
        texte = ('Match nul : le modèle ne lui donnait que %s %%, contre %s %% pour le pronostic (%s).'
                 % (pct(pi), pct(pp), NOM_ISSUE[prono]))
    elif pp >= SEUIL_FAVORI:
        cause = 'surprise'
        texte = '%s était favori à %s %% et a perdu.' % (equipe or 'Le pronostic', pct(pp))
    else:
        cause = 'serre'
        texte = ('Aucune issue nette : le pronostic (%s) ne dépassait pas %s %%, et le résultat (%s) '
                 'était possible à %s %%.' % (NOM_ISSUE[prono], pct(pp), NOM_ISSUE[issue], pct(pi)))
    return cause, texte, facteurs_de(e)


def raisons_de(e, res):
    """Ce que le modèle retenait pour ce match, et ce qui l’a contredit : marge entre les issues, facteurs les plus forts
    (contributions du modèle). Chaque raison est une phrase précise, tirée des données enregistrées. Le score n’est pas
    répété : il reste sur la ligne du match."""
    prono, issue, p = e['pronostic'], res['issue'], e['proba']
    a, b = (int(x) for x in res['score'].split('–'))
    equipe = e['domicile'] if prono == '1' else (e['exterieur'] if prono == '2' else None)
    marge = (p[prono] - max(v for k, v in p.items() if k != prono)) * 100
    # Facteurs qui poussaient vers le pronostic, les plus forts d’abord
    forts = [libelle_pesee(c, e) for c, v in facteurs_forts(e, prono)[:PESEES_MAX] if v > 0]
    raisons = []
    if prono == issue:
        if forts:
            raisons.append('Le pronostic reposait surtout sur %s.' % ', '.join(forts))
        raisons.append('Marge du modèle : %d points entre le pronostic et l’issue suivante.' % marge)
        if abs(a - b) >= 2:
            raisons.append('Victoire nette : le résultat n’a pas été serré.')
    elif issue == 'N':
        raisons.append('Le modèle donnait %s %% au nul, contre %s %% au pronostic.' % (pct(p['N']), pct(p[prono])))
        raisons.append('Marge de %d points seulement entre le pronostic et le nul : un match fermé.' % marge)
    elif p[prono] >= SEUIL_FAVORI:
        raisons.append('%s était favori à %s %% et a perdu.' % (equipe or 'Le pronostic', pct(p[prono])))
        if forts:
            raisons.append('Les facteurs qui le favorisaient étaient : %s.' % ', '.join(forts))
    else:
        raisons.append('Aucune issue nette : %s à %s %%, %s à %s %%, soit une marge de %d points.'
                       % (NOM_ISSUE[prono], pct(p[prono]), NOM_ISSUE[issue], pct(p[issue]), marge))
    if issue not in (prono, 'N'):
        if abs(a - b) >= 2:
            raisons.append('Défaite nette : l’erreur est franche, ce n’est pas un détail de match.')
        else:
            raisons.append('Un seul but d’écart : un match qui aurait pu basculer.')
    return raisons


def analyser(e, res):
    """Statut, cause principale, facteurs, explication et raisons d’un match de grille."""
    if 'proba' not in e:
        return {'statut': 'sans_pronostic', 'cause': None, 'facteurs': [], 'raisons': [],
                'explication': 'Pas de pronostic : %s.' % e.get('non_prevu', 'donnée manquante')}
    if res is None:
        return {'statut': 'attente', 'cause': None, 'facteurs': [], 'raisons': [],
                'explication': 'Résultat pas encore publié.'}
    if e['pronostic'] == res['issue']:
        return {'statut': 'ok', 'cause': None, 'facteurs': facteurs_de(e), 'explication': explication_ok(e),
                'raisons': raisons_de(e, res)}
    cause, texte, facteurs = raison_erreur(e, res)
    return {'statut': 'ko', 'cause': cause, 'facteurs': facteurs, 'explication': texte, 'raisons': raisons_de(e, res)}


def famille_de(code):
    """Famille d’un facteur : bilan_dom et bilan_ext ont la même famille, forme_dom et forme_ext aussi, etc."""
    return code.rsplit('_', 1)[0] if code.endswith(('_dom', '_ext')) else code


def facteurs_forts(e, etiquette):
    """Facteurs qui pèsent au moins PESEES_SEUIL points sur la probabilité de l’issue, les plus forts d’abord."""
    contrib = e.get('contributions') or {}
    pts = [(code, v[etiquette]) for code, v in contrib.items() if abs(v.get(etiquette, 0)) >= PESEES_SEUIL]
    return sorted(pts, key=lambda kv: -abs(kv[1]))


def compter_familles(listes):
    """Nombre de prévisions où chaque famille apparaît (une fois par prévision)."""
    compte = {}
    for familles in listes:
        for f in set(familles):
            compte[f] = compte.get(f, 0) + 1
    return compte


def facteurs_erreurs(analyses):
    """Familles de facteurs qui ont poussé vers le pronostic raté, et vers le résultat réel, sur les prévisions ratées qui
    ont un détail par facteur. Tant qu’il y a moins de MIN_PESEES_CONCLUSION prévisions détaillées, aucun effectif
    n’est donné : un échantillon si petit ne dit pas quel facteur pèse à tort."""
    resolues = [x for x in analyses if x['a']['statut'] in ('ok', 'ko')]
    detaillees = [x for x in resolues if x['e'].get('contributions')]
    ratees = [x for x in detaillees if x['a']['statut'] == 'ko']
    vers_pronostic = compter_familles(
        [[famille_de(c) for c, v in facteurs_forts(x['e'], x['e']['pronostic']) if v > 0] for x in ratees])
    vers_resultat = compter_familles(
        [[famille_de(c) for c, v in facteurs_forts(x['e'], x['res']['issue']) if v > 0] for x in ratees])

    def liste(compte):
        return [{'famille': FAMILLES.get(f, f), 'n': n} for f, n in sorted(compte.items(), key=lambda kv: (-kv[1], kv[0]))]

    conclusion = len(detaillees) >= MIN_PESEES_CONCLUSION
    return {'detaillees': len(detaillees), 'ratees': len(ratees),
            'sans_detail': len(resolues) - len(detaillees),
            'ratees_sans_detail': sum(1 for x in resolues if x['a']['statut'] == 'ko' and not x['e'].get('contributions')),
            'seuil': MIN_PESEES_CONCLUSION, 'conclusion': conclusion,
            'vers_pronostic': liste(vers_pronostic) if conclusion else [],
            'vers_resultat': liste(vers_resultat) if conclusion else []}


def precision_probas(analyses):
    """Log-loss des probabilités annoncées sur les prévisions résolues : moyenne de −ln(probabilité donnée au résultat réel).
    Plus c’est bas, mieux les probabilités collent aux résultats ; des probabilités égales (1/3) donnent ln 3."""
    pertes = [-math.log(max(x['e']['proba'][x['res']['issue']], 1e-9)) for x in analyses
              if x['a']['statut'] in ('ok', 'ko') and 'proba' in x['e']]
    if not pertes:
        return None
    return {'n': len(pertes), 'log_loss': round(sum(pertes) / len(pertes), 3), 'hasard': round(math.log(3), 3)}


def bilan(analyses):
    """Précision sur les matchs à pronostic résolu, raisons des erreurs, facteurs signalés, et précision par tranche
    de probabilité."""
    resolus = [x for x in analyses if x['a']['statut'] in ('ok', 'ko')]
    ratés = [x for x in resolus if x['a']['statut'] == 'ko']
    ok = len(resolus) - len(ratés)
    causes, facteurs = {}, {}
    for x in ratés:
        causes[x['a']['cause']] = causes.get(x['a']['cause'], 0) + 1
        for f in x['a']['facteurs']:
            facteurs[f] = facteurs.get(f, 0) + 1
    tranches = []
    for bas, haut, libelle in TRANCHES:
        dans = [x for x in resolus if bas <= x['e']['proba'][x['e']['pronostic']] < haut]
        tranches.append({'libelle': libelle, 'n': len(dans), 'ok': sum(1 for x in dans if x['a']['statut'] == 'ok')})
    return {'resolus': len(resolus), 'ok': ok, 'ko': len(ratés),
            'precision': round(ok / len(resolus), 3) if resolus else None,
            'sans_pronostic': sum(1 for x in analyses if x['a']['statut'] == 'sans_pronostic'),
            'en_attente': sum(1 for x in analyses if x['a']['statut'] == 'attente'),
            'causes': [{'code': c, 'libelle': CAUSES[c], 'n': n}
                       for c, n in sorted(causes.items(), key=lambda kv: -kv[1])],
            'facteurs': [{'code': f, 'libelle': FACTEURS[f], 'n': n}
                         for f, n in sorted(facteurs.items(), key=lambda kv: -kv[1])],
            'tranches': tranches, 'facteurs_erreurs': facteurs_erreurs(analyses),
            'precision_probas': precision_probas(analyses)}


def libelle_pesee(code, e):
    """Libellé d’un facteur d’une prévision, avec l’équipe concernée."""
    return LIBELLES_PESEES[code].format(dom=e['domicile'], ext=e['exterieur'])


def pesees(e, issue):
    """Facteurs qui ont le plus pesé sur la probabilité du pronostic, puis sur celle du résultat réel, en points de
    probabilité (variation si ce facteur était neutre). None si la prévision n’a pas été décomposée."""
    contrib = e.get('contributions')
    if not contrib:
        return None

    def classer(etiquette):
        return [{'libelle': libelle_pesee(code, e), 'points': p} for code, p in facteurs_forts(e, etiquette)[:PESEES_MAX]]

    return {'pronostic': classer(e['pronostic']),
            'resultat': classer(issue) if issue and issue != e['pronostic'] else None}


def match_resume(x, noms):
    e, res, a = x['e'], x['res'], x['a']
    championnat = noms.get(e['ligue'], e['ligue']) if 'ligue' in e else 'Sans prévision'
    return {'n': e['n'], 'domicile': e['domicile'], 'exterieur': e['exterieur'], 'championnat': championnat,
            'methode': e.get('methode'), 'pronostic': e.get('pronostic'),
            'pourcent': {c: round(e['proba'][c] * 100) for c in ('1', 'N', '2')} if 'proba' in e else None,
            'score': res['score'] if res else None, 'issue': res['issue'] if res else None,
            'source': res['source'] if res else None,
            'statut': a['statut'], 'cause': a['cause'], 'cause_libelle': CAUSES.get(a['cause']),
            'explication': a['explication'], 'facteurs': [FACTEURS[f] for f in a['facteurs']],
            'reconstituee': bool(e.get('reconstituee')), 'raisons': a.get('raisons', []),
            'pesees': pesees(e, res['issue'] if res else None),
            'pesees_reconstituees': bool(e.get('contributions_reconstituees'))}


def constat_grille(matchs):
    """Constat d’une grille : bilan des pronostics résolus, raison de chaque échec, matchs sans prévision."""
    prefixe = ('Prévisions reconstituées après coup, à partir des données d’avant la clôture. '
               if any(m.get('reconstituee') for m in matchs) else '')
    resolus = [m for m in matchs if m['statut'] in ('ok', 'ko')]
    if not resolus:
        texte = 'Pas encore de résultat à comparer.'
    else:
        bons = sum(1 for m in resolus if m['statut'] == 'ok')
        texte = '%d bon(s) sur %d pronostics résolus (%d %%).' % (bons, len(resolus), round(100 * bons / len(resolus)))
        for m in resolus:
            if m['statut'] == 'ko':
                raison = m['cause_libelle'] or 'raison non déterminée'
                if m['facteurs']:
                    raison += ' ; ' + ', '.join(m['facteurs'])
                texte += ' Raté : %s – %s (%s).' % (m['domicile'], m['exterieur'], raison)
    sans = sum(1 for m in matchs if m['statut'] == 'sans_pronostic')
    if sans:
        texte += ' %d match(s) sans prévision (équipe hors de nos championnats).' % sans
    return prefixe + texte


def grilles_resumees(analyses, noms):
    """Les grilles les plus récentes, avec leurs matchs dans l’ordre de la grille."""
    groupes = {}
    for x in analyses:
        groupes.setdefault((x['e']['format'], x['e']['numero']), []).append(x)
    recentes = sorted(groupes.values(), key=lambda membres: membres[0]['e']['cloture'], reverse=True)
    liste = []
    for membres in recentes[:GRILLES_AFFICHEES]:
        membres.sort(key=lambda x: x['e']['n'])
        cloture = dt.date.fromisoformat(membres[0]['e']['cloture'][:10])
        resumes = [match_resume(x, noms) for x in membres]
        liste.append({'format': membres[0]['e']['format'], 'numero': membres[0]['e']['numero'],
                      'cloture': membres[0]['e']['cloture'], 'cloture_fr': date_fr(cloture),
                      'complete': all(x['res'] is not None for x in membres),
                      'matchs': resumes, 'constat': constat_grille(resumes)})
    return liste


def releves_pronosoft(matchs, suivies, aujourdhui):
    """Résultats relevés par Pronosoft, par grille, pour les grilles non suivies (pas de prévision enregistrée)."""
    limite = aujourdhui - dt.timedelta(days=RELEVES_JOURS)
    groupes = {}
    for m in matchs:
        vu = dt.date.fromisoformat(m['vu'])
        if vu < limite:
            continue
        try:
            a, b = (int(x) for x in m['score'].split('-'))
        except ValueError:
            continue
        issue = '1' if a > b else ('N' if a == b else '2')
        for libelle in m.get('grilles', []):
            parties = libelle.split()
            if len(parties) != 4 or parties[:2] != ['Loto', 'Foot'] or not parties[3].startswith('n'):
                continue
            try:
                cle_grille = (int(parties[2]), int(parties[3][1:]))
            except ValueError:
                continue
            if cle_grille in suivies or cle_grille[1] in GRILLES_PRIVEES:
                continue
            g = groupes.setdefault(cle_grille, {'format': cle_grille[0], 'numero': cle_grille[1], 'releve': vu, 'matchs': []})
            g['releve'] = max(g['releve'], vu)
            g['matchs'].append({'domicile': canon_pronosoft(m['domicile']), 'exterieur': canon_pronosoft(m['exterieur']), 'score': '%d – %d' % (a, b), 'issue': issue})
    liste = sorted(groupes.values(), key=lambda g: (g['releve'], g['numero']), reverse=True)[:GRILLES_AFFICHEES]
    for g in liste:
        g['releve'] = g['releve'].isoformat()
    return liste


def principal():
    maintenant = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    aujourdhui = maintenant.date()
    donnees = json.loads((DONNEES / 'donnees_publiees.json').read_text(encoding='utf-8'))
    noms = {t['ligue']: t.get('ligue_nom', t['ligue']) for t in donnees['equipes']}
    nouvelles = enregistrer_grilles(donnees, charger_grilles(), maintenant.isoformat(), aujourdhui)
    print('grilles : %d matchs nouvellement enregistrés' % len(nouvelles))
    matchs_ps = charger_pronosoft()
    grilles_ps = charger_grilles_pronosoft()
    print('résultats : %d grilles relevées par Pronosoft' % len(grilles_ps))
    # Seules les prévisions de la version de méthode en cours sont affichées et bilancées : le bilan repart de zéro
    entrees = [x for x in charger_jsonl(JOURNAL_GRILLES) if x.get('version_methode', 1) == VERSION_METHODE]
    exclues = charger_exclusions()
    analyses = []
    for e in derniere_par_grille(entrees).values():
        if cle_entree(e) in exclues:
            continue
        res = resultat_grille(e, grilles_ps)
        analyses.append({'e': e, 'res': res, 'a': analyser(e, res)})
    retenues = prevision_du_bilan(entrees, exclues)
    pour_bilan = [x for x in analyses if retenues.get(x['e']['id']) is x['e']]
    suivies = {(x['e']['format'], x['e']['numero']) for x in analyses}
    sortie = {'maj': maintenant.isoformat(), 'bilan': bilan(pour_bilan), 'grilles': grilles_resumees(analyses, noms),
              'releves': releves_pronosoft(matchs_ps, suivies, aujourdhui)}
    SORTIE.write_text(json.dumps(sortie, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    b = sortie['bilan']
    print('résultats écrits : %d pronostics résolus, %d bons ; %d en attente ; %d grilles affichées' % (
        b['resolus'], b['ok'], b['en_attente'], len(sortie['grilles'])))


if __name__ == '__main__':
    principal()
