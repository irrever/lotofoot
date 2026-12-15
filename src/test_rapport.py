"""Contrôles des résultats de grilles (pronostic, verdict, raison, bilan), avec des données fictives."""
import datetime as dt
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rapport  # noqa: E402

CLOTURE = '2026-11-03T20:55:00+01:00'


def entree(**champs):
    base = {'id': 'x', 'n': 1, 'format': 15, 'numero': 91, 'domicile': 'Lens', 'exterieur': 'Lille',
            'cloture': CLOTURE, 'date': '2026-11-03', 'pronostic': '1',
            'proba': {'1': 0.6, 'N': 0.25, '2': 0.15}, 'methode': 'meme_championnat', 'ligue': 'F1',
            'version_methode': rapport.VERSION_METHODE}
    base.update(champs)
    return base


class Dates(unittest.TestCase):
    def test_date_francaise(self):
        self.assertEqual(rapport.date_fr(dt.date(2026, 11, 3)), '3 novembre 2026')
        self.assertEqual(rapport.date_fr(dt.date(2026, 11, 1)), '1er novembre 2026')


class Explications(unittest.TestCase):
    def test_bon_pronostic_favori(self):
        a = rapport.analyser(entree(), {'issue': '1', 'score': '2 – 1', 'source': 'football-data'})
        self.assertEqual(a['statut'], 'ok')
        self.assertIn('Lens était favori à 60 %', a['explication'])
        self.assertIsNone(a['cause'])

    def test_favori_battu(self):
        a = rapport.analyser(entree(), {'issue': '2', 'score': '0 – 1', 'source': 'pronosoft'})
        self.assertEqual((a['statut'], a['cause']), ('ko', 'surprise'))
        self.assertIn('Lens était favori à 60 %', a['explication'])

    def test_match_nul_non_anticipe(self):
        e = entree(pronostic='1', proba={'1': 0.4, 'N': 0.3, '2': 0.3})
        a = rapport.analyser(e, {'issue': 'N', 'score': '1 – 1', 'source': 'pronosoft'})
        self.assertEqual((a['statut'], a['cause']), ('ko', 'nul'))

    def test_sans_facteur_absences_ni_elo(self):
        a = rapport.analyser(entree(), {'issue': '2', 'score': '0 – 1', 'source': 'pronosoft'})
        self.assertEqual(a['facteurs'], [])
        self.assertNotIn('Elo', a['explication'])
        self.assertNotIn('Elo', ' '.join(a['raisons']))

    def test_match_entre_championnats_sans_pronostic(self):
        a = rapport.analyser({'non_prevu': 'match entre deux championnats'},
                             {'issue': '2', 'score': '0 – 1', 'source': 'pronosoft'})
        self.assertEqual(a['statut'], 'sans_pronostic')
        self.assertIn('match entre deux championnats', a['explication'])

    def test_match_serre(self):
        e = entree(pronostic='1', proba={'1': 0.42, 'N': 0.3, '2': 0.28})
        a = rapport.analyser(e, {'issue': '2', 'score': '0 – 1', 'source': 'pronosoft'})
        self.assertEqual((a['statut'], a['cause']), ('ko', 'serre'))

    def test_sans_pronostic_et_en_attente(self):
        sans = rapport.analyser({'non_prevu': 'équipe hors des 16 championnats suivis'}, None)
        self.assertEqual(sans['statut'], 'sans_pronostic')
        self.assertIn('Pas de pronostic', sans['explication'])
        self.assertEqual(rapport.analyser(entree(), None)['statut'], 'attente')


class Resultats(unittest.TestCase):
    def test_resultat_par_numero_de_grille_et_noms(self):
        grilles = {'7-138': {'libelle': 'Loto Foot 7 n138', 'maj': '2026-11-06', 'matchs': [
            {'domicile': 'Leverkusen', 'exterieur': 'Marseille', 'score': '0-1', 'issue': '2'},
            {'domicile': 'Juventus Turin', 'exterieur': 'Lille', 'score': '1-2', 'issue': '2'}]}}
        e = {'format': 7, 'numero': 138, 'n': 2, 'cloture': '2026-11-05T20:55:00+01:00',
             'domicile': 'Juventus', 'exterieur': 'Lille'}
        r = rapport.resultat_grille(e, grilles)
        self.assertEqual((r['source'], r['issue'], r['score']), ('pronosoft', '2', '1 – 2'))

    def test_sans_grille_ou_sans_score_pas_de_resultat(self):
        grilles = {'7-138': {'libelle': 'Loto Foot 7 n138', 'maj': '2026-11-06', 'matchs': [
            {'domicile': 'Leverkusen', 'exterieur': 'Marseille', 'score': None, 'issue': None}]}}
        e = {'format': 7, 'numero': 138, 'n': 1, 'cloture': '2026-11-05T20:55:00+01:00',
             'domicile': 'Leverkusen', 'exterieur': 'Marseille'}
        self.assertIsNone(rapport.resultat_grille(e, grilles))
        self.assertIsNone(rapport.resultat_grille(dict(e, numero=999), grilles))

    def test_resultat_par_noms_si_la_position_ne_correspond_pas(self):
        grilles = {'7-138': {'libelle': 'Loto Foot 7 n138', 'maj': '2026-11-06', 'matchs': [
            {'domicile': 'Leverkusen', 'exterieur': 'Marseille', 'score': '0-1', 'issue': '2'},
            {'domicile': 'Juventus Turin', 'exterieur': 'Lille', 'score': '1-2', 'issue': '2'}]}}
        e = {'format': 7, 'numero': 138, 'n': 1, 'cloture': '2026-11-05T20:55:00+01:00',
             'domicile': 'Juventus', 'exterieur': 'Lille'}
        r = rapport.resultat_grille(e, grilles)
        self.assertEqual((r['issue'], r['score']), ('2', '1 – 2'))

    def test_sans_nom_correspondant_pas_de_resultat(self):
        grilles = {'7-138': {'libelle': 'Loto Foot 7 n138', 'maj': '2026-11-06', 'matchs': [
            {'domicile': 'Leverkusen', 'exterieur': 'Marseille', 'score': '0-1', 'issue': '2'}]}}
        e = {'format': 7, 'numero': 138, 'n': 1, 'cloture': '2026-11-05T20:55:00+01:00',
             'domicile': 'Lyon', 'exterieur': 'Monaco'}
        self.assertIsNone(rapport.resultat_grille(e, grilles))

    def test_prevision_du_bilan(self):
        a = {'id': 'X', 'format': 8, 'numero': 174}
        b = {'id': 'X', 'format': 15, 'numero': 103, 'reconstituee': True}
        c = {'id': 'Y', 'format': 8, 'numero': 173, 'reconstituee': True}
        d = {'id': 'Z', 'format': 8, 'numero': 172}
        self.assertEqual(rapport.prevision_du_bilan([a, b, c, d], {(8, 172, 'Z')}), {'X': a})


MAINTENANT = '2026-11-02T10:00:00+00:00'
PLUS_TARD = '2026-11-02T18:00:00+00:00'
APRES_CLOTURE = '2026-11-04T10:00:00+00:00'
PREVU = {'proba': {'1': 0.6, 'N': 0.25, '2': 0.15}, 'pronostic': '1', 'methode': 'meme_championnat', 'ligue': 'F1',
         'contributions': {}}
SANS = {'non_prevu': 'équipe hors des 16 championnats suivis'}
SANS_DEUX = {'non_prevu': 'match entre deux championnats'}


class JournalGrilles(unittest.TestCase):
    """Le journal des grilles : un match est écrit une fois, et réécrit seulement si son résultat change."""

    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.journal = pathlib.Path(dossier.name) / 'grilles.jsonl'
        self.calcul = {}
        for correctif in (mock.patch.object(rapport, 'JOURNAL_GRILLES', self.journal),
                          mock.patch.object(rapport, 'pronostic_match',
                                            side_effect=lambda donnees, dom, ext: self.calcul[(dom, ext)])):
            correctif.start()
            self.addCleanup(correctif.stop)

    def passage(self, maintenant, cloture=CLOTURE):
        grille = [{'format': 15, 'numero': 91, 'cloture': cloture,
                   'matchs': [{'domicile': 'Lens', 'exterieur': 'Lille'}, {'domicile': 'Metz', 'exterieur': 'Brest'}]}]
        return rapport.enregistrer_grilles({}, grille, maintenant, None)

    def test_meme_resultat_pas_de_nouvelle_ligne(self):
        self.calcul = {('Lens', 'Lille'): PREVU, ('Metz', 'Brest'): SANS}
        self.assertEqual(len(self.passage(MAINTENANT)), 2)
        self.assertEqual(self.passage(PLUS_TARD), [])
        self.assertEqual(len(rapport.charger_jsonl(self.journal)), 2)

    def test_sans_prevision_reecrite_seulement_si_le_resultat_change(self):
        self.calcul = {('Lens', 'Lille'): SANS, ('Metz', 'Brest'): SANS_DEUX}
        self.passage(MAINTENANT)
        self.assertEqual(self.passage(PLUS_TARD), [])
        self.calcul[('Lens', 'Lille')] = PREVU          # équipe reconnue entre-temps : une ligne avec le pronostic
        self.assertEqual([(e['domicile'], e['pronostic']) for e in self.passage(PLUS_TARD)], [('Lens', '1')])
        self.calcul[('Metz', 'Brest')] = SANS           # autre raison d’absence de prévision : une ligne
        self.assertEqual([e['domicile'] for e in self.passage(PLUS_TARD)], ['Metz'])
        self.assertEqual(self.passage(PLUS_TARD), [])

    def test_ancienne_methode_reecrite(self):
        ancienne = {'id': '2026-11-03|Lens|Lille', 'format': 15, 'numero': 91,
                    'enregistree_le': '2026-11-01T09:00:00+00:00',
                    'non_prevu': 'équipe hors des 16 championnats suivis', 'version_methode': 2}
        self.journal.write_text(json.dumps(ancienne, ensure_ascii=False) + '\n', encoding='utf-8')
        self.calcul = {('Lens', 'Lille'): SANS, ('Metz', 'Brest'): SANS}
        nouvelles = self.passage(MAINTENANT)
        self.assertEqual([(e['domicile'], e['version_methode']) for e in nouvelles],
                         [('Lens', rapport.VERSION_METHODE), ('Metz', rapport.VERSION_METHODE)])

    def test_grille_close_rien_a_ecrire(self):
        self.calcul = {('Lens', 'Lille'): SANS, ('Metz', 'Brest'): SANS}
        self.passage(MAINTENANT)
        self.assertEqual(self.passage(APRES_CLOTURE), [])


if __name__ == '__main__':
    unittest.main()
