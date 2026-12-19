# Roadmap — Lingua AI MVP

> Chaque phase produit un **résultat vérifiable** (démo + tests exécutés) et se termine par un rapport (mission §18). Les tranches sont **verticales** (UI → API → règles → autorisation → BD → tests).
> Exigences : `docs/REQUIREMENTS_MATRIX.md`. Décisions : `docs/DECISIONS.md`.

## Ajustements par rapport à l'ordre indicatif
1. **Le cœur SRS (domaine pur) est développé en Phase 2** : il ne dépend de rien et conditionne P1, P2 et le hors-ligne.
2. **La Phase 6 (professeur) est scindée** : 6A création de contenu (nécessaire avant P1) ; le **suivi professeur** passe en Phase 12, quand des données réelles d'élèves existent.
3. **L'intégration IA est construite avec le fournisseur simulé dès la Phase 6** (génération de brouillons) ; le fournisseur réel n'est branché qu'en Phase 10 (clés API du PO).

## Phases

| Phase | Contenu | Résultat vérifiable | Dépendances externes |
|---|---|---|---|
| **0** | Analyse, questions, conception, documentation | Docs validées par le PO | — |
| **1** | Monorepo, Docker Compose (Postgres, Redis, SeaweedFS S3, Mailpit, Caddy), squelettes API/SPA, lint/typecheck/tests, CI GitHub Actions, `.env.example`, health checks | `docker compose up` → SPA + `/api/health` OK ; CI verte | — |
| **2** | Schéma de base (identité, écoles, org), RLS, auth complète (login, refresh rotatif, logout, première connexion/mot de passe temporaire, reset, vérification e-mail, TOTP super-admin), RBAC + permissions, audit, rate limiting, paramètres globaux ; **module SRS pur (TDD)** | Tests auth/RBAC/tenancy/SRS verts ; tentative IDOR inter-écoles = 404 | — |
| **3** | Design system (tokens, thèmes clair/sombre, composants), shells de navigation des 4 espaces, écrans d'auth, i18n FR, client API généré | Parcours de connexion E2E + audit axe sans violation critique | — |
| **4** | Super-Admin : écoles, espaces, administrateurs, langues, niveaux, paramètres, tableau de bord global, bibliothèque globale (squelette éditeur) | E2E : créer école + admin → l'admin se connecte | E-mail (Mailpit en local) |
| **5** | Admin d'école : professeurs, classes, groupes, affectations, langues/niveaux, permissions profs, élèves manuels, **import CSV** (validation/doublons/confirmation), codes d'invitation, départ d'un élève, tableau de bord école | E2E : import CSV → élève reçoit e-mail → première connexion ; code expiré refusé | — |
| **6A** | Contenu : cours/leçons/blocs/exercices (8 types), upload PDF + extraction, portées (classe/école/global), copie de cours global, affectation, **génération IA de brouillons (mock)** + relecture/publication | E2E : prof dépose un PDF → brouillons → publie → visible par ses élèves seulement | — |
| **7** | Élève : inscription autonome (+ e-mail vérifié, mineurs), inscription par code, onboarding, langues multiples, choix des parcours, **test de niveau adaptatif** + option A1, tableau de bord | E2E : autonome s'inscrit, passe le test, obtient un niveau ; débutant complet → A1 | — |
| **8** | Parcours 1 : lecteur de leçon, exercices, évaluation, seuil 70 %, déblocage, renforcement ciblé, correction IA des réponses libres (mock), entraînement IA à la volée | E2E : échec 60 % → renforcement ; réussite 80 % → leçon suivante débloquée | — |
| **9** | Mémorisation : notions + provenance, flashcards, sessions de révision, file quotidienne, courbe de mémorisation, intégration SRS ↔ P1 | E2E : notion apprise → révision programmée → réussite → intervalle allongé | — |
| **10** | Parcours 2 : situations, conversations, corrections structurées, explications, formulations naturelles, difficultés, mémorisation, quotas, secours, **TTS** ; branchement du **fournisseur IA réel** | Tests mock verts + vérification manuelle avec le fournisseur réel | **Clés API LLM/TTS (PO)** |
| **11** | Pont P1→P2, situations recommandées, adaptation dynamique du niveau (propositions + confirmation) | E2E : leçon « past simple » → conversation recommandée qui la cible → usage noté dans le SRS | — |
| **12** | Progression & historique élève (par langue/compétence), **suivi professeur** (classes, élèves, résultats, activité, erreurs fréquentes, notions difficiles/à revoir, historique autorisé) | E2E : le prof voit les résultats de sa classe et pas ceux d'une autre | — |
| **13** | PWA installable, paquets hors-ligne, file d'événements, `/sync`, multi-appareils, Web Push + centre de notifications | E2E Playwright offline → reconnexion → état synchronisé | Clés VAPID (générées localement) |
| **14** | Tests transversaux, audit sécurité (`/security-review`, revue indépendante), accessibilité WCAG 2.2 AA, performance, suite d'évaluation IA | Rapports d'audit + correctifs ; toutes les suites vertes | Testé (2026-12-20) |
| **15** | Documentation finale, `docs/DEPLOYMENT.md` (procédure de déploiement), sauvegardes, recette section par section du CDC | Checklist de livraison (mission §19) | Hébergement, e-mail, avis juridique (DEC-043) |

## Jalons de validation PO
- Fin Phase 0 : documentation et décisions.
- Fin Phase 3 : identité visuelle et navigation (captures).
- Fin Phase 5 : espace école utilisable.
- Fin Phase 8 et Phase 10 : parcours pédagogiques.
- Fin Phase 15 : recette.
