# Matrice RBAC — Lingua AI

> Références : CDC §11, §23, §25, §27, §28, §29, §30, §35, §39–§41 ; DEC-005 à DEC-008, DEC-026, DEC-030, DEC-033 à DEC-035 (`docs/DECISIONS.md`) ; RLS : `docs/DATABASE_SCHEMA.md` §8 ; chaîne d'autorisation : `docs/ARCHITECTURE.md` §5.

## 1. Rôles

Un compte = un rôle (DEC-006). Rôles exclusifs :

| Rôle | Rattachement | Périmètre |
|---|---|---|
| `super_admin` | plateforme (aucun `school_id`) | Écoles, administrateurs, langues, niveaux, paramètres globaux, bibliothèque globale, supervision (§35, §41). **N'accède pas** aux données pédagogiques nominatives des élèves par défaut (supervision agrégée) ; TOTP obligatoire (DEC-033). |
| `school_admin` | une école (`users.school_id`, immuable) | Toute l'organisation de **son** école : élèves, professeurs, classes, groupes, affectations, langues/niveaux de l'école, contenus `school`/`class` de l'école, codes d'invitation, imports CSV, permissions des professeurs (§29, §40). |
| `teacher` | une école (`users.school_id`, immuable) | **Uniquement ses classes affectées** (`class_teachers`) et leurs élèves (§30) ; ses contenus ; le reste via permissions déléguées (§11, §23, §39). |
| `student` | compte global ; 0..n `school_memberships` actives ; 0..n `class_enrollments` actives | **Ses propres données** (langues, SRS, P1, P2, historique) ; contenus des classes où il est inscrit (actif) ; bibliothèque globale publiée pour sa langue/son niveau (DEC-009). Un élève sans appartenance active = apprenant autonome. |

## 2. Permissions déléguables aux professeurs (DEC-035)

Accordées/retirées par le `school_admin` de l'école du professeur (`teacher_permissions`). Absence = refus.

| Permission | Effet | Limite |
|---|---|---|
| `students.create` | Créer manuellement un élève (§23, §39) | Uniquement inscrit dans **ses** classes |
| `students.import_csv` | Importer des élèves par CSV (§25) | Colonnes `class`/`group` limitées à **ses** classes |
| `students.invite` | Créer/copier/désactiver/régénérer des codes d'invitation (DEC-005) | Codes rattachés à **ses** classes |
| `content.publish_school` | Publier un contenu au niveau de l'école (`scope=school`) (§11) | Dans son école |

## 3. Chaîne d'autorisation (appliquée à chaque endpoint)

1. **Authentification** : JWT d'accès valide (cookie), utilisateur `status = active` ; si `must_change_password = true`, seuls `POST /auth/first-login/password` et `POST /auth/logout`, `GET /me` (minimal) sont autorisés → sinon `403 password_change_required`.
2. **Rôle** : le rôle figure dans la liste explicite de l'endpoint (refus par défaut, aucune route sans déclaration).
3. **Permission** : pour les actions déléguables, le professeur doit posséder la permission (§2).
4. **Tenant** : `school_id` pris **uniquement** du jeton (staff) ou des appartenances actives (élève) ; jamais du corps/de l'URL. Ressource hors école → **404** (pas 403, pour ne pas révéler l'existence).
5. **Affectation / propriété** : professeur → ressource liée à une classe de `class_teachers` ; élève → `user_id = self` ou inscription active à la classe ; auteur → `owner_id` pour modifier un brouillon.
6. **RLS PostgreSQL** : filet de sécurité même en cas d'oubli applicatif (DEC-030).
7. **Audit** : actions sensibles journalisées (`audit_logs`).

## 4. Matrice ressource × action × rôle

Légende : ✅ autorisé · ❌ refusé · 🔸 sous condition (voir note) · **P** = permission déléguée requise.
Colonnes : **SA** super_admin · **AD** school_admin · **PR** teacher · **ÉÉ** élève d'école · **AU** apprenant autonome.

### 4.1 Plateforme et écoles

| Ressource / action | SA | AD | PR | ÉÉ | AU | Notes |
|---|---|---|---|---|---|---|
| Écoles : créer / modifier / suspendre / archiver | ✅ | ❌ | ❌ | ❌ | ❌ | §41 |
| École : lire | ✅ toutes | 🔸 la sienne | 🔸 la sienne (fiche publique) | 🔸 écoles d'appartenance (nom) | ❌ | |
| École : paramètres MVP (`settings`) | ✅ | 🔸 la sienne | ❌ | ❌ | ❌ | |
| Administrateurs d'école : créer / associer / désactiver | ✅ | ❌ | ❌ | ❌ | ❌ | §41 |
| Langues, niveaux CECRL (référentiel) : gérer | ✅ | ❌ | ❌ | ❌ | ❌ | DEC-011 |
| Langues/niveaux proposés par l'école (`school_languages`) | ✅ | 🔸 la sienne | ❌ | ❌ | ❌ | §29, §40 |
| Paramètres globaux (`platform_settings`) | ✅ | ❌ | ❌ | ❌ | ❌ | seuils DEC-020/021 |
| Tableau de bord global (agrégé, sans données nominatives d'élèves) | ✅ | ❌ | ❌ | ❌ | ❌ | §29, §35 |
| Tableau de bord établissement | ❌ | 🔸 la sienne | ❌ | ❌ | ❌ | |
| Journaux d'audit : lire | ✅ tous | 🔸 sa école | ❌ | ❌ | ❌ | |
| Usage IA / coûts : lire | ✅ | 🔸 sa école (agrégé) | ❌ | ❌ | ❌ | DEC-036 |

### 4.2 Organisation de l'école

| Ressource / action | SA | AD | PR | ÉÉ | AU | Notes |
|---|---|---|---|---|---|---|
| Professeurs : créer / modifier / désactiver | ❌ | ✅ son école | ❌ | ❌ | ❌ | §40 |
| Permissions des professeurs : accorder / retirer | ❌ | ✅ son école | ❌ | ❌ | ❌ | DEC-035 |
| Classes : créer / modifier / archiver | ❌ | ✅ son école | 🔸 **créer** une classe dont il devient le professeur (langue active de son école) ; ni modifier ni archiver | ❌ | ❌ | §40, DEC-084 |
| Classes : lire | ❌ | ✅ son école | 🔸 classes affectées uniquement | 🔸 classes où inscrit (actif) | ❌ | §30 |
| Professeurs ↔ classes : affecter | ❌ | ✅ | ❌ | ❌ | ❌ | |
| Groupes : créer / modifier / supprimer | ❌ | ✅ | ❌ | ❌ | ❌ | DEC-010 |
| Élèves ↔ classes/groupes : affecter / retirer | ❌ | ✅ | 🔸 P `students.create` ou `students.import_csv`, **ses classes** | ❌ | ❌ | §23 |
| Élèves : créer manuellement | ❌ | ✅ | 🔸 **P** `students.create`, ses classes | ❌ | ❌ | §23, §39 |
| Élèves : import CSV (upload, validation, confirmation) | ❌ | ✅ | 🔸 **P** `students.import_csv`, ses classes | ❌ | ❌ | §25 |
| Élèves : lister / consulter fiche | ❌ | ✅ membres de son école | 🔸 élèves inscrits à ses classes | ❌ | ❌ | §30 |
| Élèves : modifier identité (nom, e-mail) | ❌ | 🔸 seulement si `pending_activation` | ❌ | ❌ | ❌ | DEC-006 : après activation, l'élève possède son profil |
| Élèves : réémettre mot de passe temporaire | ❌ | 🔸 `pending_activation` | 🔸 **P** `students.create`, élèves `pending_activation` de ses classes | ❌ | ❌ | DEC-034 |
| Élèves : envoyer lien de réinitialisation | ❌ | ✅ membres actifs | ❌ | ❌ | ❌ | pas de reset direct (compte global) |
| Élèves : départ de l'école (désactiver appartenance) | ❌ | ✅ | ❌ | ❌ | ❌ | DEC-008 |
| Codes d'invitation : créer / copier / désactiver / régénérer | ❌ | ✅ son école | 🔸 **P** `students.invite`, ses classes ; sans permission : les classes qu'il a **créées** (et dont il est encore professeur) | ❌ | ❌ | §27, DEC-005, DEC-084 |
| Code d'invitation : utiliser | ❌ | ❌ | ❌ | ✅ | ✅ | rôle `student` uniquement |

### 4.3 Contenus

| Ressource / action | SA | AD | PR | ÉÉ | AU | Notes |
|---|---|---|---|---|---|---|
| Cours `global` : créer / modifier / publier / archiver | ✅ | ❌ | ❌ | ❌ | ❌ | §35 |
| Cours `global` : mettre à disposition d'écoles (`school_library_access`) | ✅ | ❌ | ❌ | ❌ | ❌ | §35 |
| Cours `global` : lire | ✅ | 🔸 si mis à disposition | 🔸 si mis à disposition de son école | 🔸 publiés, via affectation ou niveau/langue | 🔸 publiés, sa langue (DEC-009) | |
| Cours `global` : copier dans l'école | ❌ | ✅ si mis à disposition | 🔸 **P** `content.publish_school` | ❌ | ❌ | DEC-004 (copie, jamais modification de l'original) |
| Cours `school` : créer / modifier / publier | ❌ | ✅ | 🔸 **P** `content.publish_school` (modifier : auteur ou admin) | ❌ | ❌ | §11 |
| Cours `class` (personnel) : créer / modifier / publier | ❌ | ✅ (lecture + archivage de tout cours de l'école) | ✅ ses cours | ❌ | ❌ | §11 par défaut |
| Cours : affecter à une classe/groupe | ❌ | ✅ | 🔸 ses classes ; cours `class` dont il est auteur ou cours `school` publié | ❌ | ❌ | §11 |
| Cours/leçons : lire en tant qu'apprenant | ❌ | ❌ | ❌ | 🔸 affectés à ses classes **actives** | 🔸 globaux publiés | DEC-008 |
| Exercices `draft` | ✅ (global) | ✅ école | 🔸 ses cours | ❌ jamais | ❌ jamais | DEC-026 |
| Clés de réponse (`answer_key`) | ✅ | ✅ | 🔸 ses cours | ❌ (sauf paquet hors-ligne, cf. OFFLINE_SYNC) | ❌ | |
| Documents PDF : téléverser | ✅ | ✅ | ✅ | ❌ | ❌ | DEC-003 |
| Documents PDF : lire | ✅ global | ✅ école | 🔸 ses documents + ceux des cours affectés à ses classes | 🔸 documents des leçons accessibles | 🔸 idem global | URL signée courte |
| Génération IA (exercices/flashcards/notions → brouillons) | ✅ global | ✅ | 🔸 ses cours | ❌ | ❌ | DEC-026 |
| Entraînement IA à la volée sur une leçon | ❌ | ❌ | ❌ | ✅ leçons accessibles | ✅ leçons accessibles | DEC-026, non compté |
| Situations de communication : gérer | ✅ global | 🔸 `school` (évolution, lecture seule MVP) | ❌ | ❌ | ❌ | §15 |
| Banque du test de niveau : gérer | ✅ | ❌ | ❌ | ❌ | ❌ | DEC-027 |

### 4.4 Apprentissage (données personnelles de l'élève)

| Ressource / action | SA | AD | PR | ÉÉ | AU | Notes |
|---|---|---|---|---|---|---|
| Profil, langues, parcours, préférences | ❌ | ❌ | ❌ | ✅ soi | ✅ soi | §22, §26 |
| Test de niveau / débutant complet | ❌ | ❌ | ❌ | ✅ (facultatif §24) | ✅ | §19, §20 |
| Progression P1, tentatives, évaluations | ❌ | 🔸 agrégés + nominatifs de son école (P1) | 🔸 **ses classes, P1 uniquement** | ✅ soi | ✅ soi | §30, DEC-007 |
| Notions / SRS / flashcards / révisions | ❌ | 🔸 notions issues des contenus de l'école (agrégé) | 🔸 notions issues de ses contenus, élèves de ses classes | ✅ soi | ✅ soi | §30 « notions à revoir » |
| Conversations P2 (messages, corrections, scores) | ❌ | ❌ | ❌ **jamais** | ✅ soi (lire, supprimer) | ✅ soi | DEC-007, DEC-042 |
| Statistiques dérivées du P2 | ❌ | ❌ | ❌ | ✅ soi | ✅ soi | DEC-007 |
| Propositions de niveau : décider | ❌ | ❌ | ❌ | ✅ soi | ✅ soi | §21, DEC-012 |
| Propositions de niveau : consulter | ❌ | 🔸 P1, son école | 🔸 P1, ses classes | ✅ | ✅ | DEC-012 |
| Historique | ❌ | 🔸 P1, son école | 🔸 P1 « historique autorisé », ses classes | ✅ soi | ✅ soi | §32, §39 |
| Synchronisation hors-ligne | ❌ | ❌ | ❌ | ✅ soi | ✅ soi | §34 |
| Notifications, abonnements push | ✅ soi | ✅ soi | ✅ soi | ✅ soi | ✅ soi | §33 |
| Supprimer son compte | ❌ (procédure plateforme) | ❌ | ❌ | ✅ | ✅ | DEC-042 |

## 5. Règles de scope transverses

- **« Ses classes »** = `class_teachers.teacher_id = self` **et** classe `status = active`.
- **« Élèves de ses classes »** = `class_enrollments.status = active` dans une de ses classes. Un élève qui quitte la classe disparaît des vues courantes ; ses résultats historiques produits dans cette classe restent visibles de l'école (DEC-008).
- **Élève multi-écoles** : chaque école ne voit que les `exercise_attempts`, `assessment_attempts`, `lesson_progress` dont `school_id` = son école (DEC-006). Jamais les appartenances à d'autres écoles (y compris lors de l'import CSV d'un e-mail existant).
- **Super-admin** : pas d'accès nominatif aux données d'apprentissage ; toute éventuelle intervention de support = procédure tracée (hors MVP).
- **Réponses hors périmètre** : 404 `resource_not_found` (jamais 403 révélateur) ; 403 uniquement pour une action interdite sur une ressource légitimement visible (ex. professeur sans permission `students.create` sur sa classe).

## 6. Tests négatifs obligatoires

Chaque test vise l'API (et non l'UI), avec identifiants **forgés manuellement**. Fixtures : écoles A et B, admin A/B, professeurs A1 (classe A-en), A2 (classe A-de), B1, élèves.

| # | Scénario | Attendu |
|---|---|---|
| N01 | Admin A lit/modifie/supprime une classe, un élève, un code, un import, un cours de B (GET/PATCH/DELETE avec ID de B) | 404, aucune modification en base |
| N02 | Admin A envoie `school_id` de B dans un corps de requête (création classe, élève, code) | ignoré → ressource créée dans A, ou 422 si champ interdit |
| N03 | Professeur A1 lit la classe A-de (non affectée), ses élèves, sa progression | 404 |
| N04 | Professeur A1 lit un élève de A non inscrit à ses classes | 404 |
| N05 | Professeur lit une conversation P2, ses messages, son feedback ou ses stats P2 (tout endpoint, tout ID) | 404 ; aucune route professeur n'expose de donnée P2 |
| N06 | Professeur sans `students.create` / `students.import_csv` / `students.invite` / `content.publish_school` tente l'action | 403 `permission_denied` |
| N07 | Professeur avec `students.create` crée un élève dans une classe non affectée | 404 |
| N08 | Élève X lit progression, notions, révisions, conversations, historique de l'élève Y (ID forgé) | 404 |
| N09 | Élève lit un cours/leçon/document d'une classe où il n'est pas inscrit, ou d'une autre école | 404 |
| N10 | Élève lit un exercice `draft` ou une `answer_key` hors paquet hors-ligne | 404 / champ absent |
| N11 | Élève ayant quitté l'école (DEC-008) accède aux leçons, documents, évaluations de l'école | 404 ; ses notions/P2/historique personnels restent accessibles |
| N12 | Utilisation d'un code expiré, désactivé, ayant atteint `max_uses` | 410 `invitation_code_invalid` (message générique), `use_count` inchangé |
| N13 | Utilisation concurrente d'un code à 1 utilisation restante (N requêtes parallèles) | exactement 1 succès |
| N14 | Compte `must_change_password` appelle toute route autre que changement de mot de passe/logout/`GET /me` | 403 `password_change_required` |
| N15 | Mot de passe temporaire expiré (> 7 jours) ou déjà utilisé | 401 `temp_password_expired` |
| N16 | Rôle non super_admin appelle `/api/v1/platform/*` | 403 (rôle) |
| N17 | Super-admin sans TOTP validé appelle une route protégée | 403 `mfa_required` |
| N18 | Refresh token réutilisé après rotation | 401 + révocation de toute la famille |
| N19 | Mutation sans en-tête CSRF valide | 403 `csrf_failed` |
| N20 | Requête directe en SQL avec le rôle `lingua_app` et `app.school_id` = A sur une table d'école de B | 0 ligne (test RLS) |
| N21 | Import CSV par admin A avec un e-mail existant dans B | compte rattaché à A, aucune info de B révélée dans le rapport |
| N22 | Élève envoie à `/sync` un événement pour une `learner_notion` d'un autre élève | rejeté (ligne en erreur), rien appliqué |
| N23 | Professeur de A génère/affecte un cours `class` d'un autre professeur | 404 |
| N24 | Admin A modifie l'identité d'un élève actif | 403 `profile_owned_by_student` |
