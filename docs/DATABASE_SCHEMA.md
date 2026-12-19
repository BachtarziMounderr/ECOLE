# Modèle de données — Lingua AI

> SGBD : PostgreSQL 16+. ORM : SQLAlchemy 2 (async). Migrations : Alembic.
> Décisions de référence : DEC-006, DEC-010, DEC-024, DEC-030, DEC-039 (`docs/DECISIONS.md`).

## 1. Conventions

- Clés primaires `id UUID` (UUID v7 générés par l'application → triables dans le temps, générables hors-ligne côté client pour les événements).
- Horodatages `TIMESTAMPTZ` en UTC : `created_at`, `updated_at` (trigger), `deleted_at` pour la suppression logique quand nécessaire.
- Noms de tables au pluriel, `snake_case`. Énumérations PostgreSQL natives pour les valeurs stables, `TEXT + CHECK` pour celles susceptibles d'évoluer.
- **Toute table de données d'école porte `school_id NOT NULL`** et une politique RLS (§6). Les tables « personnelles » de l'élève portent `user_id`.
- Clés étrangères composites `(school_id, id)` sur les tables d'école pour **garantir par contrainte** qu'une ressource ne référence jamais une ressource d'une autre école (ex. `class_enrollments(school_id, class_id) → classes(school_id, id)`).
- `citext` pour les e-mails ; `pgcrypto`/génération applicative pour les jetons ; seuls les **hachés** des secrets sont stockés.

## 2. Vue d'ensemble

```mermaid
erDiagram
    SCHOOLS ||--o{ USERS : "staff (admin/teacher)"
    SCHOOLS ||--o{ SCHOOL_MEMBERSHIPS : has
    USERS ||--o{ SCHOOL_MEMBERSHIPS : "student in"
    SCHOOLS ||--o{ CLASSES : has
    CLASSES ||--o{ CLASS_TEACHERS : taught_by
    CLASSES ||--o{ GROUPS : splits_into
    CLASSES ||--o{ CLASS_ENROLLMENTS : enrolls
    GROUPS ||--o{ GROUP_MEMBERS : contains
    SCHOOLS ||--o{ INVITATION_CODES : issues
    COURSES ||--o{ LESSONS : ordered
    LESSONS ||--o{ LESSON_BLOCKS : content
    LESSONS ||--o{ EXERCISES : practice_and_assessment
    COURSES ||--o{ COURSE_ASSIGNMENTS : assigned_to
    LESSONS ||--o{ LESSON_PROGRESS : per_learner
    EXERCISES ||--o{ EXERCISE_ATTEMPTS : answered
    NOTIONS ||--o{ LEARNER_NOTIONS : srs_state
    LEARNER_NOTIONS ||--o{ NOTION_SOURCES : provenance
    LEARNER_NOTIONS ||--o{ REVIEW_EVENTS : history
    USERS ||--o{ LEARNER_LANGUAGES : learns
    USERS ||--o{ CONVERSATIONS : has
    SITUATIONS ||--o{ CONVERSATIONS : frames
    CONVERSATIONS ||--o{ CONVERSATION_MESSAGES : contains
    CONVERSATION_MESSAGES ||--o{ MESSAGE_FEEDBACK : corrected_by
```

## 3. Identité, écoles, organisation

### `users`
| Colonne | Type | Notes |
|---|---|---|
| id | uuid PK | |
| role | enum `user_role` (`super_admin`,`school_admin`,`teacher`,`student`) | un compte = un rôle (DEC-006) |
| school_id | uuid FK schools NULL | **obligatoire** si role ∈ {school_admin, teacher}, NULL sinon (CHECK) ; immuable |
| email | citext UNIQUE NOT NULL | |
| username | citext UNIQUE NULL | identifiant choisi (§26) |
| password_hash | text NULL | Argon2id ; NULL tant que non activé |
| temp_password_hash | text NULL | §24, DEC-034 |
| temp_password_expires_at | timestamptz NULL | |
| must_change_password | bool default false | |
| status | enum (`pending_activation`,`active`,`suspended`,`deleted`) | |
| email_verified_at | timestamptz NULL | |
| first_name, last_name | text | |
| birth_date | date NULL | élèves autonomes (DEC-040) |
| guardian_consent_at | timestamptz NULL | mineurs |
| guardian_email | citext NULL | |
| ui_locale | text default 'fr' | |
| timezone | text default 'Africa/Algiers' | |
| mfa_totp_secret_enc | bytea NULL | chiffré (clé applicative) |
| mfa_enabled_at | timestamptz NULL | |
| failed_login_count, locked_until | int, timestamptz | |
| last_login_at | timestamptz | |
| deleted_at | timestamptz NULL | suppression de compte : anonymisation (e-mail → `deleted+<id>@invalid`, noms effacés, hash supprimé), purge des conversations et du P2 ; les résultats P1 restent rattachés à l'identifiant anonymisé pour les statistiques d'école (DEC-053) |

### `refresh_tokens`
`id, user_id, family_id, token_hash UNIQUE, expires_at, revoked_at, replaced_by_id, user_agent, ip_hash, created_at`.

### `mfa_recovery_codes`
`id, user_id, code_hash, used_at, created_at` — 10 codes à usage unique générés à l'activation TOTP.

### `account_requests` (droits loi 18-07)
`id, user_id, kind enum(data_export, deletion), status enum(queued, processing, completed, failed), result_object_key NULL (export JSON chiffré, lien expirant 7 j), requested_at, completed_at`.

> Clés d'idempotence HTTP (`Idempotency-Key`) : Redis, TTL 24 h (pas de table). Appareils de synchronisation : `device_id` porté par chaque événement (`review_events`, `exercise_attempts.client_event_id`), pas de table dédiée au MVP.

### `one_time_tokens`
`id, user_id, purpose enum(email_verification, password_reset), token_hash UNIQUE, expires_at, used_at`.

### `schools`
`id, name, slug UNIQUE, status enum(active, suspended, archived), country default 'DZ', timezone, contact_email, settings jsonb, created_by, created_at`.
`settings` : options MVP de l'école (ex. langues proposées, rétention, logo optionnel). Les seuils pédagogiques restent globaux (DEC-020).

### `languages` (référentiel global)
`code PK (ISO 639-1: en, de, …), name_fr, native_name, is_active, tts_voice_default`.

### `cefr_levels` (référentiel global)
`code PK (A1…C2), rank smallint, label_fr, description_fr`.

### `school_languages`
`school_id, language_code, is_active` — PK (school_id, language_code).

### `school_memberships` (élèves ↔ écoles)
`id, school_id, user_id (role=student), status enum(active, left, suspended), joined_via enum(admin_created, csv_import, invitation_code, teacher_created), invitation_code_id NULL, created_by, joined_at, left_at, student_number NULL, guardian_consent_attested_by NULL, guardian_consent_attested_at NULL` — UNIQUE(school_id, user_id).

### `teacher_permissions`
`school_id, teacher_id, permission text CHECK IN ('students.create','students.import_csv','students.invite','content.publish_school'), granted_by, granted_at` — PK (teacher_id, permission).

### `classes`
`id, school_id, name, language_code, cefr_level, description, academic_year text NULL, status enum(active, archived), created_by, created_at` — UNIQUE(school_id, id).

### `class_teachers`
`school_id, class_id, teacher_id, assigned_by, assigned_at` — PK (class_id, teacher_id) ; FK composites (school_id, class_id), (school_id, teacher_id) via `users(school_id,id)`.

### `groups`
`id, school_id, class_id, name, created_at`.

### `class_enrollments`
`id, school_id, class_id, user_id, status enum(active, left), enrolled_via, enrolled_at, left_at` — UNIQUE(class_id, user_id).

### `group_members`
`school_id, group_id, user_id` — PK (group_id, user_id) ; l'élève doit être inscrit à la classe du groupe (contrôle applicatif + trigger).

### `invitation_codes` (§27, DEC-005)
`id, school_id, class_id NOT NULL, group_id NULL, code text UNIQUE (12 car. base32 sans ambiguïté), expires_at, max_uses int, use_count int default 0, is_active bool, created_by, created_at, deactivated_at, replaced_by_id NULL` + CHECK `use_count <= max_uses`.
### `invitation_code_uses`
`id, invitation_code_id, user_id, used_at, ip_hash` — consommation transactionnelle (`UPDATE … SET use_count = use_count + 1 WHERE id = … AND is_active AND expires_at > now() AND use_count < max_uses RETURNING`).

### `csv_imports` (§25)
`id, school_id, uploaded_by, file_object_key, status enum(uploaded, validated, has_errors, confirmed, processing, completed, failed), total_rows, valid_rows, error_rows, report jsonb (erreurs par ligne/colonne), created_at, confirmed_at, completed_at`.

## 4. Contenu pédagogique

### `courses` (DEC-010)
| Colonne | Notes |
|---|---|
| id | |
| scope | enum `content_scope` : `global` (bibliothèque Super-Admin), `school` (partagé école), `class` (personnel/classe du professeur) |
| school_id NULL | NULL ssi scope = global |
| owner_id | auteur (super_admin, school_admin ou teacher) |
| language_code, cefr_level | |
| title, description, cover_object_key NULL | |
| sequential_unlock bool default true | DEC-020 |
| status | enum `publication_status` : `draft`, `published`, `archived` |
| source_course_id NULL | copie d'un cours global par une école (DEC-004, A7) |
| published_at | |

### `school_library_access`
`course_id (scope=global), school_id, granted_by, granted_at` — mise à disposition de la bibliothèque globale (§35).

### `course_assignments`
`id, school_id, course_id, class_id, group_id NULL, assigned_by, assigned_at` — un professeur n'affecte qu'à ses classes ; un cours `school` peut être affecté par tout enseignant autorisé (§11).

### `lessons`
`id, course_id, position int, title, objective text, estimated_minutes, status, created_at` — UNIQUE(course_id, position) DEFERRABLE.

### `lesson_blocks` (§12 : objectif, contenu, exemples)
`id, lesson_id, position, kind enum(text, example, vocabulary_list, document, audio_tts), body jsonb (texte riche sanitisé / liste de mots / référence document), created_at`.

### `documents` (PDF des enseignants, DEC-003)
`id, school_id NULL, owner_id, object_key, original_filename, mime_type, size_bytes, sha256, page_count, extraction_status enum(pending, done, failed, no_text), extracted_text text, created_at`. Limite : PDF ≤ 20 Mo, 100 pages ; PDF scannés sans texte → `no_text` (OCR = évolution).

### `exercises` (DEC-025)
| Colonne | Notes |
|---|---|
| id, lesson_id | |
| usage | enum : `practice`, `assessment`, `reinforcement`, `placement` (placement → `lesson_id` NULL, lié à `placement_items`) |
| type | enum `exercise_type` : `mcq`, `fill_blank`, `matching`, `ordering`, `short_answer`, `free_text`, `listening_mcq`, `flashcard` |
| skill | enum `skill` : `vocabulary`, `grammar`, `reading`, `listening`, `writing` (DEC-013) |
| prompt | jsonb (schéma par type, validé Pydantic) |
| answer_key | jsonb (jamais envoyé au client avant réponse, sauf dans le paquet hors-ligne pour les exercices d'**entraînement** — jamais d'évaluation ; tout résultat est recorrigé par le serveur, DEC-056) |
| difficulty | smallint 1–5 |
| points | smallint default 1 |
| origin | enum : `manual`, `ai_generated`, `imported` |
| review_status | enum : `draft`, `published` (DEC-026) |
| position | |

### `exercise_notions`
`exercise_id, notion_id` — notions évaluées par l'exercice (sert au renforcement ciblé et aux erreurs fréquentes).

### `ai_generation_jobs`
`id, school_id NULL, requested_by, lesson_id, source_document_id NULL, kind enum(exercises, flashcards, notions), status enum(queued, running, succeeded, failed), params jsonb, result_summary jsonb, provider, model, prompt_version, error_code, created_at, finished_at`.

## 5. Apprentissage

### `learner_languages` (§22)
`id, user_id, language_code, level cefr NULL (à définir : test ou A1), level_source enum(placement, school, complete_beginner, level_change) NULL, path_school_enabled bool, path_communication_enabled bool, started_at, last_activity_at, placement_note, archived_at NULL, reinforcement_level NULL, reinforcement_until NULL` — UNIQUE(user_id, language_code).

### `level_proposals` (§21, DEC-021, DEC-073)
`id, user_id, language_code, path learning_path(school, communication), direction enum(up, reinforce_lower), from_level, to_level, window_avg float, window_size smallint, status enum(pending, accepted, declined, expired), outcome enum(level_up, reinforcement, level_down) NULL, created_at, decided_at NULL` — index unique partiel : une seule proposition `pending` par (user_id, language_code, path). La fenêtre n'est pas stockée : elle est recalculée à partir des activités postérieures à la dernière décision. RLS propriétaire.

### `level_changes` (§21, REQ-LVL-006, DEC-073)
`id, user_id, language_code, from_level, to_level, reason enum(proposal_up, proposal_down), proposal_id NULL (SET NULL), changed_at` — historique append-only du niveau personnel. RLS propriétaire (lecture professeur P1 en Phase 12 par fonctions dédiées).

### `notion_lapses` (§32, REQ-HIST-004, DEC-074)
`id, user_id, learner_notion_id (CASCADE), review_event_id UNIQUE, occurred_at` — une ligne par oubli (le compteur `lapses` de la notion augmente pendant la projection) : alimente « notion oubliée » dans l'historique et les oublis vus par le professeur. RLS propriétaire (lecture, insertion).

`learner_languages` reçoit `reinforcement_level NULL, reinforcement_until NULL` : renforcement ciblé du niveau inférieur accepté (DEC-012), sans changer `level`.

### `placement_sessions` (§19, DEC-027, DEC-070)
`id, user_id, language_code, status(in_progress, completed, abandoned), bank_version, current_level, block_keys jsonb, results jsonb {niveau: taux}, answers jsonb, result_level NULL, applied bool, started_at, finished_at` — index unique partiel : une seule session `in_progress` par (user_id, language_code). RLS propriétaire. Les items et corrigés sont dans la banque versionnée du code (`app/modules/learning/placement_bank.py`) : pas de table `placement_items` au MVP.

### `lesson_progress`
`id, user_id, lesson_id, school_id NULL (contexte de classe), status enum(locked, available, in_progress, validated, needs_reinforcement), best_score numeric(5,2), last_score, attempts int, validated_at, updated_at` — UNIQUE(user_id, lesson_id).

### `assessment_attempts`
`id, user_id, lesson_id, school_id NULL, status enum(in_progress, scored, pending_ai_scoring), score numeric(5,2) NULL, pass_threshold numeric(5,2) (seuil en vigueur au moment de la tentative), passed bool NULL, started_at, submitted_at, scored_at, client_event_id uuid UNIQUE NULL (idempotence des renvois ; les évaluations sont en ligne uniquement, DEC-056)`.
`pending_ai_scoring` : évaluation contenant du `free_text` soumise alors que l'IA est indisponible → notée par un job de reprise ; `lesson_progress` reste `in_progress` en attendant.

### `exercise_attempts`
`id, user_id, exercise_id, assessment_attempt_id NULL, school_id NULL, context enum(practice, assessment, reinforcement, ai_practice, offline_practice), answer jsonb, is_correct bool NULL (NULL = correction IA en attente), score numeric(5,4), response_time_ms int, hint_used bool, ai_feedback jsonb NULL, client_event_id uuid UNIQUE NULL, answered_at (heure client), received_at`.

### `notions` (catalogue, DEC-024)
`id, language_code, kind enum(vocabulary, expression, grammar_rule, concept, sentence_structure, natural_phrasing, error_pattern), normalized_key text, scope content_scope, school_id NULL, owner_id NULL (notion personnelle d'un élève issue du P2), front text, back text, explanation text, examples jsonb, cefr_level NULL, base_difficulty smallint 1–5, created_at` — UNIQUE(language_code, scope, coalesce(school_id), coalesce(owner_id), normalized_key).

### `learner_notions` (état SRS, §17-18) — implémentée (DEC-071)
`id, user_id, notion_id, language_code, status enum(new, learning, review, mastered, fragile, suspended), easiness float, interval_days float, repetitions int, lapses int, error_count int, due_at timestamptz, last_reviewed_at, first_seen_at, suspended_at NULL, engine_state jsonb (erreurs/oublis récents, série, dernière issue), state_version bigint (séquence globale learner_notions_state_version_seq)` — UNIQUE(user_id, notion_id) ; index (user_id, language_code, due_at). Projection recalculée par rejeu complet des événements de la notion.

### `notion_sources` (provenance, §18)
`id, learner_notion_id, user_id, source_type enum(lesson, exercise, flashcard_deck, conversation, correction, ai_practice), source_id uuid, path enum(school, communication), school_id NULL (SET NULL), label, created_at` — UNIQUE(learner_notion_id, source_type, source_id).

### `review_events` (append-only, DEC-039)
`id uuid (client), user_id, learner_notion_id, source enum(lesson, training, flashcard, correction, conversation), exercise_type, correct, partial_score, response_time_ms, hint_used, self_rating NULL, signal NULL, grade smallint 0–5 (CHECK), outcome, reviewed_at (horloge client bornée à [reçu − 30 j, reçu + 5 min]), received_at, clock_adjusted, device_id` — jamais modifiés (RLS : lecture + insertion seulement) ; l'état `learner_notions` est une projection recalculable.

## 6. Parcours 2

### `situations` (§15)
`id, category enum situation_category(daily_life, travel, work, general_communication), slug UNIQUE, title_fr, objective_fr, scenario text (rôle et objectif pour l'IA, en anglais), min_level, max_level (FK cefr_levels), keywords jsonb (pont P1 → P2), scope content_scope, school_id NULL (CHECK portée ↔ école), is_active, created_at`. RLS : lecture par tout utilisateur authentifié (globales, ou de son école) ; écriture plateforme seulement. Bibliothèque de 20 situations : `app/seeds/situations.py` (insertion idempotente par slug).

### `conversations`
`id, user_id, language_code, situation_id NULL (SET NULL), level_snapshot, target_notion_ids jsonb (learner_notions du pont), target_usage jsonb {learner_notion_id: pire signal}, recommended_reason, status enum(active, completed, abandoned), summary NULL (mémoire roulante DEC-037), summarized_messages, user_turns, evaluated_utterances, correct_utterances, score float NULL (backend, DEC-022), goal_reached, provider, model, prompt_version, started_at, last_activity_at, ended_at, purge_after date`. RLS propriétaire.

### `conversation_messages`
`id, conversation_id (CASCADE), user_id, role enum(user, assistant), client_id NULL (UNIQUE avec user_id : idempotence d'envoi), content, evaluable, wrote_in_target_language, new_expressions jsonb, safety_flag, created_at`. Purgés après `conversation_retention_months` (12, DEC-042) par une tâche nocturne ; la ligne `conversations` (score, dates) reste. RLS propriétaire.

### `message_feedback` (§7, mission §10)
`id, message_id NULL, conversation_id NULL, user_id, category enum feedback_category(correct, grammar, lexical, syntax, less_natural), original_span, correction, explanation_fr, natural_alternative, notion_id NULL (notion personnelle créée), severity, created_at` — uniquement des corrections **validées** par le backend. Supprimés avec la conversation par l'élève. RLS propriétaire.

### `learner_error_stats` (erreurs récurrentes)
`id, user_id, notion_id, language_code, path (school | communication), occurrences, recent jsonb (horodatages des 30 derniers jours, 20 au plus), last_occurred_at` — UNIQUE (user_id, notion_id, path). Alimentée par les réponses P1 < 50 %, les corrections de réponses libres et les erreurs de conversation ; récurrente à partir de 3 occurrences en 30 jours. RLS propriétaire (lecture professeur P1 en Phase 12, DEC-007).

## 7. IA, notifications, audit, paramètres

### `ai_usage`
`id, user_id NULL, school_id NULL, feature enum(conversation, correction, generation, placement, tts), provider, model, input_tokens, output_tokens, characters, estimated_cost_micros bigint, latency_ms, status enum(ok, error, timeout, fallback), created_at`.

### `push_subscriptions`
`id, user_id, endpoint UNIQUE, p256dh, auth, user_agent, created_at, last_success_at, failure_count`. RLS propriétaire ; `release_push_endpoint(endpoint)` (SECURITY DEFINER) retire le point d'envoi d'un autre compte quand ce navigateur est abonné par un nouveau compte.

### `notification_preferences`
`user_id PK, daily_reminder_enabled, reminder_local_time time default '18:00', push_enabled, updated_at` (le centre in-app est toujours actif, DEC-076). RLS propriétaire.

### `notifications`
`id, user_id, kind enum(daily_reviews, new_communication_activity, level_proposal, system), title, body, data jsonb, read_at, sent_push_at, created_at`.

### `audit_logs`
`id, actor_id NULL, actor_role, school_id NULL, action text (ex. 'student.create', 'csv.confirm', 'invitation.regenerate', 'auth.login_failed'), target_type, target_id, metadata jsonb (sans secrets/PII inutiles), ip_hash, created_at`. Append-only (révocation UPDATE/DELETE au rôle applicatif).

### `platform_settings`
`key PK, value jsonb, updated_by, updated_at`. Clés initiales : `lesson_pass_threshold=70`, `level_up_threshold=90`, `level_down_threshold=50`, `level_window_lessons=5`, `level_window_conversations=3`, `bridge_lookback_days=14`, `ai_daily_messages_per_user=60`, `conversation_retention_months=12`, `srs.*` (paramètres du moteur, liste complète dans `docs/SRS_ALGORITHM.md` §3), `tts.max_chars`.

## 8. Row-Level Security (défense en profondeur)

À chaque transaction, la couche d'accès exécute `SET LOCAL app.user_id`, `app.role`, `app.school_id` (staff) ou `app.student_school_ids` (élève).
- Tables d'école (`classes`, `groups`, `class_*`, `invitation_codes`, `csv_imports`, `teacher_permissions`, `school_memberships`, `course_assignments`, cours `scope≠global`) : `USING (current_setting('app.role') = 'super_admin' OR school_id = current_setting('app.school_id')::uuid OR (app.role='student' AND school_id = ANY(app.student_school_ids)))` — affiné par table (un élève ne lit pas les codes d'invitation).
- Tables personnelles (`learner_*`, `review_events`, `conversations*`) : `user_id = app.user_id` pour l'élève ; lecture staff via fonctions SQL `SECURITY DEFINER` dédiées aux tableaux de suivi (périmètre classe), jamais d'accès direct.
- Fonctions de suivi (Phase 12, DEC-074) : `app_can_follow_class(classe)` (admin de l'école de la classe, ou professeur affecté à une classe active), puis `follow_class_students`, `follow_class_lessons`, `follow_lesson_progress`, `follow_assessments`, `follow_exercise_attempts`, `follow_class_notions`, `follow_notion_events` (événements hors conversation, rejoués par le backend : DEC-075), `follow_reviews` (événements de conversation exclus), `follow_level_history` (Parcours 1 seulement), `follow_levels` (niveau d'avant les changements du Parcours 2) — `SECURITY DEFINER`, `search_path = pg_catalog, public, pg_temp`, exécutables par le seul rôle applicatif, chacune limitée aux élèves inscrits et aux leçons affectées à la classe ; rien du Parcours 2.
- Le rôle de migration (propriétaire) est distinct du rôle applicatif (`lingua_app`, sans `BYPASSRLS`). Les jobs arq fixent explicitement le contexte.
- La RLS **ne remplace pas** les contrôles applicatifs (DEC-030) ; elle garantit qu'un oubli de filtre ne fuit pas de données.

## 9. Index principaux
- `learner_notions (user_id, language_code, due_at)` — file de révisions.
- `review_events (learner_notion_id, reviewed_at)` — rejeu.
- `exercise_attempts (school_id, exercise_id)`, `(user_id, answered_at)`.
- `class_enrollments (user_id) WHERE status='active'`.
- `conversation_messages (conversation_id, created_at)`.
- `audit_logs (school_id, created_at)`.
