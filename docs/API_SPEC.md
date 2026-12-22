# Spécification de l'API — Lingua AI (v1)

> Références : `docs/ARCHITECTURE.md` (§4 préfixes, §5 chaîne d'autorisation), `docs/DATABASE_SCHEMA.md`, `docs/RBAC_MATRIX.md`, `docs/DECISIONS.md`.
> Cette spécification est la **conception cible** ; la source exécutable sera le schéma OpenAPI généré par FastAPI, dont est dérivé `packages/api-client` (client TypeScript généré — aucun type d'API écrit à la main côté frontend).

## 1. Conventions globales

### 1.1 Base, versionnement, format
- Base : `/api/v1` (même origine que la SPA, servie par Caddy). Rupture de contrat → `/api/v2` ; les ajouts rétrocompatibles restent en v1.
- JSON UTF-8, `snake_case`. Dates ISO 8601 UTC (`2026-12-17T10:00:00Z`). Identifiants UUID v7.
- Toutes les entrées/sorties sont des modèles Pydantic v2 ; champs inconnus en entrée → `422` (`extra="forbid"`).
- Abréviations des tableaux : **SA** super_admin, **AD** school_admin, **PR** teacher, **ÉL** student, **P:x** permission déléguée requise (DEC-035), **pub** public (non authentifié).

### 1.2 Authentification et CSRF (DEC-033)
- Cookies `__Host-access` (JWT, 15 min) et `__Host-refresh` (opaque, rotatif, path `/api/v1/auth`), `HttpOnly; Secure; SameSite=Strict`.
- CSRF double-submit : cookie `__Host-csrf` (lisible JS) + en-tête `X-CSRF-Token` obligatoire sur `POST/PUT/PATCH/DELETE` (sauf `login`, `signup`, `join`, `forgot-password`, `reset-password`, `verify-email`, protégés par rate limit).
- Compte `must_change_password` : seules les routes `first-login/password`, `logout`, `GET /me` sont permises (→ `403 password_change_required`).
- Super-admin : jeton marqué `mfa=true` requis hors routes MFA (→ `403 mfa_required`).

### 1.3 Erreurs — RFC 9457 `application/problem+json`
```json
{ "type": "https://lingua.app/errors/invitation_code_invalid",
  "title": "Code d'invitation invalide", "status": 410,
  "code": "invitation_code_invalid", "detail": "…",
  "instance": "/api/v1/auth/join", "request_id": "01J…",
  "errors": [ { "field": "email", "code": "invalid_email", "message": "…" } ] }
```
Codes HTTP : `400` requête mal formée · `401 unauthenticated|invalid_credentials|token_expired` · `403 permission_denied|csrf_failed|mfa_required|password_change_required` · `404 resource_not_found` · `409 conflict|already_exists` · `410` ressource expirée · `413 file_too_large` · `415 unsupported_media_type` · `422 validation_error` · `423 account_locked` · `429 rate_limited` (+ `Retry-After`) · `502/503 ai_provider_unavailable|tts_unavailable` · `500 internal_error` (sans détail interne).
**Hors périmètre tenant / affectation / propriété → toujours `404`**, jamais `403` (RBAC_MATRIX §5).

### 1.4 Pagination, tri, filtres
- Pagination par curseur : `?limit=20&cursor=<opaque>` (limit max 100). Réponse : `{ "items": [...], "next_cursor": "…" | null }`.
- Tri `?sort=created_at:desc` sur une liste blanche par endpoint ; filtres explicites (`?class_id=`, `?status=`, `?q=` recherche texte).

### 1.5 Idempotence
- Événements hors-ligne : `client_event_id` (UUID v7 généré client) unique en base → rejouer = sans effet (DEC-039).
- Mutations coûteuses ou non naturellement idempotentes (création en masse, envoi de message IA, confirmation CSV, génération IA) : en-tête `Idempotency-Key` (UUID) conservé 24 h dans Redis ; même clé + même corps → même réponse ; même clé + corps différent → `409`.

### 1.6 Limitation de débit (Redis, par IP et par compte)
| Groupe | Limite indicative |
|---|---|
| `login`, `first-login`, `mfa/verify` | 5 / 15 min / compte + 20 / 15 min / IP ; verrouillage progressif (`423`) |
| `signup`, `join`, `forgot-password`, `verify-email/resend` | 5 / h / IP |
| Messages IA (conversation, correction libre, entraînement IA) | quota `ai_daily_messages_per_user` (60/j) + 10 / min |
| TTS | 60 / h / utilisateur (cache non compté) |
| Uploads (PDF, CSV) | 20 / h / utilisateur |
| Autres | 300 / min / utilisateur |

### 1.7 Divers
- `X-Request-ID` renvoyé sur chaque réponse. Logs sans secrets ni contenu de conversation.
- Fichiers : jamais servis par l'API directement ; URL **présignées** courtes (5 min) vers le stockage objet après contrôle d'accès.
- Les sorties du LLM ne sont jamais renvoyées brutes : elles passent par des schémas validés (DEC-036).

## 2. Diagrammes de séquence

### 2.1 Connexion, première connexion et rotation du refresh token
```mermaid
sequenceDiagram
  participant B as SPA
  participant A as API /auth
  participant R as Redis
  participant DB as PostgreSQL
  B->>A: POST /auth/login {login, password}
  A->>R: rate limit (IP, compte)
  A->>DB: user by email|username
  A->>A: Argon2id verify (password_hash ou temp_password_hash non expiré)
  alt temp password
    A-->>B: 200 {user, must_change_password:true} + cookies (access restreint)
    B->>A: POST /auth/first-login/password {new_password, confirm_profile}
    A->>DB: password_hash=…, temp_password_hash=NULL, must_change_password=false, status=active
  else super_admin
    A-->>B: 200 {mfa_required:true} + cookie mfa_pending
    B->>A: POST /auth/mfa/verify {totp}
  end
  A->>DB: INSERT refresh_tokens(family_id, token_hash)
  A-->>B: 200 Set-Cookie access + refresh + csrf
  Note over B,A: 15 min plus tard
  B->>A: GET /... (access expiré) → 401 token_expired
  B->>A: POST /auth/refresh (cookie refresh)
  A->>DB: token_hash trouvé, non révoqué ?
  alt valide
    A->>DB: revoke ancien, INSERT nouveau (même family, replaced_by)
    A-->>B: 200 nouveaux cookies
    B->>A: rejoue la requête initiale
  else déjà utilisé (réutilisation)
    A->>DB: revoke toute la family + audit
    A-->>B: 401 → écran de connexion
  end
```

### 2.2 Synchronisation hors-ligne (DEC-039)
```mermaid
sequenceDiagram
  participant SW as SPA / IndexedDB
  participant A as API /sync
  participant D as domain.srs (pur)
  participant DB as PostgreSQL
  SW->>A: GET /memory/en/offline-package
  A-->>SW: paquet (cartes dues+7j, vocabulaire, exercices déterministes, package_version)
  Note over SW: hors-ligne : révisions et exercices → événements {client_event_id, reviewed_at}
  SW->>A: POST /sync {device_id, last_sync_at, events:[…≤500]}
  loop par événement, trié par occurred_at
    A->>DB: client_event_id déjà présent ? → statut duplicate
    A->>A: contrôle propriété (learner_notion/exercise accessible ?) sinon rejected
    A->>DB: INSERT review_events / exercise_attempts
  end
  A->>D: rejouer les événements de chaque learner_notion touchée (ordre reviewed_at)
  D-->>A: nouvel état SRS déterministe
  A->>DB: UPDATE learner_notions (state_version+1), lesson_progress recalculé
  A-->>SW: {results:[{client_event_id, status}], updated_notions:[…], server_time}
  SW->>SW: purge des événements acceptés/dupliqués, mise à jour du cache
```

## 3. Endpoints

Notation des corps : `{champ: type}` ; `?` = optionnel ; `[T]` = liste ; `Page[T]` = `{items:[T], next_cursor}`.

### 3.1 `auth` — `/api/v1/auth` (§24, §26, §27, DEC-033/034)
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| POST | `/login` | pub | `{login: email\|username, password}` → `{user: Me, must_change_password, mfa_required}` + cookies | 401 invalid_credentials, 401 temp_password_expired, 423, 429 |
| POST | `/logout` | tous | — → 204 (révoque la famille courante) | |
| POST | `/refresh` | cookie | — → 204 + cookies | 401 token_expired / reuse_detected |
| POST | `/first-login/password` | compte `must_change_password` | `{new_password, confirm: {first_name, last_name}}` → `Me` | 422 weak_password |
| POST | `/signup` | pub | `{email, username?, password, first_name, last_name, birth_date, guardian_consent?, guardian_email?, accept_terms: true}` → 201 `{pending_verification: true}` | 409 already_exists (message neutre), 422 guardian_consent_required |
| POST | `/join` | pub | `{code, email, username?, password, first_name, last_name, birth_date, guardian_consent?}` → 201 `{pending_verification: true, school_name, class_name}` | 410 invitation_code_invalid, 409 |
| POST | `/verify-email` | pub | `{token}` → 204 | 410 token_invalid |
| POST | `/verify-email/resend` | pub | `{email}` → 202 (toujours) | 429 |
| POST | `/forgot-password` | pub | `{email}` → 202 (toujours) | 429 |
| POST | `/reset-password` | pub | `{token, new_password}` → 204 (révoque tous les refresh) | 410, 422 |
| POST | `/change-password` | tous | `{current_password, new_password}` → 204 | 401, 422 |
| POST | `/logout-others` | tous | → 204 ; révoque toutes les autres sessions, celle-ci reste (REQ-AUTH-011) | |
| POST | `/mfa/setup` | SA, AD | — → `{otpauth_uri, secret_masked}` | |
| POST | `/mfa/enable` | SA, AD | `{totp}` → `{recovery_codes: [str]}` (affichés une fois) | 422 invalid_totp |
| POST | `/mfa/verify` | SA, AD (mfa_pending) | `{totp \| recovery_code}` → cookies complets | 401, 429 |
| POST | `/mfa/disable` | AD | `{password, totp}` → 204 (interdit pour SA) | 403 |

`Me` = `{id, role, email, username, first_name, last_name, school: {id,name}?, memberships: [{school_id, school_name}]?, ui_locale, timezone, must_change_password, mfa_enabled, permissions: [str]}`.

### 3.2 `me` — `/api/v1/me`
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| GET | `/me` | tous | → `Me` ; `school` (personnel) et chaque `memberships[]` (élève) portent `appearance: {accent, photo}` de l'école (DEC-083) | |
| PATCH | `/me` | tous | `{first_name?, last_name?, username?, ui_locale?, timezone?}` → `Me` | 409 username, 422 fuseau inconnu |
| POST | `/me/join-class` | ÉL | `{code}` + `Idempotency-Key` → `{school, class, group?}` (crée appartenance + inscription) (DEC-005) | 410 invitation_code_invalid, 409 already_enrolled |
| GET | `/me/memberships` | ÉL | → `[{school, classes:[{id,name,language_code,cefr_level,teachers:[name]}], status}]` | |
| GET | `/me/data-export` | ÉL | → 202 job, lien envoyé par e-mail (loi 18-07) | |
| POST | `/me/delete-account` | ÉL | `{password}` → 204, cookies effacés ; suppression **immédiate** : identité anonymisée, Parcours 2, notifications et abonnements push effacés, sessions révoquées, résultats P1 conservés sous identifiant anonyme (DEC-053, DEC-078) ; 5 / 15 min | 401 invalid_credentials, 429 |

### 3.3 `platform` — `/api/v1/platform` (SA ; §35, §41)
| Méthode | Chemin | Requête → Réponse | Erreurs |
|---|---|---|---|
| GET | `/dashboard` | → `{schools: {active, suspended}, students_active_30d, teachers, conversations_30d, ai_cost_month_micros, reviews_30d}` (agrégé) | |
| GET/POST | `/languages` | POST `{code, name_fr, native_name, tts_voice_default?}` → `Language` | 409 |
| PATCH | `/languages/{code}` | `{name_fr?, native_name?, is_active?, tts_voice_default?}` | 404 |
| GET | `/levels` | → `[CefrLevel]` | |
| PATCH | `/levels/{code}` | `{label_fr?, description_fr?}` | |
| GET | `/settings` | → `{key: value}` | |
| PATCH | `/settings` | `{lesson_pass_threshold?: 1..100, level_up_threshold?, level_down_threshold?, level_window_lessons?, level_window_conversations?, bridge_lookback_days?, ai_daily_messages_per_user?, conversation_retention_months?, placement_up_threshold?, placement_down_threshold?}` → settings (validation de cohérence : down < pass < up ; test de niveau : descente < montée) | 422 |
| GET | `/ai-usage` | `?from&to&school_id&feature` → agrégats | |
| GET | `/audit-logs` | `?school_id&action&actor_id&cursor` → `Page[AuditLog]` | |
| GET/POST | `/situations` | POST `{category, slug, title_fr, objective_fr, min_level, max_level, scenario_prompt, starter_questions}` | 409 slug |
| PATCH/DELETE | `/situations/{id}` | | |

### 3.4 `schools` — `/api/v1/platform/schools` (SA)
| Méthode | Chemin | Requête → Réponse | Erreurs |
|---|---|---|---|
| GET | `/schools` | `?status&q&cursor` → `Page[SchoolSummary{id,name,slug,status,students_count,teachers_count,created_at}]` | |
| POST | `/schools` | `{name, slug, contact_email, timezone?, languages: [code]}` → 201 `School` (crée l'espace isolé §41) | 409 slug |
| GET | `/schools/{id}` | → `School + stats` | 404 |
| PATCH | `/schools/{id}` | `{name?, contact_email?, status?: active\|suspended\|archived, settings?}` | 404 |
| GET | `/schools/{id}/admins` | → `[UserSummary]` | |
| POST | `/schools/{id}/admins` | `{email, first_name, last_name}` → 201 (compte `school_admin`, e-mail de bienvenue + mot de passe temporaire) | 409 email existant |
| PATCH | `/schools/{id}/admins/{user_id}` | `{status: active\|suspended}` | 404 |
| GET/PUT | `/schools/{id}/library` | PUT `{course_ids: [uuid]}` → cours globaux mis à disposition | 404 |

### 3.5 `school` (admin d'école) — `/api/v1/school` (AD ; §29, §40)
| Méthode | Chemin | Requête → Réponse | Erreurs |
|---|---|---|---|
| GET | `/dashboard` | → `{students_active, students_pending_activation, students_total, teachers, classes, active_codes, imports_to_confirm}` (livré Phase 5) ; `lessons_validated_7d, reviews_7d, avg_assessment_score_30d` (P1 uniquement) ajoutés avec les Phases 6B/7 | |
| GET | `/` | → `School` (la sienne) | |
| PATCH | `/settings` | `{name?, contact_email?, timezone?, appearance?: {accent, photo}}` (fuseau validé contre `pg_timezone_names` ; `accent` ∈ petrole, indigo, bordeaux, sapin, outremer, ardoise ; `photo` ∈ library, classroom, desk ; jamais de couleur ni d'URL libre ; changements journalisés avec ancienne/nouvelle valeur) (DEC-083) | 422 |
| PUT | `/languages` | `{languages: [code]}` (parmi les langues actives plateforme) → `School` | 422, 409 language_in_use |
| GET | `/teachers` | `?q&status&cursor` → `Page[Teacher{…, permissions, classes}]` | |
| POST | `/teachers` | `{email, first_name, last_name}` → 201 (bienvenue + mot de passe temporaire) | 409 |
| PATCH | `/teachers/{id}` | `{first_name?, last_name?, status?}` | 404 |
| PUT | `/teachers/{id}/permissions` | `{permissions: [students.create\|students.import_csv\|students.invite\|content.publish_school]}` | 404, 422 |
| GET | `/audit-logs` | `?cursor` → `Page[AuditLog]` (son école) | |

### 3.6 `organization` — classes, groupes, affectations
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| GET | `/school/classes` | AD | `?language&level&status&cursor` → `Page[Class{id,name,language_code,cefr_level,teachers,students_count,groups,created_by}]` | |
| POST | `/school/classes` | AD | `{name, language_code, cefr_level, description?, academic_year?, teacher_ids?}` → 201 | 422 langue non activée |
| GET/PATCH | `/school/classes/{id}` | AD | PATCH `{name?, cefr_level?, description?, status?}` | 404 |
| POST | `/teach/classes` | PR | `{name, language_code, cefr_level, description?}` → 201 `Class` : le professeur ouvre une classe dans une langue de son école et en devient le professeur (`created_by` = lui, audit `school.class_created` `by: teacher`) (DEC-084) | 422 langue non activée |
| GET | `/teach/languages` | PR | → `[code]` langues actives de l'école (création de cours et de classes) (DEC-084) | |
| PUT | `/school/classes/{id}/teachers` | AD | `{teacher_ids: [uuid]}` (même école) | 404, 422 |
| GET | `/school/classes/{id}/students` | AD | → `Page[StudentInClass]` | |
| POST | `/school/classes/{id}/students` | AD ; PR P:students.create (sa classe) | `{user_ids: [uuid], group_id?}` (membres actifs de l'école) | 404 |
| DELETE | `/school/classes/{id}/students/{user_id}` | AD | → 204 (`status=left`) | 404 |
| POST | `/school/classes/{id}/groups` | AD | `{name}` → 201 | |
| PATCH/DELETE | `/school/groups/{id}` | AD | | 404 |
| PUT | `/school/groups/{id}/members` | AD | `{user_ids}` (inscrits à la classe) | 422 not_enrolled |

### 3.7 `students` — `/api/v1/school/students` (§23, DEC-006/008/034)
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| GET | `/school/students` | AD | `?q&class_id&status&cursor` → `Page[StudentSummary{id, name, email, status, classes, last_activity_at}]` | |
| POST | `/school/students` | AD ; PR P:students.create | `{email, first_name, last_name, class_id, group_id?, language_code, start_level, student_number?, guardian_consent_attested: bool}` → 201 `{student, account: created\|linked}` (e-mail de bienvenue si créé) | 404 class (PR hors classe), 422 |
| GET | `/school/students/{id}` | AD | → `StudentDetail` (identité, classes de **cette** école, statut) | 404 |
| PATCH | `/school/students/{id}` | AD | `{first_name?, last_name?, email?}` uniquement si `pending_activation` **et** compte créé par cette école sans autre appartenance (DEC-061) ; `{student_number?}` toujours | 403 profile_owned_by_student |
| POST | `/school/students/{id}/resend-welcome` | AD ; PR P:students.create | → 202 (nouveau mot de passe temporaire, `pending_activation` + compte géré par cette école seulement) | 403 profile_owned_by_student, 409 already_active |
| POST | `/school/students/{id}/suspend` · `/reactivate` | AD | → 200 `StudentDetail` (appartenance `suspended`/`active` ; accès coupé ou rendu immédiatement) | 404, 409 (élève parti) |
| POST | `/school/students/{id}/send-password-reset` | AD | → 202 | |
| POST | `/school/students/{id}/leave` | AD | `{reason?}` → 204 (appartenance + inscriptions `left`, DEC-008) | 404 |

### 3.8 `csv imports` — `/api/v1/school/imports` (§25)
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| GET | `/school/imports/template` | AD, PR P:students.import_csv | → `text/csv` (colonnes : `email,first_name,last_name,class,group,language,level,student_number`) | |
| POST | `/school/imports` | idem | multipart `file` (CSV UTF-8, ≤ 2 Mo, ≤ 2 000 lignes) → 202 `{import_id, status: uploaded}` | 413, 415, 422 encoding |
| GET | `/school/imports/{id}` | idem (auteur ou AD) | → `{status, total_rows, valid_rows, error_rows, rows_preview: [{line, data, status: valid\|error\|duplicate_in_file\|existing_account_will_link, errors:[{column, code}]}]}` | 404 |
| POST | `/school/imports/{id}/confirm` | idem + `Idempotency-Key` | `{skip_error_rows: bool, guardian_consent_attested: bool}` → 202 (création en masse asynchrone ; attestation horodatée sur chaque appartenance, DEC-040) | 422 consent_required, 409 has_errors (si `skip_error_rows=false`), 409 already_confirmed, 409 class_unavailable (classe plus attribuée au professeur), 429 (20 envois/h/utilisateur) |
| GET | `/school/imports` | idem | → `Page[ImportSummary]` | |

Validation : colonnes obligatoires, e-mails (syntaxe + MX optionnel), doublons fichier et base, classe/groupe existants dans l'école (et affectés au professeur si PR), langue activée, niveau ∈ A1…C2. Neutralisation des injections de formules CSV (`=`, `+`, `-`, `@`) dans le rapport téléchargeable.

### 3.9 `invitations` — codes d'invitation (§27, DEC-005)
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| GET | `/school/invitation-codes` | AD ; PR P:students.invite (ses classes) ou PR créateur de la classe (DEC-084) ; sans l'un ni l'autre : liste vide | `?class_id&active` → `Page[InvitationCode{id, code, class, group?, expires_at, max_uses, use_count, is_active, status: active\|expired\|exhausted\|inactive}]` | |
| POST | `/school/invitation-codes` | idem | `{class_id, group_id?, expires_at (≤ 90 j, DEC-055), max_uses (1..500)}` → 201 | 404 class, 422 |
| GET | `/school/invitation-codes/{id}/uses` | idem | → `[{user_id, first_name, last_name, used_at}]` (élèves encore dans l'école) | 404 |
| POST | `/school/invitation-codes/{id}/deactivate` | idem | → 200 | 404 |
| POST | `/school/invitation-codes/{id}/regenerate` | idem | `{expires_at?, max_uses?}` → 201 nouveau code (ancien désactivé, `replaced_by_id`) | 404 |
| GET | `/auth/invitation-codes/{code}/preview` | pub (rate limit) | → `{valid: bool, school_name?, class_name?, language_code?}` (aucun détail si invalide) | 429 |

« Copier » = action UI (presse-papiers) sur le champ `code`.

### 3.10 `content` — cours, leçons, blocs, exercices (§9–§12, DEC-004/010/025/026)
Rôles : SA (scope `global`), AD (scope `school`/`class` de son école), PR (scope `class` propre ; `school` si P:content.publish_school). Les élèves utilisent les routes `learning` (§3.13).
| Méthode | Chemin | Requête → Réponse | Erreurs |
|---|---|---|---|
| GET | `/content/courses` | `?scope&language&level&status&mine&cursor` → `Page[CourseSummary]` (seulement les cours visibles par l'appelant) | |
| POST | `/content/courses` | `{scope, language_code, cefr_level, title, description?, sequential_unlock?}` → 201 `Course(draft)` | 403 scope non permis |
| GET/PATCH/DELETE | `/content/courses/{id}` | GET → `CourseDetail{…, can_edit, lessons}` ; PATCH `{title?, description?, sequential_unlock?, cefr_level?, scope?: class\|school}` ; DELETE = archive (204) | 403, 404, 409 course_assigned_elsewhere |
| POST | `/content/courses/{id}/publish` | → `Course(published)` (contrôle : ≥ 1 leçon, évaluations publiées) | 409 not_publishable |
| POST | `/content/courses/{id}/copy-to-school` | AD, PR P:content.publish_school → 201 copie `scope=school\|class`, `source_course_id` | 404 si non mis à disposition |
| GET/POST | `/content/courses/{id}/assignments` | POST `{class_id, group_id?}` (classe de l'école ; PR : ses classes) | 404 |
| DELETE | `/content/assignments/{id}` | → 204 | 404 |
| POST | `/content/courses/{id}/lessons` | `{title, objective, estimated_minutes?, position?}` → 201 | |
| PATCH/DELETE | `/content/lessons/{id}` | DELETE : brouillon supprimé, leçon publiée archivée (DEC-063) | 404, 409 course_archived |
| PUT | `/content/courses/{id}/lessons/order` | `{ids: [uuid]}` (toutes les leçons non archivées, une fois chacune) → 204 | 422 order_mismatch |
| GET | `/content/lessons/{id}` | → `Lesson{blocks, exercises (avec answer_key)}` (auteurs) | 404 |
| POST | `/content/lessons/{id}/blocks` | `{kind: text\|example\|vocabulary_list\|document\|audio_tts, body}` (texte riche sanitisé côté serveur) | 422 |
| PATCH/DELETE | `/content/blocks/{id}` ; PUT `/content/lessons/{id}/blocks/order` `{ids}` | PATCH `{body}` (le type ne change pas) ; bloc `document` : 422 `documents_unavailable` jusqu'à 6A.2 | 404, 422 invalid_block |
| POST | `/content/lessons/{id}/exercises` | `ExerciseIn{usage: practice\|assessment\|reinforcement, type, skill, prompt, answer_key, difficulty, points, notion_ids?}` → 201 (`origin=manual`, `review_status=draft`) ; validation du couple `prompt/answer_key` par type | 422 |
| PATCH/DELETE | `/content/exercises/{id}` | DELETE : brouillon supprimé, exercice publié archivé | 404, 409 notion_required |
| POST | `/content/exercises/{id}/publish` ; POST `/content/lessons/{id}/exercises/publish` `{exercise_ids}` | → publiés (DEC-026) | |
| GET/POST | `/content/notions` | `?language&q&cursor` → `Page[Notion]` ; POST → 201 (créée) ou 200 (existante) ; `{language_code, kind, front, back, explanation?, examples?, cefr_level?, base_difficulty}` (scope selon rôle ; dédoublonnage sur `normalized_key` → renvoie l'existante) | |
| PUT | `/content/exercises/{id}/notions` | `{notion_ids}` | |

### 3.11 `documents` — PDF (DEC-003)
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| POST | `/content/documents` | SA, AD, PR | multipart `file` (PDF, ≤ 20 Mo, ≤ 100 pages ; type vérifié par signature, pas par extension) → 202 `Document{id, extraction_status: pending, …}` | 413 file_too_large, 415 not_a_pdf, 422 invalid_pdf\|pdf_encrypted\|too_many_pages, 429 |
| GET | `/content/documents` | SA, AD, PR | → documents utilisables dans une leçon (SA : bibliothèque ; AD : école ; PR : les siens) | |
| GET | `/content/documents/{id}` | propriétaire, AD école, accès via leçon | → `{id, original_filename, page_count, extraction_status, size_bytes}` | 404 |
| GET | `/content/documents/{id}/download-url` | idem + élève ayant accès à la leçon | → `{url, expires_at}` (présignée 5 min) | 404 |
| GET | `/content/documents/{id}/text` | auteurs | → `{extracted_text}` | 404, 409 no_text |
| DELETE | `/content/documents/{id}` | propriétaire, AD | → 204 (refus si référencé : 409) | |

### 3.12 `ai generation` — `/api/v1/content/ai-jobs` (DEC-026, DEC-036)
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| POST | `/content/lessons/{id}/ai-jobs` | auteurs du cours | `{kind: exercises\|flashcards\|notions, source: lesson_text\|document, document_id?, params: {count 1..20, types?: [exercise_type], usage?: practice\|assessment, skill?}}` + `Idempotency-Key` → 202 `AIJob` | 404, 409 no_text, 429 quota école, 503 |
| GET | `/content/ai-jobs/{id}` | demandeur, AD | → `{status, result_summary: {created_exercise_ids, created_notion_ids, rejected_items}, error_code?}` | 404 |
| GET | `/content/ai-jobs` | idem | `?lesson_id` (obligatoire) → `[AIJob]` (50 derniers ; le professeur voit les siens) | 404 |

Les éléments générés sont créés en `draft` (`origin=ai_generated`) et n'apparaissent aux élèves qu'après publication.

### 3.13 `learning` — langues, parcours, Parcours 1 (§12, §13, §22, §26, §36, §37)
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| GET | `/learning/languages` | ÉL | → `{languages: [{language_code, name_fr, level?, level_source?, path_school_enabled, path_communication_enabled, school_path: school|library|unavailable, library_course_count, managed_by_school, archived, started_at, placement?: {id, status, result_level}}], available: [{code, name_fr, native_name}], needs_onboarding}` (DEC-070) | |
| POST | `/learning/languages` | ÉL | `{language_code, path_school_enabled, path_communication_enabled}` (≥ 1 parcours) → 201 ; niveau à définir (test ou A1) ; une langue arrêtée est reprise avec son niveau | 409 language_exists, 422 language_unavailable |
| PATCH | `/learning/languages/{code}` | ÉL | `{path_school_enabled?, path_communication_enabled?}` (au moins un parcours reste actif) | 404, 422 |
| DELETE | `/learning/languages/{code}` | ÉL | arrêt (archivage, données conservées) → 204 | 404, 409 managed_by_school |
| POST | `/learning/languages/{code}/placement` | ÉL | `{mode: test|complete_beginner}` → 201 `PlacementOut{id?, language_code, status, block_number, max_blocks, items: [{key, type, skill, prompt}], result?: {level, applied, current_level}}` ; 200 si un test en cours est repris ; débutant complet → A1 immédiat | 404, 409 level_already_set, 429 |
| GET | `/learning/placement/{session_id}` | ÉL (propriétaire) | → `PlacementOut` | 404 |
| POST | `/learning/placement/{session_id}/answers` | ÉL (propriétaire) | `{answers: [{key, answer}]}` (le bloc entier, ≤ 5) → bloc suivant ou résultat | 404, 409 placement_closed, 422 |
| POST | `/learning/placement/{session_id}/abandon` | ÉL (propriétaire) | → 204 | 404, 409 |
| POST | `/learning/placement/{session_id}/accept` | ÉL (propriétaire) | applique un résultat en attente → `LearnerLanguage` | 404, 409 nothing_to_accept |
| GET | `/learning/courses?language=` | ÉL | → cours accessibles : publiés et affectés à ses classes/groupes actifs (DEC-067) ; globaux des autonomes en Phase 7 (DEC-009) `[{id, title, language_code, cefr_level, school_id, school_name, lesson_count, sequential_unlock}]` ; `validated_count`, `progress_pct` (Phase 8) ; `class_ids` : ses classes où le cours est suivi (« Mes cours », DEC-084) | |
| GET | `/learning/courses/{id}` | ÉL | → `{course, lessons: [{id, title, objective, position, exercise_count, unlocked}]}` + `status` (locked/available/in_progress/validated/needs_reinforcement), `best_score` | 404 |
| GET | `/learning/lessons/{id}` | ÉL | → `{lesson, blocks, exercises (entraînement seulement, énoncé mélangé sans answer_key ni explication), documents, next_lesson_id, progress, assessment: {mode, exercise_count, pass_threshold}}` | 404, 423 lesson_locked |
| GET | `/learning/documents/{id}/download-url` | ÉL | → `{url, expires_at}` (5 min) si le PDF est montré dans une leçon ouverte | 404 |
| POST | `/learning/exercises/{id}/answer` | ÉL | `{answer, response_time_ms, hint_used, context: practice\|reinforcement, client_event_id, answered_at?}` → `{exercise_id, is_correct, score (0..1), correct_answer, explanation?, feedback?: Feedback (free_text)}` ; association `{pairs: [[gauche, droite]]}`, ordre `{sequence: [éléments]}` (DEC-069) | 404 (brouillon, exercice d'évaluation), 422 invalid_answer, 429, 503 ai_unavailable |
| POST | `/learning/lessons/{id}/assessment` | ÉL | → 201 `{attempt_id, lesson_id, pass_threshold, started_at, exercises (sans answer_key, mélangés)}` ; 200 = reprise de la tentative non rendue (DEC-069) | 404, 423, 409 no_assessment |
| POST | `/learning/assessment-attempts/{id}/submit` | ÉL | `{answers: [{exercise_id, answer, response_time_ms}], client_event_id}` → `{attempt_id, score, passed, pass_threshold, lesson_status, best_score, next_lesson_id?, results: [{exercise_id, is_correct, score, feedback?}], failed_notions, reinforcement_available}` (score calculé serveur, DEC-020 ; pas de corrigé, DEC-069 ; renvoi du même `client_event_id` = même résultat) | 404, 409 already_submitted / assessment_changed, 422, 503 |
| POST | `/learning/lessons/{id}/complete` | ÉL | leçon sans exercice notable → `{lesson_status: validated, next_lesson_id?}` | 404, 423, 409 assessment_required |
| GET | `/learning/lessons/{id}/reinforcement` | ÉL | → `{last_score, failed_notions, exercises}` (renforcement ciblé < 70 %) | 404, 423 |
| POST | `/learning/lessons/{id}/ai-practice` | ÉL | `{count: 3..10, focus: lesson\|failed_notions}` → 201 `{batch_id, exercises: [AIPracticeExercise], rejected_count}` (non compté, DEC-026/069) | 404, 409 source_too_short, 429, 503 |
| POST | `/learning/ai-practice/{item_id}/answer` | ÉL (propriétaire) | `{answer}` → `AnswerResult` | 404, 422, 429, 503 |

### 3.14 `placement` — test de niveau (§19, §20, DEC-027, DEC-070)

Routes décrites en §3.13 (`/learning/languages/{code}/placement`, `/learning/placement/{session_id}/…`). La banque d'items est versionnée dans le code (DEC-070) : pas de route `/placement-items` au MVP.

### 3.15 `memory` — notions, SRS, flashcards (§16–§18, DEC-023/024, implémenté DEC-071)
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| GET | `/memory/{lang}/due` | ÉL | `?limit=50 (≤ 200)` → `{language_code, due_count, new_count, total, counts: {new, learning, review, mastered, fragile, suspended}, next_due_at, cards: [Card{learner_notion_id, language_code, kind, front, back, explanation, examples, status, due_at, interval_days, is_new, personal, sources: [{source_type, path, label}]}]}` — `cards` dans l'ordre de la séance | 404 langue non suivie |
| POST | `/memory/reviews` | ÉL | `{learner_notion_id, self_rating: again\|hard\|good\|easy, response_time_ms?, hint_used, reviewed_at?, client_event_id, device_id?}` → `{duplicate, grade, learner_notion: {learner_notion_id, status, due_at, interval_days, easiness, repetitions, lapses, state_version}}` ; même `client_event_id` → 200 `duplicate: true` | 404, 409 `notion_suspended`, 409 `duplicate_event` (identifiant d'un autre élève), 429 |
| GET | `/memory/{lang}/notions` | ÉL | `?status&kind&q&limit&cursor` → `Page[Card]` | 404 |
| GET | `/memory/notions/{id}` | ÉL | → `{card, state, first_seen_at, last_reviewed_at, error_count, history: [{reviewed_at, source, grade, outcome}], curve: [{date, retention}]}` | 404 |
| PATCH | `/memory/notions/{id}` | ÉL | `{status: suspended\|active}` → état | 404 |
| GET | `/memory/{lang}/forgetting-curve` | ÉL | → `{language_code, tracked, retention_now, forecast: [{date, if_you_review, if_you_stop}] (31 j), upcoming: [{date, count}] (14 j), reviews: [{date, count}] (30 j)}` (§16, §31) | 404 |
| GET | `/memory/{lang}/offline-package` | ÉL | → `{package_version, language_code, generated_at, expires_at (+7 j), state_cursor, daily_new_limit, cards: [Card] (dues sous 7 j + nouvelles ≤ limite × 7), lessons: [{id, course_id, course_title, title, objective, status, blocks (texte, exemple, vocabulaire), exercises: [{id, lesson_id, position, type (déterministe), skill, prompt présenté, expected (réponse lisible, null si l'entraînement en ligne la cache), explanation}]}]}` — **aucune clé de réponse** (DEC-076) ; 60/h | 404 langue |

### 3.16 `sync` — `/api/v1/sync` (§34, DEC-039)
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| POST | `/sync` | ÉL | `{device_id, events: [≤500 {client_event_id, type: review\|exercise_answer, occurred_at, payload}]}` ; payload review `{learner_notion_id, self_rating, response_time_ms?, hint_used}`, exercise_answer `{exercise_id, answer, response_time_ms?, hint_used}` → `{server_time, results: [{client_event_id, status: accepted\|duplicate\|rejected, error_code?, verdict?: {is_correct, score, expected, explanation}}]}` ; refus : `needs_connection`, `access_revoked`, `invalid_event`, `resource_not_found`, `duplicate_event` ; horodatage ramené dans [−30 j, +5 min] (DEC-076) ; 120/h | 422 (> 500 événements), 429 (lot entier, à rejouer) |
| GET | `/sync/changes?since=<cursor>&language=<code>` | ÉL | → `{server_time, notions: [{learner_notion_id, language_code, status, due_at, suspended, state_version}] (≤ 500), next_cursor, has_more}` | 422 curseur négatif |

`occurred_at` borné : ramené dans `[server_time − 30 j, server_time + 5 min]` et marqué `clock_adjusted` (DEC-076, comme les révisions en ligne).

### 3.17 `communication` — Parcours 2 (§14, §15, §6, §7, DEC-022/028/037, implémenté DEC-072)
Rôle élève uniquement (personnel : 403 ; conversation d'un autre élève : 404). Réponses en texte brut.
| Méthode | Chemin | Requête → Réponse | Erreurs |
|---|---|---|---|
| GET | `/communication/{lang}` | → `Overview{level, path_enabled, ai_available, ai_unavailable_reason, quota{limit, used, resets_at}, recommendation{situation, reason: bridge\|recurring_errors\|level, targets}, situations (ouvertes au niveau), active_conversation_id, recent}` | 404 (langue absente) |
| GET | `/communication/{lang}/conversations` | → `[ConversationListItem{id, situation_title, status, started_at, ended_at, user_turns, score, goal_reached}]` (50 dernières) | 404 |
| POST | `/communication/{lang}/conversations` | `{situation_id}` → 201 `Conversation` avec le message d'ouverture de l'IA ; clôt la conversation active précédente de la langue | 404 (situation hors niveau), 409 path_disabled \| level_required, 429 quota_exceeded, 503 ai_disabled \| ai_budget_exhausted \| ai_unavailable |
| GET | `/communication/conversations/{id}` | → `Conversation{situation, level, status, user_turns, max_turns (60), goal_reached, tts_voice, tts_rate, targets[{learner_notion_id, front, usage}], messages[{role, content, evaluable, feedback[], new_expressions[{index, text, meaning_fr, kind, memorized}], notice}], result?}` | 404 |
| POST | `/communication/conversations/{id}/messages` | `{client_id (UUID, idempotence), content (1–1 000 car.)}` → `Turn{duplicate, user_message, assistant_message, user_turns, goal_reached, turn_limit_reached}` ; même `client_id` → le tour enregistré, `duplicate: true`, non refacturé | 404, 409 conversation_ended \| turn_limit \| path_disabled \| duplicate_client_id, 422, 429 quota_exceeded (+ Retry-After), 503 (rien n'est enregistré, quota rendu) |
| POST | `/communication/conversations/{id}/end` | → `Conversation` avec `result{score, evaluated_utterances, correct_utterances, counts_for_level, summary_fr, notions_to_review}` | 404 |
| POST | `/communication/conversations/{id}/messages/{message_id}/expressions/{index}/memorize` | → `{learner_notion_id, created}` (expression de l'IA → notion personnelle) | 404 |
| DELETE | `/communication/conversations/{id}` | → 204 (messages et corrections effacés, notions conservées) | 404 |

Super-Admin (MFA) :
| Méthode | Chemin | Requête → Réponse |
|---|---|---|
| GET / POST | `/platform/situations` | liste (avec nombre de conversations) / création `{slug, category, title_fr, objective_fr, scenario, min_level, max_level, keywords[], is_active}` (409 slug_taken) |
| PATCH | `/platform/situations/{id}` | champs modifiables, `is_active` (désactivation ; jamais de suppression) |
| GET / PATCH | `/platform/ai` | `{ai_enabled, monthly_budget_usd, month_spend_usd, alert}` |
| GET | `/platform/ai/usage?days=` | `{total_calls, total_errors, total_cost_usd, days[], features[], schools[]}` (coût estimé, aucun contenu) |
| PUT | `/platform/schools/{id}/ai-budget` | `{monthly_budget_usd}` (0 = sans limite propre) |

### 3.18 `tts` — synthèse vocale (§8, DEC-038)
**MVP (DEC-072) : non implémenté côté serveur.** La lecture utilise la synthèse vocale du navigateur, avec la voix de la langue (`languages.tts_voice_default`) et une vitesse selon le niveau. Les routes ci-dessous restent la cible si un fournisseur TTS payant est approuvé par le PO (KI-024).
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| POST | `/tts/messages/{message_id}` | ÉL (propriétaire du message assistant) | → `{audio_url (présignée), cached: bool}` | 404, 503 tts_unavailable (le client bascule sur Web Speech API) |
| POST | `/tts/blocks/{block_id}` | utilisateur ayant accès à la leçon | → `{audio_url}` (blocs `audio_tts`, items d'écoute) | 404, 503 |

### 3.19 `progress` et propositions de niveau (§21, §31, DEC-012/021)
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| GET | `/progress/dashboard` | ÉL | Accueil élève (REQ-GEN-007) → `DashboardOut{languages: [{language_code, name_fr, level, next_lesson: {course_id, course_title, lesson_id, title, status, estimated_minutes} \| null, due_today, new_today, at_risk_count, at_risk: [≤5 {learner_notion_id, front, status, due_at, reason: fragile\|overdue}], path_communication_enabled, recommendation \| null}]}` ; prochaine leçon = à renforcer, puis en cours, puis première ouverte | |
| GET | `/progress/overview` | ÉL | → `ProgressOverviewOut{languages: [LanguageProgress{language_code, name_fr, level, reinforcement_level, p1: {lessons_validated, lessons_attempted, avg_score}, p2: {conversations, avg_score}, notions: {total, mastered, to_review}, regularity: {active_days_30d, review_days_30d, reviews_done_30d, overdue, regularity_pct}}], lessons_validated, conversations, notions_mastered, active_days_30d}` | |
| GET | `/progress/{lang}` | ÉL | → `LanguageDetailOut{summary, by_skill: [{skill, attempts, success_pct}] (5 compétences, 30 jours), mastered, to_review: [NotionItem], results: [{type: assessment\|conversation, title, score, passed, at, link_id}], weekly: [{week, p1_avg, p2_avg, reviews, notions_learned}] (12 semaines), level_history}` | 404 |
| GET | `/progress/level-proposals` | ÉL | → `[LevelProposal{id, language_code, path, direction, from_level, to_level, window_avg, window_size, created_at, reinforcement_days?}]` (en attente ; une proposition devenue caduque expire) | |
| POST | `/progress/level-proposals/{id}/accept` | ÉL | `{lower_level_change?: bool}` (pour `reinforce_lower` : renforcement seul par défaut) → `LevelState{language_code, level, reinforcement_level, reinforcement_until, outcome}` | 404, 409 not_pending |
| POST | `/progress/level-proposals/{id}/decline` | ÉL | → 204 | 404 |
| GET | `/progress/{lang}/level` | ÉL | → `LevelState` | 404 |
| GET | `/progress/{lang}/level-history` | ÉL | → `[{from_level, to_level, reason: proposal_up\|proposal_down, changed_at}]` | 404 |
| DELETE | `/progress/{lang}/reinforcement` | ÉL | arrête le renforcement en cours → 204 | 404 |

Implémenté en Phase 11 (DEC-073) : propositions, décisions, renforcement et historique ; `overview` et `/{lang}` en Phase 12 (DEC-074). Scores sur 100. `GET /communication/{lang}` renvoie aussi `personal_level` et `reinforcement_until` ; `level` y est le niveau des conversations (inférieur pendant un renforcement).

### 3.20 `history` — historique (§32)
| Méthode | Chemin | Rôle | Requête → Réponse |
|---|---|---|---|
| GET | `/history` | ÉL | `?language&type (répétable) : lesson\|exercise\|assessment\|review\|error\|notion_learned\|notion_forgotten\|correction\|conversation\|level_change&cursor&limit (1–100, 30)` → `HistoryPage{items: [HistoryEntry{id, type, occurred_at, language_code, title, detail?, score?, link_id?}], next_cursor}` (curseur opaque, du plus récent au plus ancien ; 400 si curseur invalide) |

### 3.21 `teach` — espace professeur (§30, §39 ; P1 uniquement, DEC-007)
Toutes les routes vérifient que la classe/l'élève appartient à **ses** classes ; sinon `404`. Les mêmes routes existent sous `/school/...` pour l'administration de l'école (toutes les classes actives de l'école). Implémenté en Phase 12 (DEC-074) : les vues prévues séparément (élèves, résultats, activité, erreurs, notions, historique) sont regroupées en une réponse par classe et une par élève, avec les mêmes informations.
| Méthode | Chemin | Requête → Réponse |
|---|---|---|
| GET | `/teach/dashboard` · `/school/follow` | → `FollowDashboardOut{classes: [{id, name, language_code, cefr_level, students, avg_score_30d, active_students_7d, lessons_needing_attention}], alerts: [{class_id, class_name, student_id, first_name, last_name, type: low_score\|inactive}], difficult_notions}` |
| GET | `/teach/classes/{id}/follow` · `/school/classes/{id}/follow` | → `ClassFollowOut{students: [StudentRow{level, lessons_validated, lessons_attempted, avg_score, last_activity_at, due_reviews, reviews_done_30d, review_regularity_pct, alert}], lessons: [{title, course_title, students_attempted, validated_pct, avg_score}], frequent_errors, difficult_notions, notions_to_review, activity: [{week, active_students, exercises, reviews, avg_score}] (8 semaines)}` |
| GET | `/teach/classes/{id}/students/{sid}/follow` · `/school/...` | → `StudentFollowOut{student, lessons, timeline, frequent_errors, notions_to_review, level_history (P1), history (P1 : leçons validées, évaluations, révisions par jour, niveau)}` — historique autorisé |
| POST | `/teach/classes/{id}/students` | P:students.create — même corps que §3.7 (classe forcée) |
| GET/POST | `/teach/classes/{id}/invitation-codes` | P:students.invite — alias restreint de §3.9 |

### 3.22 `notifications` — (§33, DEC-039)
| Méthode | Chemin | Rôle | Requête → Réponse | Erreurs |
|---|---|---|---|---|
| GET | `/notifications/vapid-public-key` | tous | → `{public_key}` (null : push non configuré) | |
| POST | `/notifications/push-subscriptions` | tous | `{endpoint (service push d'un navigateur uniquement), keys: {p256dh, auth}, user_agent?}` → 204 ; 10 appareils au plus | 422 point refusé, 503 push non configuré |
| POST | `/notifications/push-subscriptions/remove` | tous | `{endpoint}` → 204 (idempotent ; sans effet sur l'abonnement d'un autre compte) | |
| GET/PUT | `/notifications/preferences` | tous | `{daily_reminder_enabled, reminder_local_time: "HH:MM" (quart d'heure), push_enabled}` ; GET ajoute `timezone`, `push_devices` | 422 |
| GET | `/notifications` ; GET `/notifications/unread-count` | tous | `?unread&limit&cursor` → `Page[{id, kind, title, body, url, read_at, created_at}]` ; `{unread}` | |
| POST | `/notifications/{id}/read` ; POST `/notifications/read-all` | tous | → 204 | 404 |

### 3.23 `health`
| Méthode | Chemin | Rôle | Réponse |
|---|---|---|---|
| GET | `/api/health` | pub | `{status: ok}` (liveness, sans dépendances) |
| GET | `/api/ready` | pub (ou réseau interne) | `{db, redis, storage}` → 200/503 (readiness ; aucun détail de version ni secret) |

## 4. Schémas partagés (extraits)

```text
AIFeedback   = {category: correct|grammar|lexical|syntax|less_natural, original_span: str,
                correction: str, explanation_fr: str, natural_alternative: str|null,
                notion: {id, front}|null}
ExerciseIn   = {usage, type, skill, prompt: PromptByType, answer_key: AnswerKeyByType,
                difficulty: 1..5, points: 1..10, notion_ids?: [uuid]}
PromptByType = mcq: {question, options:[{id,text}], multiple: bool}
             | fill_blank: {text_with_gaps: "I ___ to school", gaps:[{id}]}
             | matching: {left:[{id,text}], right:[{id,text}]}
             | ordering: {items:[{id,text}]}
             | short_answer: {question}
             | free_text: {instruction, min_words?, target_notion_ids?}
             | listening_mcq: {tts_text_ref, question, options}
             | flashcard: {front, back}
Card         = {learner_notion_id, kind, front, back, examples, status, due_at}
HistoryEntry = {id, type, occurred_at, language_code, title, score: number|null, link: str}
```

## 5. Génération du client
- FastAPI expose `/api/v1/openapi.json` (désactivé en production publique, exporté au build).
- `pnpm --filter api-client generate` → `packages/api-client` (types + fonctions), consommé par `apps/web` via TanStack Query.
- La CI échoue si le client généré diffère du client committé (contrat synchronisé).
