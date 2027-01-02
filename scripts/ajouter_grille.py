#!/usr/bin/env python3
"""Ajoute, remplace ou retire une grille saisie à la main (photo ou fichier) dans data/grilles_ajoutees.json.

Ajout :
  python3 scripts/ajouter_grille.py --format 8 --numero 1 --cloture "2027-01-02 16:55" --source "..." fichier.txt
Retrait :
  python3 scripts/ajouter_grille.py --retirer --format 8 --numero 1 --annee 2027

Le fichier contient une ligne par match, « Domicile – Extérieur » (tiret, point-virgule ou tabulation acceptés).
Le nombre de matchs doit correspondre au format. scripts/grilles.py ramène les noms à ceux de l'application
à chaque passage, et n'affiche plus la grille après sa clôture.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grilles  # noqa: E402


def main():
    parseur = argparse.ArgumentParser(description="Grille saisie à la main : ajout ou retrait.")
    parseur.add_argument('fichier', nargs='?', help='texte, un match par ligne (absent avec --retirer)')
    parseur.add_argument('--format', type=int, required=True, help='7, 8, 12 ou 15')
    parseur.add_argument('--numero', type=int, required=True, help='numéro de la grille')
    parseur.add_argument('--cloture', help='clôture « AAAA-MM-JJ HH:MM », heure de Paris')
    parseur.add_argument('--source', default='saisie à la main', help="d'où vient la grille")
    parseur.add_argument('--retirer', action='store_true', help="retirer la grille au lieu de l'ajouter")
    parseur.add_argument('--annee', type=int, help='année de clôture de la grille à retirer')
    args = parseur.parse_args()

    if args.retirer:
        if args.annee is None:
            parseur.error('--retirer demande --annee')
        if grilles.retirer_grille(args.format, args.numero, args.annee):
            print('Loto Foot %d n°%d (%d) retirée.' % (args.format, args.numero, args.annee))
            return 0
        print('Loto Foot %d n°%d (%d) : aucune grille à retirer.' % (args.format, args.numero, args.annee))
        return 1
    if not args.fichier or not args.cloture:
        parseur.error('pour ajouter : un fichier et --cloture')

    connues = grilles.preparer_equipes()
    try:
        with open(args.fichier, encoding='utf-8') as f:
            matchs = grilles.lire_matchs_texte(f.read())
        remplace, inconnues = grilles.enregistrer_grille(args.format, args.numero, args.cloture, matchs,
                                                         connues, args.source)
    except ValueError as e:
        print('Erreur : %s' % e, file=sys.stderr)
        return 2
    for a, b in matchs:
        print('  %s – %s' % (grilles.canonique(a), grilles.canonique(b)))
    print('Loto Foot %d n°%d %s (%d matchs).' % (args.format, args.numero,
                                                'remplacée' if remplace else 'ajoutée', len(matchs)))
    if inconnues:
        print("Noms non reconnus (ces matchs n'auront pas de prévision) : %s" % ', '.join(inconnues))
    return 0


if __name__ == '__main__':
    sys.exit(main())
