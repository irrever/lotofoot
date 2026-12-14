"""Met à jour les données de Lotofoot en reprenant exactement la méthode en place.
1. Télécharge les résultats depuis football-data.co.uk : la saison en cours à chaque exécution, les saisons
   passées une seule fois (sauf --sans-telechargement).
2. Recalcule les profils et vecteurs des équipes, puis le modèle à 24 variables de la saison en cours seule
   (teams.py, export_model.py), avec pour date de référence le lendemain du dernier match joué.
3. Recalcule la fiche de qualité (evaluation_publiee.py) et les fréquences des issues par championnat.
4. Écrit data/donnees_publiees.json (les versions précédentes sont gardées dans data/historique/),
   puis reconstruit l’application (standalone/construire.py).
"""
import datetime as dt
import json
import os
import pathlib
import shutil
import ssl
import subprocess
import sys
import urllib.request

SRC = pathlib.Path(__file__).resolve().parent
DATA = SRC.parent / 'data'
RAW = DATA / 'raw'
sys.path.insert(0, str(SRC))

SAISON = '2627'  # saison en cours : téléchargée à chaque exécution
SAISONS_PASSEES = ['1516', '1617', '1718', '1819', '1920', '2021', '2122', '2223', '2324', '2425', '2526']
DIVISIONS = ['E0', 'E1', 'SP1', 'SP2', 'I1', 'I2', 'D1', 'D2', 'F1', 'F2', 'N1', 'P1', 'B1', 'T1', 'SC0', 'G1']
CA = '/root/.ccr/ca-bundle.crt'
MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août',
        'septembre', 'octobre', 'novembre', 'décembre']


def date_fr(d):
    return ('1er' if d.day == 1 else str(d.day)) + ' ' + MOIS[d.month - 1] + ' ' + str(d.year)


def version_publiee(asof):
    """Version des données : date de référence, complétée par LOTO_REVISION quand les données changent sans nouveau match."""
    rev = os.environ.get('LOTO_REVISION')
    return asof.isoformat() + ('.' + rev if rev else '')


def telecharger(saisons=None):
    """Retourne la liste des fichiers ajoutés ou modifiés. Par défaut : toutes les saisons."""
    ctx = ssl.create_default_context(cafile=CA) if os.path.exists(CA) else ssl.create_default_context()
    RAW.mkdir(parents=True, exist_ok=True)
    modifies = []
    for saison in (saisons or [SAISON] + SAISONS_PASSEES):
        for div in DIVISIONS:
            chemin = RAW / ('%s_%s.csv' % (saison, div))
            if saison != SAISON and chemin.exists():
                continue  # saison passée déjà téléchargée : elle ne change plus
            url = 'https://www.football-data.co.uk/mmz4281/%s/%s.csv' % (saison, div)
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, context=ctx, timeout=60) as rep:
                contenu = rep.read()
            if b'Div' not in contenu[:40]:
                raise RuntimeError('Réponse inattendue pour %s %s : %r' % (saison, div, contenu[:60]))
            if not chemin.exists() or chemin.read_bytes() != contenu:
                chemin.write_bytes(contenu)
                modifies.append('%s %s' % (saison, div))
    return modifies


def etape(script, env):
    print('>>', script, flush=True)
    subprocess.run([sys.executable, str(SRC / script)], cwd=str(SRC), env=env, check=True,
                   stdout=subprocess.DEVNULL)


def base_par_championnat(saison):
    """Fréquences des issues (1, N, 2) de chaque championnat, sur les matchs joués de la saison en cours."""
    from load import LEAGUES
    out = []
    for code, nom in LEAGUES.items():
        joues = [r for r in saison if r['league'] == code and r['result'] in ('H', 'D', 'A')]
        if not joues:
            continue
        n = len(joues)
        out.append({'code': code, 'nom': nom, 'n': n,
                    **{c: round(100 * sum(1 for r in joues if r['result'] == c) / n, 1) for c in ('H', 'D', 'A')}})
    return out


def main():
    sans_telechargement = '--sans-telechargement' in sys.argv
    modifies = [] if sans_telechargement else telecharger()
    print('Fichiers téléchargés et modifiés :', modifies or 'aucun')

    from load import load_all
    rows = load_all()
    joues = [r for r in rows if r['result'] in ('H', 'D', 'A')]
    derniere = max(r['date'] for r in joues)
    asof = derniere + dt.timedelta(days=1)
    print('Dernier match joué :', derniere, '| date de référence :', asof)

    env = dict(os.environ, LOTO_ASOF=asof.isoformat())
    etape('teams.py', env)
    etape('export_model.py', env)

    from features2 import build, donnees_saison
    saison = donnees_saison(rows)
    data, _ = build(saison)
    import evaluation_publiee as ev
    f = ev.fiche(data)
    comparaison = [
        {'nom': 'Fréquences des issues de la saison', 'erreur': round(f['moyenne'], 4), 'precision': None},
        {'nom': 'Modèle statistique (24 variables, saison en cours)', 'erreur': round(f['modele'], 4),
         'precision': round(f['modele_precision'] * 100, 1)},
    ]
    stats = {
        'periode': '2026-27 (saison en cours, jusqu’au %s)' % date_fr(derniere),
        'n_matchs': f['n'], 'premiere_date': f['premiere_date'],
        'base_stats': base_par_championnat(saison), 'comparaison': comparaison,
    }
    equipes = json.load(open(DATA / 'teams_with_vectors.json', encoding='utf-8'))['equipes']
    # Absences du jour (foot-actu.com) : joueurs absents, buteur et passeur principaux. Ce sont des alertes :
    # elles ne modifient pas les probabilités.
    from footactu import absences_par_equipe, du_jour_frais
    du = du_jour_frais()
    par_equipe = absences_par_equipe(du)
    for t in equipes:
        a = par_equipe.get((t['ligue'], t['equipe']))
        if a:
            t['absences'] = a
    print('Absences du jour :', du['date'] if du else 'aucun relevé récent', '| équipes concernées :', len(par_equipe))
    modele = json.load(open(DATA / 'model_doc.json', encoding='utf-8'))
    donnees = {'version': version_publiee(asof), 'derniere_date': derniere.isoformat(),
               'equipes': equipes, 'stats': stats, 'modele': modele,
               'absences_date': du['date'] if du else None,
               'publie_le': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}

    sortie = DATA / 'donnees_publiees.json'
    if sortie.exists():
        ancienne = json.load(open(sortie, encoding='utf-8'))
        hist = DATA / 'historique'
        hist.mkdir(exist_ok=True)
        shutil.copy(sortie, hist / ('donnees_%s.json' % ancienne['version']))
        print('Version précédente gardée :', ancienne['version'])
    sortie.write_text(json.dumps(donnees, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('Données écrites | version', donnees['version'], '| matchs de la saison mesurés :', stats['n_matchs'])
    for c in comparaison:
        print('  ', c['nom'], '| erreur', c['erreur'], '| précision', c['precision'])
    subprocess.run([sys.executable, str(SRC.parent / 'standalone' / 'construire.py')], check=True)


if __name__ == '__main__':
    main()
