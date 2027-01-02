"""Contrôles du calcul de l’application (même championnat, sans Elo) : ordre des 24 variables, formules, noms d’équipes."""
import json
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import croise  # noqa: E402
import features2  # noqa: E402

APP = pathlib.Path(__file__).resolve().parent.parent / 'standalone' / 'app.html'
CHAMPS = ['dW', 'dD', 'dL', 'eW', 'eD', 'eL', 'forme', 'gf', 'ga', 'rest', 'load', 'cadF', 'cadA', 'cor', 'car']
MODELE = {'ordonnee': {'H': 0.1, 'D': 0.0, 'A': -0.1}, 'coef': {c: [0.01] * 24 for c in 'HDA'},
          'moyenne': [0.5] * 24, 'echelle': [1.0] * 24}


def equipe(nom, ligue, **valeurs):
    v = {k: 0.5 for k in CHAMPS}
    v.update(valeurs)
    return {'equipe': nom, 'ligue': ligue, 'vec': v}


def donnees_test():
    return {'equipes': [equipe('Arsenal', 'E0', dW=0.6), equipe('Chelsea', 'E0', dW=0.8),
                        equipe('Girona', 'SP1', dW=0.2)],
            'modele': MODELE}


class Alias(unittest.TestCase):
    def test_noms_des_grilles_rapproches_des_equipes(self):
        # Noms écrits autrement dans les grilles (Pronosoft, football-data) : l’alias les rapproche de l’équipe
        d = {'equipes': [equipe('Dundee United', 'SC0'), equipe('Dundee', 'SC0'), equipe('Leganes', 'SP2')],
             'modele': MODELE}
        self.assertEqual(croise.trouver_equipe(d, 'Dundee Utd')['equipe'], 'Dundee United')
        self.assertEqual(croise.trouver_equipe(d, 'Dundee FC')['equipe'], 'Dundee')
        self.assertEqual(croise.trouver_equipe(d, 'CD Leganes')['equipe'], 'Leganes')


class Modele(unittest.TestCase):
    def test_vingt_quatre_variables_dans_l_ordre_du_modele(self):
        v = {k: float(i) for i, k in enumerate(CHAMPS)}   # valeurs distinctes pour repérer chaque variable
        w = {k: 100.0 + i for i, k in enumerate(CHAMPS)}
        x = croise.vecteur_match(v, w)
        attendu = {'dom_V': v['dW'], 'dom_N': v['dD'], 'dom_D': v['dL'], 'ext_V': w['eW'], 'ext_N': w['eD'],
                   'ext_D': w['eL'], 'forme_dom': v['forme'], 'forme_ext': w['forme'],
                   'buts_pour_dom': v['gf'], 'buts_contre_dom': v['ga'], 'buts_pour_ext': w['gf'],
                   'buts_contre_ext': w['ga'], 'repos_dom': v['rest'], 'repos_ext': w['rest'],
                   'charge_dom': v['load'], 'charge_ext': w['load'], 'cadres_pour_dom': v['cadF'],
                   'cadres_contre_dom': v['cadA'], 'cadres_pour_ext': w['cadF'], 'cadres_contre_ext': w['cadA'],
                   'corners_pour_dom': v['cor'], 'corners_pour_ext': w['cor'], 'cartons_dom': v['car'],
                   'cartons_ext': w['car']}
        self.assertEqual(features2.FEATURE_NAMES, list(attendu))
        self.assertEqual(len(x), 24)
        self.assertEqual(x, [attendu[nom] for nom in features2.FEATURE_NAMES])

    def test_probabilites_normalisees_et_ordre(self):
        p = croise.proba_match(equipe('A', 'E0', dW=0.9), equipe('B', 'E0'), MODELE)
        self.assertAlmostEqual(sum(p.values()), 1.0, places=9)
        self.assertGreater(p['H'], p['A'])

    def test_facteur_neutre_sans_effet(self):
        d = donnees_test()
        r = croise.calcul_match(d, d['equipes'][0], d['equipes'][1])
        self.assertEqual(r['contributions']['forme_dom'], {'H': 0.0, 'D': 0.0, 'A': 0.0})  # forme à la moyenne du modèle

    def test_groupes_couvrent_chaque_variable_une_fois(self):
        indices = sorted(j for _, js in croise.GROUPES_VARIABLES for j in js)
        self.assertEqual(indices, list(range(24)))


class Matchs(unittest.TestCase):
    def test_meme_championnat_seulement(self):
        d = donnees_test()
        r = croise.calcul_match(d, d['equipes'][0], d['equipes'][1])
        self.assertEqual(r['methode'], 'meme_championnat')
        self.assertAlmostEqual(sum(r['p'].values()), 1.0, places=9)
        self.assertIsNone(croise.calcul_match(d, d['equipes'][0], d['equipes'][2]))  # Arsenal (E0) contre Girona (SP1)

    def test_equipe_sans_statistiques(self):
        d = donnees_test()
        d['equipes'][1]['vec'] = None
        self.assertIsNone(croise.calcul_match(d, d['equipes'][0], d['equipes'][1]))


class Noms(unittest.TestCase):
    def test_cle_sans_accents_ni_points(self):
        self.assertEqual(croise.cle('Atl. Madrid'), 'atl madrid')
        self.assertEqual(croise.cle('  Bodø/Glimt '), 'bodø/glimt')

    def test_trouver_equipe_par_alias(self):
        cle_alias, cible = next(iter(croise.ALIAS_EQUIPES.items()))
        d = {'equipes': [equipe(cible, 'E0')]}
        self.assertEqual(croise.trouver_equipe(d, cle_alias)['equipe'], cible)

    def test_club_hors_des_16_championnats(self):
        self.assertIsNone(croise.trouver_equipe(donnees_test(), 'Bodø/Glimt'))


class Parite(unittest.TestCase):
    """L’application (standalone/app.html) suit le même calcul, sans Elo ni hypothèses de clubs."""

    @classmethod
    def setUpClass(cls):
        cls.texte = APP.read_text(encoding='utf-8')

    def test_pas_d_elo(self):
        self.assertEqual(re.findall(r'\belo\b', self.texte, re.I), [])

    def test_pas_d_hypotheses(self):
        self.assertNotIn('HYPOTHESE', self.texte)
        self.assertNotIn('hypothese', self.texte)

    def test_vingt_quatre_variables(self):
        self.assertIn('m.moyenne.length !== 24', self.texte)

    def test_alias_equipes(self):
        """L’application et src/croise.py lisent les mêmes alias, dans data/alias_equipes.json."""
        self.assertIn('var ALIAS = DATA.alias', self.texte)
        source = json.loads((APP.parent.parent / 'data' / 'alias_equipes.json').read_text(encoding='utf-8'))
        self.assertEqual(source, croise.ALIAS_EQUIPES)


class Noms2(unittest.TestCase):
    def test_noms_pronosoft(self):
        self.assertEqual(croise.canon_pronosoft('PSG'), 'Paris SG')
        self.assertEqual(croise.canon_pronosoft('Lens'), 'Lens')


if __name__ == '__main__':
    unittest.main()
