# Passation — Lingua AI (état au 2026-12-22)

> **But de ce document.** Permettre à un autre agent (ou développeur) de reprendre le projet sans rien redécouvrir : ce qui existe, comment c'est construit, comment le lancer et le tester, les règles à respecter, les pièges connus et ce qui reste à faire.
> Il résume et relie les autres documents ; en cas de doute, l'ordre d'autorité reste : **cahier des charges** (`docs/source/`) → **`docs/DECISIONS.md`** → **`docs/REQUIREMENTS_MATRIX.md`**.
> Dernier commit au moment de l'écriture : `eee6a79` (branche `main`, aucun remote configuré, rien n'est déployé).

---

## Sommaire
1. [Le produit en une page](#1-le-produit-en-une-page)
2. [Règles de travail non négociables](#2-règles-de-travail-non-négociables)
3. [Démarrer en 10 minutes](#3-démarrer-en-10-minutes)
4. [Comptes et données de démonstration](#4-comptes-et-données-de-démonstration)
5. [Architecture](#5-architecture)
6. [Rôles, comptes et autorisations](#6-rôles-comptes-et-autorisations)
7. [Fonctionnalités livrées, phase par phase](#7-fonctionnalités-livrées-phase-par-phase)
8. [Travaux récents (après la Phase 14)](#8-travaux-récents-après-la-phase-14)
9. [Tests : comment les lancer, ce qu'ils couvrent](#9-tests--comment-les-lancer-ce-quils-couvrent)
10. [Intelligence artificielle (Gemini et simulateur)](#10-intelligence-artificielle-gemini-et-simulateur)
11. [Pièges et particularités de l'environnement](#11-pièges-et-particularités-de-lenvironnement)
12. [Problèmes connus et décisions en attente du PO](#12-problèmes-connus-et-décisions-en-attente-du-po)
13. [Ce qui reste à faire](#13-ce-qui-reste-à-faire)
14. [Recettes : comment faire les tâches courantes](#14-recettes--comment-faire-les-tâches-courantes)
15. [Carte des documents](#15-carte-des-documents)

---

## 1. Le produit en une page

**Lingua AI** est une plateforme SaaS **multi-écoles** d'apprentissage des langues pour l'**Algérie** : des écoles de langues (avec leurs professeurs et élèves) et des **apprenants autonomes**. Langues au lancement : **anglais et allemand**. Interface en **français** (prête pour l'arabe et le RTL).

Deux parcours pédagogiques, reliés par un moteur de mémorisation :

| Élément | Ce que c'est |
|---|---|
| **Parcours 1 — École** | Cours → leçons → blocs de contenu et exercices (8 types). Évaluation de fin de leçon, seuil de validation **70 %** (réglable), déblocage séquentiel, renforcement ciblé en cas d'échec, correction IA des réponses libres, entraînement IA à la volée. Suivi par le professeur. |
| **Parcours 2 — Communication** | 20 situations de la vie réelle ; conversations **écrites** avec l'IA, adaptées au niveau CECRL ; corrections structurées et expliquées en français ; expressions à mémoriser ; lecture à voix haute (voix du navigateur). **Jamais visible du professeur** (DEC-007). |
| **Pont P1 → P2** | Les notions vues récemment en cours sont réutilisées comme cibles des conversations recommandées. |
| **Mémorisation (SRS)** | Répétition espacée dérivée de SM-2, par élève et par langue ; file du jour, cartes, courbe de l'oubli ; fonctionne hors ligne. |
| **Adaptation du niveau** | Fenêtres de 5 leçons (P1) et 3 conversations (P2) ; propositions « niveau supérieur » / « renforcer le niveau inférieur », **confirmées par l'élève**. |
| **Hors ligne / PWA** | Application installable, paquets par langue, file d'événements append-only synchronisée et recorrigée par le serveur. |
| **Notifications** | Centre de notifications, rappel quotidien au fuseau de l'élève, Web Push (VAPID). |

Quatre espaces : **Élève** (`/app`), **Professeur** (`/teach`), **Admin d'école** (`/school`), **Super-Admin** (`/platform`). Les pages d'édition de contenu sont partagées sous `/content`.

**Statut global :** MVP local complet (phases 0 à 14 terminées) + 2 lots de demandes du PO (DEC-083, DEC-084). **Rien n'est déployé.** La Phase 15 (déploiement) attend l'accord du PO. Dans la matrice, aucune exigence n'est encore au statut « Validé » (ce statut exige la recette du PO) ; l'audit de la Phase 14 donne, hors « Futur » : 235 Testé, 19 Implémenté, 10 En cours, 29 Non commencé (surtout des revues transversales de pré-production).

---

## 2. Règles de travail non négociables

Elles viennent du PO et de `CLAUDE.md`. Les enfreindre est la principale façon de casser la confiance du PO.

**Communication**
- Parler au PO **en français**. Code, identifiants, messages de commit **en anglais**.
- Tutoiement pour l'élève dans l'interface, vouvoiement pour le personnel. Espace insécable (U+00A0) avant `: ; ? ! %` dans les textes français.

**Produit**
- Ne **jamais supprimer, simplifier ou modifier une fonctionnalité du cahier des charges sans l'accord du PO**. Distinguer exigence du CDC et recommandation.
- **Aucune maquette, aucun faux bouton** : tout fonctionne de bout en bout, ou est clairement marqué indisponible (« Bientôt », bouton désactivé avec explication).
- **Aucune donnée d'exemple inventée** dans l'interface : uniquement des données réelles de l'API.
- Toute décision qui change le comportement → nouvelle entrée datée dans `docs/DECISIONS.md` (prochain numéro : **DEC-085**).

**Sécurité**
- Autorisation **côté serveur**, refus par défaut. Ordre : rôle → permission → tenant (`school_id` **du jeton**, jamais de la requête) → affectation/propriété. Ressource hors périmètre = **404** (pas 403).
- Toute table liée à une école a `school_id` + politique **RLS** PostgreSQL. Tout nouvel endpoint a un **test IDOR inter-écoles**.
- Le professeur ne voit que les données du **Parcours 1 de ses classes**, jamais les conversations IA (DEC-007), ni des statistiques dérivées des conversations.
- La sortie de l'IA est **non fiable** : validée par des schémas Pydantic ; les scores, niveaux, SRS et droits sont calculés par le backend. **L'IA n'écrit jamais en base.**
- **Aucune clé API dans le frontend ni dans Git.** Seul `.env.example` (sans secret) est commité. Mots de passe hachés (Argon2id).

**Tests et honnêteté**
- **Jamais de vrais appels IA payants dans les tests automatisés** : `MockProvider`. La suite E2E refuse de tourner si l'API utilise Gemini.
- **Ne jamais déclarer un test réussi sans l'avoir exécuté.** Rapporter les échecs avec la sortie.
- « Validé » dans la matrice = tests + revue + recette PO. Mettre à jour matrice, PROGRESS, DECISIONS, KNOWN_ISSUES à chaque lot.

**Opérations**
- **Pas de déploiement réel, de service payant, d'installation de plugin tiers, d'envoi de données sensibles à un service externe, ni d'opération destructive sans l'accord du PO.**
- **Ne jamais arrêter** l'Apache (port 8080) ni le PostgreSQL (port 5432) du PO.
- **Ne jamais commiter** :
  - `.env` et `apps/api/.env` ;
  - les PDF du PO à la racine : `Future Tense - Simple Future Tense.pdf`, `Past-Simple-A1-Students-worksheet.pdf`, `present_simple_or_simple_future.pdf` ;
  - la maquette `Lingua AI tableaux de bord étudiant, prof et admin.html` (racine).
  Utiliser `git add <chemins>` ciblés, jamais `git add -A` / `git add .`.
- Un commit par unité cohérente. Chaque message se termine par :
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`
- Commiter seulement quand le PO l'a autorisé (il l'a fait pour tout le travail de ces phases).

**Définition de « terminé » pour une fonctionnalité** : exigence relue → critères d'acceptation → tests d'abord quand il y a de la logique → backend + permissions → UI branchée sur l'API → cas d'erreur → tests exécutés et verts → revue indépendante (revue sécurité pour le code sensible) → docs + matrice + PROGRESS → commit.

---

## 3. Démarrer en 10 minutes

**Prérequis** : Docker Desktop (à lancer à la main sur cette machine Windows), Node 22 + pnpm 11, Python 3.12+ (3.13 installé) + `uv`.

```bash
# 1. Secrets locaux (déjà fait sur la machine du PO : .env et apps/api/.env existent)
cp .env.example .env            # remplacer chaque change-me-* (voir les commandes de génération en commentaire)

# 2. Pile complète (Postgres 17, Redis 7, SeaweedFS S3, Mailpit, API, worker, web/Caddy)
docker compose --profile app up -d --build
#   Application : http://localhost:8088     E-mails de dev (Mailpit) : http://localhost:8025     S3 : :8333

# 3. Schéma et données de démonstration
cd apps/api
uv run alembic upgrade head                       # (le conteneur API migre aussi au démarrage)
uv run python -m app.seeds.demo --reset           # comptes et écoles de démo
uv run python -m app.seeds.pdf_courses --pdf-dir ../..   # 3 cours construits depuis les PDF du PO (pile démarrée, utilise l'IA configurée)
```

**Développement à chaud** : `docker compose up -d` (infrastructure seule), puis dans `apps/api` : `uv run uvicorn app.main:app --reload`, et à la racine : `pnpm dev:web` (Vite sur :5173, proxy `/api`).

**Ports hôte** : web **8088**, Postgres **55432 par défaut**. ⚠️ Sur la machine du PO, Windows réserve la plage 55426–55525 : le port a été changé en **54329** via `POSTGRES_HOST_PORT=54329` dans `.env` et les URL de base dans `apps/api/.env` (fichiers non commités). 8080 et 5432 appartiennent au PO.

---

## 4. Comptes et données de démonstration

Mot de passe commun : **`Lingua-Demo-2026`** ; identifiants `<clé>@demo.example.com` (ou la clé seule comme identifiant).

| Rôle | Comptes | Particularités |
|---|---|---|
| Super-admin | `superadmin` | TOTP à enrôler à la 1re connexion |
| Super-admin | `ops` | TOTP déjà enrôlé, secret de dev `LINGUADEMOTOTPSECRETQ2W3E4R5T6Y7` |
| Admin d'école | `admin.horizon` (École Horizon, anglais + allemand), `admin.tassili` (Institut Tassili, anglais) | |
| Professeur | `prof.anglais` (Samir Ouali, Horizon, a la permission `students.invite`), `prof.allemand` (Horizon, sans permission), `prof.tassili` | |
| Élève d'école | `amel`, `yanis` (Horizon), `rania` (Tassili), `ines` (**les deux écoles**) | Inès : alerte « résultats faibles » ; Yanis : « inactif » |
| Autonome | `sofiane` (B1, historique de révisions), `lea`, `nadia` (scénario pont cours → conversation), `mehdi` (proposition de niveau A2 → B1 en attente) | |

Classes Horizon : « Anglais B1 — Terminale » et « Anglais A2 — Seconde » (prof.anglais), « Allemand A1 — Débutants » (prof.allemand). Code d'invitation de démo : `HORIZON-B1-2026`.

Cours issus des PDF (seed `pdf_courses`, généré par l'IA configurée) : « Past simple — le prétérit » (A2 + B1), « Simple future: will and going to » (B1), « Present simple or simple future? » (B1). Avec Gemini gratuit, une étape peut échouer (`provider_unavailable`) : relancer le seed plus tard.

⚠️ **La suite E2E réinitialise la démo** (sauf `E2E_SKIP_SEED=1`) et laisse des comptes et classes de test (ex. « desktop-chromium … », « Allemand du soir … ») : après `pnpm e2e`, relancer `seeds.demo --reset` puis `seeds.pdf_courses`.

---

## 5. Architecture

### 5.1 Stack (DEC-031)
- **API** : Python 3.12+, FastAPI, SQLAlchemy 2 async, Alembic, Pydantic v2, arq/Redis (tâches de fond), Argon2id, uv, Ruff, mypy strict, Pytest.
- **Web** : React 19 + **TypeScript 6.0** (pas 7 : typescript-eslint), Vite 8 (SPA/PWA), TanStack Router (routes fichiers, `routeTree.gen.ts` généré) et TanStack Query, Tailwind 4 (`@theme`, `@utility`), composants maison style shadcn/ui (Radix), Zod + react-hook-form, Dexie (IndexedDB), Workbox, i18next, Vitest, Playwright + axe.
- **Infra** : PostgreSQL 17 (rôles *owner* pour les migrations et *app* soumis à la RLS), Redis 7, SeaweedFS (S3), Mailpit, Caddy (sert la SPA, en-têtes de sécurité, proxy API), Docker Compose. CI écrite dans `.github/workflows/ci.yml` (jamais exécutée : pas de remote).

### 5.2 Arborescence
```
apps/api/
  app/core/          config, db, rls (contexte RLS par requête), authz (Principal, dépendances de rôle),
                     audit, errors, rate_limit, pagination, jobs, clock (horloge injectable), security/
  app/domain/        LOGIQUE PURE sans I/O (TDD) : srs/ (scheduler, grading, queue, retention), leveling,
                     bridge, conversation, placement, follow, unlocking, exercises, presentation, plain_text
  app/integrations/  llm/ (gateway, gemini, mock, types), email/, storage (S3), pdf + pdf_worker
                     (analyse PDF dans un processus enfant tuable), webpush (RFC 8291/8292 sans dépendance)
  app/modules/<domaine>/ models, schemas, service, router (+ policies/scope selon le module)
     identity        auth, /me, compte, suppression
     schools         écoles (+ appearance.py : apparence par école, DEC-083)
     organization    modèles : classes, groupes, enseignants, inscriptions, codes d'invitation, permissions
     school          espace école + /teach : organisation, élèves, invitations, imports CSV, suivi (follow), scope.py
     platform        super-admin : écoles, langues, niveaux, paramètres (platform_settings), IA et coûts, audit
     content         cours, leçons, blocs, exercices, notions, documents PDF, génération IA, vue élève (learner.py)
     learning        onboarding, langues de l'élève, test de niveau (placement_bank.py), entraînement, IA
     memory          SRS : notions de l'élève, événements de révision append-only, file du jour
     communication   Parcours 2 : situations, conversations, tours, corrections, résumés, purge
     progress        progression, historique, propositions et changements de niveau, tableau de bord élève
     offline         paquets hors ligne, /sync, /sync/changes
     notifications   centre, préférences, rappels, abonnements push
  app/prompts/       prompts versionnés + schémas Pydantic de sortie : conversation_turn, conversation_summary,
                     content_generation, open_answer_correction, practice_generation
  app/workers/       worker arq (génération IA, imports CSV, résumés, purges, rappels)
  app/seeds/         demo, library, situations, memory, progress, follow, pdf_courses
  migrations/        Alembic (23 révisions) ; RLS et fonctions SQL `follow_*` SECURITY DEFINER
  tests/unit, tests/integration, tests/ai_eval (46 cas YAML, hors CI)
apps/web/src/
  routes/            73 routes : app/ (élève), teach/, school/, platform/, content/, + auth (login, signup, join…)
  features/          logique d'écran par domaine (dashboard, school, teach, content, learn, speak, memory,
                     follow, progress, offline, notifications, account, auth, platform) + navigation.ts
  components/        ui/ (button, dialog, field, select, badge, alert…), layout/ (app-shell, auth-layout, page),
                     brand/ (logo, courbe), media/photos.tsx (photos sous licence + crédits)
  lib/               api.ts (client openapi-fetch), errors, format, i18n, offline/ (Dexie, file d'événements),
                     push, pwa, school-theme.ts, speech.ts
  locales/fr/common.json   tous les textes de l'interface
packages/api-client/  client TypeScript généré depuis l'OpenAPI de FastAPI (`pnpm gen:api`)
infra/                caddy/, postgres/ (init des rôles), seaweedfs/
docs/                 voir §15
```

### 5.3 Principes structurants
- **Multi-tenant** (DEC-030) : chaque requête fixe un contexte RLS (`app_user_id`, `app_role`, `app_school_id`, écoles de l'élève). Le rôle applicatif est soumis à la RLS ; les opérations qui traversent les écoles (code d'invitation, auth) passent explicitement en contexte `system`.
- **Transaction validée avant l'envoi de la réponse** (DEC-059).
- **Événements hors ligne append-only** avec UUID client ; le serveur rejoue et recorrige (pas de conflit d'écrasement). L'état SRS est une **projection** recalculée par rejeu complet (testé : rejeu = état stocké).
- **Seuils et fenêtres** (70/90/50 %, 5 leçons, 3 conversations, limites SRS, rétention…) dans `platform_settings`, réglables par le super-admin, jamais codés en dur.
- **Suivi professeur** uniquement via des fonctions SQL `follow_*` (SECURITY DEFINER, `search_path` figé) qui ne lisent que le Parcours 1.
- **Domaine pur** (`app/domain`) : aucune I/O, horloge injectée, développé en TDD.

---

## 6. Rôles, comptes et autorisations

Référence : `docs/RBAC_MATRIX.md`, DEC-005, DEC-006, DEC-035, DEC-084.

**Un compte = un rôle.** Rôles exclusifs : `super_admin`, `school_admin`, `teacher`, `student`.

| Rôle | Qui crée le compte | Rattachement |
|---|---|---|
| Super-admin | Existant (seed) ; TOTP obligatoire | Plateforme, aucun `school_id` |
| Admin d'école | Le super-admin (avec l'école) | Une école, `school_id` immuable |
| Professeur | **L'admin de son école uniquement** (e-mail de bienvenue, mot de passe temporaire 7 jours, changement obligatoire à la 1re connexion) | Une école, immuable |
| Élève | Lui-même (inscription libre ou par lien/code) ou l'école (manuel, CSV) | Compte **global** ; 0..n écoles (`school_memberships`), 0..n classes (`class_enrollments`) |

**Comment un élève arrive dans une école** (il ne choisit jamais dans une liste : pas d'annuaire public des écoles) :
1. **Lien / code d'invitation** (`/join?code=…`) : rattaché à une école et une classe (et éventuellement un groupe). Nouvel élève : création du compte + vérification de l'e-mail + appartenance + inscription. Élève connecté : il rejoint depuis son espace (`POST /me/join-class`). Codes : expiration ≤ 90 jours, 1 à 500 utilisations, désactivables, régénérables ; tout code invalide/expiré/épuisé répond le même 410.
2. **Création par l'école** : manuelle ou **import CSV** asynchrone (rapport, confirmation, création par le worker). E-mail déjà connu → le compte existant est **rattaché** sans accord préalable (décision PO, KI-018).
3. **Inscription autonome** (`/signup`) : apprenant sans école → onboarding (langues, parcours), test de niveau adaptatif ou « débutant complet (A1) », cours de la bibliothèque globale de sa langue et de son niveau (DEC-009). Il peut rejoindre une classe plus tard.
- Mineurs : consentement d'un parent obligatoire à l'inscription.
- Départ d'une école (DEC-008) : l'élève garde son compte et ses données personnelles, perd l'accès aux cours de l'école ; l'école garde l'historique de ses classes.
- Suppression de compte (DEC-053, DEC-078) : immédiate, identité anonymisée, Parcours 2 effacé, résultats P1 conservés sous identifiant anonyme.

**Permissions déléguables aux professeurs** (accordées par l'admin) : `students.create`, `students.import_csv`, `students.invite`, `content.publish_school`.

**Depuis DEC-084** : tout professeur peut **créer une classe** (« un cours ») dans une langue de son école et en devient le professeur ; il gère les codes d'invitation des classes **qu'il a créées** même sans `students.invite`. L'admin garde la main (voit `created_by`, renomme, archive, change les professeurs) ; le professeur ne peut ni modifier ni archiver une classe.

---

## 7. Fonctionnalités livrées, phase par phase

Détail et preuves : `docs/PROGRESS.md` (journal) et `docs/DECISIONS.md`. Toutes les phases sont « Testé » (Phase 0 « Validé »).

| Phase | Contenu livré | Décisions |
|---|---|---|
| 0 | Analyse du CDC, questions au PO, conception, 17 documents | DEC-001 à DEC-057 |
| 1 | Monorepo, Docker Compose, squelettes API/SPA, CI écrite | DEC-057 |
| 2 | Schéma identité/écoles/organisation + RLS, auth complète (refresh rotatif, première connexion, reset, vérification e-mail, TOTP), RBAC, audit, limitation de débit, **moteur SRS pur** ; revue de sécurité | DEC-058, DEC-059 |
| 3 | Design system, écrans d'auth, 4 espaces, i18n FR, client API généré, seed de démo, E2E + axe | |
| 4 | Super-admin : écoles, admins, langues, niveaux, paramètres, tableau de bord, audit | DEC-060 |
| 5 | Espace école : professeurs, classes, groupes, élèves, codes d'invitation, import CSV, permissions ; revue de sécurité | DEC-061 |
| 6A | Contenus : cours/leçons/blocs/8 types d'exercices/notions, portées classe/école/global, affectations, publication ; PDF (S3 privé, extraction en tâche de fond) ; brouillons IA ; interface auteur ; vue élève | DEC-063 à DEC-067 |
| 7 | Onboarding, plusieurs langues, test de niveau adaptatif (banque en/de A1–C1 « à valider par un pédagogue »), bibliothèque des autonomes | DEC-070 |
| 8 | Parcours 1 élève : entraînement corrigé par le serveur, évaluation, déverrouillage, renforcement, correction IA des réponses libres, entraînement IA ; fournisseur Gemini | DEC-068, DEC-069 |
| 9 | Mémorisation : notions avec provenance, événements append-only, SM-2 adapté, file du jour, séance de cartes, courbe, pause | DEC-071 |
| 10 | Parcours 2 : 20 situations, conversations (résumé roulant, 60 tours max), corrections, pont, score, « Mémoriser », écoute, historique, purge 12 mois ; quotas et coûts IA, budgets | DEC-072 |
| 11 | Adaptation dynamique du niveau, renforcement ciblé de 14 jours | DEC-073 |
| 12 | Progression et historique élève ; suivi professeur et école (P1 seulement) via `follow_*` | DEC-074, DEC-075 |
| 13 | PWA, hors ligne, synchronisation idempotente, notifications, Web Push | DEC-076, DEC-077 |
| 14 | Compte (profil, mot de passe, déconnexion des autres appareils, suppression), accueil élève §45, corrections de KI, suite d'évaluation IA, politique de confidentialité (brouillon), purge de l'audit ≥ 12 mois ; revues de sécurité ; audit transversal de la matrice | DEC-077 à DEC-082 |

---

## 8. Travaux récents (après la Phase 14)

### 8.1 Refonte des tableaux de bord d'après les maquettes du PO + apparence par école (DEC-083, commits `2e4b301`, `c5b881d`)

**Demande** : appliquer les 3 maquettes HTML (fichier racine non commité, contenu décodé d'un bundle gzip/base64) aux accueils élève, professeur et admin ; ne changer que le rendu ; couleur principale, photo d'accueil et nom de l'école configurables par école en variables CSS ; garder mode sombre, `prefers-reduced-motion`, mobile ; aucune donnée d'exemple.

**Backend**
- `apps/api/app/modules/schools/appearance.py` : `Accent` ∈ `petrole, indigo, bordeaux, sapin, outremer, ardoise` ; `Photo` ∈ `library, classroom, desk` ; `Appearance` (défaut pétrole/bibliothèque) ; `appearance_of(settings)` assainit champ par champ. Stocké dans `schools.settings["appearance"]` (JSONB existant, **aucune migration**).
- `/me` : `school.appearance` (personnel) et `memberships[].appearance` (élève).
- `PATCH /school/settings` accepte `appearance: {accent, photo}` (listes fermées, jamais d'hexadécimal ni d'URL ; journalisé ; préserve les autres clés comme `ai_budget`).
- Test : `test_school_appearance_reaches_every_space` (`tests/integration/test_school.py`).

**Web**
- `src/lib/school-theme.ts` : `themeFor(me)` (personnel → son école ; élève → son école **seulement s'il en a exactement une**, sinon apparence neutre ; hors ligne → neutre), `themeVariables`, `applySchoolTheme` (pose sur `<html>` : `--school-accent`, `--primary-light`, `--primary-dark` (teinte 45 % pour le sombre), `--school-photo`, `--school-name`), `useSchoolTheme(me)` appelé dans `app-shell.tsx`. Tests : `school-theme.test.ts`.
- `src/index.css` : nouveaux jetons clair/sombre (`:root{--primary:var(--primary-light)}`, `.dark{--primary:var(--primary-dark)}` pour que le style en ligne ne casse pas le sombre), polices **Bricolage Grotesque** (titres) et **Figtree** (texte) auto-hébergées (`public/fonts`, licence OFL jointe), rayons 8/16/28, focus 3 px (#B85C00 en clair), animations `rise`/`drift`/`grow` coupées sous reduced-motion.
- `components/layout/app-shell.tsx` réécrit : bande d'en-tête à la couleur de l'école (transparente sur les accueils `/app`, `/teach`, `/school`, `/platform`), hauteur mesurée et exposée en `--band-h`, navigation en pastilles, barre d'onglets en bas sur mobile pour l'élève, exporte `PAGE_CONTAINER`.
- `features/dashboard/hero.tsx` (Hero, HeroFigures, HERO_ACTION, DashboardBody, Panel, PanelTitle), `features/dashboard/follow-panels.tsx` (FollowBlock, AlertsPanel, DifficultNotionsPanel, ClassesPanel), `features/dashboard/today.tsx` (plan du jour par langue).
- Accueils réécrits : `routes/app/index.tsx`, `routes/teach/index.tsx`, `routes/school/index.tsx` (titre = nom de l'école), `routes/platform/index.tsx`.
- `features/school/appearance.tsx` : éditeur « Apparence de l'école » (accueil admin + page Établissement).
- Photos des maquettes **non utilisées** (licence inconnue) : seules les photos sous licence de `public/images` (crédits obligatoires via `<PhotoCredits>`).
- Sections des maquettes **non reprises faute de données** : emploi du temps du prof, messages, graphique d'activité quotidienne, présences, « productions à corriger ».
- Corrigé en route : horodatage monotone de la file hors ligne (`lib/offline/db.ts`, test intermittent) ; Playwright tourne avec `reducedMotion: 'reduce'` (axe mesurait le contraste pendant les fondus).

### 8.2 Le professeur crée ses cours et invite par lien ; « Mes cours » ; voix de la langue (DEC-084, commits `b8f65a6`, `eee6a79`)

**Demandes du PO** : (1) la lecture à voix haute lisait l'anglais avec une voix française ; (2) cours suivis clairement définis dans l'espace élève ; (3) le prof crée un cours (langue + niveau) puis invite ses élèves par lien.

**(1) Voix** — cause : sans voix explicite, Chrome/Edge prennent la voix système (française) quel que soit `lang`, et `getVoices()` est vide au premier appel.
- `src/lib/speech.ts` : `pickVoice(voices, language, wanted)` (voix de la plateforme si elle est de la bonne langue, sinon variante régionale préférée `en-GB, en-US…` / `de-DE…`, voix réseau « naturelles » d'abord, `null` si aucune), `loadVoices()` (attend `voiceschanged`), `speakIn()` → `'spoken' | 'unsupported' | 'no_voice'`. Tests : `speech.test.ts`.
- `features/content/blocks.tsx` : hook `useSpeak()` (toast explicatif si aucune voix de la langue) ; utilisé par `ListenButton` et la conversation (`routes/app/speak/$conversationId.tsx`).

**(2) « Mes cours »** (ex-« Apprendre », `routes/app/learn/index.tsx`)
- Une carte par **classe suivie** (depuis `/me/memberships`) : langue, niveau, école, professeurs, puis les cours publiés de cette classe avec progression (leçons validées, barre `role=progressbar`) et « Commencer / Continuer / Revoir le cours ». Classe sans leçon publiée → « Ton professeur prépare les leçons ». Puis la bibliothèque (autonomes) ou « Autres cours ».
- API : `LearnerCourse.class_ids` (classes de l'élève où le cours est suivi) dans `GET /learning/courses` (`content/learner.py`).
- Libellés : nav élève « Mes cours », panneau d'accueil « Mes cours ».

**(3) Création de cours par le professeur**
- API (`school/organization.py`, `school/router.py`, `school/scope.py`, `school/invitations.py`) :
  - `POST /teach/classes` `{name, language_code, cefr_level, description?}` → classe créée, professeur affecté, `created_by`, audit `school.class_created` `{by: teacher}` ; 422 si la langue n'est pas active pour l'école.
  - `GET /teach/languages` → langues actives de l'école.
  - `ClassOut.created_by`.
  - `scope.invite_class_in_scope` / `teacher_invite_class_ids` : codes gérés par l'admin, le prof avec `students.invite` (ses classes), ou le prof **créateur** de la classe. Sans l'un ni l'autre, `GET /school/invitation-codes` renvoie une liste vide (avant : 403).
  - Tests : `test_teacher_opens_a_class_and_invites_with_a_link`, `test_teacher_class_creation_is_scoped_to_their_school` (IDOR inter-écoles, `school_id` refusé dans le corps), `test_only_teachers_open_classes_from_the_teacher_space`.
- Web : `src/features/teach/invite.tsx`
  - `CreateCourseDialog` : crée **en une fois** le cours de contenu (portée classe, brouillon), une classe du même nom/langue/niveau, l'affectation et un lien d'invitation (30 jours, 100 élèves). Étapes mémorisées : un « Réessayer » reprend où ça s'est arrêté. Avec `course`, ajoute seulement la classe (depuis la page d'un cours).
  - `InviteLink` (lien à copier, « Partager » via `navigator.share`, création à la demande), `InviteDialog`, `canInvite`, `invitableClasses`.
  - Branché sur : accueil prof (bouton principal « Créer un cours », « Lien d'invitation » sur chaque classe), page d'un cours (`routes/content/courses/$courseId.tsx` : bouton par classe affectée, « Créer une classe et un lien d'invitation »), page « Codes d'invitation » (`routes/teach/invitations.tsx`, désormais visible de tous les profs).
  - `useLanguageOptions` (contenu) : pour un prof, langues de l'école (`/teach/languages`) au lieu de celles de ses classes.
- E2E : `school.spec.ts` « a teacher creates a course, shares its link, and the new learner sees it in « Mes cours » ».

**Terminologie importante** : pour le PO, un « cours » = ce que le code appelle une **classe** (élèves + langue + niveau + prof) **et** le **cours** de contenu (leçons). DEC-010 distingue : Classe / Groupe / Cours / Leçon. Le bouton « Créer un cours » crée les deux.

---

## 9. Tests : comment les lancer, ce qu'ils couvrent

| Suite | Commande | Dernier résultat (2026-12-22) |
|---|---|---|
| API (unitaires + intégration, Postgres réel, IA simulée) | `cd apps/api && uv run pytest -q -p no:cacheprovider` (~9 min) | **622 réussis** |
| Qualité API | `uv run ruff check . && uv run ruff format --check . && uv run mypy app` | propres (mypy strict, 163 fichiers) |
| Migrations | `uv run alembic check` ; up/down/up à tester pour toute nouvelle migration | propre (Phase 14) |
| Web unitaires | `pnpm test:web` (racine) | **33 réussis** |
| Web qualité | `pnpm lint:web` · `pnpm typecheck:web` · `pnpm build:web` | 0 erreur |
| E2E (Playwright + axe WCAG 2.2 AA, desktop + mobile) | voir ci-dessous (~2 min) | **56 réussis, 7 ignorés** |
| Évaluation pédagogique IA | `cd apps/api && uv run python -m tests.ai_eval.runner --real-provider` | **jamais exécutée avec Gemini** (consomme le quota) |

**E2E, procédure exacte** (la suite refuse un vrai fournisseur IA) :
```bash
LLM_PROVIDER=mock docker compose --profile app up -d --build api worker web   # reconstruire après un changement de code
cd apps/web && pnpm exec playwright test --reporter=line                    # ou `pnpm e2e` depuis la racine
# puis revenir à Gemini et remettre la démo :
docker compose --profile app up -d api worker
cd apps/api && uv run python -m app.seeds.demo --reset && uv run python -m app.seeds.pdf_courses --pdf-dir ../..
```
- 4 navigateurs en parallèle maximum (au-delà la machine sature). Les 7 ignorés sont des cas propres à un projet (desktop/mobile).
- Les tests tournent **en parallèle** et partagent les comptes de démo : une assertion ne doit pas dépendre de l'absence de données créées par un autre test (ex. le prof.allemand peut avoir une classe créée par le test de création de cours).
- Intermittent connu : la suppression de compte sous charge (passe seule) ; démarrage de conversation lent (attente portée à 30 s, KI-031).
- Captures d'écran : le navigateur Playwright MCP n'a pas Chrome sur cette machine ; utiliser un script Node avec le Chromium de `@playwright/test` (`require` via `createRequire('apps/web/package.json')`).

---

## 10. Intelligence artificielle (Gemini et simulateur)

- **Choix du fournisseur au démarrage** : `docker-compose.yml` passe `LLM_PROVIDER: ${LLM_PROVIDER:-mock}` à l'API et au worker ; la valeur vient du shell, sinon de `.env` (`auto` sur la machine du PO), sinon `mock`. D'où `LLM_PROVIDER=mock docker compose …` pour l'E2E et un redémarrage sans préfixe pour revenir à Gemini.
- **Passerelle** `app/integrations/llm/gateway.py` ; fournisseurs `mock.py` (déterministe, tests) et `gemini.py`. `LLM_PROVIDER=auto` + `GEMINI_API_KEY` → Gemini ; sinon simulateur. Les tests forcent toujours `mock`.
- Modèles : `gemini-3.5-flash-lite` par défaut (~2 s), `gemini-3.6-flash` en secours (mesuré ~120 s et souvent saturé en offre gratuite). Délai des tâches du worker : 900 s.
- **Offre gratuite = données de démonstration uniquement** (Google peut réutiliser les requêtes ; conditions d'âge ≥ 18 ans incompatibles avec des élèves mineurs) : pour la production, offre payante + avis juridique (DEC-068, KI-003).
- Prompts versionnés dans `app/prompts/<nom>/v<n>/` (`system.md` + `schema.py`). Toute sortie est validée ; contrôle d'ancrage des brouillons (extraits présents dans la source, comparaison sans espaces ni marques de mise en forme).
- Coûts estimés, quotas par élève, budgets plateforme et école (super-admin « IA et coûts »).
- Conversations : l'IA répond dans la langue étudiée ; explications des corrections en français (voulu). Lecture à voix haute = **voix du navigateur** (pas de TTS serveur : service payant soumis à l'accord du PO, KI-024).

---

## 11. Pièges et particularités de l'environnement

- **Windows + Git Bash/PowerShell.** Chemins en `/c/...` ou `C:/...` ; dans un script Python inline, utiliser des chemins relatifs ou `C:/`.
- **Docker Desktop** doit être lancé à la main ; vérifier `docker ps` avant tout.
- **Port Postgres** : voir §3 (54329 sur cette machine).
- **Édition de `locales/fr/common.json`** : via Python `json` (`indent=2`, `ensure_ascii=False`, saut de ligne final), pour garder l'UTF-8 et les espaces insécables. Le terminal affiche parfois les accents en `?` : c'est l'affichage, pas le fichier.
- **Client API** : après tout changement de schéma Pydantic, `pnpm gen:api`. Un champ avec valeur par défaut devient **optionnel** côté TypeScript (`x?:`) : prévoir `?? []`.
- **Couleurs** : jetons en triplets RGB, utilisés en `rgb(var(--x))`. Ne pas poser `--primary` en ligne (casserait le mode sombre) : passer par `--primary-light` / `--primary-dark`.
- **Lint React** : la règle « refs lues pendant le rendu » est active ; recopier l'état d'un `useRef` dans un `useState` pour l'affichage.
- **E2E et animations** : `reducedMotion: 'reduce'` est indispensable pour axe.
- **`pdf_courses`** : dépend de l'IA ; avec Gemini gratuit, des 429/503 arrivent (relancer ; vider Redis `FLUSHDB` si des compteurs de quota bloquent).
- **Fichiers non commités à la racine** : PDF du PO et maquette HTML (voir §2).

---

## 12. Problèmes connus et décisions en attente du PO

Liste complète : `docs/KNOWN_ISSUES.md` (KI-001 à KI-031). À retenir :

**Décisions attendues du PO**
- **KI-029** : rattacher chaque révision SRS à son école, ou montrer au suivi toute la mémoire de l'élève sur les notions du cours (comportement actuel).
- **KI-026** : conserver les scores des conversations supprimées pour la fenêtre de niveau, ou accepter qu'un élève puisse les effacer.
- **KI-022** : correction manuelle par le prof d'une note IA de réponse libre, ou plafonner son poids.
- **DEC-082 (L2)** : effacer aussi, à la suppression du compte, les signaux dérivés des conversations (aujourd'hui conservés sans texte).
- **DEC-052 / KI-004** : élèves sans e-mail.
- **DEC-043 / KI-003** : transferts de données hors d'Algérie, majorité numérique (avis juridique avant production).
- **KI-024** : TTS serveur (payant).
- Acceptation de la politique de confidentialité pour les comptes créés par une école (DEC-081).

**Dette technique prévue en Phase 15** : vérification de l'en-tête `Origin` (KI-011), contexte RLS à portée limitée dans l'auth (KI-012), CAPTCHA ou délai progressif à la connexion (KI-013), index du code d'invitation normalisé (KI-014), outbox d'e-mails transactionnelle (KI-017), découpage lecture → appel IA → écriture (KI-021), profilage du démarrage de conversation (KI-031).

**Contenu** : banque du test de niveau et bibliothèque minimales, items « à valider par un pédagogue » (KI-001) ; PDF scannés sans OCR (KI-005) ; PDF sans espaces (KI-020).

---

## 13. Ce qui reste à faire

1. **Recette du PO** des derniers lots (DEC-083, DEC-084) et réponses aux décisions du §12.
2. **Revue de sécurité indépendante** du lot DEC-084 (nouvel endpoint `POST /teach/classes`, élargissement des droits sur les codes d'invitation) — à faire avant de le considérer terminé selon la définition de « terminé ». Mettre à jour `REQUIREMENTS_MATRIX.md` pour les lignes touchées (création de classe, invitations, « Mes cours », TTS).
3. **Phase 15** (après accord du PO) : `docs/DEPLOYMENT.md`, hébergement, e-mail transactionnel réel, sauvegardes, durcissements listés au §12, revues transversales restantes (performance REQ-NFR-006, accessibilité complète), recette section par section du CDC, passage des exigences en « Validé ».
4. **Évaluation IA** avec Gemini (KI-025) pour une mesure de référence.
5. Pistes produit possibles (non demandées, à proposer seulement) : modification/archivage d'une classe par le prof qui l'a créée, choix de la durée et du nombre d'utilisations dans « Créer un cours », TTS serveur.

---

## 14. Recettes : comment faire les tâches courantes

**Ajouter un endpoint**
1. Schéma Pydantic (`StrictModel` pour les entrées : champs inconnus refusés), service, route avec dépendance de rôle (`Teacher`, `SchoolAdmin`, `Staff`, `Student`… dans `app/core/authz.py`).
2. Périmètre : `school_id` depuis le `Principal`, helpers de `school/scope.py` (`class_in_scope`, `require`…) ; hors périmètre → `not_found()`.
3. Audit des actions sensibles (`scope.audit_school` / `app.core.audit.audit`).
4. Tests d'intégration : cas nominal, rôle refusé (403), **IDOR inter-écoles (404)**, validation (422).
5. `pnpm gen:api`, puis l'UI.

**Ajouter une table liée à une école** : migration Alembic avec `school_id` + politiques RLS (voir les migrations existantes, ex. `20261217_2000_..._rls_write_policies.py`), `alembic upgrade head`, test RLS direct (voir `tests/integration/test_rls.py`), `alembic check`, up/down/up.

**Ajouter un texte d'interface** : clé dans `locales/fr/common.json` (via Python, §11), tutoiement côté élève, vouvoiement côté personnel.

**Changer un seuil pédagogique** : `platform_settings` (écran super-admin « Paramètres »), jamais dans le code.

**Changer l'apparence d'une école** : admin d'école → Tableau de bord → « Apparence de l'école » (ou Établissement).

**Après chaque lot** : tests complets (§9) → `docs/DECISIONS.md` (DEC-085…), `PROGRESS.md` (journal avec les chiffres réels des tests), `REQUIREMENTS_MATRIX.md`, `KNOWN_ISSUES.md`, `API_SPEC.md`, `RBAC_MATRIX.md`, `DESIGN_SYSTEM.md` si concernés → commits ciblés → remettre Gemini et la démo → rapport au PO en français.

---

## 15. Carte des documents

| Document | Contenu |
|---|---|
| `CLAUDE.md` (racine) | Règles et commandes pour l'agent (à lire en premier) |
| `docs/source/CAHIER_DES_CHARGES_V1.txt` (+ PDF) | Le cahier des charges, 45 sections : la référence |
| `docs/DECISIONS.md` | DEC-001 à DEC-084 (validées PO, décisions CTO) |
| `docs/REQUIREMENTS_MATRIX.md` | Chaque exigence REQ-* avec statut, fichiers, tests |
| `docs/PROGRESS.md` | État par phase et journal daté avec résultats de tests |
| `docs/ROADMAP.md` | Phases 0 à 15 et jalons |
| `docs/KNOWN_ISSUES.md` | KI-001 à KI-031 |
| `docs/PRODUCT_SPEC.md`, `USER_FLOWS.md` | Spécification fonctionnelle et parcours |
| `docs/ARCHITECTURE.md`, `DATABASE_SCHEMA.md`, `API_SPEC.md`, `RBAC_MATRIX.md` | Technique |
| `docs/AI_ARCHITECTURE.md`, `SRS_ALGORITHM.md`, `OFFLINE_SYNC.md` | Moteurs |
| `docs/SECURITY.md`, `TEST_PLAN.md`, `DESIGN_SYSTEM.md` | Qualité (DESIGN_SYSTEM §13 = refonte DEC-083) |
| `docs/HANDOFF.md` | Ce document |

**Checklist de reprise** : lire `CLAUDE.md` → ce document → `docs/PROGRESS.md` → dernières entrées de `docs/DECISIONS.md` → `git status` / `git log` → lancer les suites de tests pour détecter une régression → demander au PO la prochaine priorité (ou reprendre §13).
