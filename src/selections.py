"""Ligue des nations (équipes nationales) : classement des groupes de la ligue A, écrit dans data/selections.json.

Source : historique des matchs internationaux (dépôt martj42/international_results, sur GitHub).
Ce fichier ne contient que des résultats : aucun Elo ni prévision pour les sélections, qui ne font pas partie des
16 championnats suivis par le modèle. Un match de sélections n’a donc pas de pronostic calculé.

Usage : python3 selections.py [chemin_du_csv]
Sans téléchargement possible, le fichier publié précédemment est conservé.
"""
import collections, csv, datetime as dt, json, pathlib, sys, urllib.request

RACINE = pathlib.Path(__file__).resolve().parent.parent
SOURCE = 'https://raw.githubusercontent.com/martj42/international_results/master/results.csv'
CACHE = RACINE / 'data' / 'raw' / 'international_results.csv'   # ignoré par git
SORTIE = RACINE / 'data' / 'selections.json'

# Nations des groupes : nom affiché dans l’application -> nom dans le fichier source
NATIONS = {
    'Albanie': 'Albania', 'Allemagne': 'Germany', 'Andorre': 'Andorra', 'Angleterre': 'England',
    'Argentine': 'Argentina', 'Arménie': 'Armenia', 'Autriche': 'Austria', 'Azerbaïdjan': 'Azerbaijan',
    'Belgique': 'Belgium', 'Biélorussie': 'Belarus', 'Bosnie-Herzégovine': 'Bosnia and Herzegovina',
    'Bulgarie': 'Bulgaria', 'Chili': 'Chile', 'Chypre': 'Cyprus', 'Colombie': 'Colombia', 'Croatie': 'Croatia',
    'Danemark': 'Denmark', 'Écosse': 'Scotland', 'Espagne': 'Spain', 'Estonie': 'Estonia', 'Finlande': 'Finland',
    'France': 'France', 'Gibraltar': 'Gibraltar', 'Géorgie': 'Georgia', 'Grèce': 'Greece', 'Hongrie': 'Hungary',
    'Irlande': 'Republic of Ireland', 'Irlande du Nord': 'Northern Ireland', 'Islande': 'Iceland', 'Italie': 'Italy',
    'Îles Féroé': 'Faroe Islands', 'Kazakhstan': 'Kazakhstan', 'Lettonie': 'Latvia', 'Liechtenstein': 'Liechtenstein',
    'Luxembourg': 'Luxembourg', 'Macédoine du Nord': 'North Macedonia', 'Moldavie': 'Moldova',
    'Monténégro': 'Montenegro', 'Norvège': 'Norway', 'Pays de Galles': 'Wales', 'Pays-Bas': 'Netherlands',
    'Pologne': 'Poland', 'Portugal': 'Portugal', 'Roumanie': 'Romania', 'Saint-Marin': 'San Marino',
    'Serbie': 'Serbia', 'Slovaquie': 'Slovakia', 'Slovénie': 'Slovenia', 'Suisse': 'Switzerland', 'Suède': 'Sweden',
    'Tchéquie': 'Czech Republic', 'Turquie': 'Turkey', 'Ukraine': 'Ukraine', 'Uruguay': 'Uruguay',
}
AFFICHAGE = {v: k for k, v in NATIONS.items()}
# Ligue des nations 2026-2027, ligue A : quatre groupes (tirage du 12 février 2026)
DEBUT_LIGUE = dt.date(2026, 8, 1)
TOURNOI_LIGUE = 'UEFA Nations League'
GROUPES_LIGUE_A = [
    ('A1', ['France', 'Italie', 'Belgique', 'Turquie']),
    ('A2', ['Allemagne', 'Pays-Bas', 'Serbie', 'Grèce']),
    ('A3', ['Espagne', 'Angleterre', 'Croatie', 'Tchéquie']),
    ('A4', ['Portugal', 'Danemark', 'Norvège', 'Pays de Galles']),
]


def charger(argument):
    if argument:
        return pathlib.Path(argument)
    try:
        with urllib.request.urlopen(SOURCE, timeout=120) as rep:
            contenu = rep.read()
    except Exception as erreur:  # réseau indisponible : on ne publie pas de données anciennes
        print('Sélections : téléchargement impossible :', erreur)
        return None
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_bytes(contenu)
    return CACHE


def classement_groupe(equipes, rencontres):
    """Points, puis confrontations directes, puis différence de buts et buts marqués."""
    def stats(liste, matchs):
        s = {e: {'J': 0, 'V': 0, 'N': 0, 'D': 0, 'BP': 0, 'BC': 0, 'pts': 0} for e in liste}
        for m in matchs:
            for equipe, bp, bc in ((m['dom'], m['bd'], m['be']), (m['ext'], m['be'], m['bd'])):
                x = s[equipe]
                x['J'] += 1; x['BP'] += bp; x['BC'] += bc
                if bp > bc:
                    x['V'] += 1; x['pts'] += 3
                elif bp == bc:
                    x['N'] += 1; x['pts'] += 1
                else:
                    x['D'] += 1
        for e in s:
            s[e]['diff'] = s[e]['BP'] - s[e]['BC']
        return s
    base = stats(equipes, rencontres)
    par_pts = collections.defaultdict(list)
    for e in equipes:
        par_pts[base[e]['pts']].append(e)
    ordre = []
    for p in sorted(par_pts, reverse=True):
        egaux = par_pts[p]
        if len(egaux) > 1:
            confr = [m for m in rencontres if m['dom'] in egaux and m['ext'] in egaux]
            mini = stats(egaux, confr)
            egaux = sorted(egaux, key=lambda e: (-mini[e]['pts'], -mini[e]['diff'], -mini[e]['BP'], -base[e]['diff'], -base[e]['BP'], e))
        ordre += egaux
    return [dict(rang=i, equipe=e, **base[e]) for i, e in enumerate(ordre, 1)]


def groupes_ligue_a(rows):
    """Classement des quatre groupes de la ligue A, à partir des matchs de la saison 2026-2027."""
    rencontres = []
    for d, h, a, hs, als, neutre, tournoi in rows:
        if d < DEBUT_LIGUE or tournoi != TOURNOI_LIGUE:
            continue
        rencontres.append({'date': d, 'dom': AFFICHAGE.get(h, h), 'ext': AFFICHAGE.get(a, a), 'bd': hs, 'be': als})
    groupes = []
    for label, equipes in GROUPES_LIGUE_A:
        confr = [m for m in rencontres if m['dom'] in equipes and m['ext'] in equipes]
        dernier = max((m['date'] for m in confr), default=None)
        groupes.append({'id': label, 'ligue': 'Ligue A', 'equipes': equipes,
                        'classement': classement_groupe(equipes, confr),
                        'dernier': dernier.isoformat() if dernier else None})
    return groupes


def calculer(chemin, asof):
    rows = []
    with open(chemin, encoding='utf-8') as f:
        for r in csv.DictReader(f):
            try:
                d = dt.date.fromisoformat(r['date'])
            except ValueError:
                continue
            if d > asof or not r['home_score'] or not r['away_score']:
                continue
            rows.append((d, r['home_team'], r['away_team'], int(r['home_score']), int(r['away_score']),
                         r['neutral'] == 'TRUE', r['tournament']))
    rows.sort()
    dernier = max(x[0] for x in rows)
    return {'version': 2, 'asof': asof.isoformat(),
            'source': f'martj42/international_results, {len(rows)} matchs, dernier le {dernier.isoformat()}',
            'groupes': groupes_ligue_a(rows)}


def main():
    chemin = charger(sys.argv[1] if len(sys.argv) > 1 else None)
    if chemin is None:
        print('Sélections : données non mises à jour, le fichier publié est conservé.')
        return
    resultat = calculer(chemin, dt.date.today())
    SORTIE.write_text(json.dumps(resultat, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('Ligue des nations :', len(resultat['groupes']), 'groupes, données arrêtées au', resultat['asof'])


if __name__ == '__main__':
    main()
