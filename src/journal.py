"""Journal des prévisions : enregistre la probabilité de chaque match à venir, avant son déroulement.

Les rencontres à venir viennent de la liste football-data (fixtures.csv). Seuls les codes de division,
les dates, les heures et les noms d’équipes sont lus ; les colonnes de cotes du fichier ne sont ni lues
ni enregistrées. Une prévision n’est écrite qu’une fois, à la première exécution où le match apparaît.
Le fichier data/journal/predictions.jsonl ne reçoit que des lignes ajoutées en fin de fichier : aucune
prévision ancienne n’est modifiée. Chaque ligne porte la version du modèle (« modele ») : le bilan (bilan.py)
ne compare que les prévisions de la version en cours, celle du modèle de la saison seule, sans Elo.

Les absences ne changent pas les probabilités : elles restent des alertes (footactu.py, application).

Les variables du modèle (repos, charge) sont mesurées à la date de référence, comme dans l’application : le lendemain du
dernier match joué. Chaque ligne l’indique (« variables_au ») ; les lignes plus anciennes, sans ce champ, sont mesurées à
la date du match.

Usage : python3 journal.py [--jours 14]
"""
import argparse, csv, datetime as dt, io, json, os, ssl, sys, urllib.request, warnings
import numpy as np
warnings.filterwarnings('ignore')
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from features2 import build, donnees_saison
from load import load_all, LEAGUES

HERE = os.path.dirname(os.path.abspath(__file__))
JOURNAL = os.path.join(HERE, '..', 'data', 'journal', 'predictions.jsonl')
FIXTURES_URL = 'https://www.football-data.co.uk/fixtures.csv'
CA = '/root/.ccr/ca-bundle.crt'
ORDRE = ['H', 'D', 'A']
ETIQ = {'H': '1', 'D': 'N', 'A': '2'}
# Version du modèle écrite avec chaque prévision : le bilan ne compte que les prévisions de cette version
MODELE = 'saison-seule'
# Noms de la liste des rencontres -> noms des résultats (même source, orthographe différente)
ALIAS_LISTE = {'Sheffield Utd': 'Sheffield United', 'KV Mechelen': 'Mechelen'}


def rencontres_a_venir():
    """Lit la liste des rencontres à venir, sans conserver les colonnes de cotes."""
    ctx = ssl.create_default_context(cafile=CA) if os.path.exists(CA) else ssl.create_default_context()
    req = urllib.request.Request(FIXTURES_URL, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, context=ctx, timeout=60) as rep:
        texte = rep.read().decode('utf-8-sig', errors='ignore')
    if not texte.startswith('Div') and 'HomeTeam' not in texte[:2000]:
        raise RuntimeError('réponse inattendue de la liste des rencontres')
    out = []
    for r in csv.DictReader(io.StringIO(texte)):
        if not r.get('Div') or not r.get('HomeTeam'):
            continue
        out.append({'ligue': r['Div'].strip(), 'date': dt.datetime.strptime(r['Date'].strip(), '%d/%m/%Y').date(),
                    'heure_source': (r.get('Time') or '').strip(),
                    'domicile': ALIAS_LISTE.get(r['HomeTeam'].strip(), r['HomeTeam'].strip()),
                    'exterieur': ALIAS_LISTE.get(r['AwayTeam'].strip(), r['AwayTeam'].strip())})
    return out


def identifiant(m):
    return f"{m['ligue']}|{m['date'].isoformat()}|{m['domicile']}|{m['exterieur']}"


def lire_ids(chemin):
    if not os.path.exists(chemin):
        return set()
    with open(chemin, encoding='utf-8') as f:
        return {json.loads(l)['id'] for l in f if l.strip()}


def principal(jours):
    rows = load_all()
    jouees = [r for r in rows if r['result'] in ORDRE and r['hg'] not in (None, '') and r['ag'] not in (None, '')]
    reference = max(r['date'] for r in jouees) + dt.timedelta(days=1)
    saison_courante = max(r['season'] for r in rows)
    # Même modèle que la publication : la saison en cours seule
    data, st = build(donnees_saison(rows))
    X = np.array([d['x'] for d in data], dtype=float)
    y = [d['y'] for d in data]
    sc = StandardScaler().fit(X)
    lr = LogisticRegression(C=0.5, max_iter=5000).fit(sc.transform(X), y)
    cl = list(lr.classes_)
    deja = lire_ids(JOURNAL)
    fin = reference + dt.timedelta(days=jours)
    try:
        liste = rencontres_a_venir()
    except Exception as e:
        print('liste des rencontres indisponible :', e)
        sys.exit(1)
    a_venir = sorted([m for m in liste if m['ligue'] in LEAGUES and reference <= m['date'] <= fin],
                     key=lambda m: (m['date'], m['ligue'], m['domicile']))
    maintenant = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()

    def proba(x):
        p = lr.predict_proba(sc.transform(np.array([x], dtype=float)))[0]
        return {c: float(p[cl.index(c)]) for c in ORDRE}

    nouvelles, inconnues = [], []
    for m in a_venir:
        ident = identifiant(m)
        if ident in deja:
            continue
        if (m['ligue'], m['domicile']) not in st.hist or (m['ligue'], m['exterieur']) not in st.hist:
            inconnues.append(f"{m['domicile']} – {m['exterieur']} ({m['ligue']})")
            continue
        deja.add(ident)
        # Variables mesurées à la date de référence, comme dans l’application (et non à la date du match)
        pr = proba(st.features(m['ligue'], m['domicile'], m['exterieur'], reference))
        nouvelles.append({'id': ident, 'enregistree_le': maintenant, 'reference_donnees': reference.isoformat(),
                          'variables_au': reference.isoformat(), 'saison': saison_courante, 'modele': MODELE,
                          'ligue': m['ligue'], 'date': m['date'].isoformat(), 'heure_source': m['heure_source'],
                          'domicile': m['domicile'], 'exterieur': m['exterieur'],
                          'proba': {ETIQ[c]: round(pr[c], 6) for c in ORDRE},
                          'pronostic': ETIQ[max(ORDRE, key=lambda c: pr[c])]})

    os.makedirs(os.path.dirname(JOURNAL), exist_ok=True)
    with open(JOURNAL, 'a', encoding='utf-8') as f:
        for e in nouvelles:
            f.write(json.dumps(e, ensure_ascii=False) + '\n')
    print(f'rencontres de nos championnats du {reference.isoformat()} au {fin.isoformat()} : {len(a_venir)} | '
          f'nouvelles prévisions enregistrées : {len(nouvelles)}')
    if inconnues:
        print('équipes absentes des données, non enregistrées :', ' ; '.join(inconnues))
    for e in nouvelles:
        pr = e['proba']
        print(f"  {e['date']} {e['ligue']:4s} {e['domicile']} – {e['exterieur']} : "
              f"1 {pr['1'] * 100:.0f} %  N {pr['N'] * 100:.0f} %  2 {pr['2'] * 100:.0f} %  -> {e['pronostic']}")


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--jours', type=int, default=14, help='horizon des matchs enregistrés, en jours')
    principal(ap.parse_args().jours)
