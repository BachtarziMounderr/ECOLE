# Lingua AI

Plateforme intelligente d'apprentissage des langues pour les **écoles de langues** et les **apprenants autonomes** : apprendre, pratiquer, mémoriser et **réutiliser au bon moment**, grâce à la répétition espacée et à un partenaire de conversation IA adapté au niveau CECRL.

> **Statut :** voir [`docs/PROGRESS.md`](docs/PROGRESS.md). **Reprise du projet par un autre agent ou développeur :** lire [`docs/HANDOFF.md`](docs/HANDOFF.md).

> **In English.** Multi-tenant language-learning SaaS (English and German) for language schools and self-learners in Algeria: school courses with graded lessons and exercises, an AI conversation partner adapted to the CEFR level, spaced repetition that brings back what was learnt in class, offline-first PWA, and four role-based spaces (learner, teacher, school admin, platform admin). Built with FastAPI, PostgreSQL row-level security, React 19 and Tailwind. Local MVP, not deployed.

## Aperçu

> Captures prises sur les données de démonstration (personnes et écoles fictives).

### Espace élève
| Accueil du jour | Mes cours |
|---|---|
| ![Accueil de l'élève](docs/screenshots/02-student-home.png) | ![Mes cours](docs/screenshots/03-student-my-courses.png) |
| **Réviser (répétition espacée)** | **Parler avec l'IA** |
| ![Révisions](docs/screenshots/04-student-review.png) | ![Situations de conversation](docs/screenshots/05-student-speak.png) |
| **Progrès** | **Mode sombre** |
| ![Progression](docs/screenshots/06-student-progress.png) | ![Accueil en mode sombre](docs/screenshots/14-student-home-dark.png) |

| Mobile : accueil | Mobile : mes cours |
|---|---|
| <img src="docs/screenshots/15-student-mobile.png" alt="Accueil élève sur mobile" width="300"> | <img src="docs/screenshots/16-student-mobile-courses.png" alt="Mes cours sur mobile" width="300"> |

### Espace professeur
| Accueil | Créer un cours et inviter par lien |
|---|---|
| ![Accueil du professeur](docs/screenshots/08-teacher-home.png) | ![Créer un cours](docs/screenshots/09-teacher-create-course.png) |
| **Cours et contenus** | **Suivi des élèves (Parcours 1)** |
| ![Cours du professeur](docs/screenshots/10-teacher-courses.png) | ![Suivi des élèves](docs/screenshots/11-teacher-follow.png) |

### Espace école
| Tableau de bord | Apparence de l'école (couleur, photo, nom) |
|---|---|
| ![Tableau de bord de l'école](docs/screenshots/12-school-admin-home.png) | ![Apparence de l'école](docs/screenshots/13-school-appearance.png) |

| Connexion |
|---|
| ![Page de connexion](docs/screenshots/01-login.png) |

## Concepts clés
- **Parcours 1 — École** : cours, exercices, évaluations (seuil de validation 70 %), renforcement ciblé, suivi par le professeur.
- **Parcours 2 — Communication** : situations de la vie réelle, conversations écrites avec l'IA, corrections expliquées, synthèse vocale.
- **Pont** : les notions récemment étudiées en Parcours 1 sont réutilisées dans les conversations du Parcours 2.
- **Moteur de mémorisation** : répétition espacée dérivée de SM-2, par élève et par langue, disponible hors-ligne.
- **Multi-écoles** : chaque école dispose d'un espace isolé (élèves, professeurs, classes, contenus, résultats).

## Espaces
Élève · Professeur · Administrateur d'école · Super-Admin.

## Stack
FastAPI · PostgreSQL (RLS) · Redis · React/Vite PWA · Tailwind/shadcn · Docker Compose. Détails : [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Démarrage local
Prérequis : Docker Desktop, Node 22 + pnpm 11, Python 3.13 + uv.

```bash
cp .env.example .env          # puis remplacer chaque valeur change-me-*
docker compose --profile app up -d --build
# Application : http://localhost:8088   ·   E-mails de dev (Mailpit) : http://localhost:8025
```

Développement avec rechargement à chaud : `docker compose up -d` (infrastructure seule), puis `uv run uvicorn app.main:app --reload` dans `apps/api` et `pnpm dev:web` (Vite sur :5173, proxy `/api`).

### Données de démonstration (développement uniquement)
```bash
cd apps/api && uv run python -m app.seeds.demo --reset   # refusé si ENVIRONMENT=production
```
Deux écoles (École Horizon : anglais + allemand ; Institut Tassili : anglais), 13 comptes `<clé>@demo.example.com`, mot de passe commun **`Lingua-Demo-2026`** :

| Rôle | Comptes |
|---|---|
| Super-admin (TOTP à enrôler à la 1re connexion) | `superadmin` |
| Super-admin (TOTP déjà enrôlé, secret de dev `LINGUADEMOTOTPSECRETQ2W3E4R5T6Y7` à saisir dans une app d'authentification) | `ops` |
| Admins d'école | `admin.horizon`, `admin.tassili` |
| Professeurs | `prof.anglais`, `prof.allemand` (Horizon), `prof.tassili` |
| Élèves d'école | `amel`, `yanis` (Horizon), `rania` (Tassili), `ines` (**les deux écoles**) |
| Apprenants autonomes | `sofiane`, `lea`, `nadia` (scénario pont cours → conversation), `mehdi` (proposition de niveau en attente) |

Code d'invitation de démo : `HORIZON-B1-2026` (classe Anglais B1).

Bibliothèque de démo (cours globaux publiés) : allemand A1, anglais A2, anglais B1 — visibles par les autonomes de ce niveau (`sofiane` en B1). Un nouveau compte autonome passe par l'onboarding : langues, parcours, puis test de niveau ou « débutant complet (A1) ». Cours de démo des professeurs construits depuis des PDF : `cd apps/api && uv run python -m app.seeds.pdf_courses --pdf-dir ../..` (pile démarrée ; à relancer après `pnpm e2e`, qui réinitialise la démo).

Tests : `cd apps/api && uv run pytest` · `pnpm test:web` · `pnpm e2e` (pile complète démarrée ; réinitialise les données de démo et les compteurs Redis, sauf `E2E_SKIP_SEED=1`).

E2E et IA réelle : la suite E2E refuse de tourner si l'API utilise un vrai fournisseur IA (Gemini). Avant `pnpm e2e` : `LLM_PROVIDER=mock docker compose --profile app up -d api worker`, puis retour à Gemini : `docker compose --profile app up -d api worker`.

Client API typé : `pnpm gen:api` régénère `packages/api-client` depuis le contrat OpenAPI de FastAPI.

## Documentation
| Document | Contenu |
|---|---|
| [Cahier des charges](docs/source/) | Source fonctionnelle de référence |
| [DECISIONS](docs/DECISIONS.md) | Décisions validées |
| [PRODUCT_SPEC](docs/PRODUCT_SPEC.md) · [USER_FLOWS](docs/USER_FLOWS.md) | Spécifications et parcours |
| [REQUIREMENTS_MATRIX](docs/REQUIREMENTS_MATRIX.md) | Traçabilité des exigences |
| [ARCHITECTURE](docs/ARCHITECTURE.md) · [DATABASE_SCHEMA](docs/DATABASE_SCHEMA.md) · [API_SPEC](docs/API_SPEC.md) · [RBAC_MATRIX](docs/RBAC_MATRIX.md) | Technique |
| [AI_ARCHITECTURE](docs/AI_ARCHITECTURE.md) · [SRS_ALGORITHM](docs/SRS_ALGORITHM.md) · [OFFLINE_SYNC](docs/OFFLINE_SYNC.md) | Moteurs |
| [SECURITY](docs/SECURITY.md) · [TEST_PLAN](docs/TEST_PLAN.md) · [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) | Qualité |
| [ROADMAP](docs/ROADMAP.md) · [PROGRESS](docs/PROGRESS.md) · [KNOWN_ISSUES](docs/KNOWN_ISSUES.md) | Pilotage |
| [HANDOFF](docs/HANDOFF.md) | Passation complète : état, règles, architecture, tests, pièges, reste à faire |
