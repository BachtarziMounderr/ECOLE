# Plan de tests — Lingua AI

> Références : mission §15 (tests obligatoires), CDC complet, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md` §7, `docs/SECURITY.md`.
> **Règle absolue** : aucun test n'est déclaré réussi sans avoir été **réellement exécuté** ; le rapport cite la commande et le résultat (nombre de tests, échecs). Un test non exécutable est marqué `non exécuté` avec la raison dans `docs/PROGRESS.md` / `docs/KNOWN_ISSUES.md`. Aucun test n'est désactivé (`skip`, `xfail`) pour masquer un problème sans entrée dans `KNOWN_ISSUES.md`.

## 1. Stratégie (pyramide)

```mermaid
flowchart TB
  E2E["E2E Playwright (navigateur réel)\n~40 parcours critiques"]
  API["Tests API / intégration\nFastAPI + PostgreSQL + Redis réels\nautorisation, multi-tenant, sync, jobs"]
  UNIT["Tests unitaires\ndomaine pur : SRS, scoring, niveaux, pont, test de niveau\nvalidateurs, composants UI"]
  E2E --> API --> UNIT
```

| Niveau | Part visée | Rôle |
|---|---|---|
| Unitaires | ~65 % | Règles métier déterministes, rapides, exhaustives (cas limites) |
| Intégration / API | ~28 % | Chaîne complète endpoint → authz → base (RLS active) → réponse |
| E2E | ~7 % | Parcours utilisateurs réels des 4 espaces |

Couverture minimale (bloquante en CI) : `app/domain/**` ≥ 90 %, `app/core/authz` + `app/core/db` ≥ 90 %, backend global ≥ 80 %, frontend `src/lib/**` (offline, sync, api) ≥ 80 %.

## 2. Outils

| Domaine | Outils |
|---|---|
| Backend | Pytest, pytest-asyncio, httpx `AsyncClient`, factory_boy (fabriques), freezegun / horloge injectée, Hypothesis (propriétés SRS), pytest-cov |
| Base de test | PostgreSQL et Redis réels (services Docker en local, services GitHub Actions en CI) ; migrations Alembic appliquées ; **rôle `lingua_app` sans BYPASSRLS** pour que la RLS soit testée réellement ; transaction annulée par test |
| Frontend | Vitest, Testing Library, MSW (simulation API), `fake-indexeddb` (Dexie) |
| E2E | Playwright (Chromium, Firefox, WebKit ; profil mobile Pixel/iPhone), stack Docker Compose complète, Mailpit (lecture des e-mails via son API), `MockProvider` LLM/TTS |
| Accessibilité | `@axe-core/playwright` sur chaque écran E2E, `eslint-plugin-jsx-a11y`, contrôles manuels clavier/lecteur d'écran (NVDA) |
| Sécurité | tests d'autorisation dédiés, gitleaks, pip-audit, pnpm audit, Trivy, OWASP ZAP baseline (Phase 14) |
| IA | `MockProvider` déterministe (scénarios scriptés), suite d'évaluation pédagogique `tests/ai_eval/` |

## 3. Environnements

| Environnement | Usage | IA |
|---|---|---|
| `local` (Docker Compose) | développement, E2E locaux | `MockProvider` par défaut ; vrai fournisseur possible via `.env` local |
| `test` (CI) | toutes les suites automatisées | **`MockProvider` uniquement** — aucun appel payant |
| `staging` (Phase 15) | recette, évaluation IA réelle | vrai fournisseur, quotas bas |
| `production` | — | vrai fournisseur + secours |

## 4. Jeu de données de démonstration (`apps/api/seeds/`)

Commande idempotente `make seed` (ou `uv run python -m seeds.demo`). Mot de passe commun de démonstration documenté dans le README uniquement pour l'environnement local.

| Élément | Contenu |
|---|---|
| Super-admin | `superadmin@demo.lingua.local` (TOTP de démo documenté) |
| Langues | `en`, `de` actives ; `es` inactive (pour tester l'activation) |
| Écoles | **École A « Horizon Langues » (Alger)** — anglais + allemand ; **École B « Atlas Academy » (Oran)** — anglais ; **École C « Archivée »** (statut `archived`, pour tester les refus) |
| Admins | 1 admin pour A (MFA activé), 1 admin pour B |
| Professeurs | A : 3 (prof EN avec `students.import_csv` + `content.publish_school`, prof EN sans permission, prof DE avec `students.invite`) ; B : 2 |
| Classes / groupes | A : « EN B1 Soir » (2 groupes), « EN A2 Matin », « DE A1 Samedi » ; B : « EN A1 Intensif », « EN B2 Pro » |
| Élèves | A : 12 ; B : 8 ; **1 élève inscrit dans A (DE A1) et B (EN B2)** ; 1 élève `pending_activation` (mot de passe temporaire) ; 1 élève ayant quitté A (`left`) ; 1 élève mineur avec consentement attesté |
| Autonomes | 3 : un débutant complet A1 (P2 seul), un B1 en anglais + A2 en allemand (deux langues, deux parcours), un sans e-mail vérifié |
| Contenus | Bibliothèque globale : 1 cours EN A1 (4 leçons), 1 cours DE A1 (3 leçons) — publiés, accordés à A ; école A : 1 cours EN B1 (5 leçons, dont « Past Simple ») scope `class`, 1 cours partagé `school` ; école B : 1 cours EN A1 copié de la bibliothèque ; 1 PDF de démonstration ; tous les types d'exercices (DEC-025) représentés |
| Situations | Toutes les situations de CDC §15 (4 catégories), en/de |
| Test de niveau | Banque réduite en/de A1–C1 (≥ 6 items par niveau et langue), marquée « à valider » (DEC-027) |
| Historique | Tentatives, révisions SRS sur 30 jours (dont révisions en retard), 3+ conversations avec corrections, une proposition de niveau en attente, erreurs fréquentes pour alimenter le suivi professeur |
| Invitations | A : un code valide, un expiré, un épuisé (`use_count = max_uses`), un désactivé |

Les fabriques de tests (`tests/factories.py`) réutilisent la même logique que le seed, mais chaque test crée ses propres données minimales.

## 5. Tests par catégorie

### 5.1 Unitaires (backend, `tests/unit/`)
- `domain/srs` : transitions SM-2 adapté (notes 0–5, hésitation, indice, pénalité d'erreurs, plafond, fuzz seedé), rejeu d'événements dans le désordre = même état, propriétés Hypothesis (intervalle ≥ 0, EF ≥ 1.3, déterminisme). Voir `docs/SRS_ALGORITHM.md`.
- `domain/scoring` : correction de chaque type d'exercice (`mcq` simple/multiple, `fill_blank` avec variantes, `matching`, `ordering`, `short_answer` insensible à la casse/espaces/apostrophes typographiques), score de leçon, score de conversation (DEC-022 : `less_natural` non pénalisant, seuil de 4 énoncés).
- `domain/leveling` : seuil 70 % (= 70 validé, 69,99 non), fenêtres 5/3, > 90 % avec aucune activité < 70 %, < 50 %, fenêtre incomplète → aucune proposition, non-reproposition après refus (DEC-020, DEC-021).
- `domain/bridge` : sélection des notions P1 (14 jours, fragilité × récence, max 5, langue correcte, aucune notion d'une école quittée — DEC-008).
- `domain/placement` : paliers adaptatifs, arrêt, maximum 30 items, option débutant complet (CDC §20).
- Validateurs : CSV (colonnes, e-mails, doublons, formules), schémas d'exercices, schémas de sortie IA, codes d'invitation (expiration, limite, statut).
- Sécurité : hachage/vérification Argon2id, rotation et réutilisation des refresh tokens, TOTP, génération des mots de passe temporaires.

### 5.2 Intégration / API (`tests/api/`, `tests/integration/`)
Chaque endpoint a au minimum : cas nominal, validation (422), non authentifié (401), mauvais rôle (403 ou 404), hors école (404), ressource inexistante (404). Jobs arq testés en exécution synchrone (CSV, génération IA, extraction PDF, push, purges). Migrations : `upgrade head` puis `downgrade -1`/`upgrade` sur CI.

### 5.3 Frontend (`apps/web/src/**/*.test.tsx`)
Composants du design system (états : défaut, survol, focus, désactivé, chargement, erreur), formulaires (validation Zod, messages d'erreur reliés aux champs), lecteurs d'exercices, flashcards, garde de routes par rôle, gestion des erreurs API (401 → refresh, 403 `password_change_required` → redirection), file d'événements hors-ligne et moteur de synchronisation (avec `fake-indexeddb`).

### 5.4 E2E (`apps/web/e2e/`)
Parcours critiques sur la stack complète (voir §7) ; profils desktop et mobile ; captures et traces conservées en cas d'échec.

### 5.5 Autorisation (`tests/authz/`)
Matrice générée à partir de `docs/RBAC_MATRIX.md` : pour **chaque endpoint × chaque rôle**, résultat attendu (autorisé / 403 / 404). Un endpoint ajouté sans entrée dans la matrice fait **échouer** le test (refus par défaut vérifié). Cas spécifiques : professeur sans permission tentant `students.create`, `students.import_csv`, `students.invite`, `content.publish_school` ; professeur tentant de s'accorder une permission ; élève appelant une API staff ; compte `must_change_password` appelant une autre API.

### 5.6 Multi-tenant / IDOR (`tests/tenancy/`)
Pour chaque ressource d'école (école, classe, groupe, inscription, élève, professeur, code d'invitation, import CSV, cours, leçon, exercice, document, tentative, statistiques de suivi) : un utilisateur de l'école B remplace l'identifiant par celui d'une ressource de A → **404** et aucune donnée retournée, en lecture **et** en écriture. Tests directs en SQL avec le rôle `lingua_app` : sans `SET LOCAL app.*` correct, les tables d'école renvoient 0 ligne (RLS). Test de contrainte : impossible d'insérer une inscription référant une classe d'une autre école (FK composite). Élève dans deux écoles : l'admin de A ne voit que les données produites dans A.

### 5.7 Synchronisation (`tests/sync/` + E2E)
Idempotence (même lot envoyé deux fois), événements dans le désordre, deux appareils hors-ligne puis synchronisés → même état final, bornes temporelles (futur, > 30 jours), exercices recorrigés côté serveur (score client ignoré), élève ayant quitté l'école pendant la période hors-ligne (événements de contenus de l'école refusés proprement, notions personnelles conservées), session expirée pendant le hors-ligne.

### 5.8 SRS (`tests/unit/domain/srs/` + intégration)
Voir 5.1 + file de révisions (dues, en retard, nouvelles limitées par jour), courbe de mémorisation (données exposées), séparation stricte par langue (CDC §22) et par utilisateur, absence de doublon de notion entre P1 et P2 avec provenances multiples (DEC-024).

### 5.9 IA avec fournisseur simulé (`tests/ai/`)
`MockProvider` scriptable : réponse valide, JSON invalide puis valide (1 retry), JSON invalide deux fois → erreur propre, timeout → bascule sur fournisseur de secours, les deux indisponibles → message « IA indisponible » sans perte du message élève, quota dépassé → 429, réponse contenant une tentative d'injection → aucun effet de bord, comptage `ai_usage`. Vérification qu'aucune donnée interdite (e-mail, nom de famille, école) n'est présente dans les requêtes envoyées au fournisseur (DEC-041). Adaptation au niveau : le prompt construit contient le niveau CECRL et les notions cibles attendus.

### 5.10 Régression
Toute anomalie corrigée reçoit un test qui échouait avant la correction (`tests/regression/test_<id>.py` ou test E2E nommé), référencé dans `docs/KNOWN_ISSUES.md` ou le commit. La suite complète tourne à chaque PR.

### 5.11 Accessibilité (WCAG 2.2 AA)
axe sur chaque écran visité en E2E (aucune violation `serious`/`critical` tolérée) ; navigation clavier complète des parcours élève (leçon, exercice, flashcard, conversation) ; focus visible ; tailles de cible ≥ 24×24 px ; contraste vérifié via les jetons (`docs/DESIGN_SYSTEM.md`) ; tests manuels lecteur d'écran sur 5 écrans clés en Phase 14 ; `prefers-reduced-motion` respecté.

### 5.12 Performance (Phase 14)
Temps de réponse API p95 < 300 ms hors IA sur le jeu de démo ; tableau de bord professeur d'une classe de 40 élèves < 1 s ; Lighthouse PWA/performance sur l'espace élève mobile (cible ≥ 90).

## 6. Suite d'évaluation pédagogique IA (`tests/ai_eval/`)
- Jeu de cas (YAML) par langue : phrases avec erreur grammaticale (« I go to the beach yesterday » → `grammar`, correction « went », CDC §7), lexicale, syntaxique, formulation correcte mais peu naturelle (`less_natural`), phrase correcte (`correct`, aucune correction inventée), tentatives d'injection, contenus hors sujet ; adaptation au niveau (réponse A2 vs C1 : longueur de phrase, vocabulaire).
- Critères automatiques : validité du schéma, catégorie attendue, présence de la correction attendue, absence de faux positifs sur phrases correctes, longueur moyenne des phrases selon niveau.
- **Politique d'exécution** : jamais en CI standard ; lancement manuel (`make ai-eval PROVIDER=…`) avant chaque changement de prompt/modèle et en staging ; coût estimé affiché avant exécution ; résultats versionnés dans `tests/ai_eval/reports/`. En CI, la même suite tourne contre `MockProvider` uniquement pour valider le harnais.

## 7. Scénarios obligatoires (mission §15) → fichiers de test prévus

| # | Scénario | Tests prévus |
|---|---|---|
| 1 | Création d'une école | `tests/api/platform/test_schools.py` ; `e2e/superadmin/create-school.spec.ts` |
| 2 | Affectation d'un administrateur | `tests/api/platform/test_school_admins.py` ; `e2e/superadmin/assign-admin.spec.ts` |
| 3 | Création d'un professeur | `tests/api/school/test_teachers.py` ; `e2e/admin/create-teacher.spec.ts` |
| 4 | Import CSV d'élèves (validation, doublons, erreurs, confirmation) | `tests/api/school/test_csv_import.py`, `tests/unit/test_csv_validator.py` ; `e2e/admin/csv-import.spec.ts` |
| 5 | Changement du mot de passe à la première connexion | `tests/api/auth/test_first_login.py` ; `e2e/student/first-login.spec.ts` (e-mail lu dans Mailpit) |
| 6 | Suivi d'un cours | `tests/api/learning/test_lesson_flow.py` ; `e2e/student/follow-course.spec.ts` |
| 7 | Validation ou échec d'une leçon (70 %, renforcement) | `tests/unit/domain/test_leveling.py`, `tests/api/learning/test_assessment.py` ; `e2e/student/lesson-pass-fail.spec.ts` |
| 8 | Révision programmée | `tests/unit/domain/srs/test_sm2.py`, `tests/api/memory/test_review_queue.py` ; `e2e/student/scheduled-review.spec.ts` |
| 9 | Conversation avec l'IA | `tests/api/communication/test_conversation.py` (mock) ; `e2e/student/ai-conversation.spec.ts` |
| 10 | Correction et mémorisation d'une erreur | `tests/api/communication/test_feedback_to_srs.py` ; `e2e/student/correction-memorized.spec.ts` |
| 11 | Réutilisation d'une notion du P1 dans le P2 (pont) | `tests/unit/domain/test_bridge.py`, `tests/api/communication/test_bridge.py` ; `e2e/student/bridge-past-simple.spec.ts` |
| 12 | Suivi des progrès par le professeur | `tests/api/teach/test_class_dashboard.py` ; `e2e/teacher/track-progress.spec.ts` |
| 13 | Gestion simultanée de plusieurs langues | `tests/api/learning/test_multi_language.py` ; `e2e/student/multi-language.spec.ts` |
| 14 | Tentative d'accès non autorisé à une autre école | `tests/tenancy/test_cross_school_*.py` ; `e2e/security/cross-school.spec.ts` |
| 15 | Tentative d'accès à une classe non affectée | `tests/authz/test_teacher_class_scope.py` ; `e2e/security/unassigned-class.spec.ts` |
| 16 | Fonctionnement hors ligne | `apps/web/src/lib/offline/*.test.ts` ; `e2e/student/offline-reviews.spec.ts` (`context.setOffline(true)`) |
| 17 | Synchronisation après reconnexion | `tests/sync/test_replay.py` ; `e2e/student/offline-sync.spec.ts` |
| 18 | Gestion des erreurs du fournisseur IA | `tests/ai/test_provider_failures.py` ; `e2e/student/ai-unavailable.spec.ts` |

Scénarios complémentaires : code d'invitation (valide, expiré, épuisé, désactivé, régénéré) `e2e/student/join-with-code.spec.ts` ; test de niveau et option débutant complet `e2e/student/placement.spec.ts` ; départ d'un élève (DEC-008) `tests/api/school/test_student_leave.py` ; génération IA de QCM depuis un PDF puis publication par le professeur `e2e/teacher/ai-generate-from-pdf.spec.ts` ; proposition de changement de niveau acceptée/refusée `e2e/student/level-proposal.spec.ts` ; notification push (abonnement + réception simulée) `tests/api/notifications/test_push_scheduler.py` ; professeur sans accès aux conversations P2 (DEC-007) `tests/authz/test_p2_privacy.py`.

## 8. Portes de qualité en CI (GitHub Actions)
Ordre bloquant sur chaque PR :
1. Lint et format : Ruff, ESLint, Prettier (check).
2. Typage : mypy strict, `tsc --noEmit`.
3. Secrets et dépendances : gitleaks, pip-audit, pnpm audit (critique/élevée corrigeable = échec).
4. Tests unitaires backend + frontend avec seuils de couverture (§1).
5. Tests d'intégration/API/authz/tenancy/sync/IA-mock (Postgres + Redis en services).
6. Vérification des migrations (upgrade/downgrade) et génération du client OpenAPI sans diff non commité.
7. Build SPA + build images Docker (Trivy).
8. E2E Playwright + axe sur la stack Compose (Chromium sur PR ; 3 navigateurs + mobile sur `main` et nightly).
Une PR ne peut pas être fusionnée si une étape échoue. La suite `ai_eval` réelle n'est **jamais** déclenchée par la CI.

## 9. Rapport de tests
Chaque fin de phase (`docs/PROGRESS.md`) inclut : commandes exécutées, résultats bruts résumés (passés/échoués/ignorés), couverture, scénarios §7 couverts, tests non exécutés avec raison. Le statut « testé » d'une exigence dans `docs/REQUIREMENTS_MATRIX.md` exige au moins un test automatisé exécuté et réussi qui la vérifie.
