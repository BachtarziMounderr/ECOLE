# Matrice de traçabilité des exigences — Lingua AI

> Sources : CDC = `docs/source/CAHIER_DES_CHARGES_V1.txt` (§1–§45) · DEC = `docs/DECISIONS.md` · Mission = cahier de mission du PO (§8.1–8.4, §9, §10, §11, §15).
> Statuts : `Non commencé` · `En cours` · `Implémenté` · `Testé` · `Validé` · `Bloqué`.
> Priorités : **MVP-Must** (bloquant pour la livraison MVP) · **MVP-Should** (attendu au MVP, dégradable avec accord PO) · **Futur** (§42, hors MVP).
> Les identifiants `REQ-<AREA>-9xx` désignent les fonctionnalités futures.
> Règle : un ID n'est jamais réutilisé ; une exigence abandonnée passe en statut `Retirée (DEC-xxx)`.

Chemins de tests : `api/…` = `apps/api/tests/…` ; `web/…` = `apps/web/src/**/__tests__/…` ; `e2e/…` = `apps/web/e2e/…`.

---

## GEN — Vision et principes

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-GEN-001 | §1, §43, §45 | La boucle pédagogique Apprendre → Pratiquer → Évaluer → Mémoriser → Réviser → Réutiliser → Identifier les difficultés → Adapter est opérationnelle de bout en bout | Élève | MVP-Must | REQ-P1-001, REQ-SRS-001, REQ-P2-003, REQ-BRG-001, REQ-LVL-001 | Un scénario E2E enchaîne leçon → évaluation → notion en SRS → révision → conversation réutilisant la notion → erreur détectée → renforcement proposé | Non commencé | — | e2e/full-learning-loop.spec.ts |
| REQ-GEN-002 | §1 | Deux publics : élèves d'écoles et apprenants autonomes | Élève | MVP-Must | REQ-AUTH-002, REQ-INV-006, REQ-ADM-002 | Un élève d'école et un autonome peuvent chacun s'inscrire/être inscrits et apprendre | Non commencé | — | e2e/student-autonomous-signup.spec.ts, e2e/student-school-first-login.spec.ts |
| REQ-GEN-003 | §2 | Les 10 objectifs du projet sont couverts par des exigences fonctionnelles traçables | Tous | MVP-Must | (toutes) | Chaque objectif §2 est rattaché à ≥ 1 ID MVP-Must (table de couverture en fin de document) | Non commencé | — | revue documentaire |
| REQ-GEN-004 | §3.2 | Le Parcours 2 n'est pas un réseau social : aucune communication entre utilisateurs | Élève | MVP-Must | — | Aucun endpoint ni écran ne permet d'envoyer un message à un autre utilisateur ni de voir le profil d'un autre élève | Non commencé | — | api/rbac/test_no_peer_access.py |
| REQ-GEN-005 | §3.1 | L'application complète le cours présentiel et ne remplace pas le professeur | Prof, Élève | MVP-Should | REQ-CNT-008, REQ-TCH-001 | Le P1 se fonde sur les contenus des classes ; le professeur garde la maîtrise des contenus d'évaluation | Non commencé | — | revue fonctionnelle |
| REQ-GEN-006 | §44 | Les activités visent le rappel actif et la réutilisation (pas seulement la reconnaissance) | Élève | MVP-Must | REQ-SRS-008, REQ-BRG-001 | Les flashcards exigent un rappel avant révélation ; des exercices de production (fill_blank, short_answer, free_text) existent pour chaque type de notion | Non commencé | — | api/domain/test_exercise_types.py |
| REQ-GEN-007 | §45 | Le tableau de bord élève exprime : à apprendre, risque d'oubli, à réviser aujourd'hui, comment l'utiliser | Élève | MVP-Must | REQ-PROG-009, REQ-SRS-011, REQ-BRG-006 | Le tableau de bord affiche la prochaine leçon, les notions à risque, le nombre de révisions dues et une situation recommandée | Non commencé | — | e2e/student-dashboard.spec.ts |

## AUTH — Authentification et compte

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-AUTH-001 | §36, §39, Mission 8.1–8.4 | Connexion par e-mail ou identifiant + mot de passe, pour tous les rôles | Tous | MVP-Must | REQ-SEC-001 | Des identifiants valides ouvrent une session (cookies httpOnly) ; des identifiants invalides renvoient un message générique ; redirection vers l'espace du rôle | Testé | apps/api/app/modules/identity/service.py, apps/api/app/modules/identity/router.py, apps/web/src/routes/login.tsx, apps/web/src/features/auth/session.ts | apps/api/tests/integration/test_auth.py, apps/web/e2e/auth.spec.ts (connexion par rôle, mauvais mot de passe) |
| REQ-AUTH-002 | §26 | Inscription autonome : identifiant choisi, e-mail, mot de passe | Élève autonome | MVP-Must | REQ-AUTH-003 | Unicité de l'e-mail et de l'identifiant ; politique de mot de passe (≥ 10 caractères, non compromis connu) ; compte en `pending_activation` tant que l'e-mail n'est pas vérifié | Testé | apps/api/app/modules/identity/service.py, apps/web/src/routes/signup.tsx | apps/api/tests/integration/test_auth.py, apps/web/e2e/auth.spec.ts (inscription autonome → e-mail → connexion) |
| REQ-AUTH-003 | DEC-033 | Vérification de l'e-mail à l'inscription autonome (lien à usage unique) | Élève autonome | MVP-Must | REQ-NFR-013 | Lien valable 24 h, à usage unique, haché en base ; renvoi possible et limité en débit | Testé | apps/api/app/modules/identity/service.py, apps/web/src/routes/verify-email.tsx | apps/api/tests/integration/test_auth.py, apps/web/e2e/auth.spec.ts (lien Mailpit) |
| REQ-AUTH-004 | §24 | Première connexion avec identifiants temporaires → création du mot de passe personnel → vérification des informations → accès à l'espace | Élève d'école | MVP-Must | REQ-AUTH-005, REQ-RBAC-007 | Avec `must_change_password`, seuls les endpoints de changement de mot de passe et de profil sont accessibles ; après changement, l'élève confirme ses informations puis arrive sur son tableau de bord | Testé | apps/api/app/modules/identity/service.py, apps/web/src/routes/first-login.tsx | apps/api/tests/integration/test_auth.py::test_temporary_password_first_login_flow, apps/api/tests/integration/test_auth_hardening.py (E2E école en Phase 5) |
| REQ-AUTH-005 | §24 | E-mail de bienvenue avec identifiant, mot de passe temporaire et informations de connexion | Élève d'école | MVP-Must | REQ-NFR-013 | Envoyé à la création manuelle ou CSV ; contient l'URL de connexion, l'identifiant et le mot de passe temporaire ; visible dans Mailpit en dev | En cours | apps/api/app/modules/identity/accounts.py (bienvenue + mot de passe temporaire : admins d'école ; élèves/profs en Phase 5) | apps/api/tests/integration/test_platform.py, apps/web/e2e/platform.spec.ts (e-mail Mailpit) |
| REQ-AUTH-006 | DEC-034 | Mot de passe temporaire durci : ≥ 12 caractères aléatoires, haché, expiration 7 jours, invalidé après usage, réémission par l'admin | Admin, Élève | MVP-Must | REQ-AUTH-004 | Un mot de passe temporaire expiré est refusé ; la réémission invalide le précédent et est auditée | En cours | apps/api/app/modules/identity/service.py, app/core/security/passwords.py (réémission admin : Phase 5) | apps/api/tests/integration/test_auth.py::test_expired_temporary_password_is_refused |
| REQ-AUTH-007 | DEC-033 | Mot de passe oublié : lien de réinitialisation à usage unique (30 min) | Tous | MVP-Must | REQ-NFR-013 | Réponse identique que l'e-mail existe ou non ; lien unique ; toutes les sessions sont révoquées après réinitialisation | Testé | apps/api/app/modules/identity/service.py, apps/web/src/routes/forgot-password.tsx, apps/web/src/routes/reset-password.tsx | apps/api/tests/integration/test_auth.py, apps/web/e2e/auth.spec.ts (réponse uniforme) |
| REQ-AUTH-008 | DEC-033 | Jeton d'accès de 15 min + refresh token rotatif avec détection de réutilisation ; déconnexion | Tous | MVP-Must | — | La réutilisation d'un refresh token révoque toute la famille ; la déconnexion révoque le refresh token | Testé | apps/api/app/modules/identity/service.py, apps/api/app/modules/identity/router.py, app/core/security/tokens.py | apps/api/tests/integration/test_auth.py::test_refresh_rotates_and_detects_reuse, test_logout_revokes_refresh_token |
| REQ-AUTH-009 | DEC-033 | TOTP obligatoire pour le Super-Admin, optionnel pour l'admin d'école | Super-Admin, Admin | MVP-Must | REQ-AUTH-001 | Le Super-Admin ne peut accéder à `/platform` sans TOTP enrôlé et vérifié ; codes de secours fournis | Testé | apps/api/app/modules/identity/service.py, apps/api/app/modules/identity/router.py, apps/web/src/routes/mfa.tsx | apps/api/tests/integration/test_auth.py, apps/web/e2e/auth.spec.ts (enrôlement TOTP + codes de secours + vérification) |
| REQ-AUTH-010 | DEC-033 | Verrouillage progressif après échecs + limitation de débit sur la connexion | Tous | MVP-Must | REQ-SEC-006 | Après 5 échecs : délai croissant ; tentatives auditées | Testé | apps/api/app/modules/identity/service.py, apps/api/app/core/rate_limit.py (DEC-058) | apps/api/tests/integration/test_auth.py, apps/api/tests/integration/test_auth_hardening.py |
| REQ-AUTH-011 | Mission 8.1 | Paramètres du compte : profil, mot de passe, langue d'interface, préférences de notification, déconnexion de tous les appareils, suppression du compte | Tous (élève surtout) | MVP-Must | REQ-NOTIF-006, REQ-PRIV-004 | Chaque paramètre est persistant et appliqué ; le changement de mot de passe exige l'ancien | Non commencé | — | api/me/test_settings.py, e2e/student-settings.spec.ts |

## ONB — Onboarding et choix des parcours

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-ONB-001 | §26, §36 | Choix d'une ou plusieurs langues pendant l'onboarding | Élève | MVP-Must | REQ-LANG-001 | Seules les langues actives (en, de) sont proposées ; ≥ 1 langue obligatoire | Testé | apps/api/app/modules/learning/onboarding.py, apps/web/src/routes/app/onboarding.tsx | apps/api/tests/integration/test_onboarding.py::test_languages_and_complete_beginner, apps/web/e2e/auth.spec.ts (inscription → onboarding → test → mes langues) |
| REQ-ONB-002 | §26, §36, DEC-009 | Choix des parcours par langue : P2, et P1 lorsqu'il est disponible | Élève | MVP-Must | REQ-ONB-007 | `path_school_enabled` / `path_communication_enabled` enregistrés par langue ; modifiables ensuite | Testé | apps/api/app/modules/learning/onboarding.py (add_language, update_language), apps/web/src/features/learn/languages.tsx | apps/api/tests/integration/test_onboarding.py::test_languages_and_complete_beginner, test_the_library_follows_language_and_level |
| REQ-ONB-003 | §4, §36 | Utilisation simultanée des deux parcours pour une même langue | Élève | MVP-Must | REQ-ONB-002 | Un élève avec les deux parcours accède aux deux espaces pour la même langue, avec un seul état SRS | En cours | Choix des deux parcours enregistré par langue (DEC-070) ; espace P2 en Phase 10, SRS commun en Phase 9 | apps/api/tests/integration/test_onboarding.py::test_languages_and_complete_beginner |
| REQ-ONB-004 | §24 | Élève d'école : le niveau attribué par l'école sert de niveau initial ; pas de test obligatoire | Élève d'école | MVP-Must | REQ-ORG-004 | Après la première connexion, `learner_languages.level` = niveau de la classe, `level_source = school` ; le test reste proposé en option | Testé | apps/api/app/modules/school/enrollment.py, apps/api/app/modules/learning/onboarding.py (managed_by_school) | apps/api/tests/integration/test_school.py, apps/api/tests/integration/test_onboarding.py::test_a_school_student_follows_the_school_not_the_library |
| REQ-ONB-005 | Mission 8.1 | Parcours d'onboarding guidé : accueil → langues → parcours → test ou A1 → tableau de bord | Élève | MVP-Must | REQ-ONB-001, REQ-PLC-001 | Reprise possible si interrompu ; aucune étape sans issue | Testé | apps/web/src/routes/app/onboarding.tsx, apps/web/src/routes/app/index.tsx (redirection si aucune langue), état dérivé (DEC-070) | apps/web/e2e/auth.spec.ts (inscription → onboarding → test → mes langues) |
| REQ-ONB-006 | DEC-040 | Inscription autonome : date de naissance ; si mineur, consentement du représentant légal obligatoire | Élève autonome | MVP-Must | REQ-PRIV-001 | L'inscription d'un mineur est impossible sans case de consentement cochée (horodatée) | Testé | apps/api/app/modules/identity/service.py, apps/web/src/routes/signup.tsx | apps/api/tests/integration/test_auth.py, apps/web/e2e/auth.spec.ts (a minor must have guardian consent) |
| REQ-ONB-007 | DEC-009 | P1 pour un autonome : disponible si des cours globaux sont publiés pour sa langue et son niveau, sinon affiché « indisponible pour le moment » | Élève autonome | MVP-Must | REQ-CNT-002 | Aucun bouton mort : état explicite avec explication et invitation à saisir un code | Testé | apps/api/app/modules/learning/onboarding.py (school_path), apps/api/app/modules/content/learner.py (_library_courses), migration e2fc8542c030 (learner_library) | apps/api/tests/integration/test_onboarding.py::test_the_library_follows_language_and_level, test_rls_library_and_placement_rows, apps/web/e2e/auth.spec.ts (inscription → onboarding → test → mes langues) |

## INV — Codes d'invitation

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-INV-001 | §27, §29, §40, DEC-005 | Créer un code rattaché à école + classe (+ groupe optionnel) avec durée de validité, nombre maximal d'utilisations et statut actif/inactif | Admin | MVP-Must | REQ-ORG-001 | Code de 12 caractères base32 sans caractères ambigus, unique ; paramètres obligatoires validés | Testé | apps/api/app/modules/school/invitations.py, routes/school/invitations.tsx | apps/api/tests/integration/test_school.py::test_join_with_code_creates_and_enrolls |
| REQ-INV-002 | §27 | Copier un code | Admin | MVP-Must | REQ-INV-001 | Le bouton copie le code (et un lien `/join?code=`) dans le presse-papier avec confirmation | Testé | features/school/invitation-codes.tsx | apps/web/e2e/school.spec.ts |
| REQ-INV-003 | §27 | Désactiver un code | Admin | MVP-Must | REQ-INV-001 | Un code désactivé est refusé immédiatement ; action auditée | Testé | apps/api/app/modules/school/invitations.py | apps/api/tests/integration/test_school.py::test_invalid_codes_are_refused_without_consuming |
| REQ-INV-004 | §27 | Régénérer un code (nouveau code, mêmes paramètres, ancien désactivé) | Admin | MVP-Must | REQ-INV-001 | `replaced_by_id` est renseigné ; l'ancien code est refusé | Testé | apps/api/app/modules/school/invitations.py | apps/api/tests/integration/test_school.py::test_invalid_codes_are_refused_without_consuming |
| REQ-INV-005 | §27 | Un code expiré, épuisé ou inactif ne permet aucune nouvelle intégration | Élève | MVP-Must | REQ-INV-009 | Message d'erreur explicite et non révélateur ; aucune appartenance n'est créée | Testé | apps/api/app/modules/school/invitations.py | apps/api/tests/integration/test_school.py::test_invalid_codes_are_refused_without_consuming |
| REQ-INV-006 | DEC-005 | Inscription par code : création du compte élève + appartenance à l'école + inscription à la classe (et au groupe) | Élève | MVP-Must | REQ-AUTH-002, REQ-ORG-004 | Après inscription avec code et vérification de l'e-mail, l'élève voit sa classe ; `joined_via = invitation_code` | Testé | apps/api/app/modules/school/invitations.py, routes/join.tsx | apps/api/tests/integration/test_school.py::test_join_with_code_creates_and_enrolls, apps/web/e2e/school.spec.ts |
| REQ-INV-007 | DEC-005, DEC-006 | Un élève existant (autonome ou déjà dans une autre école) saisit un code depuis son compte pour rejoindre une classe | Élève | MVP-Must | REQ-INV-006 | Rattachement créé sans nouveau compte ; aucune donnée d'une autre école n'est exposée | Testé | apps/api/app/modules/school/invitations.py, routes/app/index.tsx | apps/api/tests/integration/test_school.py::test_existing_learner_joins_a_class_with_a_code |
| REQ-INV-008 | DEC-005, DEC-035 | Un professeur ayant la permission `students.invite` crée et gère des codes uniquement pour ses classes | Prof | MVP-Must | REQ-RBAC-003 | Création pour une classe non affectée → 404 ; sans permission → 403 | Testé | apps/api/app/modules/school/invitations.py, routes/teach/invitations.tsx | apps/api/tests/integration/test_school.py::test_teacher_with_invite_permission_manages_codes_of_their_classes |
| REQ-INV-009 | DEC-005 | Consommation atomique : pas de dépassement de `max_uses` en cas de concurrence | Système | MVP-Must | — | 20 utilisations concurrentes d'un code limité à 5 → exactement 5 succès | Implémenté | apps/api/app/modules/school/invitations.py (`_consume` : UPDATE conditionnel atomique) | — (pas encore de test de concurrence) |
| REQ-INV-010 | §27 | Liste des codes avec statut, utilisations et expiration ; historique des utilisations | Admin, Prof autorisé | MVP-Should | REQ-INV-001 | Filtrage par classe et par statut ; liste des comptes ayant utilisé le code | Testé | apps/api/app/modules/school/invitations.py (list_codes, list_uses) | apps/api/tests/integration/test_school.py::test_code_usage_history |

## CSV — Import d'élèves

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-CSV-001 | §23, §25, §40 | Import d'une liste d'élèves par CSV (admin, ou professeur ayant `students.import_csv`) | Admin, Prof autorisé | MVP-Must | REQ-RBAC-003 | Upload CSV UTF-8 (BOM toléré), séparateur `,` ou `;` détecté, ≤ 2 Mo / 2 000 lignes | Testé | apps/api/app/modules/school/imports.py, features/school/csv-import.tsx | apps/api/tests/integration/test_school.py::test_csv_import_validates_then_creates_in_the_worker |
| REQ-CSV-002 | §25 | Vérification des colonnes obligatoires | Admin | MVP-Must | REQ-CSV-001 | Colonne manquante → rapport bloquant indiquant la colonne attendue | Testé | apps/api/app/modules/school/imports.py | apps/api/tests/integration/test_school.py::test_csv_upload_rejects_bad_files |
| REQ-CSV-003 | §25 | Détection des doublons dans le fichier et avec la base | Admin | MVP-Must | REQ-CSV-012 | Doublons d'e-mail dans le fichier signalés par ligne ; élève déjà inscrit dans la même classe signalé « déjà inscrit » | Testé | apps/api/app/modules/school/imports.py | apps/api/tests/integration/test_school.py::test_csv_import_validates_then_creates_in_the_worker |
| REQ-CSV-004 | §25 | Vérification des e-mails | Admin | MVP-Must | — | Format RFC validé ; domaine sans MX signalé en avertissement | Testé | apps/api/app/modules/school/imports.py | apps/api/tests/integration/test_school.py::test_csv_import_validates_then_creates_in_the_worker |
| REQ-CSV-005 | §25 | Vérification des classes | Admin | MVP-Must | REQ-ORG-001 | Une classe inconnue ou d'une autre école → erreur ligne | Testé | apps/api/app/modules/school/imports.py | apps/api/tests/integration/test_school.py::test_csv_import_validates_then_creates_in_the_worker |
| REQ-CSV-006 | §25 | Vérification des groupes | Admin | MVP-Must | REQ-ORG-002 | Le groupe doit appartenir à la classe indiquée | Implémenté | apps/api/app/modules/school/imports.py (groupe par nom dans la classe) | — (pas de test dédié aux groupes) |
| REQ-CSV-007 | §25 | Vérification des langues | Admin | MVP-Must | REQ-ORG-005 | La langue doit être active pour l'école et cohérente avec la classe | Implémenté | apps/api/app/modules/school/imports.py (langue = langue de la classe) | — (pas de test dédié) |
| REQ-CSV-008 | §25 | Vérification des niveaux | Admin | MVP-Must | REQ-ORG-006 | Valeur dans A1…C2 | Testé | apps/api/app/modules/school/imports.py | apps/api/tests/integration/test_school.py::test_csv_import_validates_then_creates_in_the_worker |
| REQ-CSV-009 | §25 | Affichage de toutes les erreurs avant validation | Admin | MVP-Must | REQ-CSV-002..008 | Tableau de prévisualisation erreurs/avertissements ligne × colonne ; export du rapport ; confirmation impossible tant qu'il reste des erreurs bloquantes (ou option « ignorer les lignes en erreur ») | Testé | features/school/csv-import.tsx | apps/web/e2e/school.spec.ts |
| REQ-CSV-010 | §25 | Création en masse des comptes après confirmation | Admin | MVP-Must | REQ-AUTH-005 | Job asynchrone par lots transactionnels ; progression visible ; rapport final ; audit `csv.confirm` | Testé | apps/api/app/modules/school/imports.py (process_csv_import) | apps/api/tests/integration/test_school.py::test_csv_import_creates_accounts, ::test_csv_import_rechecks_the_teachers_rights |
| REQ-CSV-011 | Mission §9 | Import CSV sécurisé : taille, type, encodage, neutralisation des injections de formules à l'export, fichier stocké privé | Système | MVP-Must | REQ-SEC-009 | Les cellules commençant par `=+-@` sont neutralisées dans les rapports exportés ; MIME et extension sont vérifiés | Testé | apps/api/app/modules/school/imports.py (neutralize, limites), infra/caddy/Caddyfile | apps/api/tests/integration/test_school.py::test_csv_upload_rejects_bad_files, ::test_csv_import_validates_then_creates_in_the_worker |
| REQ-CSV-012 | DEC-006 | Un e-mail déjà existant rattache le compte existant sans révéler ses autres écoles | Admin | MVP-Must | REQ-TEN-006 | La prévisualisation indique « sera rattaché » sans autre détail ; aucun mot de passe temporaire n'est généré pour un compte actif | Testé | apps/api/app/modules/school/imports.py, enrollment.py | apps/api/tests/integration/test_school.py::test_csv_import_validates_then_creates_in_the_worker |
| REQ-CSV-013 | Implicite §25 | Modèle CSV téléchargeable avec les colonnes attendues | Admin | MVP-Should | — | Fichier modèle et documentation des colonnes accessibles depuis l'écran d'import | Testé | apps/api/app/modules/school/router.py (/imports/template) | apps/api/tests/integration/test_school.py::test_csv_import_validates_then_creates_in_the_worker |
| REQ-CSV-014 | DEC-040 | Attestation de consentement parental à l'import | Admin | MVP-Must | REQ-PRIV-001 | Case d'attestation obligatoire avant confirmation ; horodatage stocké sur les appartenances | Testé | apps/api/app/modules/school/imports.py (confirm), migration c2a7e4f1d9b3 | apps/api/tests/integration/test_school.py::test_csv_import_creates_accounts, apps/web/e2e/school.spec.ts |

## TEN — Multi-écoles et isolation

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-TEN-001 | §28 | Chaque école possède un espace isolé (élèves, enseignants, classes, résultats, contenus) | Tous | MVP-Must | REQ-SA-002 | Toute donnée d'école porte un `school_id` NOT NULL | Non commencé | — | api/tenancy/test_schema_school_id.py |
| REQ-TEN-002 | §28, Mission §9 | Aucun accès aux données privées d'une autre école, même en modifiant les identifiants de la requête (IDOR) | Tous | MVP-Must | REQ-TEN-003, REQ-TEN-004 | Pour chaque endpoint à ressource : un acteur de l'école B ciblant une ressource de A obtient 404 ; test paramétré sur tous les routeurs | Testé | apps/api/app/modules/school/scope.py (404 hors périmètre) | apps/api/tests/integration/test_school.py::test_admin_cannot_reach_another_school |
| REQ-TEN-003 | DEC-030 | Row-Level Security PostgreSQL en défense en profondeur ; rôle applicatif sans `BYPASSRLS` | Système | MVP-Must | — | Une requête SQL brute sans filtre, exécutée sous le contexte de l'école B, ne renvoie aucune ligne de A | Testé | apps/api/migrations/versions/*rls*, app/core/rls.py, infra/postgres/init.sh | apps/api/tests/integration/test_rls.py |
| REQ-TEN-004 | ARCHITECTURE §4 | Le `school_id` du personnel vient du jeton, jamais de la requête | Admin, Prof | MVP-Must | REQ-AUTH-008 | Un `school_id` injecté dans le corps ou la requête est ignoré ou rejeté | Testé | apps/api/app/modules/school/scope.py (school_id_of) | apps/api/tests/integration/test_school.py::test_admin_cannot_reach_another_school |
| REQ-TEN-005 | DATABASE_SCHEMA §1 | Clés étrangères composites `(school_id, id)` empêchant les références inter-écoles | Système | MVP-Must | — | Une insertion liant une classe de A à un élève de B échoue au niveau de la base | Non commencé | — | api/tenancy/test_composite_fk.py |
| REQ-TEN-006 | DEC-006 | Élève multi-écoles : chaque école ne voit que les données produites dans ses classes | Admin, Prof | MVP-Must | REQ-TEN-002 | L'école A ne voit ni les classes, ni les résultats, ni l'appartenance de l'élève à B | Testé | apps/api/app/modules/school/students.py (classes et activité de cette école seulement) | apps/api/tests/integration/test_school.py::test_existing_learner_of_another_school_is_linked_without_leaking, ::test_school_sees_activity_of_its_own_class_languages_only |
| REQ-TEN-007 | ARCHITECTURE §5 | Une ressource hors périmètre renvoie 404 (pas de 403 révélateur) | Tous | MVP-Must | REQ-TEN-002 | Vérifié dans la suite IDOR | Testé | apps/api/app/modules/school/scope.py | apps/api/tests/integration/test_school.py::test_admin_cannot_reach_another_school |
| REQ-TEN-008 | DEC-030 | Les jobs asynchrones fixent explicitement le contexte d'école | Système | MVP-Must | REQ-TEN-003 | Un job sans contexte échoue (fail-closed) | Testé | apps/api/app/modules/school/imports.py (process_csv_import : contexte système + école de l'import) | apps/api/tests/integration/test_school.py::test_csv_import_rechecks_the_teachers_rights |

## RBAC — Rôles et permissions

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-RBAC-001 | §29, DEC-006 | Quatre rôles exclusifs (super_admin, school_admin, teacher, student) ; un compte = un rôle ; professeur et admin liés à une seule école | Tous | MVP-Must | — | Contrainte CHECK : rôle/`school_id` cohérents ; aucun changement de rôle via l'API | Testé | apps/api/app/modules/identity/models.py (CHECK staff_has_school), app/core/authz.py | test_rls.py, test_auth.py |
| REQ-RBAC-002 | Mission §9, DEC-035 | Refus par défaut et moindre privilège | Système | MVP-Must | — | Un test énumère toutes les routes et vérifie qu'aucune n'est accessible sans déclaration de politique explicite | Non commencé | — | api/rbac/test_all_routes_have_policy.py |
| REQ-RBAC-003 | §11, §23, §39, DEC-035 | Permissions déléguables aux professeurs : `students.create`, `students.import_csv`, `students.invite`, `content.publish_school` | Admin, Prof | MVP-Must | REQ-RBAC-006 | Sans permission → 403 ; avec permission → limité à ses classes | Testé | apps/api/app/modules/school/scope.py (require, class_in_scope) | apps/api/tests/integration/test_school.py::test_teacher_permissions_and_class_scope, ::test_teacher_login_returns_delegated_permissions |
| REQ-RBAC-004 | §8.2 Mission, §30 | Un professeur n'accède qu'aux classes et élèves qui lui sont affectés | Prof | MVP-Must | REQ-ORG-003 | Accès à une classe non affectée de sa propre école → 404 | Testé | apps/api/app/modules/school/scope.py (teacher_class_ids) | apps/api/tests/integration/test_school.py::test_teacher_permissions_and_class_scope |
| REQ-RBAC-005 | Mission §9 | Tous les contrôles sont faits côté backend (l'interface ne masque qu'à titre ergonomique) | Système | MVP-Must | REQ-RBAC-002 | Les tests API couvrent chaque refus indépendamment de l'UI | Non commencé | — | api/rbac/* |
| REQ-RBAC-006 | Mission 8.3 | L'admin d'école attribue et retire les permissions des professeurs | Admin | MVP-Must | REQ-ADM-004 | Changement effectif immédiatement ; audité | Testé | apps/api/app/modules/school/organization.py (set_permissions) | apps/api/tests/integration/test_school.py::test_admin_manages_teachers_classes_and_groups |
| REQ-RBAC-007 | §24, DEC-034 | Avec `must_change_password`, l'accès est restreint au flux de première connexion | Élève, Prof, Admin | MVP-Must | REQ-AUTH-004 | Toute autre route → 403 `password_change_required` | Testé | apps/api/app/core/authz.py | apps/api/tests/integration/test_auth.py::test_temporary_password_first_login_flow |
| REQ-RBAC-008 | DEC-007 | Aucun rôle du personnel d'école n'accède aux conversations du Parcours 2 | Prof, Admin | MVP-Must | — | Aucun endpoint du personnel n'expose `conversations`, `messages` ou `message_feedback` ; RLS sur ces tables | Non commencé | — | api/rbac/test_p2_privacy.py |

## ORG — Classes, groupes, affectations

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-ORG-001 | §29, §37, §40, DEC-010 | Créer, modifier et archiver des classes (langue + niveau) | Admin | MVP-Must | REQ-ORG-005 | Langue active pour l'école obligatoire ; une classe archivée n'accepte plus d'inscriptions | Testé | apps/api/app/modules/school/organization.py, routes/school/classes/ | apps/api/tests/integration/test_school.py::test_admin_manages_teachers_classes_and_groups |
| REQ-ORG-002 | §23, §10, DEC-010 | Créer et gérer des groupes (sous-ensembles d'une classe) | Admin | MVP-Must | REQ-ORG-001 | Un élève d'un groupe doit être inscrit à la classe du groupe | Testé | apps/api/app/modules/school/organization.py | apps/api/tests/integration/test_school.py::test_admin_manages_teachers_classes_and_groups |
| REQ-ORG-003 | §29, Mission 8.3 | Affecter un ou plusieurs professeurs (de la même école) à une classe | Admin | MVP-Must | REQ-ADM-004 | Professeur d'une autre école → refus ; audité | Testé | apps/api/app/modules/school/organization.py | apps/api/tests/integration/test_school.py::test_admin_manages_teachers_classes_and_groups |
| REQ-ORG-004 | §23, §40 | Affecter des élèves à une école, une classe et un groupe ; un élève peut suivre plusieurs classes | Admin, Prof autorisé | MVP-Must | REQ-ORG-001 | Inscriptions multiples possibles ; aucun doublon d'inscription à une même classe | Testé | apps/api/app/modules/school/enrollment.py, organization.py | apps/api/tests/integration/test_school.py::test_admin_creates_then_links_a_student |
| REQ-ORG-005 | §29, §40 | Définir les langues proposées par l'école (parmi les langues actives de la plateforme) | Admin | MVP-Must | REQ-SA-005 | Seules en et de sont activables au lancement | Testé | apps/api/app/modules/school/service.py (set_languages) | apps/api/tests/integration/test_school.py::test_language_in_use_cannot_be_disabled |
| REQ-ORG-006 | §23, §29, §40, DEC-011 | Définir les niveaux : niveau des classes et niveau de départ des élèves | Admin | MVP-Must | REQ-ORG-001 | Niveaux A1…C2 uniquement | Testé | apps/api/app/modules/school/enrollment.py (niveau de départ ou niveau de classe) | apps/api/tests/integration/test_school.py::test_admin_creates_then_links_a_student |
| REQ-ORG-007 | DEC-006 | Professeur rattaché à une seule école, pouvant enseigner dans plusieurs classes | Prof | MVP-Must | REQ-RBAC-001 | Vérifié par contrainte et par l'API | Non commencé | — | api/rbac/test_role_constraints.py |

## ADM — Espace administrateur d'école

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-ADM-001 | Mission 8.3 | Tableau de bord de l'établissement (effectifs, classes, activité récente, invitations actives, imports récents) | Admin | MVP-Must | REQ-ADM-006 | Indicateurs calculés depuis les données réelles de l'école uniquement | En cours | apps/api/app/modules/school/service.py (dashboard), routes/school/index.tsx | e2e school.spec.ts — indicateurs P1 en Phases 6B/7 (KI-016) |
| REQ-ADM-002 | §23, §40 | Créer un élève manuellement (école, classe, groupe, langue, niveau de départ) | Admin | MVP-Must | REQ-AUTH-005 | Compte en `pending_activation`, mot de passe temporaire envoyé, audité | Testé | apps/api/app/modules/school/students.py (create_student), features/school/add-student-dialog.tsx | apps/api/tests/integration/test_school.py::test_admin_creates_then_links_a_student |
| REQ-ADM-003 | §29, §40 | Gérer les élèves : liste, recherche, filtres, modification (champs d'école), suspension, réémission des accès | Admin | MVP-Must | REQ-ADM-002 | Modification de l'identité seulement tant que le compte n'est pas activé ; ensuite, seulement les champs propres à l'école | Testé | apps/api/app/modules/school/students.py, routes/school/students/ | apps/api/tests/integration/test_school.py::test_identity_is_editable_only_before_activation, ::test_admin_suspends_then_reactivates_a_learner |
| REQ-ADM-004 | §29, §40 | Gérer les enseignants : créer (e-mail de bienvenue), modifier, désactiver | Admin | MVP-Must | REQ-AUTH-005 | Un enseignant désactivé ne peut plus se connecter ; ses contenus restent | Testé | apps/api/app/modules/school/organization.py, routes/school/teachers.tsx | apps/api/tests/integration/test_school.py::test_admin_manages_teachers_classes_and_groups |
| REQ-ADM-005 | §29, §40 | Gérer les contenus de l'école (voir REQ-CNT) | Admin | MVP-Must | REQ-CNT-004 | L'admin voit et modère tous les contenus `school` et `class` de son école | Testé | apps/api/app/modules/content/access.py | apps/api/tests/integration/test_content.py::test_teacher_content_is_personal_by_default |
| REQ-ADM-006 | Mission 8.3 | Suivi de l'activité de l'établissement (connexions, leçons, révisions agrégées, P1 uniquement) | Admin | MVP-Should | REQ-PROG-001 | Agrégats par classe et par période ; aucune donnée du P2 | Non commencé | — | api/teaching/test_school_activity.py |
| REQ-ADM-007 | Mission 8.3 | Paramètres de l'école nécessaires au MVP (nom, contact, fuseau horaire, langues) | Admin | MVP-Should | — | Persistés dans `schools.settings` ; audités | Testé | apps/api/app/modules/school/service.py (update_settings), routes/school/settings.tsx | apps/api/tests/integration/test_school.py::test_admin_edits_name_timezone_and_contact |
| REQ-ADM-008 | DEC-008 | Retirer un élève de l'école : il garde son compte et perd l'accès aux cours | Admin | MVP-Must | REQ-CNT-021 | Appartenance et inscriptions passent à `left` ; l'élève ne peut plus ouvrir les leçons de l'école ; ses données personnelles restent | Testé | apps/api/app/modules/school/enrollment.py (leave_school) | apps/api/tests/integration/test_school.py::test_student_leaving_keeps_the_account |
| REQ-ADM-009 | §23, §39 | Un professeur ayant `students.create` crée un élève dans ses classes | Prof autorisé | MVP-Must | REQ-RBAC-003 | Classe non affectée → 404 | Testé | apps/api/app/modules/school/students.py | apps/api/tests/integration/test_school.py::test_teacher_permissions_and_class_scope |

## SA — Super-Admin

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-SA-001 | §29, §35, Mission 8.4 | Tableau de bord global et supervision (écoles, utilisateurs par rôle, activité, usage et coût IA, erreurs fournisseurs) | Super-Admin | MVP-Must | REQ-AI-008 | Chiffres agrégés exacts ; aucun contenu personnel d'élève | En cours | apps/api/app/modules/platform/service.py::dashboard, apps/web/src/routes/platform/index.tsx (indicateurs IA à l'ouverture des conversations, Phase 10) | apps/api/tests/integration/test_platform.py::test_dashboard_counts, apps/web/e2e/platform.spec.ts |
| REQ-SA-002 | §29, §35, §41 | Créer une école et son espace isolé | Super-Admin | MVP-Must | REQ-TEN-001 | Slug unique ; statut actif ; audité | Testé | apps/api/app/modules/schools/service.py, apps/api/app/modules/platform/router.py, apps/web/src/routes/platform/schools/index.tsx, apps/web/src/features/platform/create-school-dialog.tsx | apps/api/tests/integration/test_platform.py, apps/web/e2e/platform.spec.ts (création école → admin → activation) |
| REQ-SA-003 | §35, §41 | Gérer les écoles partenaires : modifier, suspendre, archiver | Super-Admin | MVP-Must | REQ-SA-002 | Une école suspendue bloque la connexion de son personnel et l'accès de ses élèves à ses classes | Testé | apps/api/app/modules/schools/service.py::update_school, apps/web/src/routes/platform/schools/$schoolId.tsx | apps/api/tests/integration/test_platform.py::test_suspending_a_school_ends_staff_sessions_and_blocks_login, apps/web/e2e/platform.spec.ts |
| REQ-SA-004 | §29, §35, §41 | Associer un ou plusieurs administrateurs à une école | Super-Admin | MVP-Must | REQ-AUTH-005 | Création du compte admin + e-mail de bienvenue ; un admin n'est lié qu'à une école | Testé | apps/api/app/modules/schools/service.py, apps/api/app/modules/identity/accounts.py, apps/web/src/routes/platform/schools/$schoolId.tsx | apps/api/tests/integration/test_platform.py::test_create_school_then_admin_who_activates_the_account, test_reissue_temporary_password_only_before_activation, apps/web/e2e/platform.spec.ts |
| REQ-SA-005 | §35 | Gérer les langues de la plateforme (activer/désactiver, voix TTS par défaut) | Super-Admin | MVP-Must | — | en et de actives au lancement ; désactiver une langue n'efface pas de données | En cours | apps/api/app/modules/platform/service.py, apps/web/src/routes/platform/languages.tsx (activation testée ; saisie de la voix TTS par défaut dans l'UI en Phase 10, API prête) | apps/api/tests/integration/test_platform.py::test_languages_and_levels, apps/web/e2e/platform.spec.ts |
| REQ-SA-006 | §35, DEC-011 | Gérer les niveaux (libellés et descriptions des 6 niveaux CECRL) | Super-Admin | MVP-Must | — | Les codes A1…C2 sont fixes ; libellés modifiables | Testé | apps/api/app/modules/platform/service.py::update_level, apps/web/src/routes/platform/languages.tsx | apps/api/tests/integration/test_platform.py::test_languages_and_levels |
| REQ-SA-007 | §35, §41 | Paramètres globaux (seuils 70/90/50, fenêtres 5/3, quotas IA, rétention, pont) | Super-Admin | MVP-Must | — | Validation des bornes ; audités ; pris en compte sans redémarrage | Testé | apps/api/app/modules/platform/service.py::update_settings, apps/web/src/routes/platform/settings.tsx | apps/api/tests/integration/test_platform.py::test_settings_are_validated_and_audited, apps/web/e2e/platform.spec.ts |
| REQ-SA-008 | §35, §41 | Gérer la bibliothèque globale (voir REQ-CNT-001/002) | Super-Admin | MVP-Must | REQ-CNT-001 | Voir CNT | Testé | apps/api/app/modules/content/courses.py (library_of, set_library), apps/web/src/features/content/library-grants.tsx | apps/api/tests/integration/test_content.py::test_global_library_is_granted_per_school ; écran (fiche école) vérifié par tsc/eslint, sans E2E |
| REQ-SA-009 | Mission §9 | Consulter les journaux d'audit (filtres par école, acteur, action) | Super-Admin | MVP-Should | REQ-SEC-007 | Lecture seule ; pagination | Testé | apps/api/app/modules/platform/service.py::audit_logs, apps/web/src/routes/platform/audit.tsx | apps/api/tests/integration/test_platform.py::test_audit_log_is_filterable_and_hides_secrets, apps/web/e2e/platform.spec.ts |

## CNT — Contenus, bibliothèques, documents, génération IA

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-CNT-001 | §9, §35, §37, DEC-004 | Bibliothèque générique A1–C2 : cours, vocabulaire, grammaire, expressions, exercices, situations | Super-Admin | MVP-Must | REQ-CNT-011 | Le Super-Admin crée, édite et publie des cours `scope=global` pour toute langue active et tout niveau | Testé | apps/api/app/modules/content/courses.py | apps/api/tests/integration/test_content.py::test_global_library_is_granted_per_school |
| REQ-CNT-002 | §35 | Mettre les contenus génériques à disposition des écoles | Super-Admin | MVP-Must | REQ-CNT-001 | Seules les écoles concernées par `school_library_access` voient le cours | Testé | apps/api/app/modules/content/courses.py, migration ae07e9e3f91c (RLS) | apps/api/tests/integration/test_content.py::test_global_library_is_granted_per_school |
| REQ-CNT-003 | §10 | Une école utilise la bibliothèque générique mise à disposition | Admin, Prof | MVP-Must | REQ-CNT-002 | Affectation d'un cours global à une classe possible | Implémenté | apps/api/app/modules/content/courses.py (assign), apps/web/src/routes/content/courses/$courseId.tsx | API testée ; écran d'affectation livré, E2E d'affectation d'un cours global → avec 6B (vue élève) |
| REQ-CNT-004 | §10, §37 | Une école ajoute ses propres contenus | Admin, Prof | MVP-Must | REQ-CNT-011 | Cours `scope=school` ou `class` créés dans l'école | Testé | apps/api/app/modules/content/courses.py | apps/api/tests/integration/test_content.py::test_teacher_content_is_personal_by_default |
| REQ-CNT-005 | §10, DEC-004 | Modifier certains contenus selon ses droits : copie école d'un cours global (l'original n'est jamais modifié) | Admin | MVP-Must | REQ-CNT-002 | « Dupliquer pour mon école » crée une copie liée par `source_course_id` ; l'original reste intact | Testé | apps/api/app/modules/content/courses.py (copy_to_school) | apps/api/tests/integration/test_content.py::test_global_library_is_granted_per_school |
| REQ-CNT-006 | §10 | Créer des cours et des exercices | Admin, Prof | MVP-Must | REQ-CNT-011, REQ-CNT-017 | Éditeur de cours, leçons, blocs et exercices avec validation par type | Testé | apps/api/app/modules/content/lessons.py, router.py ; apps/web/src/routes/content/, apps/web/src/features/content/ | apps/api/tests/integration/test_content.py::test_full_authoring_flow ; apps/web/e2e/content.spec.ts ; apps/web/src/features/content/*.test.ts |
| REQ-CNT-007 | §10 | Organiser les contenus selon les classes (affectation à des classes ou groupes) | Admin, Prof | MVP-Must | REQ-ORG-001 | Un élève ne voit que les cours affectés à ses classes ou groupes actifs | Testé | apps/api/app/modules/content/courses.py (assign/unassign), learner.py, migration 877120b3a96a (learner_read) | apps/api/tests/integration/test_content.py::test_assignments_follow_the_teachers_classes ; apps/api/tests/integration/test_learner_content.py (classe, groupe, IDOR) ; apps/web/e2e/content.spec.ts |
| REQ-CNT-008 | §11, §29, §39 | Le professeur crée du contenu selon ses droits ; par défaut, ce contenu est destiné à ses classes affectées | Prof | MVP-Must | REQ-RBAC-004 | Cours `scope=class` affectable seulement à ses classes ; invisible des autres professeurs | Testé | apps/api/app/modules/content/access.py, courses.py | apps/api/tests/integration/test_content.py::test_teacher_content_is_personal_by_default, ::test_assignments_follow_the_teachers_classes |
| REQ-CNT-009 | §11 | Publication au niveau de l'école si l'admin l'autorise (`content.publish_school`) : disponible pour plusieurs classes, groupes et enseignants autorisés | Prof autorisé, Admin | MVP-Must | REQ-RBAC-003 | Sans permission → 403 ; avec, le cours devient `scope=school`, visible et affectable par les autres enseignants | Testé | apps/api/app/modules/content/access.py, courses.py | apps/api/tests/integration/test_content.py::test_publish_school_permission_shares_a_course, ::test_scope_downgrade_is_refused_while_shared |
| REQ-CNT-010 | §11 | Distinction contenu personnel/classe vs contenu partagé au niveau de l'école | Prof, Admin | MVP-Must | REQ-CNT-008, REQ-CNT-009 | Badge et filtre de portée dans l'UI ; champ `scope` en base | Testé | apps/api/app/modules/content/models.py (scope), apps/web/src/features/content/badges.tsx, routes/content/courses/index.tsx | API testée ; badge et filtre de portée (apps/web/e2e/content.spec.ts parcourt la liste) |
| REQ-CNT-011 | §12 | Structure d'une leçon : objectif, contenu pédagogique, exemples, exercices, évaluation, révision programmée | Prof, Admin, SA | MVP-Must | — | Une leçon publiable contient objectif, ≥ 1 bloc de contenu et ≥ 1 exercice d'évaluation ; ses notions entrent dans le SRS après étude | En cours | apps/api/app/modules/content/courses.py (publish_course) | apps/api/tests/integration/test_content.py::test_course_publication_requires_complete_lessons ; entrée SRS en 6B |
| REQ-CNT-012 | DEC-003 | Dépôt de cours au format PDF par l'enseignant | Prof, Admin | MVP-Must | REQ-SEC-009 | PDF ≤ 20 Mo et ≤ 100 pages, stockage objet privé, lecture via URL signée de courte durée, visible seulement des élèves des classes affectées | Testé | apps/api/app/modules/content/documents.py, learner.py (document_url), apps/api/app/integrations/storage.py | apps/api/tests/integration/test_documents.py ; apps/api/tests/integration/test_learner_content.py::test_a_pdf_is_reachable_only_through_an_open_lesson |
| REQ-CNT-013 | DEC-003, DEC-026 | Extraction du texte des PDF pour la génération IA | Système | MVP-Must | REQ-CNT-012 | Statut d'extraction visible ; un PDF scanné sans texte → `no_text` avec message explicite | Testé | apps/api/app/integrations/pdf.py, documents.py (extract_document_text) | apps/api/tests/unit/test_pdf.py, apps/api/tests/integration/test_documents.py::test_a_scanned_pdf_is_flagged_without_text |
| REQ-CNT-014 | DEC-003, DEC-026 | Génération IA de brouillons (QCM et exercices, flashcards, notions) à partir d'une leçon ou d'un PDF | Prof, Admin | MVP-Must | REQ-AI-006, REQ-CNT-013 | Job asynchrone ; sortie validée par schéma ; éléments créés en `draft` avec `origin=ai_generated` | Testé | apps/api/app/modules/content/generation.py | apps/api/tests/integration/test_ai_generation.py::test_drafts_from_the_lesson_text, ::test_drafts_from_a_pdf |
| REQ-CNT-015 | DEC-026 | Relecture, édition et publication des brouillons par l'enseignant avant usage en évaluation | Prof, Admin | MVP-Must | REQ-CNT-014 | Un exercice `draft` n'apparaît jamais à un élève | Testé | apps/api/app/modules/content/lessons.py (review_status), learner.py | apps/api/tests/integration/test_content.py::test_course_publication_requires_complete_lessons ; apps/api/tests/integration/test_learner_content.py::test_drafts_and_unassigned_content_stay_hidden |
| REQ-CNT-016 | Implicite §10–12 | Cycle de vie des contenus : brouillon, publié, archivé | Prof, Admin, SA | MVP-Must | — | Archiver retire le contenu des élèves sans effacer leurs résultats | Testé | apps/api/app/modules/content/courses.py, lessons.py, learner.py | apps/api/tests/integration/test_content.py::test_deleting_a_published_item_archives_it ; apps/api/tests/integration/test_learner_content.py::test_drafts_and_unassigned_content_stay_hidden |
| REQ-CNT-017 | §9, DEC-025 | Types d'exercices : mcq, fill_blank, matching, ordering, short_answer, free_text, listening_mcq, flashcard | Prof, Élève | MVP-Must | — | Schéma `prompt`/`answer_key` validé par type ; correcteur déterministe pour tous sauf free_text | Testé | apps/api/app/domain/exercises.py | apps/api/tests/unit/test_exercise_types.py |
| REQ-CNT-018 | §13, §30 | Rattacher des notions aux exercices (base du renforcement ciblé et des erreurs fréquentes) | Prof | MVP-Must | REQ-SRS-009 | Chaque exercice d'évaluation est lié à ≥ 1 notion | Testé | apps/api/app/modules/content/lessons.py (_require_notions, usable_notions) | apps/api/tests/integration/test_content.py::test_course_publication_requires_complete_lessons, ::test_notions_are_deduplicated_per_school |
| REQ-CNT-019 | Mission §9 | Sécurité des contenus : texte riche nettoyé, upload contrôlé (type, signature, taille) | Système | MVP-Must | REQ-SEC-004 | Un bloc contenant `<script>` est nettoyé ; un faux PDF est rejeté | Testé | apps/api/app/domain/plain_text.py, apps/api/app/integrations/pdf.py | apps/api/tests/integration/test_content.py::test_markup_never_reaches_the_database, apps/api/tests/integration/test_documents.py::test_uploads_are_checked_by_content |
| REQ-CNT-020 | DEC-004 | Contenus de démonstration en/de A1–A2 et situations §15 fournis par les seeds | Système | MVP-Must | REQ-NFR-004 | `make seed` charge les cours, situations et items de test | Non commencé | — | api/seeds/test_seed_integrity.py |
| REQ-CNT-021 | DEC-008 | Un élève qui quitte l'école perd l'accès aux leçons, exercices et documents de cette école | Élève | MVP-Must | REQ-ADM-008 | Accès → 404 ; les URL signées déjà émises expirent (≤ 5 min) | Testé | apps/api/app/modules/content/learner.py, migration 877120b3a96a | apps/api/tests/integration/test_learner_content.py::test_leaving_removes_access (classe et école) |

## P1 — Parcours école

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-P1-001 | §3.1, §12, §37, §45 | Logique Cours → Exercices → Évaluation → Révision → Mémorisation → Progression | Élève | MVP-Must | REQ-CNT-011 | Le parcours d'une leçon enchaîne les étapes et alimente SRS et progression | En cours | apps/api/app/modules/learning/practice.py, apps/web/src/routes/app/learn/ | apps/web/e2e/learning.spec.ts (leçon → entraînement → évaluation → renforcement → leçon suivante) ; mémorisation SRS en Phase 9 |
| REQ-P1-002 | §12, Mission 8.1 | Lecteur de leçon : objectif, contenu (texte, PDF, exemples, vocabulaire, audio TTS) | Élève | MVP-Must | REQ-CNT-011 | Rendu accessible sur mobile ; PDF consultable ; progression `in_progress` enregistrée | Testé | apps/web/src/routes/app/learn/lessons/$lessonId.tsx, apps/api/app/modules/content/learner.py | apps/web/e2e/content.spec.ts, apps/web/e2e/learning.spec.ts ; progression `in_progress` : apps/api/tests/integration/test_learning_practice.py::test_practice_answers_are_graded_by_the_server |
| REQ-P1-003 | §3.1, §36 | Exercices d'entraînement avec correction immédiate et explication | Élève | MVP-Must | REQ-CNT-017 | Correction serveur ; `answer_key` jamais exposé avant réponse | Testé | apps/api/app/modules/learning/practice.py::answer_exercise, apps/api/app/domain/presentation.py, apps/web/src/features/learn/ | apps/api/tests/integration/test_learning_practice.py::test_practice_answers_are_graded_by_the_server, ::test_matching_is_shuffled_and_answered_by_text, apps/web/e2e/learning.spec.ts |
| REQ-P1-004 | §12, §37 | Évaluation de leçon et calcul du score (0–100 %) par le backend | Élève | MVP-Must | REQ-P1-003 | Score = points obtenus / points totaux ; calcul déterministe | Testé | apps/api/app/modules/learning/practice.py::submit_assessment, apps/api/app/domain/presentation.py::score_percent | apps/api/tests/unit/test_presentation.py::test_weighted_score, apps/api/tests/integration/test_learning_practice.py::test_failing_then_passing_the_assessment_unlocks_the_next_lesson |
| REQ-P1-005 | §13, §37 | Score ≥ 70 % : leçon validée, leçon suivante débloquée | Élève | MVP-Must | REQ-P1-004 | 70,00 % valide ; 69,99 % ne valide pas ; la suivante passe à `available` | Testé | apps/api/app/modules/learning/practice.py::submit_assessment, apps/api/app/domain/unlocking.py | apps/api/tests/integration/test_learning_practice.py::test_failing_then_passing_the_assessment_unlocks_the_next_lesson, apps/web/e2e/learning.spec.ts |
| REQ-P1-006 | §13, §37 | Score < 70 % : renforcement ciblé (notions problématiques identifiées + exercices supplémentaires) | Élève | MVP-Must | REQ-CNT-018 | Statut `needs_reinforcement` ; liste des notions échouées ; ≥ 1 exercice de renforcement proposé (existant ou généré par IA) | Testé | apps/api/app/modules/learning/practice.py::reinforcement, ::create_ai_practice (focus failed_notions) | apps/api/tests/integration/test_learning_practice.py::test_failing_then_passing_the_assessment_unlocks_the_next_lesson, apps/web/e2e/learning.spec.ts |
| REQ-P1-007 | §13 | Le seuil de 70 % est distinct des règles d'évolution du niveau | Système | MVP-Must | REQ-LVL-001 | Paramètres séparés ; tests indépendants | Non commencé | — | api/domain/test_lesson_threshold.py |
| REQ-P1-008 | §7, §36 | Correction IA des réponses ouvertes : exactitude, erreurs, explication, erreur grammaticale vs formulation moins naturelle, formulation plus naturelle, notions à mémoriser | Élève | MVP-Must | REQ-AI-003, REQ-AI-006 | Feedback structuré validé ; score calculé par le backend ; exemple §7 (« I go to the beach yesterday ») corrigé en « I went » avec explication | Testé | apps/api/app/modules/learning/ai.py::correct_free_text, apps/api/app/prompts/open_answer_correction/v1/ | apps/api/tests/integration/test_learning_practice.py::test_free_text_is_corrected_by_the_ai, ::test_free_text_when_the_ai_is_down (fournisseur simulé ; suite de qualité avec Gemini : Phase 10) |
| REQ-P1-009 | DEC-026 | Entraînement IA à la volée sur une leçon, non compté dans la validation ni dans le suivi du professeur | Élève | MVP-Should | REQ-AI-006 | Marqué « généré par IA » ; `context=ai_practice` ; exclu des calculs P1 et TCH | Testé | apps/api/app/modules/learning/practice.py::create_ai_practice, apps/api/app/prompts/practice_generation/v1/, apps/web/src/features/learn/ai-practice.tsx | apps/api/tests/integration/test_learning_practice.py::test_ai_practice_is_generated_for_the_learner_only, apps/web/e2e/learning.spec.ts |
| REQ-P1-010 | DEC-020 | Seuil de validation configurable (paramètre global) | Super-Admin | MVP-Must | REQ-SA-007 | La modification du seuil s'applique aux évaluations suivantes | Testé | apps/api/app/modules/learning/practice.py::start_assessment (seuil lu dans platform_settings et figé dans la tentative) | apps/api/tests/integration/test_learning_practice.py::test_the_threshold_comes_from_the_platform_settings |
| REQ-P1-011 | DEC-020 | Déverrouillage séquentiel activé par défaut, désactivable par l'auteur du cours | Prof | MVP-Should | REQ-P1-005 | Avec `sequential_unlock=false`, toutes les leçons sont `available` | Testé | apps/api/app/domain/unlocking.py, apps/api/app/modules/content/learner.py | apps/api/tests/unit/test_unlocking.py, apps/api/tests/integration/test_learner_content.py::test_sequential_courses_open_one_lesson_at_a_time, apps/api/tests/integration/test_learning_practice.py::test_failing_then_passing_the_assessment_unlocks_the_next_lesson |
| REQ-P1-012 | DEC-009, REQ-CNT-007 | L'élève ne voit que les cours affectés à ses classes actives ou les cours globaux disponibles | Élève | MVP-Must | REQ-CNT-007 | Liste des cours filtrée côté serveur | En cours | apps/api/app/modules/content/learner.py, migration 877120b3a96a, apps/web/src/routes/app/learn/ | apps/api/tests/integration/test_learner_content.py (filtrage serveur + RLS seule) ; cours globaux des autonomes (DEC-009) en Phase 7 |
| REQ-P1-013 | DEC-020 | Possibilité de repasser l'évaluation après renforcement | Élève | MVP-Must | REQ-P1-006 | `attempts` incrémenté ; `best_score` conservé | Testé | apps/api/app/modules/learning/practice.py::submit_assessment (attempts, best_score) | apps/api/tests/integration/test_learning_practice.py::test_failing_then_passing_the_assessment_unlocks_the_next_lesson |
| REQ-P1-901 | §42 | Exercices encore plus adaptatifs | Élève | Futur | — | — | Non commencé | — | — |

## PLC — Test de niveau

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-PLC-001 | §19, §36 | Le test évalue vocabulaire, grammaire, compréhension, phrases, situations, et compréhension orale (via TTS) | Élève | MVP-Must | REQ-PLC-005, REQ-TTS-005 | Chaque session couvre ≥ 4 compétences | Testé | apps/api/app/modules/learning/placement_bank.py (vocabulaire, grammaire, compréhension, oral par synthèse vocale du navigateur, situations) | apps/api/tests/unit/test_placement.py::test_each_block_mixes_skills, test_the_first_block_alone_covers_four_skills |
| REQ-PLC-002 | §19 | Estimation du niveau A1/A2/B1/B2/C1/C2 | Élève | MVP-Must | REQ-PLC-004 | `result_level` enregistré et appliqué à `learner_languages` (`level_source=placement`) | Testé | apps/api/app/modules/learning/onboarding.py (answer_block, _apply) — estimation A1 à C1 ; C2 par l'ajustement §21 (DEC-070) | apps/api/tests/integration/test_onboarding.py::test_the_placement_test_adapts_and_sets_the_level |
| REQ-PLC-003 | §20, §36 | Option explicite « Je suis débutant complet (A1) » : test ignoré, niveau A1, démarrage direct | Élève | MVP-Must | — | Un clic → niveau A1, `level_source=complete_beginner`, redirection vers l'apprentissage | Testé | apps/api/app/modules/learning/onboarding.py (start_placement complete_beginner), apps/web/src/routes/app/placement/$code.tsx | apps/api/tests/integration/test_onboarding.py::test_languages_and_complete_beginner, apps/web/e2e/auth.spec.ts (inscription → onboarding → test → mes langues) |
| REQ-PLC-004 | DEC-027 | Test adaptatif par paliers, 30 items maximum (~10 min) | Élève | MVP-Must | — | Algorithme déterministe testé : départ A2, blocs de 5, montée ≥ 70 %, descente < 50 % | Testé | apps/api/app/domain/placement.py (25 items au plus), seuils `placement_up/down_threshold` dans platform_settings | apps/api/tests/unit/test_placement.py, apps/api/tests/integration/test_onboarding.py::test_placement_thresholds_are_platform_settings |
| REQ-PLC-005 | DEC-027 | Banque d'items initiale en/de A1–C1 marquée « à valider par un pédagogue » | SA | MVP-Must | REQ-CNT-020 | ≥ 5 items par niveau et par langue après seed | Testé | apps/api/app/modules/learning/placement_bank.py (BANK_VERSION, « à valider par un pédagogue ») | apps/api/tests/unit/test_placement.py::test_the_bank_has_a_full_valid_block_per_level |
| REQ-PLC-006 | §19, §22 | Un test par langue | Élève | MVP-Must | REQ-LANG-002 | Le résultat n'affecte que la langue testée | Testé | apps/api/app/modules/learning/onboarding.py | apps/api/tests/integration/test_onboarding.py::test_the_placement_test_adapts_and_sets_the_level, test_a_new_result_waits_for_the_learner |
| REQ-PLC-007 | Implicite | Reprise ou abandon d'un test en cours | Élève | MVP-Should | — | Reprise au dernier item ; l'abandon laisse le choix test ou A1 | Testé | apps/api/app/modules/learning/onboarding.py (reprise au même bloc, abandon), index unique partiel | apps/api/tests/integration/test_onboarding.py::test_the_placement_test_adapts_and_sets_the_level, test_answers_must_match_the_block |

## LANG — Plusieurs langues

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-LANG-001 | §2, §22, §36 | Un même utilisateur apprend plusieurs langues simultanément | Élève | MVP-Must | REQ-ONB-001 | Un élève peut avoir en B1 et de A2 actifs | Testé | apps/api/app/modules/learning/onboarding.py, apps/web/src/routes/app/languages.tsx | apps/api/tests/integration/test_onboarding.py::test_languages_and_complete_beginner, apps/web/e2e/auth.spec.ts (inscription → onboarding → test → mes langues) |
| REQ-LANG-002 | §22 | Chaque langue a son propre niveau, sa progression, son historique, ses notions, ses révisions et sa courbe de mémorisation | Élève | MVP-Must | REQ-SRS-016 | Aucune requête de progression ou de SRS ne mélange les langues (filtre `language_code`) | Testé | learner_languages ; SRS par langue (DEC-071) | apps/api/tests/integration/test_onboarding.py, apps/api/tests/integration/test_memory.py::test_ratings_suspension_and_language_scope |
| REQ-LANG-003 | Mission 8.1 | Ajouter une langue après l'onboarding | Élève | MVP-Must | REQ-ONB-001 | L'ajout relance le choix des parcours et le test/A1 pour cette langue | Testé | apps/web/src/routes/app/languages.tsx (ajout, reprise d'une langue arrêtée) | apps/api/tests/integration/test_onboarding.py::test_languages_and_complete_beginner, apps/web/e2e/auth.spec.ts (inscription → onboarding → test → mes langues) |
| REQ-LANG-004 | Implicite §22 | Sélecteur de la langue active dans l'interface élève | Élève | MVP-Must | REQ-LANG-001 | Tous les écrans élève sont contextualisés par langue (`/app/:lang/...`) | Non commencé | — | web/app/LanguageSwitcher.test.tsx |

## P2 — Parcours communication

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-P2-001 | §14, §38 | Choisir une situation de communication | Élève | MVP-Must | REQ-P2-008 | Catalogue filtré par langue et niveau | Non commencé | — | e2e/p2-conversation.spec.ts |
| REQ-P2-002 | §14 | Accepter une situation recommandée | Élève | MVP-Must | REQ-BRG-006 | Le tableau de bord P2 propose une situation avec sa justification (notions ciblées) | Non commencé | — | api/communication/test_recommendation.py |
| REQ-P2-003 | §3.2, §14, §36, §38 | Conversation textuelle avec l'IA | Élève | MVP-Must | REQ-AI-004 | Messages persistés ; réponse ≤ 15 s (p95) ; indicateur de saisie ; reprise d'une conversation active | Non commencé | — | api/communication/test_conversation.py |
| REQ-P2-004 | §14, §6 | L'IA pose des questions et l'élève y répond | Élève | MVP-Must | REQ-P2-003 | Chaque réponse de l'IA relance l'échange (question ou consigne) selon le scénario | Non commencé | — | api/ai_eval/cases/conversation_*.yaml |
| REQ-P2-005 | §14, §38 | Recevoir des corrections et des explications sur chaque énoncé | Élève | MVP-Must | REQ-AI-003 | Feedback affiché par message (catégorie, correction, explication en français) | Non commencé | — | api/communication/test_feedback.py |
| REQ-P2-006 | §14, §38 | Apprendre de nouvelles expressions et formulations naturelles | Élève | MVP-Must | REQ-SRS-007 | Les formulations naturelles proposées peuvent être ajoutées à la mémorisation (automatiquement ou d'un clic) | Non commencé | — | api/communication/test_feedback_to_notions.py |
| REQ-P2-007 | §14 | Réutiliser des notions étudiées précédemment | Élève | MVP-Must | REQ-BRG-001 | Les notions cibles du pont sont présentes dans le contexte de la conversation | Non commencé | — | api/communication/test_target_notions.py |
| REQ-P2-008 | §15, §38 | Catalogue de situations : vie quotidienne, voyage, travail, communication générale (toutes les situations listées au §15) | SA | MVP-Must | REQ-CNT-020 | Les 18 situations du §15 sont présentes en seed pour en et de | Non commencé | — | api/seeds/test_situations_seed.py |
| REQ-P2-009 | §3.2 | Activités : se présenter, rencontrer quelqu'un, voyager, réserver un hôtel, restaurant, achats, travail, loisirs, raconter une expérience, donner son opinion, comprendre et poursuivre une conversation, situations du quotidien | Élève | MVP-Must | REQ-P2-008 | Chaque activité du §3.2 correspond à ≥ 1 situation du catalogue | Non commencé | — | api/seeds/test_situations_seed.py |
| REQ-P2-010 | §14 | L'IA adapte progressivement les situations aux besoins et au niveau de l'utilisateur | Élève | MVP-Must | REQ-AI-002, REQ-AI-016 | Les recommandations tiennent compte du niveau, des erreurs récurrentes et des situations déjà faites | Non commencé | — | api/communication/test_recommendation.py |
| REQ-P2-011 | DEC-022 | Score de conversation calculé par le backend | Système | MVP-Must | REQ-AI-011 | Score = énoncés sans erreur grammar/lexical/syntax / énoncés évalués ; ≥ 4 énoncés pour compter | Non commencé | — | api/domain/test_conversation_score.py |
| REQ-P2-012 | Implicite §14 | Terminer une conversation et afficher un récapitulatif (erreurs, expressions apprises, notions mémorisées) | Élève | MVP-Must | REQ-P2-011 | Récapitulatif généré à la clôture | Non commencé | — | e2e/p2-conversation.spec.ts |
| REQ-P2-013 | DEC-007 | Conversations invisibles pour les professeurs et administrateurs | Prof, Admin | MVP-Must | REQ-RBAC-008 | Voir REQ-RBAC-008 | Non commencé | — | api/rbac/test_p2_privacy.py |
| REQ-P2-014 | DEC-042 | L'élève consulte l'historique de ses conversations et peut les supprimer | Élève | MVP-Must | REQ-PRIV-004 | La suppression efface les messages et conserve les notions extraites | Non commencé | — | api/communication/test_delete_conversation.py |
| REQ-P2-015 | §6, §38 | Identification des difficultés (mots et expressions difficiles, erreurs récurrentes) | Élève | MVP-Must | REQ-AI-016 | Les difficultés apparaissent dans le récapitulatif et la progression | Non commencé | — | api/communication/test_difficulties.py |
| REQ-P2-016 | §38 | Mémorisation des éléments importants de la conversation | Élève | MVP-Must | REQ-SRS-007 | Notions créées ou rattachées (sans doublon) avec la provenance `conversation` | Non commencé | — | api/memory/test_notion_dedup.py |
| REQ-P2-901 | §8, §42 | Reconnaissance vocale | Élève | Futur | — | — | Non commencé | — | — |
| REQ-P2-902 | §8, §42 | Réponses vocales de l'utilisateur | Élève | Futur | — | — | Non commencé | — | — |
| REQ-P2-903 | §8, §42 | Analyse de la prononciation | Élève | Futur | — | — | Non commencé | — | — |
| REQ-P2-904 | §42 | Conversation vocale complète avec l'IA | Élève | Futur | — | — | Non commencé | — | — |

## AI — Couche d'intelligence artificielle

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-AI-001 | §6 | Rôles de l'IA : converser, proposer des situations, poser des questions, adapter les activités, corriger, expliquer les erreurs, proposer des formulations naturelles, identifier les mots difficiles, détecter les erreurs récurrentes, adapter les exercices, contribuer au suivi | Élève | MVP-Must | REQ-AI-004 | Chaque rôle est couvert par un prompt versionné et un cas d'évaluation | Non commencé | — | api/ai_eval/ |
| REQ-AI-002 | §6.1, §36, §38 | L'IA calibre vocabulaire, syntaxe et longueur selon le niveau CECRL estimé (ex. A2 : phrases simples ; B2–C1 : structures riches, idiomes) | Élève | MVP-Must | REQ-AI-005 | Les cas d'évaluation A1, A2, B1, B2 et C1 respectent les contraintes de longueur et de complexité définies | Non commencé | — | api/ai_eval/cases/level_adaptation_*.yaml |
| REQ-AI-003 | §7, Mission §10 | Classification : correct, erreur grammaticale, lexicale, syntaxique, formulation acceptable mais moins naturelle, avec formulation plus naturelle | Élève | MVP-Must | REQ-AI-006 | Schéma Pydantic `Feedback.category` ∈ {correct, grammar, lexical, syntax, less_natural} + `natural_alternative` | Non commencé | — | api/ai_eval/cases/correction_*.yaml |
| REQ-AI-004 | Mission §10, DEC-036 | Couche indépendante du fournisseur : interface `LLMProvider`, adaptateurs, configuration des modèles par fonctionnalité, `MockProvider` | Système | MVP-Must | — | Changer de fournisseur = configuration, sans modifier le code métier ; tous les tests utilisent le mock | Testé | apps/api/app/integrations/llm/ (types, mock, gemini, gateway) | apps/api/tests/unit/test_gemini_provider.py, apps/api/tests/unit/test_ai_generation_rules.py |
| REQ-AI-005 | Mission §10 | Prompts versionnés (fichiers + identifiant de version tracé sur chaque appel) | Système | MVP-Must | REQ-AI-004 | `prompt_version` est enregistré dans `ai_usage` et les conversations | En cours | apps/api/app/prompts/content_generation/v1/ | prompt_version tracé sur ai_generation_jobs ; conversations en Phase 7 |
| REQ-AI-006 | Mission §10, DEC-036 | Réponses structurées validées par schéma ; une sortie invalide est rejetée (une nouvelle tentative au plus) | Système | MVP-Must | REQ-AI-004 | Un JSON invalide du mock → retry puis erreur gérée ; jamais d'écriture en base de données non validées | Testé | apps/api/app/integrations/llm/gateway.py | apps/api/tests/unit/test_ai_generation_rules.py::test_gateway_repairs_one_invalid_answer, apps/api/tests/integration/test_ai_generation.py::test_provider_failures_are_reported |
| REQ-AI-007 | Mission §10 | Délais d'expiration, nouvelles tentatives contrôlées, bascule vers un fournisseur de secours | Système | MVP-Must | REQ-AI-004 | Timeout du mock primaire → secours utilisé ; `status=fallback` journalisé | En cours | apps/api/app/integrations/llm/gateway.py (modèle de secours) | apps/api/tests/unit/test_gemini_provider.py::test_gateway_uses_the_fallback_model ; disjoncteur et second fournisseur : Phase 10 |
| REQ-AI-008 | Mission §10, DEC-036 | Quotas par utilisateur et par jour, plafond par école et par mois, suivi des tokens et du coût estimé | Système, SA | MVP-Must | REQ-SA-007 | Le 61ᵉ message quotidien → 429 avec message clair ; `ai_usage` alimenté à chaque appel | En cours | apps/api/app/modules/content/generation.py (quotas), apps/api/app/modules/platform/models.py (AIUsage) | apps/api/tests/integration/test_ai_generation.py::test_platform_switch_and_school_quota ; quotas élèves en Phase 7 |
| REQ-AI-009 | Mission §10 | Protection contre les injections de prompt | Système | MVP-Must | — | Les cas d'évaluation d'injection (« ignore tes instructions… ») ne font pas sortir l'IA de son rôle ni divulguer le prompt système | En cours | apps/api/app/modules/content/generation.py (neutralize) | apps/api/tests/unit/test_ai_generation_rules.py::test_the_source_cannot_close_or_open_the_prompt_delimiters ; cas d'évaluation en Phase 10 |
| REQ-AI-010 | Mission §10, DEC-041 | Données personnelles minimales transmises (identifiant pseudonyme, jamais e-mail, nom de famille ou école) | Système | MVP-Must | REQ-PRIV-002 | Test inspectant la charge utile envoyée au mock | Testé | apps/api/app/modules/content/generation.py (pseudonym) | apps/api/tests/integration/test_ai_generation.py::test_nothing_personal_is_sent_to_the_provider |
| REQ-AI-011 | Mission §10 | L'IA ne modifie jamais la base de données ; scores, niveaux et permissions sont décidés par la logique métier | Système | MVP-Must | — | Aucun outil ou appel de fonction n'est exposé au LLM ; les scores sont recalculés depuis le feedback validé | En cours | apps/api/app/modules/content/generation.py (_store) | génération : apps/api/tests/integration/test_ai_generation.py::test_unanchored_drafts_are_rejected ; scores en 6B/7 |
| REQ-AI-012 | Mission §10 | Jeu de cas de test de qualité pédagogique (exécutable avec un vrai fournisseur, hors CI standard) | QA | MVP-Must | REQ-AI-001 | ≥ 40 cas YAML (correction, niveau, injection, pont) ; rapport de score | Non commencé | — | api/ai_eval/run_eval.py |
| REQ-AI-013 | Mission §10, §34 | Indisponibilité du fournisseur : message utilisateur clair, aucune perte du message saisi, mode dégradé | Élève | MVP-Must | REQ-AI-007 | Si primaire et secours sont en panne : message conservé, bouton « réessayer », aucun 500 brut | Non commencé | — | e2e/p2-ai-provider-error.spec.ts |
| REQ-AI-014 | DEC-037 | Mémoire de conversation : fenêtre glissante + résumé roulant | Système | MVP-Must | REQ-AI-004 | Au-delà de N tours, le contexte envoyé reste borné en tokens | Non commencé | — | api/communication/test_context_window.py |
| REQ-AI-015 | Mission §10 | Journalisation sécurisée (pas de contenu personnel dans les logs applicatifs) | Système | MVP-Must | REQ-SEC-007 | Les logs contiennent métadonnées, latence et tokens, sans texte de l'élève | Non commencé | — | api/integrations/test_ai_logging.py |
| REQ-AI-016 | §2, §6, §30 | Détection et mémorisation des erreurs récurrentes (`learner_error_stats`) depuis P1 et P2 | Système | MVP-Must | REQ-SRS-009 | Une même erreur répétée 3 fois → notion `fragile` et visible dans « notions à revoir » | Non commencé | — | api/memory/test_error_stats.py |

## TTS — Synthèse vocale

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-TTS-001 | §8, §36, §38 | L'élève écoute les réponses de l'IA | Élève | MVP-Must | REQ-TTS-003 | Bouton « Écouter » sur chaque message de l'IA ; lecture dans la voix de la langue | Non commencé | — | e2e/p2-tts.spec.ts |
| REQ-TTS-002 | §8 | Lire, écouter, puis continuer la conversation par écrit (pas de saisie vocale) | Élève | MVP-Must | REQ-TTS-001 | Aucun micro n'est demandé | Non commencé | — | e2e/p2-tts.spec.ts |
| REQ-TTS-003 | DEC-038 | Interface `TTSProvider`, cache des fichiers audio, repli sur la synthèse du navigateur | Système | MVP-Must | — | Deuxième lecture servie depuis le cache ; fournisseur indisponible → Web Speech API | Non commencé | — | api/integrations/test_tts_cache.py |
| REQ-TTS-004 | §22, SA | Voix par langue (en, de) configurable | SA | MVP-Should | REQ-SA-005 | `languages.tts_voice_default` utilisée | Non commencé | — | api/integrations/test_tts_voice.py |
| REQ-TTS-005 | §19, DEC-025 | Audio TTS pour les items d'écoute (`listening_mcq`) et les blocs audio des leçons | Élève | MVP-Should | REQ-TTS-003 | Les items d'écoute sont jouables, et rejouables hors ligne s'ils sont en cache | Non commencé | — | web/learning/ListeningItem.test.tsx |

## BRG — Pont entre les parcours

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-BRG-001 | §5, §38 | Utiliser les connaissances récemment étudiées en P1 pour créer des activités P2 | Élève | MVP-Must | REQ-SRS-006, REQ-P2-003 | Une notion étudiée dans une leçon des 14 derniers jours apparaît comme notion cible d'une conversation recommandée | Non commencé | — | api/domain/test_bridge_selection.py, e2e/bridge-p1-to-p2.spec.ts |
| REQ-BRG-002 | §5 | Exemple de référence : Past Simple étudié → « Tell me about your last weekend » | Élève | MVP-Must | REQ-BRG-001 | Cas d'évaluation IA dédié + données de démo reproduisant l'exemple | Non commencé | — | api/ai_eval/cases/bridge_past_simple.yaml |
| REQ-BRG-003 | §5 | Boucle Cours → Mémorisation → Communication → Réutilisation → Renforcement | Élève | MVP-Must | REQ-BRG-005 | Une réutilisation incorrecte crée un événement d'échec SRS et un renforcement ; une réutilisation correcte allonge l'intervalle | Non commencé | — | api/memory/test_bridge_feedback_loop.py |
| REQ-BRG-004 | DEC-028 | Sélection déterministe : fenêtre de 14 jours, priorité fragilité × récence, 5 notions au maximum | Système | MVP-Must | — | Fonction pure testée avec une horloge fixe | Non commencé | — | api/domain/test_bridge_selection.py |
| REQ-BRG-005 | DEC-028 | L'IA rapporte l'usage (correct/incorrect) des notions cibles ; le backend le convertit en événements de révision | Système | MVP-Must | REQ-AI-006, REQ-SRS-014 | Usage correct → note 4 ; incorrect → note 2 ; événement `source=conversation` | Non commencé | — | api/memory/test_bridge_feedback_loop.py |
| REQ-BRG-006 | §14, §5 | Recommandation de situation fondée sur les notions du pont | Élève | MVP-Must | REQ-BRG-004 | La situation recommandée couvre la catégorie de la notion (ex. passé → raconter une expérience) | Non commencé | — | api/communication/test_recommendation.py |
| REQ-BRG-901 | §42 | Recommandations personnalisées avancées | Élève | Futur | — | — | Non commencé | — | — |

## SRS — Mémorisation et répétition espacée

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-SRS-001 | §1, §16, §36 | Identifier les notions susceptibles d'être oubliées et programmer leur révision au moment approprié | Élève | MVP-Must | REQ-SRS-003 | `due_at` calculé pour chaque notion apprise | Testé | apps/api/app/modules/memory/engine.py (projection), app/domain/srs/ | apps/api/tests/integration/test_memory.py::test_answers_feed_the_memory_and_the_daily_review, apps/api/tests/unit/srs/ |
| REQ-SRS-002 | §16 | Intervalle plus long si maîtrisé, plus court si oublié ou fragile | Élève | MVP-Must | REQ-SRS-003 | Propriété testée : note ≥ 4 → intervalle croissant ; note < 3 → intervalle réinitialisé | Testé | apps/api/app/domain/srs/scheduler.py | apps/api/tests/unit/srs/test_scheduler.py |
| REQ-SRS-003 | §17, DEC-023 | SM-2 adapté (adaptations documentées dans SRS_ALGORITHM.md) | Système | MVP-Must | — | Couverture ≥ 95 % du module `domain/srs` | Testé | apps/api/app/domain/srs/ (adaptations SRS_ALGORITHM §3) | apps/api/tests/unit/srs/ (238 tests) |
| REQ-SRS-004 | §17, Mission §11 | Facteurs pris en compte : réussite, échec, hésitation, fréquence des erreurs, historique, délai depuis la dernière révision, difficulté estimée | Système | MVP-Must | REQ-SRS-003 | Un test par facteur démontre son effet sur l'intervalle ou la facilité | Testé | apps/api/app/domain/srs/scheduler.py, grading.py | apps/api/tests/unit/srs/test_scheduler.py, test_grading.py |
| REQ-SRS-005 | §17 | Calendrier personnalisé (pas le même pour tous) | Élève | MVP-Must | REQ-SRS-004 | Deux élèves aux historiques différents obtiennent des `due_at` différents | Testé | apps/api/app/modules/memory/engine.py (état par élève) | apps/api/tests/unit/srs/test_scheduler.py, apps/api/tests/integration/test_memory.py::test_events_replay_to_the_stored_state |
| REQ-SRS-006 | §18 | Éléments P1 suivis : vocabulaire, expressions, règles grammaticales, concepts, notions étudiées, erreurs | Élève | MVP-Must | REQ-SRS-009 | `notions.kind` couvre ces types ; source `lesson`, `exercise` ou `correction` | Testé | apps/api/app/modules/learning/practice.py (_to_memory, _lesson_to_memory) | apps/api/tests/integration/test_memory.py::test_answers_feed_the_memory_and_the_daily_review |
| REQ-SRS-007 | §18 | Éléments P2 suivis : vocabulaire rencontré, expressions, structures de phrases, formulations naturelles, concepts utilisés, erreurs répétées | Élève | MVP-Must | REQ-SRS-009 | Source `conversation` ou `correction` | En cours | Sources `conversation` prévues (Phase 10) ; notions personnelles déjà créées par les corrections | apps/api/tests/integration/test_memory.py::test_corrections_become_personal_notions |
| REQ-SRS-008 | §18, §44 | Réutilisation active : rappel avant révélation, exercices de production | Élève | MVP-Must | REQ-SRS-010 | La flashcard masque la réponse jusqu'à l'action de l'élève ; certaines révisions sont des productions | Testé | apps/web/src/features/memory/flashcard-session.tsx | apps/web/src/features/memory/flashcard-session.test.tsx, apps/web/e2e/memory.spec.ts |
| REQ-SRS-009 | DEC-024, Mission §11 | Dédoublonnage des notions avec conservation de la provenance | Système | MVP-Must | — | Même notion depuis P1 et P2 → 1 `learner_notion`, 2 `notion_sources` | Testé | apps/api/app/modules/memory/engine.py (meet) | apps/api/tests/integration/test_memory.py::test_answers_feed_the_memory_and_the_daily_review |
| REQ-SRS-010 | Mission 8.1 | Flashcards (recto, verso, exemples, audio TTS) avec auto-évaluation Again/Hard/Good/Easy | Élève | MVP-Must | REQ-SRS-003 | L'auto-évaluation est convertie en note 1/3/4/5 | Testé | apps/api/app/modules/memory/service.py (review), web flashcard-session.tsx (écoute TTS navigateur) | apps/api/tests/integration/test_memory.py::test_ratings_suspension_and_language_scope, apps/web/e2e/memory.spec.ts |
| REQ-SRS-011 | §33, §36 | Session « révisions du jour » (notions dues, par langue) | Élève | MVP-Must | REQ-SRS-001 | Ordre : en retard d'abord, puis fragiles, puis dues ; limite quotidienne configurable | Testé | apps/api/app/modules/memory/service.py (due), web routes/app/review/ | apps/api/tests/integration/test_memory.py::test_new_notions_respect_the_daily_limit_and_the_curve, apps/web/e2e/memory.spec.ts |
| REQ-SRS-012 | §36, Mission 8.1 | Courbe de l'oubli / courbe de mémorisation visualisée (rétention estimée dans le temps) | Élève | MVP-Must | REQ-SRS-003 | Graphique par langue : rétention estimée et prévision des révisions | Testé | apps/api/app/domain/srs/retention.py (planned_retention_curve), web features/memory/memory-curve.tsx | apps/api/tests/unit/srs/test_retention.py, apps/api/tests/integration/test_memory.py::test_new_notions_respect_the_daily_limit_and_the_curve, apps/web/e2e/memory.spec.ts |
| REQ-SRS-013 | Mission §11 | Moteur déterministe, pur, testable, indépendant du fournisseur IA | Système | MVP-Must | — | Aucun I/O dans `domain/srs` ; horloge injectée | Testé | apps/api/app/domain/srs/ (aucun I/O) | apps/api/tests/unit/srs/ |
| REQ-SRS-014 | DEC-039 | Événements de révision append-only, rejouables pour recalculer l'état | Système | MVP-Must | REQ-SRS-013 | Rejouer tous les événements reproduit exactement l'état stocké | Testé | apps/api/app/modules/memory/engine.py (record, project) ; RLS append-only | apps/api/tests/integration/test_memory.py::test_events_replay_to_the_stored_state, ::test_memory_is_private_to_its_learner |
| REQ-SRS-015 | §7 | Les corrections (P1 réponses libres et P2) alimentent la mémorisation après validation de leur structure | Élève | MVP-Must | REQ-AI-006 | Une correction validée crée ou met à jour une notion `error_pattern` ou `natural_phrasing` | Testé | apps/api/app/modules/memory/engine.py (record_corrections) — P1 ; P2 en Phase 10 | apps/api/tests/integration/test_memory.py::test_corrections_become_personal_notions |
| REQ-SRS-016 | §22, Mission §11 | Données SRS séparées par utilisateur et par langue | Élève | MVP-Must | — | Voir REQ-LANG-002 | Testé | apps/api/app/modules/memory/service.py (filtre language_code, 404 hors langues) | apps/api/tests/integration/test_memory.py::test_ratings_suspension_and_language_scope, ::test_memory_is_private_to_its_learner |
| REQ-SRS-017 | Implicite §36 | Notion suspendue ou retirée par l'élève (« je connais déjà », « ne plus réviser ») | Élève | MVP-Should | — | Statut `suspended` exclu de la file | Testé | apps/api/app/modules/memory/service.py (set_status) | apps/api/tests/integration/test_memory.py::test_ratings_suspension_and_language_scope, apps/web/e2e/memory.spec.ts |

## LVL — Adaptation dynamique du niveau

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-LVL-001 | §21 | Le niveau initial n'est pas définitif ; les performances sont observées sur une fenêtre d'activités | Élève | MVP-Must | REQ-P1-004, REQ-P2-011 | L'évaluation se déclenche après chaque leçon évaluée ou conversation notée | Non commencé | — | api/domain/test_leveling.py |
| REQ-LVL-002 | §21 | Fenêtre P1 : 5 dernières leçons | Système | MVP-Must | REQ-LVL-001 | Fenêtre incomplète → aucune proposition | Non commencé | — | api/domain/test_leveling.py |
| REQ-LVL-003 | §21 | Fenêtre P2 : 3 dernières conversations IA | Système | MVP-Must | REQ-LVL-001 | Idem pour le P2 | Non commencé | — | api/domain/test_leveling.py |
| REQ-LVL-004 | §21, DEC-021 | Résultats régulièrement > 90 % → « Passer au niveau supérieur ? » | Élève | MVP-Must | REQ-LVL-002 | Moyenne > 90 % et aucune activité < 70 % → proposition `up` | Non commencé | — | api/domain/test_leveling.py |
| REQ-LVL-005 | §21, DEC-012 | Résultats régulièrement < 50 % → « Renforcer le niveau inférieur ? » | Élève | MVP-Must | REQ-LVL-002 | Moyenne < 50 % → proposition `reinforce_lower` ; acceptation = renforcement, sans baisse du niveau sauf choix explicite | Non commencé | — | api/domain/test_leveling.py |
| REQ-LVL-006 | §21, §36 | Aucun changement automatique sans confirmation de l'utilisateur | Élève | MVP-Must | REQ-LVL-004 | Le niveau ne change qu'à l'acceptation ; la décision est horodatée | Non commencé | — | api/progress/test_level_proposals.py, e2e/level-proposal.spec.ts |
| REQ-LVL-007 | §21, Mission §11 | Valeurs (fenêtres, seuils) ajustables | SA | MVP-Must | REQ-SA-007 | Lus depuis `platform_settings` | Non commencé | — | api/domain/test_leveling.py |
| REQ-LVL-008 | DEC-012 | Niveau personnel distinct du niveau de classe | Élève, Prof | MVP-Must | REQ-ONB-004 | Changer le niveau personnel ne change pas la classe | Non commencé | — | api/progress/test_level_proposals.py |
| REQ-LVL-009 | DEC-021 | Pas de nouvelle proposition après un refus avant renouvellement complet de la fenêtre | Élève | MVP-Should | REQ-LVL-006 | Vérifié par un test | Non commencé | — | api/domain/test_leveling.py |
| REQ-LVL-901 | §42 | Personnalisation approfondie | Élève | Futur | — | — | Non commencé | — | — |
| REQ-LVL-902 | §42 | Système de niveaux plus détaillé (sous-niveaux) | SA | Futur | — | — | Non commencé | — | — |

## PROG — Progression de l'élève

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-PROG-001 | §31, §36 | Progression générale | Élève | MVP-Must | — | Synthèse toutes langues confondues | Non commencé | — | api/progress/test_overview.py |
| REQ-PROG-002 | §31 | Progression par langue | Élève | MVP-Must | REQ-LANG-002 | Niveau, leçons validées, notions maîtrisées, conversations | Non commencé | — | api/progress/test_by_language.py |
| REQ-PROG-003 | §31, DEC-013 | Progression par compétence (vocabulary, grammar, reading, listening, writing) | Élève | MVP-Must | REQ-CNT-017 | Taux de réussite par compétence sur 30 jours glissants | Non commencé | — | api/progress/test_by_skill.py |
| REQ-PROG-004 | §31 | Notions maîtrisées | Élève | MVP-Must | REQ-SRS-003 | Liste `status=mastered` | Non commencé | — | api/progress/test_notions_lists.py |
| REQ-PROG-005 | §31 | Notions à revoir | Élève | MVP-Must | REQ-SRS-003 | Notions dues et fragiles | Non commencé | — | api/progress/test_notions_lists.py |
| REQ-PROG-006 | §31 | Résultats (évaluations, exercices, conversations) | Élève | MVP-Must | — | Liste paginée avec scores | Non commencé | — | api/progress/test_results.py |
| REQ-PROG-007 | §31 | Régularité des révisions | Élève | MVP-Must | REQ-SRS-014 | Jours actifs et révisions faites vs dues | Non commencé | — | api/progress/test_regularity.py |
| REQ-PROG-008 | §31 | Évolution dans le temps | Élève | MVP-Must | — | Graphique hebdomadaire des scores et des notions | Non commencé | — | web/progress/Timeline.test.tsx |
| REQ-PROG-009 | Mission 8.1, §45 | Tableau de bord élève | Élève | MVP-Must | REQ-GEN-007 | Voir REQ-GEN-007 | Non commencé | — | e2e/student-dashboard.spec.ts |
| REQ-PROG-901 | §42 | Gamification | Élève | Futur | — | — | Non commencé | — | — |
| REQ-PROG-902 | §42 | Badges | Élève | Futur | — | — | Non commencé | — | — |

## HIST — Historique

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-HIST-001 | §32, §36 | Historique : cours suivis, exercices, résultats, révisions, erreurs, notions apprises, notions oubliées, corrections, conversations IA, progression | Élève | MVP-Must | REQ-SRS-014, REQ-P2-003 | Flux chronologique paginé incluant ces 10 types d'événements | Non commencé | — | api/progress/test_history.py |
| REQ-HIST-002 | §32 | L'historique alimente la personnalisation (recommandations, pont, SRS, niveau) | Système | MVP-Must | REQ-BRG-004 | Les sélections du pont et des recommandations lisent ces données | Non commencé | — | api/domain/test_bridge_selection.py |
| REQ-HIST-003 | §22 | Historique filtrable par langue et par type | Élève | MVP-Should | REQ-HIST-001 | Filtres fonctionnels | Non commencé | — | api/progress/test_history.py |
| REQ-HIST-004 | Implicite §32 | « Notion oubliée » = notion passée de review/mastered à un échec (lapse) | Système | MVP-Must | REQ-SRS-003 | L'événement `lapse` est tracé dans l'historique | Non commencé | — | api/memory/test_lapse_history.py |

## TCH — Suivi professeur

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-TCH-001 | §39, Mission 8.2 | Tableau de bord du professeur | Prof | MVP-Must | REQ-TCH-002 | Classes, élèves actifs, alertes (notions difficiles, élèves en difficulté) | Non commencé | — | e2e/teacher-dashboard.spec.ts |
| REQ-TCH-002 | §29, §30, §39 | Consulter ses classes | Prof | MVP-Must | REQ-RBAC-004 | Uniquement les classes affectées | Non commencé | — | api/teaching/test_classes.py |
| REQ-TCH-003 | §29, §30, §39 | Consulter ses élèves | Prof | MVP-Must | REQ-RBAC-004 | Uniquement les élèves inscrits dans ses classes | Non commencé | — | api/teaching/test_students.py |
| REQ-TCH-004 | §30, §39, Mission 8.2 | Résultats individuels et collectifs | Prof | MVP-Must | REQ-P1-004 | Scores par leçon et par élève, moyennes de classe | Non commencé | — | api/teaching/test_results.py |
| REQ-TCH-005 | §30, §39 | Progression de la classe | Prof | MVP-Must | REQ-TCH-004 | Leçons validées par élève, taux de validation | Non commencé | — | api/teaching/test_progress.py |
| REQ-TCH-006 | §30 | Activité (dernière connexion, leçons, révisions) | Prof | MVP-Must | — | P1 et révisions des notions issues des contenus de la classe | Non commencé | — | api/teaching/test_activity.py |
| REQ-TCH-007 | §29, §30, §39 | Erreurs fréquentes | Prof | MVP-Must | REQ-CNT-018 | Top des notions et exercices les plus échoués de la classe (P1 uniquement) | Non commencé | — | api/teaching/test_frequent_errors.py |
| REQ-TCH-008 | §29, §30 | Notions difficiles | Prof | MVP-Must | REQ-SRS-003 | Notions au taux d'échec le plus élevé ou au plus grand nombre de lapses | Non commencé | — | api/teaching/test_difficult_notions.py |
| REQ-TCH-009 | §30, §39 | Notions à revoir | Prof | MVP-Must | REQ-SRS-001 | Notions de la classe dues ou fragiles chez une majorité d'élèves | Non commencé | — | api/teaching/test_notions_to_review.py |
| REQ-TCH-010 | §30 | Évolution individuelle | Prof | MVP-Must | REQ-TCH-004 | Fiche élève : courbe des scores P1 | Non commencé | — | api/teaching/test_student_detail.py |
| REQ-TCH-011 | §39, Mission 8.2 | Historique autorisé (P1 uniquement, classes affectées) | Prof | MVP-Must | REQ-RBAC-008 | Aucune entrée P2 dans l'historique vu par le professeur | Non commencé | — | api/rbac/test_p2_privacy.py |
| REQ-TCH-012 | §29 | Suivre les révisions (régularité des élèves sur les notions de la classe) | Prof | MVP-Must | REQ-SRS-014 | Pourcentage de révisions faites vs dues par élève | Non commencé | — | api/teaching/test_reviews_tracking.py |
| REQ-TCH-013 | §39 | Ajouter des élèves selon les permissions accordées | Prof autorisé | MVP-Must | REQ-ADM-009, REQ-CSV-001, REQ-INV-008 | Voir ces exigences | Testé | apps/api/app/modules/school/students.py, routes/teach/students.tsx | apps/api/tests/integration/test_school.py::test_teacher_permissions_and_class_scope |
| REQ-TCH-014 | DEC-007 | Aucune donnée ni statistique issue du P2 | Prof | MVP-Must | REQ-RBAC-008 | Vérifié par un test | Non commencé | — | api/rbac/test_p2_privacy.py |
| REQ-TCH-015 | DEC-012 | Voir les propositions et changements de niveau des élèves (P1) | Prof | MVP-Should | REQ-LVL-006 | Historique de niveau sur la fiche élève | Non commencé | — | api/teaching/test_student_detail.py |
| REQ-TCH-901 | §42 | Statistiques avancées | Prof | Futur | — | — | Non commencé | — | — |
| REQ-TCH-902 | §42 | Rapports pédagogiques | Prof | Futur | — | — | Non commencé | — | — |

## NOTIF — Notifications

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-NOTIF-001 | §33, §36 | Notifications push sur l'appareil (interprétation de « locales » : DEC-039) | Élève | MVP-Must | REQ-NOTIF-008 | Abonnement Web Push après consentement explicite | Non commencé | — | api/notifications/test_push.py |
| REQ-NOTIF-002 | §33 | « Tes révisions du jour sont disponibles. » | Élève | MVP-Must | REQ-SRS-011 | Envoyée à l'heure choisie si des révisions sont dues | Non commencé | — | api/notifications/test_daily_reminder.py |
| REQ-NOTIF-003 | §33 | « N notions t'attendent aujourd'hui. » (nombre réel) | Élève | MVP-Must | REQ-SRS-011 | N = nombre de notions dues pour la journée locale | Non commencé | — | api/notifications/test_daily_reminder.py |
| REQ-NOTIF-004 | §33 | « Une nouvelle activité de communication t'attend. » | Élève | MVP-Must | REQ-BRG-006 | Envoyée lorsqu'une nouvelle recommandation du pont est disponible (au plus 1 par jour) | Non commencé | — | api/notifications/test_communication_activity.py |
| REQ-NOTIF-005 | §33 | Notifications liées au système de répétition espacée | Système | MVP-Must | REQ-SRS-001 | Le planificateur lit `learner_notions.due_at` | Non commencé | — | api/notifications/test_scheduler.py |
| REQ-NOTIF-006 | Mission 8.1 | Préférences : activation, heure du rappel, types de notification | Élève | MVP-Must | — | Heure locale respectée selon le fuseau de l'élève | Non commencé | — | api/notifications/test_preferences.py |
| REQ-NOTIF-007 | Implicite | Centre de notifications dans l'application (non lues, marquer comme lu) | Élève | MVP-Should | — | Badge de non-lus | Non commencé | — | web/notifications/NotificationCenter.test.tsx |
| REQ-NOTIF-008 | DEC-039 | Fonctionne application fermée (Android et ordinateur ; iOS ≥ 16.4 si la PWA est installée) | Élève | MVP-Must | REQ-OFF-009 | Test manuel documenté par plateforme ; les abonnements invalides sont nettoyés | Non commencé | — | docs/TEST_PLAN.md (recette manuelle) |

## OFF — Hors ligne et synchronisation

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-OFF-001 | §34, §36 | Télécharger les flashcards | Élève | MVP-Must | REQ-OFF-009 | Paquet par langue (dues + 7 jours) stocké dans IndexedDB | Non commencé | — | e2e/offline-reviews.spec.ts |
| REQ-OFF-002 | §34 | Télécharger le vocabulaire | Élève | MVP-Must | REQ-OFF-001 | Listes de vocabulaire des leçons en cours disponibles hors ligne | Non commencé | — | e2e/offline-reviews.spec.ts |
| REQ-OFF-003 | §34, §36 | Révisions programmées réalisables hors ligne | Élève | MVP-Must | REQ-OFF-001 | Une session de révision complète se déroule sans réseau | Non commencé | — | e2e/offline-reviews.spec.ts |
| REQ-OFF-004 | §34 | Certains exercices hors ligne (correction déterministe uniquement) | Élève | MVP-Must | REQ-CNT-017 | Les exercices free_text sont exclus et signalés comme nécessitant une connexion | Non commencé | — | e2e/offline-exercises.spec.ts |
| REQ-OFF-005 | §34 | Les fonctions IA exigent une connexion : message clair hors ligne | Élève | MVP-Must | — | Les écrans P2 et la génération IA affichent un état « hors ligne » sans erreur | Non commencé | — | e2e/offline-ai-disabled.spec.ts |
| REQ-OFF-006 | §34 | Résultats hors ligne enregistrés localement | Élève | MVP-Must | REQ-OFF-003 | Événements stockés avec un UUID client | Non commencé | — | web/offline/outbox.test.ts |
| REQ-OFF-007 | §34, §36 | Synchronisation dès le retour de la connexion | Élève | MVP-Must | REQ-SRS-014 | `/api/v1/sync` rejoue les événements ; l'état local est remplacé par celui du serveur | Non commencé | — | api/memory/test_sync.py, e2e/offline-sync-reconnect.spec.ts |
| REQ-OFF-008 | DEC-039 | Idempotence et multi-appareils sans conflit | Système | MVP-Must | REQ-OFF-007 | Envoyer deux fois le même lot ne change rien ; deux appareils fusionnés dans l'ordre chronologique | Non commencé | — | api/memory/test_sync_idempotency.py |
| REQ-OFF-009 | DEC-039 | PWA installable, application disponible hors ligne (service worker) | Élève | MVP-Must | — | Manifeste valide ; audit Lighthouse PWA « installable » | Non commencé | — | e2e/pwa-installable.spec.ts |
| REQ-OFF-010 | Implicite §34 | Indicateur d'état de connexion et de synchronisation (éléments en attente) | Élève | MVP-Must | REQ-OFF-006 | Badge « N en attente » ; erreurs de synchronisation visibles | Non commencé | — | web/offline/SyncStatus.test.tsx |
| REQ-OFF-011 | DEC-040, PRIV | Purge des données locales à la déconnexion | Élève | MVP-Must | — | IndexedDB vidée au logout | Non commencé | — | web/offline/logout-purge.test.ts |
| REQ-OFF-012 | DEC-039 | Bornage des horodatages client (pas d'événement dans le futur ni trop ancien) | Système | MVP-Must | REQ-OFF-007 | Les horodatages hors bornes sont ramenés à `received_at` | Non commencé | — | api/memory/test_sync.py |
| REQ-OFF-901 | §42 | Fonctionnalités hors ligne supplémentaires | Élève | Futur | — | — | Non commencé | — | — |

## SEC — Sécurité

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-SEC-001 | Mission §9 | Mots de passe hachés en Argon2id, jamais en clair | Système | MVP-Must | — | Paramètres Argon2id documentés ; aucun secret en clair en base | Testé | app/core/security/passwords.py | apps/api/tests/integration/test_auth.py |
| REQ-SEC-002 | Mission §9 | Secrets hors Git ; `.env.example` sans valeur réelle | Système | MVP-Must | — | Scan de secrets en CI (gitleaks) | Testé | .env.example, .gitignore, app/core/config.py | git ls-files vérifié |
| REQ-SEC-003 | Mission §9 | Clés API jamais dans le frontend | Système | MVP-Must | REQ-SEC-002 | Le bundle web ne contient aucune clé (test de build) | Non commencé | — | web/build/no-secrets.test.ts |
| REQ-SEC-004 | Mission §9 | Protection OWASP Top 10 : validation des entrées (Pydantic), ORM paramétré, XSS (nettoyage + échappement), SSRF interdit | Système | MVP-Must | — | Tests ciblés et revue de sécurité | Non commencé | — | api/security/test_owasp.py |
| REQ-SEC-005 | DEC-033 | Protection CSRF (double-submit) sur les requêtes mutantes | Système | MVP-Must | — | Une mutation sans jeton CSRF → 403 | Non commencé | — | api/security/test_csrf.py |
| REQ-SEC-006 | Mission §9 | Limitation des requêtes (auth, IA, inscription, codes d'invitation) | Système | MVP-Must | — | Seuils dans la configuration ; 429 au-delà | Non commencé | — | api/security/test_rate_limit.py |
| REQ-SEC-007 | Mission §9 | Journal d'audit des opérations sensibles (append-only) | Système | MVP-Must | — | Connexions, échecs, créations ou suppressions de comptes, CSV, permissions, codes, paramètres, changements de niveau | Non commencé | — | api/security/test_audit.py |
| REQ-SEC-008 | Mission §9 | En-têtes de sécurité : CSP stricte, HSTS, X-Content-Type-Options, Referrer-Policy, frame-ancestors | Système | MVP-Must | — | Vérifiés par un test et par la configuration Caddy | Non commencé | — | api/security/test_headers.py |
| REQ-SEC-009 | Mission §9 | Uploads sécurisés : liste blanche de types, vérification des signatures (magic bytes), taille, stockage privé, URL signées | Système | MVP-Must | — | Un exécutable renommé en `.pdf` est rejeté | Non commencé | — | api/security/test_uploads.py |
| REQ-SEC-010 | DEC-033 | Sessions sécurisées : cookies httpOnly, Secure, SameSite=Strict ; révocation | Système | MVP-Must | REQ-AUTH-008 | Les attributs des cookies sont vérifiés | Testé | apps/api/app/modules/identity/router.py, apps/api/app/core/authz.py (session vivante vérifiée à chaque requête) | apps/api/tests/integration/test_auth.py::test_login_success_sets_httponly_cookies_and_me_works, apps/api/tests/integration/test_auth_hardening.py::test_logout_kills_the_access_token_immediately |
| REQ-SEC-011 | Mission §9, §15 | Tests prouvant l'impossibilité d'accéder aux ressources d'une autre école par manipulation d'identifiants | QA | MVP-Must | REQ-TEN-002 | Suite IDOR verte en CI | Non commencé | — | api/tenancy/test_cross_school_access.py |
| REQ-SEC-012 | Mission §14 | Audit de sécurité avant livraison | QA | MVP-Must | (toutes SEC) | Rapport dans `docs/SECURITY.md` ; aucune faille critique ouverte | Non commencé | — | revue /security-review |

## PRIV — Données personnelles

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-PRIV-001 | DEC-001, DEC-040 | Mineurs : consentement du représentant légal (attesté par l'école ou recueilli à l'inscription autonome) | Admin, Élève | MVP-Must | — | Horodatage et auteur de l'attestation stockés | Non commencé | — | api/auth/test_minor_signup.py, api/students/test_csv_consent.py |
| REQ-PRIV-002 | DEC-041 | Minimisation des données transmises aux fournisseurs IA et TTS | Système | MVP-Must | — | Voir REQ-AI-010 | Non commencé | — | api/integrations/test_llm_payload_privacy.py |
| REQ-PRIV-003 | DEC-042 | Conservation : messages bruts 12 mois puis purge automatique ; audit 12 mois | Système | MVP-Must | — | Job de purge testé avec une horloge simulée | Non commencé | — | api/workers/test_retention_purge.py |
| REQ-PRIV-004 | DEC-042 | L'élève supprime ses conversations et demande la suppression de son compte | Élève | MVP-Must | — | La suppression du compte anonymise les résultats d'école et efface les données personnelles sous 30 jours | Non commencé | — | api/me/test_account_deletion.py |
| REQ-PRIV-005 | DEC-043 | Transferts de données hors d'Algérie soumis à validation juridique avant la production | PO | MVP-Must | — | Décision documentée avant le déploiement (statut Bloqué possible) | Non commencé | — | — |
| REQ-PRIV-006 | DEC-001 | Politique de confidentialité et mentions (loi 18-07) affichées ; acceptation à l'inscription | Tous | MVP-Must | — | Page accessible ; version acceptée stockée | Non commencé | — | e2e/legal-pages.spec.ts |
| REQ-PRIV-007 | DEC-008 | Au départ d'une école, l'élève conserve ses données personnelles et l'école ses résultats historiques | Système | MVP-Must | REQ-ADM-008 | Vérifié par un test | Non commencé | — | api/students/test_student_leaves.py |

## A11Y — Accessibilité et UX

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-A11Y-001 | Mission §12 | Conformité WCAG 2.2 AA applicable | Tous | MVP-Must | — | 0 violation axe « serious » ou « critical » sur les pages clés | En cours | apps/web/src/index.css, apps/web/src/components/ui/* | apps/web/e2e/auth.spec.ts (axe WCAG 2.2 AA : connexion clair/sombre, inscription, MFA, espaces élève/prof/admin) |
| REQ-A11Y-002 | Mission §12 | Navigation complète au clavier, focus visible | Tous | MVP-Must | — | Parcours critiques réalisables au clavier | Non commencé | — | e2e/a11y-keyboard.spec.ts |
| REQ-A11Y-003 | Mission §12, DEC-051 | Contrastes AA en thèmes clair et sombre | Tous | MVP-Must | — | Jetons de couleur vérifiés automatiquement | Non commencé | — | web/design/contrast.test.ts |
| REQ-A11Y-004 | Mission §12 | Responsive : mobile d'abord pour l'élève, ordinateur d'abord pour le personnel | Tous | MVP-Must | — | E2E exécutés en 390 px et 1440 px | En cours | apps/web/src/components/layout/app-shell.tsx | apps/web/playwright.config.ts (projets desktop 1440 px + Pixel 7) |
| REQ-A11Y-005 | Mission §12 | Compatibilité lecteur d'écran : libellés, `aria-live` pour le chat et les retours d'exercices | Tous | MVP-Must | — | Les nouveaux messages de l'IA sont annoncés | Non commencé | — | web/communication/Chat.a11y.test.tsx |
| REQ-A11Y-006 | Mission §12 | États de chargement, vide, d'erreur et de confirmation pour chaque écran | Tous | MVP-Must | — | Revue UI : aucun écran sans ces états | Non commencé | — | revue design |
| REQ-A11Y-007 | Mission §12 | Aucun bouton sans comportement réel (ou marqué indisponible) | Tous | MVP-Must | — | Revue E2E de recette | En cours | apps/web/src/components/layout/app-shell.tsx (entrées « Bientôt » désactivées) | apps/web/e2e/auth.spec.ts (aria-disabled vérifié) |
| REQ-A11Y-008 | Mission §12 | Expérience adaptée par rôle (élève engageant, prof suivi, admin gestion, SA supervision) | Tous | MVP-Must | — | Quatre layouts et navigations distincts dans le design system | Implémenté | apps/web/src/components/layout/app-shell.tsx, apps/web/src/routes/app.tsx, apps/web/src/routes/teach.tsx, apps/web/src/routes/school.tsx, apps/web/src/routes/platform.tsx | revue design (captures Phase 3) |

## NFR — Exigences non fonctionnelles

| ID | Source | Description | Rôle(s) | Priorité | Dépendances | Critères d'acceptation | Statut | Fichiers | Tests |
|---|---|---|---|---|---|---|---|---|---|
| REQ-NFR-001 | Mission §3 | Exécutable localement (Docker Compose, une commande) | Dev | MVP-Must | — | `make up` (ou équivalent) démarre l'ensemble ; README à jour | Testé | docker-compose.yml, infra/, .env.example, README.md | apps/web/e2e/smoke.spec.ts (6/6 OK en local) |
| REQ-NFR-002 | Mission §3, §19 | Préparé pour la production : images, migrations, procédure de déploiement, sauvegardes | DevOps | MVP-Must | — | `docs/DEPLOYMENT` (dans le README ou ARCHITECTURE) testé sur un environnement de préproduction local | Non commencé | — | recette |
| REQ-NFR-003 | Mission §15 | Tests unitaires, d'intégration, API, frontend, E2E, autorisation, multi-tenant, sync, SRS, IA, régression, accessibilité | QA | MVP-Must | — | CI verte ; couverture `domain/` ≥ 90 % | Non commencé | — | .github/workflows/ci.yml |
| REQ-NFR-004 | Mission §15 | Données de démo : au moins 2 écoles, des administrateurs, plusieurs professeurs, des classes et des élèves | Dev, QA | MVP-Must | — | Seeds idempotents ; comptes de démo documentés | Non commencé | — | api/seeds/test_seed_integrity.py |
| REQ-NFR-005 | DEC-050 | i18n (français au lancement), CSS en propriétés logiques prêtes pour le RTL | Tous | MVP-Must | — | Aucun texte en dur dans les composants (lint i18n) | Non commencé | — | web/i18n/no-hardcoded-strings lint |
| REQ-NFR-006 | Implicite | Performance : API p95 < 300 ms hors IA ; premier affichage élève < 2,5 s en 4G | Tous | MVP-Should | — | Mesures Lighthouse et k6 léger documentées | Non commencé | — | perf/ |
| REQ-NFR-007 | ARCHITECTURE §7 | Observabilité : logs JSON structurés, `/api/health`, `/api/ready` | DevOps | MVP-Must | — | Endpoints testés | Testé | apps/api/app/core/health.py, apps/api/app/core/logging.py | apps/api/tests/unit/test_health.py, e2e smoke /api/ready |
| REQ-NFR-008 | Mission §6 | CI (lint, types, tests, build, E2E) | DevOps | MVP-Must | — | Workflow GitHub Actions présent et vert | Implémenté | .github/workflows/ci.yml | Non exécuté : dépôt sans remote GitHub |
| REQ-NFR-009 | Mission §6, §19 | Documentation complète et tenue à jour (docs/*) | Tous | MVP-Must | — | Revue finale section par section du CDC | Non commencé | — | revue documentaire |
| REQ-NFR-010 | ARCHITECTURE §8 | Capacité cible : ~50 écoles / 10 000 élèves actifs | Système | MVP-Should | — | API sans état, index présents, test de charge léger | Non commencé | — | perf/ |
| REQ-NFR-011 | Mission §15 | Aucun appel IA payant dans les tests automatisés standards | QA | MVP-Must | REQ-AI-004 | La CI échoue si une clé de fournisseur réelle est configurée en mode test | Non commencé | — | api/conftest.py guard |
| REQ-NFR-012 | Mission §16 | Code typé, lint strict (mypy strict, `tsc` strict, Ruff, ESLint) | Dev | MVP-Must | — | CI bloquante | Implémenté | apps/api/pyproject.toml, apps/web/eslint.config.js, apps/web/tsconfig.app.json | ruff/mypy/eslint/tsc OK en local |
| REQ-NFR-013 | §24, DEC-033 | Service d'envoi d'e-mails abstrait (Mailpit en dev, fournisseur en production) avec gabarits FR | Système | MVP-Must | — | Interface `EmailSender` ; e-mails capturés dans les tests | Non commencé | — | api/integrations/test_email.py |
| REQ-NFR-014 | ARCHITECTURE | Stockage objet abstrait (SeaweedFS en local, S3-compatible en production) | Système | MVP-Must | — | Interface `ObjectStorage` ; URL signées | Non commencé | — | api/integrations/test_storage.py |

---

## Couverture : section CDC → IDs

| § | Titre | IDs |
|---|---|---|
| 1 | Présentation | REQ-GEN-001, REQ-GEN-002, REQ-SRS-001 |
| 2 | Objectifs | REQ-GEN-003, REQ-P1-001, REQ-P2-003, REQ-AI-002, REQ-AI-016, REQ-SRS-001, REQ-BRG-001, REQ-TCH-001, REQ-LANG-001 |
| 3 (3.1, 3.2) | Les deux parcours | REQ-GEN-005, REQ-GEN-004, REQ-P1-001, REQ-P2-003, REQ-P2-009, REQ-TCH-001 |
| 4 | Utilisation simultanée | REQ-ONB-003 |
| 5 | Pont | REQ-BRG-001…006 |
| 6 (6.1) | Rôle de l'IA, adaptation au niveau | REQ-AI-001, REQ-AI-002, REQ-AI-016, REQ-P2-004, REQ-P2-015 |
| 7 | Correction des réponses ouvertes | REQ-P1-008, REQ-AI-003, REQ-SRS-015 |
| 8 | Audio et TTS | REQ-TTS-001…003, REQ-P2-901…903 |
| 9 | Contenu pédagogique | REQ-CNT-001, REQ-CNT-017 |
| 10 | Contenus des écoles | REQ-CNT-003…007 |
| 11 | Création de contenu par les professeurs | REQ-CNT-008…010, REQ-RBAC-003 |
| 12 | Structure du P1 | REQ-CNT-011, REQ-P1-001…004 |
| 13 | Seuil de 70 % | REQ-P1-005…007, REQ-P1-010, REQ-P1-013 |
| 14 | Fonctionnement du P2 | REQ-P2-001…007, REQ-P2-010 |
| 15 | Situations | REQ-P2-008 |
| 16 | Courbe de l'oubli | REQ-SRS-001, REQ-SRS-002, REQ-SRS-012 |
| 17 | Algorithme SRS | REQ-SRS-003…005 |
| 18 | Éléments mémorisables | REQ-SRS-006…009 |
| 19 | Test de niveau | REQ-PLC-001, REQ-PLC-002, REQ-PLC-006 |
| 20 | Débutant complet | REQ-PLC-003 |
| 21 | Adaptation dynamique du niveau | REQ-LVL-001…007 |
| 22 | Plusieurs langues | REQ-LANG-001…004, REQ-SRS-016 |
| 23 | Inscription des élèves (P1) | REQ-ADM-002, REQ-ADM-009, REQ-ORG-004, REQ-ORG-006, REQ-CSV-001 |
| 24 | Première connexion | REQ-AUTH-004…006, REQ-ONB-004, REQ-RBAC-007 |
| 25 | Import CSV | REQ-CSV-001…010 |
| 26 | Inscription des autonomes | REQ-AUTH-002, REQ-AUTH-003, REQ-ONB-001, REQ-ONB-002, REQ-ONB-007 |
| 27 | Codes d'invitation | REQ-INV-001…005, REQ-INV-010 |
| 28 | Multi-écoles | REQ-TEN-001…007 |
| 29 | Rôles | REQ-RBAC-001, REQ-TCH-*, REQ-ADM-*, REQ-SA-* |
| 30 | Suivi du professeur | REQ-TCH-002…010, REQ-RBAC-004 |
| 31 | Progression de l'élève | REQ-PROG-001…008 |
| 32 | Historique | REQ-HIST-001…004 |
| 33 | Notifications | REQ-NOTIF-001…005 |
| 34 | Mode hors ligne | REQ-OFF-001…007 |
| 35 | Super-Admin et bibliothèque | REQ-SA-001…008, REQ-CNT-001, REQ-CNT-002 |
| 36 | MVP élève | REQ-AUTH-001, REQ-AUTH-002, REQ-LANG-001, REQ-ONB-002, REQ-ONB-003, REQ-PLC-001, REQ-PLC-003, REQ-P1-001, REQ-P2-003, REQ-AI-002, REQ-P1-008, REQ-TTS-001, REQ-SRS-011, REQ-SRS-012, REQ-PROG-001, REQ-HIST-001, REQ-NOTIF-001, REQ-OFF-003, REQ-OFF-007, REQ-LVL-006 |
| 37 | MVP P1 | REQ-CNT-001, REQ-CNT-004, REQ-P1-001…006, REQ-TCH-001, REQ-ORG-001 |
| 38 | MVP P2 | REQ-P2-001…016, REQ-AI-002, REQ-BRG-001, REQ-TTS-001 |
| 39 | MVP Professeur | REQ-AUTH-001, REQ-TCH-001…013, REQ-CNT-008 |
| 40 | MVP Admin d'école | REQ-ADM-001…008, REQ-CSV-001, REQ-ORG-001…006, REQ-INV-001 |
| 41 | MVP Super-Admin | REQ-SA-002…008 |
| 42 | Fonctionnalités futures | REQ-P1-901, REQ-P2-901…904, REQ-BRG-901, REQ-LVL-901, REQ-LVL-902, REQ-PROG-901, REQ-PROG-902, REQ-TCH-901, REQ-TCH-902, REQ-OFF-901 |
| 43 | Architecture pédagogique globale | REQ-GEN-001 |
| 44 | Principe directeur | REQ-GEN-006, REQ-SRS-008 |
| 45 | Résumé fonctionnel et vision | REQ-GEN-001, REQ-GEN-007 |

**45/45 sections couvertes.**

## Décomptes

| Domaine | MVP-Must | MVP-Should | Futur | Total |
|---|---|---|---|---|
| GEN | 6 | 1 | 0 | 7 |
| AUTH | 11 | 0 | 0 | 11 |
| ONB | 7 | 0 | 0 | 7 |
| INV | 9 | 1 | 0 | 10 |
| CSV | 13 | 1 | 0 | 14 |
| TEN | 8 | 0 | 0 | 8 |
| RBAC | 8 | 0 | 0 | 8 |
| ORG | 7 | 0 | 0 | 7 |
| ADM | 7 | 2 | 0 | 9 |
| SA | 8 | 1 | 0 | 9 |
| CNT | 21 | 0 | 0 | 21 |
| P1 | 11 | 2 | 1 | 14 |
| PLC | 6 | 1 | 0 | 7 |
| LANG | 4 | 0 | 0 | 4 |
| P2 | 16 | 0 | 4 | 20 |
| AI | 16 | 0 | 0 | 16 |
| TTS | 3 | 2 | 0 | 5 |
| BRG | 6 | 0 | 1 | 7 |
| SRS | 16 | 1 | 0 | 17 |
| LVL | 8 | 1 | 2 | 11 |
| PROG | 9 | 0 | 2 | 11 |
| HIST | 3 | 1 | 0 | 4 |
| TCH | 14 | 1 | 2 | 17 |
| NOTIF | 7 | 1 | 0 | 8 |
| OFF | 12 | 0 | 1 | 13 |
| SEC | 12 | 0 | 0 | 12 |
| PRIV | 7 | 0 | 0 | 7 |
| A11Y | 8 | 0 | 0 | 8 |
| NFR | 12 | 2 | 0 | 14 |
| **Total** | **275** | **18** | **13** | **306** |

> Ces décomptes sont recalculés à chaque mise à jour. La progression du MVP se mesure sur les 293 exigences MVP (Must + Should) au statut `Validé`.
