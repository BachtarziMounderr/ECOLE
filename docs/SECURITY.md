# Exigences de sécurité — Lingua AI

> Références : CDC §23-§29 (comptes, invitations, multi-écoles, rôles), §30 (périmètre professeur), §34 (hors-ligne) ; décisions DEC-005, DEC-006, DEC-007, DEC-030, DEC-033 à DEC-036, DEC-040 à DEC-043 (`docs/DECISIONS.md`) ; modèle `docs/DATABASE_SCHEMA.md` ; architecture `docs/ARCHITECTURE.md`.
> Niveau visé : **OWASP ASVS 4.0 niveau 2** pour l'ensemble de l'application, contrôles de niveau 3 ciblés sur l'authentification, l'isolation des écoles et les comptes `super_admin`.

## 1. Actifs à protéger

| Actif | Sensibilité | Raison |
|---|---|---|
| Données personnelles des élèves (dont **mineurs**, DEC-001) | Critique | Loi 18-07, confiance des écoles |
| Isolation entre écoles (CDC §28) | Critique | Exigence fondamentale du produit |
| Comptes `super_admin` / `school_admin` | Critique | Accès massif aux données |
| Résultats, progression, historique (§30-32) | Élevée | Données pédagogiques nominatives |
| Conversations IA (P2) | Élevée | Contenu libre potentiellement intime ; invisible du professeur (DEC-007) |
| Contenus des écoles (PDF, exercices) | Moyenne | Propriété intellectuelle des écoles |
| Clés API (LLM, TTS, e-mail), secrets JWT, clé de chiffrement TOTP | Critique | Coût financier et compromission |
| Budget IA | Élevée | Abus → coûts réels |

## 2. Modèle de menaces (STRIDE)

| Menace | Exemples concrets | Contrôles principaux |
|---|---|---|
| **S**poofing (usurpation) | Vol de mots de passe, bourrage d'identifiants, réutilisation d'un mot de passe temporaire intercepté, vol de refresh token | Argon2id, rate limit + verrouillage progressif, TOTP super-admin, expiration/usage unique du mot de passe temporaire, rotation + détection de réutilisation des refresh tokens (§4) |
| **T**ampering (altération) | Modification d'un `school_id`/`class_id` dans une requête, falsification d'un score envoyé par le client, événements hors-ligne forgés, CSV piégé | `school_id` jamais lu depuis la requête, scores **toujours recalculés côté serveur**, rejeu borné des événements (§9), validation Pydantic stricte, clés étrangères composites `(school_id, id)` |
| **R**epudiation | Admin niant un import massif ou une régénération de code | Journal d'audit append-only (§12) |
| **I**nformation disclosure | IDOR inter-écoles, professeur accédant à une classe non affectée (§30), fuite via messages d'erreur, fuite vers le fournisseur IA, énumération d'e-mails à l'import CSV | Chaîne d'autorisation + RLS (§6), réponses 404 uniformes, minimisation IA (DEC-041), messages neutres à l'import (DEC-006) |
| **D**enial of service | Spam de messages IA (coût), gros PDF/CSV, inscriptions massives | Quotas IA (DEC-036), limites de taille/pages/lignes, rate limit Redis, jobs asynchrones arq |
| **E**levation of privilege | Professeur qui s'octroie `content.publish_school`, élève appelant une API staff, compte `must_change_password` utilisant d'autres API | Refus par défaut, dépendances FastAPI par rôle et permission, garde « changement de mot de passe obligatoire », permissions modifiables uniquement par `school_admin` de la même école |

## 3. Correspondance OWASP Top 10 (2021) → contrôles

| Catégorie | Contrôles Lingua AI | Section ASVS |
|---|---|---|
| A01 Broken Access Control | Refus par défaut ; dépendances rôle → permission → tenant → affectation ; RLS ; tests IDOR systématiques (`tests/tenancy/`) ; 404 hors périmètre | V4 |
| A02 Cryptographic Failures | TLS partout (Caddy, HSTS) ; Argon2id ; secrets hachés (SHA-256) en base : refresh tokens, tokens à usage unique ; secret TOTP chiffré (AES-GCM, clé hors base) ; pas de données sensibles en `localStorage` | V2, V6, V9 |
| A03 Injection | SQLAlchemy paramétré exclusivement (aucune concaténation SQL) ; sanitisation HTML des blocs riches (bleach/nh3 côté serveur) ; échappement React ; neutralisation des formules CSV (§8.3) ; prompts IA avec délimitation des entrées (§11) | V5 |
| A04 Insecure Design | Domaine pur pour scores/niveaux/SRS ; sorties IA non fiables jusqu'à validation ; modèle de menaces maintenu dans ce document | V1 |
| A05 Security Misconfiguration | En-têtes de sécurité et CSP stricte (§10) ; documentation OpenAPI désactivée en production ; debug off ; images Docker non-root ; rôle BD applicatif sans `BYPASSRLS` | V14 |
| A06 Vulnerable Components | `pip-audit`, `pnpm audit`, Dependabot, scan d'images (Trivy) en CI (§14) | V14.2 |
| A07 Identification & Authentication Failures | §4 de ce document | V2, V3 |
| A08 Software & Data Integrity Failures | Lockfiles (uv, pnpm), CI signée par branche protégée, événements hors-ligne validés et idempotents, pas de désérialisation non sûre (pickle interdit) | V10 |
| A09 Logging & Monitoring Failures | Logs JSON structurés avec request-id ; audit (§12) ; alertes sur pics d'échecs de connexion et de coûts IA | V7 |
| A10 SSRF | Aucune récupération d'URL fournie par l'utilisateur au MVP ; appels sortants limités à une liste blanche (LLM, TTS, e-mail, Web Push) | V12.6 |

## 4. Authentification et sessions (DEC-033, DEC-034)

### 4.1 Mots de passe
- Hachage **Argon2id** (`argon2-cffi`), paramètres minimaux : `memory_cost=19 MiB`, `time_cost=2`, `parallelism=1` (recommandation OWASP), revus au déploiement ; rehachage transparent si les paramètres évoluent.
- Politique : 10 caractères minimum, pas de règles de composition arbitraires, refus des mots de passe les plus courants (liste locale), longueur max 128.
- Messages d'échec génériques (« Identifiants invalides »), même durée de réponse que le compte existe ou non.

### 4.2 Mot de passe temporaire (§24, DEC-034) — fonctionnement retenu
1. Création manuelle ou import CSV → génération aléatoire (`secrets`) de **12 caractères minimum** dans un alphabet sans caractères ambigus.
2. Seul le **haché** est stocké (`temp_password_hash`), avec `temp_password_expires_at = +7 jours` et `must_change_password = true`.
3. E-mail de bienvenue : identifiant, mot de passe temporaire, URL de connexion. Aucune autre donnée personnelle.
4. Première connexion : la session obtenue est **restreinte** : seules `POST /auth/first-login/password` et `GET /me` sont accessibles (garde globale). Toute autre API renvoie `403 password_change_required`.
5. Après changement : le haché temporaire est effacé, toutes les autres sessions sont révoquées, l'événement est audité.
6. Expiré ou perdu → l'admin (ou un professeur autorisé `students.create`) **réémet** un nouveau mot de passe temporaire (audit).

### 4.3 Alternative recommandée — lien d'activation (**non implémentée sans validation PO**)
Le mot de passe temporaire envoyé en clair par e-mail reste exposé (boîtes partagées, transferts, historique de messagerie). Alternative documentée : e-mail contenant un **lien d'activation à usage unique** (jeton 256 bits, haché en base, valable 72 h) menant à la création du mot de passe, puis à la vérification des informations (même parcours élève que §24). Avantages : aucun secret réutilisable dans la boîte mail, vérification implicite de l'adresse. Le modèle `one_time_tokens` le permet déjà (ajout d'un `purpose = account_activation`). **Bascule uniquement sur décision du Product Owner.**

### 4.4 Jetons et cookies
| Élément | Valeur |
|---|---|
| Jeton d'accès | JWT signé (HS256 ou EdDSA), 15 min, claims : `sub`, `role`, `school_id` (staff), `sid`, `pwd_change` ; jamais de données personnelles |
| Refresh token | opaque 256 bits, haché en base (`refresh_tokens`), 30 jours glissants, **rotation à chaque usage** ; réutilisation d'un jeton déjà remplacé → révocation de toute la `family_id` + audit |
| Cookies | `__Host-access` et `__Host-refresh` : `HttpOnly; Secure; SameSite=Strict; Path=/` (refresh limité à `/api/v1/auth/refresh` si compatible avec le préfixe `__Host-` ; sinon `__Secure-` + `Path`) |
| CSRF | double-submit : cookie `csrf` lisible + en-tête `X-CSRF-Token` obligatoire sur toute méthode mutante ; vérification de `Origin` |
| Déconnexion | révocation du refresh token courant ; « déconnecter tous les appareils » révoque toutes les familles |
| Changement de rôle/permissions/suspension | effet au plus tard à l'expiration du jeton d'accès (15 min) ; suspension → révocation immédiate des refresh tokens |

### 4.5 Authentification multifacteur
- **TOTP obligatoire** pour `super_admin` (RFC 6238, fenêtre ±1), enrôlement au premier login, 10 codes de récupération à usage unique (hachés).
- Optionnel pour `school_admin` (recommandé dans l'UI), non proposé aux élèves au MVP.
- Secret chiffré au repos (`mfa_totp_secret_enc`), clé dans les secrets d'environnement.

### 4.6 Récupération de compte et vérification e-mail
- Réinitialisation : lien à usage unique, 30 min, haché ; réponse identique que l'e-mail existe ou non ; révocation de toutes les sessions après réinitialisation.
- Vérification de l'e-mail obligatoire pour les inscriptions autonomes (lien 24 h) avant accès aux fonctionnalités IA (limite l'abus de quotas).
- Récupération TOTP super-admin perdue : procédure manuelle hors bande par un autre super-admin, auditée.

## 5. Contrôle d'accès (RBAC + permissions fines, DEC-035)

Ordre de vérification **à chaque requête** : (1) authentifié et actif → (2) garde `must_change_password` → (3) rôle autorisé pour l'endpoint → (4) permission fine si requise (`students.create`, `students.import_csv`, `students.invite`, `content.publish_school`) → (5) tenant : ressource dans l'école du staff / dans une école d'appartenance active de l'élève → (6) affectation/propriété : professeur affecté à la classe (§30), auteur du contenu, propriétaire de la donnée personnelle.

Règles complémentaires :
- Le `school_id` d'un admin/professeur provient **exclusivement du jeton** (DEC-030, ARCHITECTURE §4).
- Les permissions des professeurs ne peuvent être accordées que par un `school_admin` **de la même école** ; un professeur ne peut jamais modifier ses propres permissions.
- Un professeur n'a **aucun accès** aux données du Parcours 2 (DEC-007), ni aux élèves de classes non affectées (§30).
- Un élève n'accède aux contenus d'une école que par une inscription `active` (DEC-008).
- Matrice complète : `docs/RBAC_MATRIX.md`.

## 6. Isolation multi-écoles (CDC §28, DEC-030)

Trois couches indépendantes :
1. **Dépendances FastAPI** (rôle/permission/tenant/affectation), testées unitairement.
2. **Couche d'accès (repositories)** : toute requête sur une table d'école reçoit un contexte obligatoire ; un repository sans contexte lève une exception (pas de valeur par défaut « tout voir »).
3. **RLS PostgreSQL** (DATABASE_SCHEMA §8) : rôle applicatif `lingua_app` sans `BYPASSRLS`, variables `SET LOCAL app.*` par transaction, politiques par table ; les vues de suivi professeur passent par des fonctions `SECURITY DEFINER` à périmètre classe. Les **clés étrangères composites `(school_id, id)`** empêchent par contrainte les références croisées entre écoles.

**Protection IDOR** : identifiants UUID v7 (non devinables mais non considérés comme secrets), revérification systématique de chaque identifiant présent dans l'URL ou le corps, réponse **404** identique pour « inexistant » et « hors périmètre ». Tests obligatoires : `docs/TEST_PLAN.md` §6.

## 7. Validation des entrées
- Schémas Pydantic v2 en mode strict (`extra="forbid"`), longueurs maximales sur toutes les chaînes, énumérations fermées.
- Texte riche des leçons : format JSON structuré ou HTML assaini côté serveur (liste blanche de balises), jamais de `dangerouslySetInnerHTML` non assaini côté client.
- Messages de conversation : 2 000 caractères max, normalisation Unicode NFC, suppression des caractères de contrôle.
- Exercices : `prompt`/`answer_key` validés par un schéma propre à chaque `exercise_type` ; `answer_key` jamais renvoyé avant soumission (sauf paquet hors-ligne, `docs/OFFLINE_SYNC.md`).

## 8. Téléversement de fichiers

### 8.1 Règles communes
- Upload via l'API (pas d'URL présignée en écriture au MVP), stockage objet **privé**, clé objet aléatoire (jamais le nom d'origine), téléchargement via URL présignée courte (5 min) après contrôle d'autorisation.
- Vérification du type par **signature binaire** (magic bytes) et non par extension ou `Content-Type` ; refus de tout autre type.
- Nom d'origine assaini et stocké seulement pour l'affichage ; `Content-Disposition: attachment` sauf PDF affiché en lecteur intégré avec `X-Content-Type-Options: nosniff`.
- Analyse antivirus (ClamAV) : **optionnelle au MVP** (service désactivable), recommandée en production — voir `docs/KNOWN_ISSUES.md`.

### 8.2 PDF des enseignants (DEC-003)
- ≤ 20 Mo, ≤ 100 pages (DATABASE_SCHEMA §4) ; refus des PDF chiffrés ; extraction de texte dans le **worker** (jamais dans le processus API), avec délai maximal (60 s) et limite mémoire ; JavaScript embarqué ignoré (aucun rendu côté serveur).
- Texte extrait traité comme **non fiable** (il peut contenir des injections de prompt, §11).

### 8.3 Import CSV (CDC §25)
- ≤ 2 Mo, ≤ 2 000 lignes par fichier, UTF-8 (BOM accepté) ou détection contrôlée, séparateur `,` ou `;`.
- Parsing par la bibliothèque standard `csv` (aucune évaluation), colonnes attendues en liste blanche.
- **Injection de formules** : toute cellule commençant par `=`, `+`, `-`, `@`, tabulation ou retour chariot est rejetée en validation (champs nom/prénom) ou neutralisée (préfixe `'`) dans tout export ou rapport d'erreurs téléchargeable.
- Validation complète **avant** toute création (colonnes, doublons dans le fichier et en base, e-mails, classes, groupes, langues, niveaux) ; confirmation explicite ; création par lots transactionnels dans le worker ; rapport sans révéler l'existence d'un compte dans une autre école (DEC-006).
- Attestation du consentement parental par l'école enregistrée à la confirmation (DEC-040).

## 9. Hors-ligne et synchronisation (CDC §34, DEC-039)
- Le serveur **ne fait jamais confiance** aux scores calculés par le client : il recorrige les réponses à partir de `answer_key` et recalcule l'état SRS par rejeu.
- Événements : UUID client unique (idempotence), `reviewed_at`/`answered_at` bornés (pas dans le futur, pas plus de 30 jours dans le passé, pas avant le téléchargement du paquet), taille de lot limitée (500 événements).
- Paquet hors-ligne : uniquement les contenus auxquels l'élève a accès ; purge d'IndexedDB à la déconnexion et au changement d'utilisateur (appareils partagés par des mineurs).
- Les clés de réponse incluses dans un paquet sont nécessairement lisibles par un élève techniquement averti : les exercices d'**évaluation** (seuil de 70 %) ne sont **pas** inclus dans les paquets hors-ligne au MVP ; seuls les exercices d'entraînement et les flashcards le sont.

## 10. En-têtes HTTP et CSP (Caddy)
```
Strict-Transport-Security: max-age=31536000; includeSubDomains
Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline';
  img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self';
  connect-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'
X-Content-Type-Options: nosniff
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=()
Cross-Origin-Opener-Policy: same-origin
```
Polices auto-hébergées (pas de CDN tiers). Audio TTS servi depuis la même origine (proxy) pour rester compatible avec `media-src 'self'`. `style-src 'unsafe-inline'` sera retiré si l'outillage le permet (nonce).

## 11. Risques spécifiques à l'IA (DEC-036, DEC-041)
| Risque | Contrôle |
|---|---|
| Injection de prompt (message élève, texte extrait d'un PDF) | Instructions système séparées ; contenu utilisateur encadré par des délimiteurs et déclaré non fiable ; aucun outil/action accordé au modèle ; sortie limitée à un schéma JSON validé ; la sortie ne peut jamais modifier permissions, niveaux, scores ou données directement (mission §10) |
| Sortie invalide ou hallucinée | Validation Pydantic, 1 nouvel essai avec rappel du schéma, sinon erreur propre « correction indisponible » ; scores calculés par le backend (DEC-022) |
| Fuite de données personnelles vers le fournisseur | Identifiant pseudonyme, ni e-mail, ni nom, ni école, ni âge (DEC-041) ; filtrage regex des e-mails/numéros dans le texte libre avant envoi (masquage) |
| Contenu inapproprié pour des mineurs | Consigne système de cadrage pédagogique, modération du fournisseur activée, refus poli hors sujet ; signalement possible par l'élève (évolution) |
| Abus de coût | Quotas journaliers par utilisateur, plafonds mensuels par école, rate limit, e-mail vérifié requis, alerte de dépassement |
| Fuite de clés | Clés uniquement côté serveur (variables d'environnement), jamais dans le bundle frontend ni dans Git ; rotation documentée |
| Journalisation | `ai_usage` sans contenu ; aucun prompt complet dans les logs applicatifs de production |

## 12. Journal d'audit (`audit_logs`, append-only)
Événements obligatoires :
- **Auth** : `auth.login_succeeded`, `auth.login_failed`, `auth.locked`, `auth.logout_all`, `auth.password_changed`, `auth.password_reset_requested`, `auth.password_reset_completed`, `auth.refresh_reuse_detected`, `auth.mfa_enrolled`, `auth.mfa_failed`, `auth.temp_password_reissued`.
- **Plateforme** : `school.create`, `school.update`, `school.suspend`, `school_admin.assign`, `language.update`, `settings.update`, `library.grant_access`.
- **Organisation** : `teacher.create`, `teacher.deactivate`, `teacher_permission.grant`, `teacher_permission.revoke`, `class.create`, `class.archive`, `class_teacher.assign`, `enrollment.create`, `enrollment.end`, `membership.end` (départ, DEC-008).
- **Élèves** : `student.create`, `student.update`, `csv.upload`, `csv.confirm`, `csv.completed`, `guardian_consent.attested`.
- **Invitations** : `invitation.create`, `invitation.deactivate`, `invitation.regenerate`, `invitation.used`.
- **Contenu** : `content.publish`, `content.publish_school`, `content.archive`, `ai_generation.requested`.
- **Données personnelles** : `account.deletion_requested`, `account.deleted`, `conversation.deleted`, `data.export`.

Contenu : acteur, rôle, école, cible, métadonnées **sans secret ni contenu pédagogique**, IP hachée (HMAC avec sel tournant). Rôle applicatif : `INSERT` seulement sur la table. Conservation 12 mois (DEC-042). Consultable par le super-admin (global) et par l'admin d'école (son école) — évolution UI hors MVP si non prioritaire ; la donnée est collectée dès le MVP.

## 13. Limitation de débit (Redis, fenêtre glissante)
| Endpoint | Limite | Clé |
|---|---|---|
| `POST /auth/login` | 5 / min et 20 / h ; verrouillage progressif après 5 échecs (1, 5, 15 min) | IP + identifiant |
| `POST /auth/signup` | 5 / h | IP |
| `POST /auth/forgot-password` | 3 / h | IP + e-mail |
| `POST /auth/refresh` | 30 / min | utilisateur |
| Saisie d'un code d'invitation | 10 / h | IP ; codes 12 caractères base32 (~60 bits) |
| Messages de conversation IA | 10 / min ; 60 / jour (`ai_daily_messages_per_user`) | utilisateur |
| Correction IA `free_text`, génération IA | 20 / min ; plafond mensuel école | utilisateur / école |
| TTS | 30 / min (cache prioritaire) | utilisateur |
| Upload PDF / CSV | 20 / h | utilisateur |
| `POST /sync` | 30 / min | utilisateur |
| Toute API authentifiée | 300 / min | utilisateur |
Réponse `429` avec `Retry-After`.

## 14. Secrets, configuration et chaîne d'approvisionnement
- Secrets uniquement en variables d'environnement (`.env` local **non versionné**, `.gitignore`), fichier **`.env.example` sans aucune valeur réelle**. Production : secrets du PaaS/hôte ou fichier `.env` en permissions 600 hors dépôt.
- Aucune clé dans le frontend : le bundle Vite n'expose que des variables `VITE_*` non sensibles (ex. clé publique VAPID).
- Hook pré-commit + CI : détection de secrets (gitleaks).
- Dépendances : lockfiles, `pip-audit`, `pnpm audit --prod`, Dependabot hebdomadaire, Trivy sur les images ; blocage CI sur vulnérabilité critique/élevée corrigeable.
- Conteneurs : images slim, utilisateur non-root, système de fichiers en lecture seule là où c'est possible.

## 15. Données personnelles et loi algérienne 18-07

> ⚠️ Les points ci-dessous sont des exigences de conception ; leur conformité juridique **doit être validée par un juriste** avant la mise en production (DEC-043).

- **Mineurs (DEC-040)** : comptes d'école → l'école atteste le consentement du représentant légal (horodaté à la création/import) ; inscription autonome → date de naissance ; si < 19 ans (majorité civile, à confirmer), case de consentement du représentant légal obligatoire et e-mail du représentant facultatif au MVP. Aucune fonctionnalité sociale (CDC §3.2).
- **Minimisation** : seules les données nécessaires (nom, prénom, e-mail, langue, niveau) ; pas de photo, pas de téléphone au MVP.
- **Transparence** : politique de confidentialité et mentions d'information affichées à l'inscription et à la première connexion ; information explicite sur l'usage d'un fournisseur IA.
- **Droits** : accès/export des données personnelles (JSON), rectification, suppression du compte (suppression logique immédiate, purge définitive sous 30 jours, anonymisation des résultats conservés par l'école conformément à DEC-008).
- **Conservation (DEC-042)** : messages de conversation 12 mois (purge automatique par job, `purge_after`), journaux d'audit 12 mois, fichiers de cours tant que le cours existe, comptes inactifs : politique à définir avec les écoles.
- **Transferts hors d'Algérie (DEC-043)** : hébergement, fournisseurs IA/TTS/e-mail situés à l'étranger = transferts encadrés par la loi 18-07 (autorisation de l'autorité nationale). **À valider par un juriste** ; l'architecture reste portable (Docker) pour un hébergement local. Déclarations/autorisations auprès de l'ANPDP à instruire avant production.

## 16. Sauvegarde et restauration
- PostgreSQL : sauvegarde complète quotidienne (`pg_dump` chiffré) + WAL/PITR si l'hébergeur le permet ; rétention 30 jours ; copie hors site chiffrée.
- Stockage objet : versionnage ou réplication quotidienne.
- **Test de restauration** documenté et exécuté au moins une fois avant la mise en production (Phase 15), puis trimestriellement.
- Objectifs : RPO ≤ 24 h, RTO ≤ 8 h (MVP).

## 17. Gestion des incidents
1. Détection (alertes : échecs de connexion, réutilisation de refresh tokens, pics de coûts IA, erreurs 5xx).
2. Confinement : révocation des sessions (globale ou par école), rotation des secrets, suspension d'une école/compte, coupure de l'IA par paramètre global.
3. Analyse via journaux d'audit et logs structurés.
4. Notification : écoles concernées ; autorité de protection des données selon les obligations légales (à préciser avec le juriste).
5. Post-mortem et mise à jour de ce document et de `docs/KNOWN_ISSUES.md`.

## 18. Vérifications de sécurité prévues
- Tests automatisés d'autorisation et d'isolation (`docs/TEST_PLAN.md` §6-7).
- `/security-review` et revue de code indépendante sur chaque module sensible (auth, authz, tenancy, CSV, upload, IA, sync).
- Audit de sécurité global en Phase 14 (OWASP ZAP baseline sur l'environnement local, revue de la configuration).
