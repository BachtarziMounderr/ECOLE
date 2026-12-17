# Architecture technique — Lingua AI

> Décisions : DEC-030 à DEC-039 (`docs/DECISIONS.md`). Modèle de données : `docs/DATABASE_SCHEMA.md`.

## 1. Principes

1. **Monolithe modulaire** : un backend, découpé en modules métier aux frontières nettes ; pas de microservices.
2. **Logique métier côté serveur** : permissions, scores, niveaux, SRS, validation des sorties IA. Le frontend n'est qu'une vue (plus un cache hors-ligne).
3. **Refus par défaut** et **isolation par école** à trois niveaux : dépendances FastAPI (rôle/permission/tenant/affectation) → couche d'accès (filtres obligatoires) → RLS PostgreSQL.
4. **Domaine pur testable** : SRS, scoring, règles de niveau, pont P1→P2 = fonctions pures sans I/O, horloge injectée.
5. **Fournisseurs externes derrière des interfaces** : LLM, TTS, e-mail, stockage, push → adaptateurs + implémentations factices pour dev/tests.
6. **Événements append-only** pour tout ce qui peut être produit hors-ligne.

## 2. Vue de déploiement

```mermaid
flowchart LR
  subgraph Client["Navigateur / PWA installée"]
    SPA["SPA React (Vite)\nService Worker (Workbox)\nIndexedDB (Dexie)"]
  end
  subgraph Server["Hôte Docker"]
    Caddy["Caddy\nTLS, même origine\n/ → SPA statique\n/api → API"]
    API["FastAPI (uvicorn)\napps/api"]
    Worker["Worker arq\n(e-mails, CSV, IA génération,\nextraction PDF, push, purges)"]
    PG[("PostgreSQL\n+ RLS")]
    Redis[("Redis\nfile de jobs, rate limit, cache")]
    S3[("Stockage objet S3\n(SeaweedFS en local, DEC-057)\nPDF, audio TTS, CSV")]
  end
  LLM["Fournisseur LLM\n(+ secours)"]
  TTS["Fournisseur TTS"]
  Mail["Fournisseur e-mail\n(Mailpit en dev)"]
  Push["Services Web Push\n(FCM/Mozilla/Apple)"]
  SPA -- HTTPS cookies httpOnly --> Caddy
  Caddy --> API
  API --> PG & Redis & S3
  Worker --> PG & Redis & S3
  API --> LLM & TTS
  Worker --> LLM & Mail & Push
```

## 3. Arborescence du monorepo

```
/
├─ apps/
│  ├─ api/                      # FastAPI
│  │  ├─ app/
│  │  │  ├─ main.py             # création app, middlewares, routers
│  │  │  ├─ core/               # config, sécurité (jwt, argon2, csrf), db (session + RLS ctx),
│  │  │  │                      # authz (deps rôle/permission/tenant), errors, rate_limit, audit, clock, ids
│  │  │  ├─ domain/             # logique pure : srs/, scoring/, leveling/, bridge/, placement/
│  │  │  ├─ integrations/       # llm/ (interface + adapters + mock), tts/, email/, storage/, push/, pdf/
│  │  │  ├─ modules/            # un dossier par domaine : models.py, schemas.py, repository.py,
│  │  │  │  ├─ auth/            #   service.py, router.py, policies.py
│  │  │  │  ├─ platform/        # langues, niveaux, paramètres globaux, supervision (super-admin)
│  │  │  │  ├─ schools/         # écoles, administrateurs
│  │  │  │  ├─ organization/    # classes, groupes, affectations, inscriptions, permissions profs
│  │  │  │  ├─ students/        # création, import CSV, appartenances, départ
│  │  │  │  ├─ invitations/
│  │  │  │  ├─ content/         # cours, leçons, blocs, exercices, documents, génération IA, bibliothèque
│  │  │  │  ├─ learning/        # langues apprenant, test de niveau, progression P1, tentatives, renforcement
│  │  │  │  ├─ memory/          # notions, SRS, flashcards, révisions, sync hors-ligne
│  │  │  │  ├─ communication/   # situations, conversations, corrections, TTS
│  │  │  │  ├─ progress/        # progression, historique, propositions de niveau
│  │  │  │  ├─ teaching/        # tableaux de suivi professeur
│  │  │  │  └─ notifications/
│  │  │  ├─ prompts/            # prompts versionnés (fichiers .md + schéma de sortie)
│  │  │  └─ workers/            # tâches arq
│  │  ├─ migrations/            # Alembic
│  │  ├─ seeds/                 # données de démonstration
│  │  └─ tests/                 # unit/, integration/, api/, tenancy/, ai_eval/
│  └─ web/                      # SPA React + Vite
│     └─ src/
│        ├─ app/                # routeur, providers, layout par espace
│        ├─ routes/             # student/, teacher/, admin/, superadmin/, auth/
│        ├─ features/           # composants + hooks par domaine
│        ├─ components/ui/      # design system (shadcn/ui personnalisé)
│        ├─ lib/                # api client, i18n, offline (dexie, sync), push
│        └─ locales/fr/
├─ packages/api-client/         # client TS généré depuis l'OpenAPI
├─ infra/                       # docker-compose.yml, Caddyfile, Dockerfiles, scripts
├─ docs/
└─ .github/workflows/
```

## 4. Préfixes d'API et routes frontend

| Espace | Routes SPA | API |
|---|---|---|
| Public / auth | `/login`, `/signup`, `/join` (code), `/first-login`, `/forgot-password`, `/reset-password`, `/verify-email` | `/api/v1/auth/*` |
| Élève | `/app/*` (`/app`, `/app/languages`, `/app/:lang/school/...`, `/app/:lang/communication/...`, `/app/:lang/reviews`, `/app/progress`, `/app/history`, `/app/settings`) | `/api/v1/me/*`, `/api/v1/learning/*`, `/api/v1/memory/*`, `/api/v1/communication/*`, `/api/v1/sync` |
| Professeur | `/teach/*` | `/api/v1/teach/*` (+ `/api/v1/content/*`) |
| Admin d'école | `/school/*` | `/api/v1/school/*` (+ `/api/v1/content/*`) |
| Super-Admin | `/platform/*` | `/api/v1/platform/*` (+ `/api/v1/content/*` scope global) |

Le `school_id` d'un admin/professeur **n'est jamais lu depuis la requête** : il vient du jeton. Les identifiants de ressource dans l'URL sont toujours revérifiés (appartenance à l'école + affectation).

## 5. Chaîne d'autorisation (chaque endpoint)

```mermaid
sequenceDiagram
  participant C as Client
  participant M as Middlewares
  participant D as Dépendances authz
  participant S as Service
  participant R as Repository
  participant DB as PostgreSQL (RLS)
  C->>M: requête + cookies
  M->>M: CSRF (mutations), rate limit, request-id
  M->>D: utilisateur courant (JWT)
  D->>D: statut actif, must_change_password ?
  D->>D: rôle autorisé ? permission ? (refus par défaut)
  D->>S: contexte (user, role, school_id)
  S->>R: opération métier
  R->>DB: SET LOCAL app.* + requête filtrée par school_id/affectation
  DB-->>R: lignes visibles uniquement
  R-->>S: 404 si absent/hors périmètre (pas de 403 révélateur)
  S-->>C: réponse validée Pydantic
```

## 6. Flux transverses clés

- **Import CSV** : upload → job de validation (colonnes, doublons fichier/base, e-mails, classes, groupes, langues, niveaux) → rapport ligne par ligne → confirmation → job de création en masse transactionnel par lots → e-mails de bienvenue → audit.
- **Génération IA de contenu** : enseignant demande → job → extraction texte leçon/PDF → prompt versionné → sortie JSON validée → brouillons `draft` → relecture/publication enseignant.
- **Conversation P2** : message → quota → construction du contexte (niveau, situation, notions cibles, résumé) → LLM (timeout, retry, secours) → réponse + feedback structuré validés → enregistrement → mise à jour notions/erreurs/SRS par le backend → TTS à la demande (cache).
- **Révisions hors-ligne** : téléchargement d'un paquet → révisions locales (événements UUID) → `/api/v1/sync` à la reconnexion → rejeu idempotent → nouvel état renvoyé.
- **Notifications** : job planifié toutes les 15 min → utilisateurs dont l'heure locale de rappel tombe dans la fenêtre et qui ont des révisions dues → Web Push + notification in-app.

## 7. Qualité et outillage
- Backend : Ruff (lint+format), mypy strict, Pytest (+ pytest-asyncio, testcontainers ou service Postgres CI), couverture ≥ 85 % sur `domain/` et `core/authz`.
- Frontend : ESLint, `tsc --noEmit` strict, Vitest + Testing Library, Playwright (E2E + axe).
- CI GitHub Actions : lint → typecheck → tests unitaires → tests d'intégration (Postgres/Redis services) → build → E2E (compose).
- Observabilité : logs JSON structurés (request-id, user pseudonymisé), endpoint `/api/health` et `/api/ready`, compteurs d'usage IA ; Sentry optionnel (désactivé par défaut).

## 8. Évolutivité
Cible : ~50 écoles / 10 000 élèves actifs sur un hôte unique (API stateless → réplication horizontale possible derrière Caddy ; worker séparable ; Postgres géré). Points d'extension prévus : enveloppe Capacitor, OCR, reconnaissance vocale, recommandations avancées (§42).
