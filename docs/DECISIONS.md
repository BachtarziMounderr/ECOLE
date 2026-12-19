# Registre des décisions — Lingua AI

> Source de vérité n°1 : [`docs/source/CAHIER DES CHARGES V1.docx.pdf`](source/) (texte UTF-8 : `docs/source/CAHIER_DES_CHARGES_V1.txt`).
> Source de vérité n°2 : ce registre. Une décision « **Validée (PO)** » vient du Product Owner ; « **Proposée (CTO)** » est une décision d'expert prise par délégation du PO (« pour toute autre question floue, réfléchis logiquement et trouve une solution professionnelle ») — elle reste contestable lors de la revue de la Phase 0.
> Toute modification d'une décision validée passe par une nouvelle entrée datée (on ne réécrit pas l'historique).

Statuts : `Validée (PO)` · `Proposée (CTO)` · `À confirmer` · `Remplacée par DEC-xxx`

---

## 1. Produit et périmètre

### DEC-001 — Pays de lancement et public — Validée (PO) — 2026-12-17
Lancement en **Algérie**. Des **mineurs** sont potentiellement concernés.
**Conséquences** : conformité à la **loi algérienne n° 18-07** (protection des données à caractère personnel, autorité ANPDP) ; consentement du représentant légal pour les mineurs ; minimisation des données envoyées aux fournisseurs IA ; fuseau horaire par défaut `Africa/Algiers`. Voir DEC-040 à DEC-043.

### DEC-002 — Langues au lancement — Validée (PO) — 2026-12-17
**Anglais (`en`) et allemand (`de`)** uniquement au lancement, avec peu de contenu. L'architecture reste multi-langues (une langue = une ligne de référentiel activable par le Super-Admin, sans code).

### DEC-003 — Origine du contenu pédagogique — Validée (PO) — 2026-12-17
Chaque école alimente sa propre bibliothèque. **Les enseignants déposent leurs cours (PDF) et leurs exercices**, visibles par défaut **uniquement par leurs élèves** (conforme §11). **L'IA peut générer des QCM, flashcards et notions à mémoriser à partir des cours suivis**. Le PO fournira ultérieurement quelques PDF de test.

### DEC-004 — Maintien de la bibliothèque générique globale — Proposée (CTO) — 2026-12-17
Le CDC (§9, §35, §37, §41) exige une bibliothèque générique A1→C2 gérée par le Super-Admin. DEC-003 ne la supprime pas : **la fonctionnalité est conservée intégralement** (création, publication, mise à disposition des écoles, copie par l'école), mais elle démarre **quasi vide** (contenus de démonstration en/de A1–A2 + situations de communication §15 + banque du test de niveau). Le remplissage réel est une activité éditoriale, hors développement.
**À confirmer par le PO** lors de la revue Phase 0 (aucune fonctionnalité supprimée).

### DEC-005 — Code d'invitation = création de compte élève rattaché — Validée (PO) + Proposée (CTO) — 2026-12-17
PO : le code d'invitation sert à **créer un compte étudiant**, et doit permettre de **lier chaque étudiant à son professeur / son cours**.
CTO : un code est **toujours rattaché à une école et à une classe** (optionnellement à un groupe de cette classe). L'utilisation du code (à l'inscription, ou plus tard depuis un compte existant) crée l'appartenance à l'école + l'inscription à la classe → le lien au(x) professeur(s) est implicite via la classe. Paramètres §27 : expiration, nombre max d'utilisations, actif/inactif ; actions : créer, copier, désactiver, régénérer. Créés par l'administrateur, ou par un professeur ayant la permission `students.invite` pour ses propres classes.

### DEC-006 — Comptes et rattachements — Validée (PO) + Proposée (CTO) — 2026-12-17
PO : **un compte = un rôle** ; **un professeur appartient à une seule école** et enseigne plusieurs cours (classes) dans cette école ; **une personne (élève) peut suivre plusieurs cours**.
CTO :
- Rôles exclusifs : `super_admin`, `school_admin`, `teacher`, `student`.
- `school_admin` et `teacher` portent un `school_id` obligatoire et immuable.
- Un `student` a un compte **global** (son apprentissage, ses langues, son SRS et son Parcours 2 lui appartiennent) et des **appartenances** (`school_memberships`) à 0..n écoles, plus des **inscriptions** (`class_enrollments`) à 0..n classes. Un élève peut donc suivre l'anglais dans l'école A et l'allemand dans l'école B. Chaque école ne voit que les données produites dans **ses** classes (isolation, DEC-030).
- Un **apprenant autonome** est simplement un `student` sans appartenance active.
- Une même adresse e-mail = un seul compte. Un import CSV d'une adresse déjà existante **rattache** le compte existant (sans révéler à l'école l'existence d'autres rattachements).

### DEC-007 — Visibilité du Parcours 2 par le professeur — Validée (PO) — 2026-12-17
**Non.** Le professeur ne voit ni les conversations IA ni leur contenu.
CTO : par extension et prudence (mineurs), le suivi professeur repose **uniquement sur les données du Parcours 1** issues de ses classes (résultats, activité, erreurs fréquentes, notions difficiles/à revoir, révisions des notions issues de ses contenus). Aucune statistique dérivée des conversations n'est exposée au professeur.

### DEC-008 — Départ d'un élève — Validée (PO) — 2026-12-17
L'élève **garde son compte et perd l'accès aux cours** de l'école.
CTO : désactivation de l'appartenance et des inscriptions (`status = left`, date) ; l'élève conserve ses données personnelles (Parcours 2, SRS, historique, notions déjà mémorisées — y compris celles issues des cours, qui sont *ses* connaissances) mais perd l'accès aux leçons, exercices, documents et évaluations de l'école. L'école conserve les résultats historiques produits dans ses classes (nécessaires au suivi pédagogique), sous forme nominative tant que la politique de conservation de l'école le prévoit (DEC-042).

### DEC-009 — Parcours 1 pour un apprenant autonome — Proposée (CTO) — 2026-12-17
Interprétation de §26 « lorsque celui-ci est disponible pour leur situation » : le Parcours 1 est disponible pour un autonome **si la bibliothèque générique contient des cours publiés pour sa langue et son niveau**, ou dès qu'il rejoint une classe via un code d'invitation. Sinon, l'option est affichée comme « indisponible pour le moment » (jamais un bouton mort).

### DEC-010 — Classes, cours et groupes (A6) — Proposée (CTO) — 2026-12-17
- **Classe** (`class`) : unité d'enseignement d'une école = une langue + un niveau CECRL + 1..n professeurs + 0..n élèves (ce que l'école appelle souvent « le cours » d'un professeur).
- **Groupe** (`group`) : sous-ensemble d'élèves **d'une classe** (ex. groupe TD, groupe de soutien). Sert à cibler des contenus/codes d'invitation.
- **Cours** (`course`) : **contenu pédagogique** = suite ordonnée de leçons (CDC §9, §12). Un cours est affecté à des classes/groupes.
Libellés UI : « Classe », « Groupe », « Cours », « Leçon ».

### DEC-011 — Niveaux (A8) — Proposée (CTO) — 2026-12-17
Les 6 niveaux CECRL (A1…C2) sont **fixes** au MVP (les sous-niveaux sont une fonctionnalité future §42). « Gérer les niveaux » = pour le Super-Admin : libellés/descriptions et activation par langue ; pour l'école : niveaux proposés dans l'école, niveau des classes et niveau de départ des élèves.

### DEC-012 — Niveau personnel vs niveau de classe (A5) — Proposée (CTO) — 2026-12-17
Chaque élève a un **niveau personnel par langue** (`learner_languages.level`) qui pilote l'IA, le test et les recommandations. Il est initialisé par : le niveau de la classe (élève d'école, §24), le test de niveau, ou l'option débutant complet A1 (§20). Le niveau de la **classe** reste géré par l'école. Les propositions d'ajustement (§21) modifient uniquement le niveau personnel, **après confirmation de l'élève** ; le professeur en voit l'historique (P1 uniquement, DEC-007). « Renforcer le niveau inférieur ? » = activer un renforcement ciblé du niveau inférieur ; le niveau n'est abaissé que si l'élève le choisit explicitement.

### DEC-013 — Compétences suivies (A10) — Proposée (CTO) — 2026-12-17
Compétences : `vocabulary`, `grammar`, `reading` (compréhension écrite), `listening` (compréhension orale via TTS), `writing` (expression écrite). Chaque exercice/question est étiqueté avec une compétence principale.

## 2. Pédagogie

### DEC-020 — Seuil de validation 70 % (A3) — Proposée (CTO)
Le déblocage séquentiel des leçons d'un cours est **activé par défaut**. Score de leçon = score de l'évaluation de la leçon (0–100 %). `score ≥ 70 %` → leçon validée, suivante débloquée. `< 70 %` → statut `needs_reinforcement` : les notions échouées sont identifiées et des exercices de renforcement (existants ou générés) sont proposés ; l'élève peut repasser l'évaluation. Le seuil est un **paramètre global** (Super-Admin) ; un cours peut désactiver le verrouillage séquentiel (option de l'auteur) mais pas le seuil de validation.

### DEC-021 — Adaptation dynamique du niveau (A4) — Proposée (CTO)
Fenêtres configurables : 5 dernières leçons évaluées (P1), 3 dernières conversations notées (P2). Règle : proposition « niveau supérieur » si la fenêtre est **complète** et la **moyenne > 90 %** et **aucune activité < 70 %** ; proposition « renforcer le niveau inférieur » si fenêtre complète et **moyenne < 50 %**. Évaluée séparément par parcours ; une proposition refusée n'est pas reproposée avant que la fenêtre soit entièrement renouvelée. Tous les seuils sont dans `platform_settings`.

### DEC-022 — Score d'une conversation — Proposée (CTO)
Score = énoncés sans erreur `grammar`/`lexical`/`syntax` ÷ énoncés évalués de l'utilisateur (les formulations `less_natural` ne pénalisent pas). Calculé **par le backend** à partir de la classification structurée produite par l'IA. Une conversation compte dans la fenêtre si elle a au moins 4 énoncés utilisateur.

### DEC-023 — Moteur SRS — Proposée (CTO)
SM-2 adapté, module Python pur, déterministe (horloge injectée). Détails : `docs/SRS_ALGORITHM.md`. Note 0–5 dérivée (succès/échec, temps de réponse → hésitation, indice utilisé, auto-évaluation des flashcards Again/Hard/Good/Easy). Ajouts : pénalité de fréquence d'erreurs, difficulté initiale de la notion, plafond d'intervalle, fuzz déterministe (seedé).

### DEC-024 — Notions mémorisables sans doublon — Proposée (CTO)
`notions` (catalogue par langue, clé normalisée unique par portée) + `learner_notions` (état SRS par élève × notion) + `notion_sources` (provenance : leçon, exercice, conversation, correction). Une même notion rencontrée en P1 et P2 = **un seul** état SRS, plusieurs provenances.

### DEC-025 — Types d'exercices — Proposée (CTO)
`mcq` (choix unique/multiple), `fill_blank`, `matching`, `ordering`, `short_answer` (réponses acceptées), `free_text` (correction IA), `listening_mcq` (TTS + QCM), `flashcard`. Correction déterministe pour tous sauf `free_text`.

### DEC-026 — Génération IA de contenu à partir des cours — Proposée (CTO)
À partir du texte d'une leçon (saisi ou extrait d'un PDF), l'IA propose des **brouillons** : QCM/exercices, flashcards, notions à mémoriser. Règle de confiance :
- Les exercices d'**évaluation** (qui comptent pour le seuil de 70 %) et les notions rattachées à un cours doivent être **relus et publiés par l'enseignant** (statut `draft` → `published`).
- L'élève peut demander un **entraînement IA à la volée** (« m'entraîner sur cette leçon ») : exercices générés, validés par schéma, marqués « générés par IA », **non comptés** dans la validation de leçon ni dans le suivi professeur ; ils alimentent le SRS de l'élève.

### DEC-027 — Test de niveau — Proposée (CTO)
Test adaptatif par paliers : départ A2, blocs de 5 items par niveau (vocabulaire, grammaire, compréhension, phrases, situations, écoute via TTS) ; ≥ 70 % → palier supérieur, < 50 % → palier inférieur, arrêt quand le niveau est encadré ; maximum 30 items (~10 min). Option « Je suis débutant complet (A1) » sur l'écran d'accueil du test (§20). Banque initiale réduite en/de A1–C1, marquée « à valider par un pédagogue ».

### DEC-028 — Pont P1 → P2 — Proposée (CTO)
Récupération en base (pas de RAG vectoriel au MVP) des notions P1 étudiées dans les 14 derniers jours (configurable), priorisées par fragilité × récence (max 5). Elles servent à recommander une situation et sont injectées comme « notions cibles » dans le prompt. L'IA rapporte (sortie structurée) l'usage correct/incorrect de chaque notion cible ; le backend convertit cet usage en événements de révision SRS.

## 3. Architecture et technique

### DEC-030 — Multi-tenant — Proposée (CTO)
Base PostgreSQL unique, `school_id` sur toutes les données d'école ; filtrage obligatoire via une couche d'accès centrale + **Row-Level Security PostgreSQL** en défense en profondeur (variables de session `app.user_id`, `app.role`, `app.school_ids` fixées par transaction ; rôle applicatif sans `BYPASSRLS`). Tests automatisés de non-accès inter-écoles (IDOR) obligatoires.

### DEC-031 — Stack — Proposée (CTO)
- **Backend** : Python 3.12+, FastAPI, SQLAlchemy 2 (async, asyncpg), Alembic, Pydantic v2, arq (jobs Redis), Argon2id (argon2-cffi), uv, Ruff, mypy strict, Pytest.
- **Frontend** : **React + TypeScript + Vite (SPA PWA)**, TanStack Router + TanStack Query, Tailwind CSS, shadcn/ui (Radix), react-hook-form + Zod, vite-plugin-pwa (Workbox), Dexie (IndexedDB), i18next, Recharts ; Vitest, Testing Library, Playwright, axe-core ; pnpm, ESLint.
- **Infra** : PostgreSQL 17, Redis 7, stockage objet S3-compatible (SeaweedFS en local, DEC-057), Mailpit (e-mails en dev), Caddy (reverse proxy, même origine `/` + `/api`), Docker Compose, GitHub Actions.
- **Écart assumé vs stack indicative** : **Vite SPA au lieu de Next.js**. Raison : application 100 % authentifiée et *offline-first* — aucun besoin de SSR/SEO ; une SPA statique simplifie fortement le service worker, le hors-ligne, l'auth par cookies même origine et l'hébergement (fichiers statiques). Next.js n'apporterait que de la complexité (serveur Node, hydratation, double couche d'auth). Réversible : la page vitrine éventuelle peut être faite à part.
- Versions : dernières versions stables vérifiées dans la documentation officielle à l'initialisation (Phase 1) et figées par lockfiles.

### DEC-032 — Monorepo — Proposée (CTO)
`apps/api`, `apps/web`, `packages/api-client` (client TypeScript **généré** depuis l'OpenAPI FastAPI), `infra/`, `docs/`. Monolithe modulaire côté backend (un module par domaine), pas de microservices.

### DEC-033 — Authentification — Proposée (CTO)
JWT d'accès 15 min + refresh token opaque rotatif (stocké haché, détection de réutilisation → révocation de la famille), tous deux en **cookies httpOnly Secure SameSite=Strict** même origine ; jeton CSRF double-submit pour les requêtes mutantes. Argon2id. Vérification e-mail pour l'inscription autonome. Réinitialisation par lien à usage unique (30 min). **TOTP obligatoire pour `super_admin`**, optionnel pour `school_admin`. Verrouillage progressif et limitation de débit (Redis).

### DEC-034 — Première connexion par mot de passe temporaire (§24) — Proposée (CTO)
Le fonctionnement du CDC est **conservé** (e-mail de bienvenue avec identifiant + mot de passe temporaire) mais durci : mot de passe aléatoire 12+ caractères, haché, **expiration 7 jours**, changement **obligatoire** à la première connexion (aucune autre API accessible avant), invalidé après usage, réémission par l'admin. Alternative recommandée documentée (lien d'activation) dans `docs/SECURITY.md`, non implémentée sans validation du PO. L'inscription par code d'invitation (DEC-005) n'utilise pas de mot de passe temporaire.

### DEC-035 — RBAC + permissions fines — Proposée (CTO)
Refus par défaut. Contrôle systématique : rôle → permission → tenant → affectation/propriété. Permissions déléguables aux professeurs par l'admin d'école : `students.create`, `students.import_csv`, `students.invite`, `content.publish_school`. Matrice : `docs/RBAC_MATRIX.md`.

### DEC-036 — Couche IA — Proposée (CTO)
Interface `LLMProvider` + adaptateurs (OpenAI, Anthropic, Google, Mistral possibles) + `MockProvider` déterministe pour dev/tests. Prompts versionnés en fichiers, sorties JSON validées par Pydantic, timeout, 1–2 retries, bascule vers un fournisseur de secours, quotas par utilisateur/jour et plafonds par école/mois, journal d'usage (tokens, coût estimé). **Le choix du fournisseur réel et des modèles est reporté à la Phase 10** (décision financière du PO) ; tout le développement se fait avec `MockProvider`.

### DEC-037 — Mémoire de conversation — Proposée (CTO)
Fenêtre glissante des N derniers tours + résumé roulant généré lorsque la conversation dépasse le seuil ; contexte apprenant compact (langue, niveau, notions cibles, erreurs récurrentes) ; jamais d'e-mail ni de nom de famille.

### DEC-038 — TTS — Proposée (CTO)
Interface `TTSProvider` : fournisseur cloud (choisi en Phase 10) avec **cache** des fichiers audio (clé = hash texte+voix+langue) dans le stockage objet, et **repli** sur la synthèse du navigateur (Web Speech API) si indisponible.

### DEC-039 — Hors-ligne, synchronisation et notifications — Proposée (CTO)
- PWA installable. Données téléchargeables : flashcards dues + 7 jours, vocabulaire, exercices à correction déterministe des leçons en cours.
- Les résultats hors-ligne sont des **événements append-only** à identifiant client (UUID v7) ; le serveur les **rejoue** dans l'ordre chronologique → pas de conflit, multi-appareils natif, idempotence.
- Notifications : **Web Push (VAPID)** planifié côté serveur selon l'heure préférée de l'utilisateur + centre de notifications in-app. Interprétation de §33 « push locales » : notifications système de l'appareil, fonctionnant application fermée (Android/desktop ; iOS ≥ 16.4 si la PWA est installée). Une enveloppe **Capacitor** (notifications locales natives) est l'évolution prévue si nécessaire.

## 4. Sécurité, données personnelles, conformité

### DEC-040 — Mineurs — Proposée (CTO)
Comptes créés par l'école : l'école est responsable du recueil du consentement parental (attestation lors de la création/import, horodatée). Inscription autonome : date de naissance demandée ; si mineur (< 19 ans, majorité civile algérienne — **à confirmer par un juriste**), case de consentement du représentant légal obligatoire + e-mail du représentant (optionnel au MVP). Aucune fonctionnalité sociale (§3.2).

### DEC-041 — Données envoyées aux fournisseurs IA/TTS — Proposée (CTO)
Uniquement : texte de l'activité, langue, niveau, notions cibles, identifiant pseudonyme. Jamais : e-mail, nom, école, âge précis. Choix d'un fournisseur avec engagement de non-entraînement et rétention minimale.

### DEC-042 — Conservation — Proposée (CTO)
Messages bruts de conversation : 12 mois puis suppression automatique (erreurs/notions extraites conservées). L'élève peut supprimer ses conversations et demander la suppression de son compte. Journaux d'audit : 12 mois. Fichiers des cours : tant que le cours existe.

### DEC-043 — Transferts hors d'Algérie — À confirmer (PO + juriste)
La loi 18-07 encadre les transferts de données personnelles à l'étranger (hébergement, fournisseurs IA/TTS/e-mail). L'application est **portable** (Docker) et peut être hébergée en Algérie ou à l'étranger. Décision d'hébergement de production et de fournisseurs = Phase 15, après avis juridique. **Ne bloque pas le développement.**

## 5. Interface

### DEC-050 — Langue de l'interface — Proposée (CTO)
Français au lancement ; i18n prête (i18next, clés) ; CSS en **propriétés logiques** pour permettre l'arabe RTL sans refonte (traduction arabe recommandée juste après le MVP).

### DEC-051 — Nom et identité — Proposée (CTO)
Nom de travail « Lingua AI » (à confirmer). Pas de charte existante : création d'une identité propre (voir `docs/DESIGN_SYSTEM.md`). Thèmes clair et sombre. Responsive mobile-first pour l'élève ; desktop-first (responsive) pour professeur/admin/super-admin. WCAG 2.2 AA.

### DEC-053 — Suppression de compte — Proposée (CTO)
Sur demande de l'utilisateur (ou de l'admin pour un compte créé par l'école et jamais activé) : anonymisation immédiate de l'identité, purge des conversations/P2 et des abonnements push ; résultats P1 conservés sous identifiant anonymisé. Journalisé.

### DEC-054 — École suspendue — Proposée (CTO)
Super-Admin suspend une école : son personnel (admin, professeurs) ne peut plus se connecter (message explicite) ; ses élèves conservent leur espace personnel (P2, SRS, autres écoles) mais perdent l'accès aux cours de cette école. Réactivation réversible. Archivage = suspension définitive.

### DEC-055 — Limites opérationnelles par défaut — Proposée (CTO)
Codes d'invitation : expiration ≤ 90 jours, 1–500 utilisations. CSV : ≤ 2 Mo, ≤ 2 000 lignes, UTF-8 (BOM toléré), séparateur `,` ou `;`. Mot de passe : ≥ 10 caractères + vérification contre une liste de mots de passe compromis courants. Lien de vérification e-mail : 24 h. Un rappel de révision par jour maximum. PDF : ≤ 20 Mo, ≤ 100 pages. Un cours n'est modifiable que par son auteur (et par l'admin d'école pour les cours de portée `school`) — pas de co-auteurs au MVP.

### DEC-056 — Évaluations en ligne uniquement — Proposée (CTO)
Hors-ligne (§34 « certains exercices ») = flashcards, vocabulaire, révisions et **exercices d'entraînement** à correction déterministe. Les **évaluations de leçon** (seuil 70 %) exigent une connexion : leurs clés de réponse ne quittent jamais le serveur (sinon lisibles sur l'appareil). Toute réponse hors-ligne est **recorrigée par le serveur** à la synchronisation.

### DEC-057 — Ajustements d'outillage Phase 1 — Proposée (CTO) — 2026-12-17
- **SeaweedFS** (Apache 2.0) remplace MinIO comme stockage S3 local : les images communautaires MinIO ne sont plus publiées (échec de `docker pull`). Le code n'utilise que l'API S3 → tout service S3 compatible en production.
- **TypeScript 6.0** (et non 7.0) : typescript-eslint 8.x exige TS < 6.1.
- **redis-py 5.x** : arq 0.28 l'exige (< 6).
- **Ports hôte** : web 8088 et Postgres 55432, car 8080 (Apache) et 5432 (PostgreSQL) sont occupés sur le poste du PO. Configurables (`WEB_HOST_PORT`, `POSTGRES_HOST_PORT`).
- PostgreSQL 17 et Redis 7.

### DEC-052 — Exigence de l'élève sans e-mail — À confirmer
Le CDC impose la vérification des e-mails à l'import (§25). Au MVP l'e-mail est **obligatoire** pour tout compte. Si des écoles ont des élèves sans e-mail, une évolution (identifiant + mot de passe remis par l'école) sera à valider.

### DEC-058 — Durcissement suite à la revue de sécurité indépendante — Décision CTO — 2026-12-17
Revue indépendante (sous-agent, lecture seule) du code d'authentification et des politiques RLS. Corrigé et couvert par des tests de non-régression (`tests/integration/test_auth_hardening.py`, `test_rls.py`) :
- **Verrouillage de compte** : pendant un verrou, toute tentative reçoit le 401 générique, mot de passe juste ou faux (ni oracle de mot de passe, ni énumération) ; le message invite à « Mot de passe oublié », qui débloque le compte. Chaque nouveau lot de 5 échecs verrouille à nouveau, durée doublée mais **plafonnée à 1 h** (15 min, 30 min, 1 h) — un verrou est aussi un levier de déni de service ; le compteur ne repart à zéro qu'après une connexion réussie ou une réinitialisation, et un seul échec après expiration ne reverrouille pas.
- **Sessions** : chaque requête vérifie que la famille de session est encore active → déconnexion, changement de mot de passe, première connexion et détection de réutilisation coupent immédiatement les jetons d'accès (pas après 15 min). La première connexion révoque toutes les autres sessions (ouvertes avec le mot de passe temporaire).
- **RLS** : politiques lecture/écriture séparées. Un élève lit ses adhésions/inscriptions mais ne peut pas les écrire (l'adhésion passe par le service de code d'invitation). Le personnel n'écrit que les utilisateurs professeur/élève de son école, ou les élèves liés par une adhésion **active**. Trigger `users_guard` : rôle et école modifiables par la plateforme seulement ; e-mail, mot de passe et secret MFA d'un autre utilisateur immuables.
- **Limites de débit** : par IP relevées (connexion 100/15 min, inscription 30/h) pour les NAT d'écoles et d'opérateurs mobiles, la limite par compte reste à 10/15 min. **Arbitrage assumé** : pas de plafond d'échecs par IP, qui bloquerait toute une classe derrière le NAT de l'école ; la pulvérisation de mots de passe reste bornée par la limite IP globale, la limite par compte, le verrou et le refus des mots de passe courants. CAPTCHA / délai progressif envisagés en Phase 15 (KI-013). Fenêtre Redis atomique (`SET NX EX` + `INCR`). Changement de mot de passe limité à 5/15 min par utilisateur.
- **Proxy** : uvicorn ne fait confiance à `X-Forwarded-For` que depuis le réseau Docker (`FORWARDED_ALLOW_IPS`, défaut `172.16.0.0/12`), plus `*`.
- **MFA** : relecture de la ligne utilisateur sous verrou (`populate_existing`) ; rotation du jeton de rafraîchissement sous `SELECT … FOR UPDATE` ; temps Argon2 égalisé à l'inscription.
Points restants : voir KI-010 à KI-012.

### DEC-059 — Transaction validée avant l'envoi de la réponse — Décision CTO — 2026-12-17
FastAPI 0.168 termine par défaut les dépendances `yield` **après** l'envoi de la réponse (`scope="request"`). Notre session SQL validait donc la transaction après avoir répondu : un client pouvait recevoir `200` pour une écriture finalement annulée, et une requête suivante pouvait précéder la validation (observé en E2E : `/me` juste après la connexion → 401). La session est désormais déclarée avec `scope="function"` : validation ou annulation **avant** la réponse ; un échec de validation renvoie `500`. Test de non-régression : `tests/integration/test_transactions.py` (il échoue avec l'ancien réglage).

### DEC-060 — Super-Admin : périmètre livré en Phase 4 — Décision CTO — 2026-12-17
Livré : écoles (création avec langues, fiche, modification, suspension/réactivation/archivage avec fermeture des sessions du personnel), administrateurs d'école (création + e-mail de bienvenue avec mot de passe temporaire, suspension/réactivation, réémission tant que le compte n'est pas activé), langues (activation, ajout — inactive par défaut), libellés des niveaux CECRL, paramètres pédagogiques (bornes + cohérence baisse < validation ≤ montée, journalisés avec ancienne/nouvelle valeur), tableau de bord agrégé, journal d'audit filtrable. Reporté, entrées marquées « Bientôt » : **bibliothèque générique** (Phase 6A, avec le modèle de contenu) et **IA et coûts** (Phase 10). Un second super-admin de démo `ops` a la double authentification déjà enrôlée sur un secret public de développement (refusé en production comme toutes les données de démo) pour les tests E2E.

### DEC-061 — Espace école (Phase 5) : choix de réalisation et revue de sécurité — Décision CTO — 2026-12-18
**Codes d'invitation.** 12 caractères `XXXX-XXXX-XXXX` tirés d'un alphabet sans caractères ambigus (ni 0/O, ni 1/I/L), saisie insensible à la casse, aux espaces et aux tirets. Validité par défaut 30 jours, **90 jours au plus** (DEC-055), 1 à 500 utilisations. Consommation atomique (`UPDATE … WHERE use_count < max_uses`). Code invalide, expiré, épuisé ou désactivé : même réponse 410. Historique des utilisations consultable (élèves encore dans l'école).
**Inscription par code avec un e-mail déjà connu.** Réponse identique à une création, pas de second compte, code non consommé ; le titulaire reçoit un e-mail l'invitant à se connecter puis à saisir le code depuis son espace (« Rejoindre une classe »). Aucune énumération des comptes.
**Import CSV.** La classe est désignée par son **nom** (insensible à la casse et aux espaces), dans les classes de l'école ou du professeur. Prévisualisation sans rien créer, rapport téléchargeable (cellules `= + - @` neutralisées), confirmation puis traitement par le worker, un point de sauvegarde par ligne. **Attestation de consentement parental obligatoire à la confirmation** (DEC-040 / REQ-CSV-014) : impossible de connaître l'âge ligne par ligne, l'école atteste pour tout le fichier ; horodatage et auteur stockés sur chaque appartenance créée. Les droits de la personne qui confirme sont revérifiés à la confirmation **et** au traitement (professeur désaffecté ou permission retirée entre-temps → rien n'est créé).
**Prise de contrôle de compte (revue de sécurité, gravité élevée).** Une école ne peut modifier l'identité/l'e-mail d'un compte en attente, ni lui renvoyer un mot de passe temporaire, que si **elle l'a créé** et qu'il n'appartient à aucune autre école. Sinon 403 : l'élève utilise « Mot de passe oublié ».
**Confidentialité entre écoles (DEC-006).** La fiche élève vue par une école ne montre plus la dernière connexion globale ; la « dernière activité » est limitée aux langues des classes actives de cette école. En Phase 6B elle sera calculée sur les seuls événements du Parcours 1 de l'école.
**Niveaux de l'élève.** RLS `learner_languages` séparée : le personnel lit et peut ajouter une langue manquante à l'inscription, jamais modifier ni supprimer un niveau ; seul l'élève (et la plateforme) écrit.
**Réadmission.** Seul l'admin d'école réintègre un élève suspendu ou parti ; un professeur reçoit 409. Un élève parti peut revenir de lui-même avec un code ; un élève suspendu, jamais.
**Énumération résiduelle assumée.** REQ-CSV-012 exige que la prévisualisation annonce « compte existant rattaché » : un membre du personnel peut donc savoir qu'un e-mail a un compte. Bornage : budget commun de **4 000 vérifications d'e-mail par heure et par membre du personnel**, décompté **par ligne CSV** et par création manuelle (une ligne = une vérification), plus 20 envois CSV et 300 créations par heure ; actions journalisées.
**Divers.** Permissions déléguées lues en base à chaque connexion (jamais depuis le jeton). Horodatage des journaux d'audit fixé côté application (le professeur n'a pas le droit de relire la table). Limite de corps de requête dans Caddy (3 Mo pour l'import CSV, 25 Mo ailleurs). `elevated()` ne masque plus l'erreur d'origine après une erreur SQL.

### DEC-062 — Refonte visuelle des espaces élève et professeur — Décision CTO sur demande PO — 2026-12-18
Demande PO : des pages élève/professeur plus modernes et professionnelles, proches de tableaux de bord d'école, avec des photos. Réalisé sans changer l'identité « Encre & Safran » ni aucune fonctionnalité : rail de navigation encre (tous les espaces), bandeau d'accueil photographique avec chiffres réels, couvertures de classe par langue, colonne d'actions selon les permissions, fonctionnalités à venir explicitement « Bientôt ». Photos **auto-hébergées** (pas d'appel à un service tiers depuis le navigateur des élèves, CSP inchangée), sous licence libre vérifiée, **créditées** à l'écran (DESIGN_SYSTEM §12). Nouveau : lien « Voir les élèves de <classe> » qui ouvre la liste filtrée (`/teach/students?class=`).


### DEC-063 — Contenus (Phase 6A.1) : visibilité, édition, publication — Décision CTO — 2026-12-18
**Visibilité (côté auteurs).** Super-Admin : bibliothèque globale seulement (jamais les contenus d'une école). Admin d'école : tous les cours `school` et `class` de son école + les cours globaux **publiés** mis à disposition de l'école. Professeur : ses cours `class`, les cours `school` publiés (ou dont il est l'auteur), les cours globaux publiés mis à disposition. Hors périmètre = 404 ; visible mais non modifiable = 403.
**Édition.** Global → Super-Admin. École → l'admin, ou son auteur tant qu'il détient `content.publish_school`. Classe → son auteur, ou l'admin (modération, REQ-ADM-005). Changer la portée classe ↔ école exige `content.publish_school` ; repasser en `class` est refusé (409) tant que le cours est affecté à des classes d'autres enseignants.
**Affectation.** L'admin affecte à toute classe active de l'école, le professeur à ses seules classes ; un cours `class` ne va qu'aux classes de son auteur, même par l'admin (REQ-CNT-008). La langue du cours doit être celle de la classe (409 `language_mismatch`).
**Publication.** Un cours est publiable si chaque leçon non archivée a ≥ 1 bloc de contenu et ≥ 1 exercice d'évaluation **publié** ; un exercice d'évaluation publié est rattaché à ≥ 1 notion (REQ-CNT-018). Publier le cours publie ses leçons en brouillon. Les exercices créés sont toujours `draft` (DEC-026).
**Suppression.** Un brouillon jamais montré est supprimé ; un élément publié est **archivé** (statut `archived` ajouté à `review_status`) pour conserver les résultats qui y renvoient (REQ-CNT-016). `DELETE` d'un cours = archivage ; un cours archivé n'est plus modifiable.
**« Dupliquer pour mon école ».** Copie profonde d'un cours global mis à disposition (leçons en brouillon, blocs, exercices avec leur statut, liens vers les notions globales), `source_course_id` renseigné ; portée `school` pour l'admin ou un professeur autorisé, sinon `class`. L'original n'est jamais modifié.
**Texte.** Les contenus sont stockés et rendus comme du **texte** (markdown léger rendu par notre composant, jamais du HTML) ; tout balisage est retiré à l'entrée (`plain_text`). Les blocs « document PDF » sont refusés (422 `documents_unavailable`) jusqu'à la livraison du dépôt de PDF (6A.2).
**Notions.** Dédoublonnage sur une clé normalisée (casse, espaces, ponctuation finale) par langue et par école ; la création d'un doublon renvoie l'existante (200). Les notions globales ne sont lisibles que par un utilisateur connecté (jamais en session anonyme).
**Correcteur.** Les 8 types sont validés par des schémas stricts côté serveur (`app/domain/exercises.py`) ; correction déterministe pour tous sauf `free_text` (évalué par l'IA en Phase 7), tolérante à la casse, aux espaces et aux apostrophes typographiques.

### DEC-064 — Documents PDF (Phase 6A.2) : bibliothèques et règles d'accès — Décision CTO — 2026-12-18
**Dépendances ajoutées** (open source, gratuites, exécutées localement, aucune donnée transmise à un tiers) : **pypdf** (licence BSD, Python pur) pour compter les pages et extraire le texte ; **boto3** (Apache 2.0) pour le stockage objet S3 (SeaweedFS en local, tout service compatible S3 en production). Écartée : PyMuPDF (licence AGPL). Le PO peut s'y opposer ; le remplacement resterait local au module `app/integrations`.
**Contrôles au dépôt.** Type reconnu par la **signature** `%PDF-` (jamais par l'extension ni le Content-Type annoncé) → 415 `not_a_pdf` ; PDF illisible ou protégé par mot de passe → 422 ; > 20 Mo → 413 ; > 100 pages → 422 `too_many_pages` ; analyse hors boucle d'événements avec délai maximal ; 30 dépôts par heure et par auteur ; nom de fichier nettoyé (pas de chemin, pas de caractère de contrôle).
**Stockage privé.** Objets jamais publics (accès non signé refusé, vérifié) ; le navigateur ne reçoit qu'une URL présignée de **5 minutes** (REQ-CNT-021). Suppression de l'objet après validation de la transaction ; un document utilisé dans une leçon ne peut pas être supprimé (409).
**Isolation de l'analyse** (revue de sécurité automatique) : comptage des pages et extraction s'exécutent dans un **processus enfant tué à l'expiration du délai** (20 s au dépôt, 120 s en tâche de fond), avec limites mémoire (1 Gio) et CPU sous Linux, et des plafonds de décompression pypdf abaissés à 50 Mo : un PDF hostile ne peut plus occuper un fil de l'API ni du worker.
**Extraction.** Tâche de fond (arq) ; moins de 40 caractères de texte → `no_text` (« document scanné », message explicite, génération IA impossible) ; texte plafonné à 400 000 caractères ; échec → `failed`.
**Accès.** Un document est visible de son auteur, de l'admin de son école, et de quiconque peut lire un cours dont une leçon l'affiche. Un collègue ne voit donc pas le PDF privé d'un autre professeur ; une école ne voit un document de la bibliothèque qu'à travers un cours mis à disposition ou sa copie « Dupliquer pour mon école ». Un bloc « document » ne peut afficher qu'un document de l'espace du cours (école, ou bibliothèque pour un cours global). Accès élève : Phase 6B.

### DEC-065 — Génération de brouillons par IA (Phase 6A.3) — Décision CTO — 2026-12-18
**Périmètre livré avec le fournisseur simulé** (aucun appel payant, DEC-036) : interface `LLMProvider`, `MockProvider` déterministe, passerelle (délai, 2 nouvelles tentatives avec attente croissante, validation par schéma, **une** tentative de réparation, enregistrement de chaque appel dans `ai_usage`), prompt versionné `content_generation/v1`, table `ai_generation_jobs`. Reportés en Phase 10 avec le vrai fournisseur : fournisseur de secours, disjoncteur, table de prix et budgets mensuels, suite d'évaluation de qualité.
**Ce que décide le backend, jamais l'IA.** Chaque exercice proposé est revalidé par le schéma de son type, doit être **ancré** dans le texte source (≥ 80 % de l'extrait retrouvé d'un seul tenant, sinon rejeté `not_anchored`), doit être d'un type demandé, sans doublon ; tout est créé en `draft` / `ai_generated` et n'apparaît jamais à un élève avant publication par l'auteur (DEC-026). Les notions proposées sont dédoublonnées avec les notions existantes de l'école (ou globales pour un cours de bibliothèque). Résumé du job : identifiants créés, éléments rejetés avec leur motif, avertissements.
**Sources.** Texte de la leçon (objectif, textes, exemples, vocabulaire ; ≥ 80 caractères sinon 409 `source_too_short`) ou PDF extrait (409 `no_text` / `extraction_pending` / `extraction_failed`). Source plafonnée à 30 000 caractères ; ses balises `<lesson_source>`/`<task>` sont neutralisées (injection).
**Données transmises** : le texte du cours, la langue, le niveau et un identifiant pseudonyme (HMAC) ; jamais e-mail, nom, école ni identifiant interne (testé).
**Garde-fous.** Interrupteur `ai_enabled` et quota `ai_generation_jobs_per_school_per_day` (50) dans `platform_settings` (écran Super-Admin en Phase 10) ; 20 demandes par heure et par auteur ; clé `Idempotency-Key` ; un job ne s'exécute qu'une fois. Un job est visible de son demandeur et de l'admin de l'école.

### DEC-066 — Interface auteur des contenus (Phase 6A.4) — Décision CTO — 2026-12-18
**Navigation.** Les pages d'édition sont communes aux trois rôles auteurs (`/content/...`), affichées dans la navigation de chaque espace (professeur, école, Super-Admin). L'entrée « Exercices » prévue dans la navigation du professeur est **fusionnée** dans « Cours » : un exercice appartient toujours à une leçon (DEC-063), il se crée, se relit et se publie depuis la leçon. Aucune fonction retirée ; entrée « Documents PDF » ajoutée. « Suivi des élèves » reste marqué « Bientôt » (Phase 7).
**Relecture avant publication.** Chaque exercice est présenté comme l'élève le lira, avec la réponse attendue, l'explication et, pour un brouillon IA, l'extrait source ; publication à l'unité, de la sélection ou de tous les brouillons. Le serveur reste seul juge (`not_publishable`, notion exigée pour une évaluation).
**Formats de saisie.** Texte de leçon en markdown réduit rendu en éléments React (jamais en HTML) ; vocabulaire « mot | traduction | exemple » une ligne par entrée ; réponses alternatives séparées par « | ». Bloc audio lu par la synthèse vocale du navigateur dans la langue du cours (bouton désactivé et annoncé si le navigateur ne la propose pas).
**Brouillons IA.** Demande avec clé d'idempotence (un double clic ne crée pas deux jobs), suivi par interrogation toutes les 2 s tant qu'un job est en cours, rechargement de la leçon à la fin, résumé créés / écartés et message clair par code d'erreur.

### DEC-067 — Ce que l'élève voit des contenus (Phase 6A.5) — Décision CTO — 2026-12-18
**Règle.** Un cours est visible d'un élève s'il est **publié** et **attribué** à une classe (ou à un groupe de cette classe) où l'élève est **inscrit et actif**, dans une école où son **adhésion est active**, la classe n'étant pas archivée. Ses leçons publiées, leurs blocs, leurs exercices publiés et les PDF montrés dans un bloc suivent. Tout le reste répond 404, quel que soit l'identifiant essayé (DEC-008 : quitter la classe ou l'école retire l'accès immédiatement).
**Double barrière.** Politiques RLS `learner_read` chaînées (attributions → cours → leçons → blocs, exercices, documents), sans fonction `SECURITY DEFINER` ; et la même règle réécrite explicitement dans chaque requête du service `/learning`. Un test prouve que la RLS seule suffit.
**Pas de corrigé côté client.** L'élève reçoit l'énoncé (`prompt`) sans `answer_key` ni explication ; la correction sera faite par le serveur (Phase 8). Un PDF ne s'ouvre que par une leçon ouverte qui le montre (URL signée de 5 min).
**Déverrouillage.** Règle pure `unlocked_lessons` : déverrouillage séquentiel par défaut, première leçon ouverte, la suivante après réussite de la précédente. Les réussites arrivent avec les évaluations (Phase 8) ; d'ici là, seule la première leçon d'un cours séquentiel est ouverte. Une leçon fermée répond 423 `lesson_locked` (l'élève sait qu'elle existe, elle figure dans le parcours).
**Exercices.** Visibles dans la leçon avec le bouton « Commencer les exercices » désactivé et annoncé « Disponible dans une prochaine version » jusqu'à la Phase 8.
**Reste à faire.** Cours de la bibliothèque pour les apprenants autonomes selon leur langue et leur niveau (DEC-009) : Phase 7, avec le test de niveau.

### DEC-068 — Réponses du PO du 2026-12-19 et fournisseur IA Gemini — Validée (PO) + décision CTO — 2026-12-19
**KI-018 (PO) : non.** Une école peut rattacher un compte élève existant **sans l'accord préalable de l'élève** ; le flux de DEC-006 est conservé tel quel. KI-018 est clos.
**Dépendances (PO) :** aucune opposition à pypdf et boto3 (DEC-064).
**Fournisseur IA (PO) :** Google **Gemini** est utilisé pour les premiers tests, avec une clé gratuite (`GEMINI_API_KEY`) que le PO place lui-même dans `.env`. Cette réponse tranche le choix reporté par DEC-036.
**Mise en œuvre (CTO).** Adaptateur `app/integrations/llm/gemini.py` : appel REST `generateContent` (httpx, aucun SDK ajouté), clé dans l'en-tête `x-goog-api-key` (jamais dans l'URL), sortie JSON contrainte par le schéma Pydantic (`responseJsonSchema`, avec repli « schéma dans les instructions » si un modèle le refuse), erreurs normalisées (429 → quota, 5xx → indisponible, 4xx → configuration, blocage de sécurité → refus). Modèle principal `GEMINI_MODEL` (par défaut `gemini-3.6-flash`) et modèle de secours `GEMINI_FALLBACK_MODEL` (`gemini-3.5-flash-lite`) essayé quand le principal est indisponible, saturé ou inconnu. `LLM_PROVIDER=auto` : Gemini dès que la clé est renseignée, fournisseur simulé sinon. Les tests automatisés forcent toujours le fournisseur simulé ; l'adaptateur est testé sans réseau. La sortie de Gemini est revalidée comme toute sortie d'IA (DEC-065).
**Risque juridique signalé au PO (à trancher avant la mise en production).** (1) Les conditions de l'offre **gratuite** de l'API Gemini autorisent Google à utiliser les requêtes et réponses pour améliorer ses produits, avec relecture humaine possible : seules des **données de démonstration** doivent y passer. (2) Les conditions additionnelles de l'API Gemini (versions de 2025 consultées) exigent un utilisateur de **18 ans ou plus** et interdisent son usage dans un service destiné ou susceptible d'être utilisé par des mineurs — or nos élèves peuvent être mineurs (DEC-001). Pour la production : offre payante (données non réutilisées) et vérification juridique de la clause d'âge, ou autre fournisseur ; le changement se limite à un adaptateur (DEC-036).
**Prompt.** `content_generation/v2` : l'IA identifie d'abord le point enseigné par la leçon (grammaire, thème lexical, compréhension) et l'entraîne sous la même forme — une leçon de grammaire produit des exercices d'application de la règle (conjugaison en contexte, choix de la forme, ordre des mots, transformations) sur des phrases nouvelles, et non des mots à trous pris au hasard. Champ facultatif `hint` ajouté aux textes à trous (ex. « (go) »).

### DEC-069 — Parcours 1 de l'élève (Phase 8) — Décision CTO — 2026-12-19
**Entraînement.** Les exercices publiés d'usage `practice`/`reinforcement` (et les cartes) sont servis dans la leçon et corrigés **un par un par le serveur** : verdict, réponse attendue, explication de l'auteur. Chaque réponse est un événement append-only (`exercise_attempts`, `client_event_id` idempotent, heure client bornée). Les exercices d'évaluation ne sont **jamais servis ni corrigeables avant l'évaluation** (404).
**Évaluation.** Un lot = les exercices marqués « évaluation » ; si l'auteur n'en a marqué aucun, tous les exercices notables comptent ; s'il n'y a rien à noter, la leçon est validée par sa lecture (« J'ai terminé cette leçon »). Une tentative non rendue est **reprise** (200) au lieu de répondre 409 ; l'ordre des questions change à chaque affichage. Score = Σ(points × ratio) / Σ points, en pourcentage, calculé par le backend ; une réponse illisible ou absente vaut 0. Seuil lu dans `platform_settings` au début de la tentative et **figé** dans celle-ci. ≥ seuil → leçon `validated` (jamais rétrogradée) et suivante déverrouillée ; < seuil → `needs_reinforcement`. Après une évaluation, l'élève voit juste/faux par question et les **notions à revoir**, **pas les réponses attendues** (sinon il les apprendrait par cœur avant de repasser).
**Renforcement.** Notions des questions manquées à la dernière tentative ; exercices d'entraînement de la leçon liés à ces notions (tous à défaut) ; entraînement IA ciblé sur ces notions.
**KI-019 corrigé.** Les colonnes d'association et les éléments à ordonner sont **mélangés à chaque service** (générateur aléatoire système) et l'élève répond par le **texte** des éléments, jamais par leur position : l'énoncé servi ne révèle plus rien et le serveur n'a rien à mémoriser.
**Réponses libres.** Corrigées par l'IA (`open_answer_correction/v1`) : l'IA indique les critères atteints et les erreurs (catégories grammaire, lexique, syntaxe, orthographe, formulation moins naturelle) ; **le score est calculé par le backend** (critères atteints / critères ; 0 hors sujet ; plafonné à 50{N}% sous le minimum de mots). Une réponse libre est « juste » à partir de 70{N}% des critères. IA indisponible → 503 clair, rien n'est enregistré, l'élève réessaie (pas d'état `pending_ai_scoring` au MVP). Budget quotidien par élève : `ai_daily_messages_per_user` (60), commun avec le Parcours 2.
**Entraînement IA à la volée** (DEC-026). `practice_generation/v1` : exercices nouveaux du même type que la leçon (règle de grammaire appliquée sur des phrases nouvelles, etc.), ciblés sur les notions manquées si demandé, à partir du texte de la leçon et de ses PDF. Revalidés et ancrés comme les brouillons des professeurs, stockés pour l'élève seul (`ai_practice_items`, corrigé côté serveur), **jamais comptés** dans la validation ni visibles du professeur ; 20 lots par jour et par élève (`ai_practice_per_user_per_day`).
**Données et accès.** Tables `lesson_progress`, `assessment_attempts`, `exercise_attempts`, `ai_practice_items` : RLS « propriétaire » (l'élève seul, et la plateforme) ; lecture élève des notions des exercices qu'il voit (`learner_read` chaînée) ; insertion de ses propres lignes `ai_usage`. La lecture par le professeur de ses classes arrive avec le suivi (Phase 12, DEC-007). Quitter la classe retire aussi l'accès aux tentatives (404).
**Démonstration.** `python -m app.seeds.pdf_courses --pdf-dir <dossier>` : le professeur de démo construit, **par l'API publique**, trois cours d'anglais à partir des fiches PDF fournies par le PO (texte de leçon rédigé comme le ferait le professeur, fiche jointe, brouillons IA publiés, cours attribués à ses classes). Les PDF eux-mêmes ne sont pas versionnés.
**Dépendance.** `httpx` (déjà utilisée par les tests) passe en dépendance d'exécution pour l'adaptateur Gemini.
**Durcissement (revue de sécurité, 2026-12-19).** (1) Sans exercice marqué « évaluation », tous les exercices notés comptent dans l'évaluation : en entraînement, la correction indique juste/faux mais **la réponse attendue et l'explication ne sont affichées qu'une fois la leçon validée** (sinon le corrigé de l'évaluation s'apprendrait en entraînement). (2) Les exemples envoyés à l'IA pour l'entraînement ne viennent que des exercices hors évaluation. (3) Réponse libre : bornes déterministes que le modèle ne peut pas contourner (injection dans le texte de l'élève) — trop court ou plus de 1,5 × le maximum de mots → au plus 50 % ; moins de 3 mots → 0.

### DEC-070 — Phase 7 : langues, parcours, test de niveau, bibliothèque des autonomes — Décidée (CTO) — 2026-12-19
**Langues (§22, §26).** `learner_languages.level` reste vide tant que l'élève n'a ni passé le test ni choisi « débutant complet ». Plusieurs langues à la fois ; au moins un parcours actif par langue (P1 et/ou P2), modifiable ensuite. « Arrêter une langue » l'archive (`archived_at`) : niveau et historique conservés, la reprendre la réactive au même niveau. Une langue enseignée dans une classe active de l'élève ne peut pas être arrêtée par lui (409 `managed_by_school` : l'école la gère).
**Disponibilité du Parcours 1 (mise en œuvre de DEC-009).** « école » si l'élève a une classe active dans cette langue ; « bibliothèque » si l'élève est autonome (aucune école active) et que des cours globaux publiés existent pour sa langue **et** son niveau ; sinon « indisponible pour le moment » avec l'invitation à saisir un code. Les cours de la bibliothèque sont lus par l'autonome via la politique RLS `learner_library` (langue, niveau, langue non archivée) ; l'interrupteur P1 est appliqué par l'application. Un élève d'école ne voit pas la bibliothèque globale (son école la met à disposition ou la copie, DEC-003).
**Test de niveau (§19, §20, DEC-027).** Banque versionnée dans le code (`placement_bank.py`, 5 items par niveau A1–C1 et par langue, vocabulaire, grammaire, compréhension écrite et orale, situations ; marquée « à valider par un pédagogue ») ; le bloc de départ (A2) couvre au moins 4 compétences. Départ A2, un bloc par niveau, corrigé en entier par le serveur (sans réponse ou réponse mal formée = erreur) ; montée ≥ `placement_up_threshold` (70 %), descente < `placement_down_threshold` (50 %), seuils dans `platform_settings` modifiables par le Super-Admin ; un niveau n'est jamais testé deux fois, donc **25 items au plus** (DEC-027 autorise 30). Le test estime A1 à C1 : **C2 n'est pas estimé par le test** (banque A1–C1 de DEC-027) ; il reste atteignable par l'ajustement de niveau (§21, Phase 11). Une seule session ouverte par langue (index unique partiel) ; reprise au même bloc, dans le même ordre ; abandon possible ; 10 démarrages par jour et par élève. Les corrigés ne quittent jamais le serveur ; la compréhension orale est lue par la synthèse vocale du navigateur (KI-023).
**Application du résultat.** Premier niveau d'une langue : appliqué immédiatement (`level_source = placement`). Si un niveau existe déjà (école, débutant, test précédent), le nouveau résultat n'est appliqué qu'après acceptation explicite de l'élève (§21 : jamais de changement sans son contrôle) ; un résultat identique vaut confirmation.
**Débutant complet (§20).** Bouton « Je suis débutant complet (A1) » sur l'écran du test et sur la fiche de la langue, proposé seulement tant qu'aucun niveau n'est défini (sinon il ferait baisser un niveau sans contrôle) : niveau A1 immédiat, `level_source = complete_beginner`.
**Onboarding.** État dérivé, pas de drapeau : un élève sans aucune langue est conduit à `/app/onboarding` (langues et parcours, puis niveau de chacune) ; un élève avec une langue sans niveau voit « Définir mon niveau ». Un élève d'école reçoit la langue et le niveau de sa classe (§24) et n'est pas redirigé ; le test lui reste proposé.
**Démonstration.** La bibliothèque de démo contient 3 cours publiés (allemand A1, anglais A2, anglais B1) ; textes et exercices rédigés par le CTO, à relire par un pédagogue.
**Écart avec la conception initiale.** La table `placement_items` et les routes Super-Admin `/placement-items` prévues en Phase 0 (recommandation CTO, absente du CDC) sont remplacées par la banque versionnée dans le code : toute modification d'un item passe par une revue de code, et chaque session enregistre `bank_version`. Une édition de la banque depuis l'espace Super-Admin pourra être ajoutée plus tard sans changer le moteur.
**Complément DEC-068 (2026-12-19).** La clé Gemini du PO étant active, `docker-compose.yml` laisse le shell surcharger `LLM_PROVIDER` pour un démarrage, et la préparation des E2E vérifie le fournisseur de l'API en cours : elle refuse de lancer la suite sur un vrai fournisseur (aucun appel IA réel dans les tests automatisés), sauf `E2E_ALLOW_REAL_AI=1` explicite. Vérifié en réel : `gemini-3.6-flash` répond (schéma JSON parfois refusé → nouvelle tentative avec le schéma dans les consignes, comme prévu).

### DEC-071 — Phase 9 : mémorisation (SRS) branchée sur le Parcours 1 — Décision CTO — 2026-12-19
**Données.** `learner_notions` (un état par élève × notion, `UNIQUE(user_id, notion_id)`), `notion_sources` (provenance dédoublonnée : leçon, exercice, correction, entraînement IA… ; parcours `school`/`communication` ; école d'origine conservée après un départ, DEC-008), `review_events` (append-only, identifiant client, signaux bruts nécessaires au rejeu : type d'exercice, juste/faux, score partiel, temps, indice, auto-évaluation, signal IA ; note et issue dérivées par le backend). L'état stocké est une **projection** : chaque nouvel événement relance le **rejeu complet** des événements de la notion par le moteur pur (`app/domain/srs`), donc l'ordre d'arrivée n'a pas d'effet (hors-ligne, multi-appareils) et `rejeu == état stocké` est testé. Les paramètres en vigueur s'appliquent au rejeu (SRS_ALGORITHM §4). `state_version` vient d'une séquence globale (curseur de synchronisation de la Phase 13). Le reste de l'état du moteur (erreurs et oublis récents, série de réussites) est dans `engine_state` (JSONB). La pause (« je connais déjà ») est `suspended_at` : statut `suspended`, l'état de planification est conservé.
**Accès.** RLS propriétaire sur les trois tables ; `review_events` : lecture et insertion seulement (ni modification ni suppression, même pour l'élève). Le personnel n'y a aucun accès direct (routes `/memory` réservées au rôle élève, 403) ; le suivi professeur passera par des fonctions dédiées en Phase 12 (P1 seulement, DEC-007). L'élève lit les notions de sa mémoire même après avoir quitté l'école (politique `learner_memory`) et peut créer des **notions personnelles** (`owner_id` = lui, portée globale, jamais visibles du personnel).
**Alimentation par le Parcours 1.** Chaque réponse notée (entraînement, renforcement, évaluation) donne un événement par notion de l'exercice (note SRS_ALGORITHM §5.2 ; carte de leçon « je savais / je ne savais pas » → good/again ; réponse libre → signal correct ≥ 70 %, moins naturel ≥ 50 %, erreur sinon). Une leçon validée fait entrer toutes ses notions en mémoire (statut `new` si jamais travaillées). L'entraînement IA n'alimente que les notions **de la leçon** dont il cite la clé (l'IA ne crée jamais de notion). Les corrections d'une réponse libre (structure validée, 3 au plus) deviennent des notions personnelles « erreur à corriger » ou « formulation naturelle », enregistrées comme une erreur à revoir dès le lendemain (REQ-SRS-015). Écart : SRS_ALGORITHM §10 prévoit pour les erreurs une taxonomie contrôlée de slugs ; au MVP la clé est le texte corrigé normalisé (dédoublonnage par élève), la taxonomie viendra avec le Parcours 2 (Phase 10).
**File du jour.** Par langue, fin de la journée locale de l'élève (fuseau du compte) ; fragiles d'abord puis retard relatif, nouvelles entrelacées (1 pour 4) dans la limite `srs_daily_new_limit` (10) moins les nouvelles déjà vues aujourd'hui, révisions limitées à `srs_daily_review_limit` (100) — deux nouveaux réglages du Super-Admin. Une carte « À revoir » revient en fin de séance (A6).
**Écart d'API.** `POST /memory/reviews` rejoué avec le même `client_event_id` répond **200 `{duplicate: true}`** avec l'état courant (au lieu de 409) : plus simple pour les clients hors-ligne, toujours idempotent. Une révision d'une notion en pause est refusée (409 `notion_suspended`). Le paquet hors-ligne (`/offline-package`) est livré avec la Phase 13.
**Courbe.** Par langue : rétention moyenne estimée sur 30 jours « si tu fais tes révisions » (chaque notion revue avec succès à sa date) et « si tu arrêtes », révisions prévues sur 14 jours, révisions faites sur 30 jours ; par notion : courbe en dents de scie. Présentée comme une estimation pédagogique.
**Démonstration.** Les cours de la bibliothèque ont désormais des notions liées à leurs exercices ; l'apprenant de démo Sofiane a deux semaines d'historique sur deux notions (une due le jour même).

