# Spécification fonctionnelle consolidée — Lingua AI (MVP)

> Sources : cahier des charges `docs/source/CAHIER DES CHARGES V1.docx.pdf` (cité **§n**) et `docs/DECISIONS.md` (cité **DEC-xxx**).
> Légende : **[CDC]** = exigence du cahier des charges · **[DEC]** = décision CTO/PO consignée dans le registre · **[REC]** = recommandation non encore validée.
> Les identifiants d'exigence `REQ-*` sont attribués dans `docs/REQUIREMENTS_MATRIX.md` (ce document n'en crée pas).

## 1. Vision

Plateforme multi-écoles d'apprentissage des langues pour (1) les élèves d'écoles de langues partenaires, en complément des cours présentiels, et (2) les apprenants autonomes centrés sur la communication (§1). Trois piliers : **Apprendre → Pratiquer → Mémoriser**, plus un objectif : **réutiliser les connaissances au bon moment** (§1, §44). Le moteur central est la **courbe de l'oubli + répétition espacée + historique des performances** (§16, §45).

### 1.1 Boucle pédagogique (§43) [CDC]

```mermaid
flowchart LR
  A[Apprendre] --> B[Pratiquer] --> C[Évaluer] --> D[Mémoriser] --> E[Réviser au bon moment]
  E --> F[Réutiliser en communication] --> G[Identifier les difficultés] --> H[Adapter l'apprentissage] --> A
```

Principe directeur (§44) : amener l'utilisateur à *comprendre → retenir → récupérer → utiliser → réutiliser naturellement*. Toute fonctionnalité doit servir cette boucle.

## 2. Glossaire

| Terme | Définition | Réf. |
|---|---|---|
| École | Espace isolé (tenant) d'un établissement partenaire | §28, DEC-030 |
| Classe | Unité d'enseignement d'une école : 1 langue + 1 niveau CECRL + 1..n professeurs + 0..n élèves (le « cours » au sens de l'école) | DEC-010 |
| Groupe | Sous-ensemble d'élèves d'une classe (TD, soutien) | DEC-010 |
| Cours | Contenu pédagogique : suite ordonnée de leçons, affectée à des classes/groupes | §9, §12, DEC-010 |
| Leçon | Objectif + contenu + exemples + exercices + évaluation + révision programmée | §12 |
| Exercice | Item d'entraînement, d'évaluation, de renforcement ou du test de niveau | DEC-025 |
| Évaluation | Ensemble des exercices `assessment` d'une leçon, dont le score décide la validation (70 %) | §13 |
| Notion | Élément mémorisable (vocabulaire, expression, règle, concept, structure, formulation naturelle, erreur type) | §18, DEC-024 |
| État SRS | État de révision d'une notion pour un élève (facilité, intervalle, échéance) | §17, DEC-023 |
| Parcours 1 (École) | Cours → exercices → évaluation → révision → mémorisation → progression | §3.1, §12 |
| Parcours 2 (Communication) | Situations et conversations textuelles avec l'IA, corrections, TTS | §3.2, §14 |
| Pont | Réutilisation des notions récentes du P1 dans le P2 | §5, DEC-028 |
| Niveau personnel | Niveau CECRL de l'élève pour une langue, pilotant l'IA et les recommandations | DEC-012 |
| Situation | Scénario de communication (vie quotidienne, voyage, travail, communication générale) | §15 |
| Code d'invitation | Code à durée et usages limités rattachant un élève à une école + classe | §27, DEC-005 |
| Bibliothèque globale | Contenus A1→C2 gérés par le Super-Admin, mis à disposition des écoles | §35, DEC-004 |

## 3. Types d'utilisateurs [CDC §29 + DEC-006]

| Rôle | Rattachement | Création du compte |
|---|---|---|
| `student` — élève d'école | 1..n écoles via appartenances, 1..n classes | Par l'admin ou un professeur autorisé (manuel/CSV) ou via code d'invitation (§23, §25, DEC-005) |
| `student` — apprenant autonome | Aucune appartenance active | Inscription libre (§26) |
| `teacher` | Une seule école, n classes | Par l'admin d'école |
| `school_admin` | Une seule école | Associé par le Super-Admin (§41) |
| `super_admin` | Plateforme | Seed / autre super-admin |

Un compte = un rôle (DEC-006). Un apprenant autonome devient élève d'école en utilisant un code d'invitation ; il quitte l'école sans perdre son compte (DEC-008).

## 4. Périmètre

### 4.1 MVP [CDC §36–§41]
Tout ce qui est décrit aux sections 5 à 20 de ce document.

### 4.2 Hors MVP — fonctionnalités futures [CDC §42]
Reconnaissance vocale, réponses vocales de l'utilisateur, analyse de prononciation, conversation vocale complète, exercices encore plus adaptatifs, recommandations avancées, gamification, badges, statistiques avancées, rapports pédagogiques, personnalisation approfondie, hors-ligne étendu, niveaux plus détaillés (sous-niveaux). Également hors MVP [DEC] : OCR des PDF scannés, application native (enveloppe Capacitor), traduction arabe de l'interface (préparée, DEC-050), paiement.

### 4.3 Hors périmètre définitif [CDC §3.2]
Toute communication entre utilisateurs (pas de réseau social, pas de messagerie).

## 5. Authentification et comptes

**[CDC]**
- Création/connexion (§36). Inscription autonome : identifiant, e-mail, mot de passe (§26).
- Élève créé par l'école : e-mail de bienvenue avec identifiant + mot de passe temporaire ; première connexion → création du mot de passe personnel → vérification des informations → accès direct à l'espace (§24).

**[DEC]**
- Sessions : JWT d'accès 15 min + refresh rotatif, cookies httpOnly SameSite=Strict, CSRF double-submit (DEC-033).
- Mot de passe temporaire : ≥ 12 caractères aléatoires, haché, expire après 7 jours, changement obligatoire ; tant que `must_change_password`, seuls `/auth/first-login` et `/auth/logout` sont accessibles ; réémission possible par l'admin (DEC-034).
- Politique de mot de passe : ≥ 10 caractères, refus des mots de passe courants/compromis (liste locale), pas de règles de composition arbitraires.
- Inscription autonome : vérification de l'e-mail par lien (24 h) avant accès aux fonctionnalités IA ; date de naissance ; si mineur (< 19 ans, à confirmer juridiquement), consentement du représentant légal obligatoire (DEC-040).
- Mot de passe oublié : lien unique 30 min ; réponse identique que le compte existe ou non.
- MFA TOTP obligatoire pour `super_admin`, optionnel pour `school_admin` (DEC-033).
- Verrouillage progressif après échecs + limitation de débit par IP et par compte.
- Compte `suspended` : connexion refusée avec message neutre. Compte `deleted` : anonymisé.

## 6. Organisation multi-écoles [CDC §28]

- Chaque école est un espace isolé : élèves, enseignants, classes, résultats, contenus. Aucun utilisateur d'une école n'accède aux données privées d'une autre (§28).
- [DEC-006] Un élève peut appartenir à plusieurs écoles ; chaque école ne voit que les données produites dans ses classes et ignore l'existence des autres rattachements.
- [DEC-008] Départ d'un élève : appartenance + inscriptions `left` ; l'élève garde son compte, son P2, son SRS et son historique ; il perd l'accès aux leçons, exercices, documents et évaluations de l'école ; l'école conserve les résultats historiques.
- [DEC-030] Isolation garantie côté backend (contrôles applicatifs + contraintes FK composites + RLS). Accès hors périmètre → 404.

## 7. Rôles et permissions [CDC §29, DEC-035]

Détail exhaustif dans `docs/RBAC_MATRIX.md`. Règles clés :
- Professeur : uniquement ses classes affectées et les élèves inscrits dans ces classes (§30, §8.2 mission).
- Permissions déléguables par l'admin à un professeur : `students.create`, `students.import_csv`, `students.invite`, `content.publish_school` (§11, §23, §39).
- Un professeur avec `students.create` ne peut créer/inscrire des élèves **que dans ses classes**.
- Admin d'école : tout le périmètre de son école, rien en dehors.
- Super-Admin : plateforme, écoles, administrateurs, bibliothèque globale, référentiels, paramètres (§35). Il ne consulte pas les conversations IA des élèves.

## 8. Gestion d'école

### 8.1 Enseignants, classes, groupes [CDC §29, §40]
- Admin : créer/modifier/suspendre des professeurs (e-mail de bienvenue, même flux que §24) ; créer/archiver des classes (nom, langue, niveau, année) ; créer des groupes dans une classe ; affecter 1..n professeurs à une classe ; inscrire/désinscrire des élèves ; définir les langues et niveaux proposés par l'école (DEC-011).
- Une classe archivée reste consultable en lecture (historique) mais n'accepte plus d'inscriptions ni de codes.

### 8.2 Création manuelle d'élève [CDC §23]
Champs : prénom, nom, e-mail, classe (obligatoire), groupe (optionnel), langue (déduite de la classe), niveau de départ (par défaut celui de la classe), numéro d'élève (optionnel), attestation de consentement parental si mineur [DEC-040]. Effet : compte `pending_activation` (ou rattachement d'un compte existant, DEC-006), appartenance, inscription, `learner_languages` initialisé avec `level_source=school`, e-mail de bienvenue.

### 8.3 Import CSV [CDC §25]
**Format** : UTF-8 (BOM accepté), séparateur `,` ou `;` détecté, ≤ 2 Mo, ≤ 2 000 lignes. Colonnes : `first_name`*, `last_name`*, `email`*, `class_name`*, `group_name`, `language_code`, `cefr_level`, `student_number`, `guardian_consent` (oui/non).
**Validation (avant toute création)** — rapport ligne par ligne et colonne par colonne :
1. Colonnes obligatoires présentes ; colonnes inconnues signalées (avertissement).
2. E-mail syntaxiquement valide, normalisé en minuscules.
3. Doublons **dans le fichier** (même e-mail) → erreur sur les lignes concernées.
4. Doublons **dans l'école** (élève déjà membre actif) → ligne marquée « déjà inscrit — sera ajouté à la classe si différente, sinon ignorée ».
5. E-mail appartenant à un compte **d'un autre rôle** (professeur/admin) → erreur « adresse non utilisable ».
6. E-mail d'un compte élève existant hors de l'école → ligne marquée **« valide »** sans autre précision (pas de fuite d'information) ; à la confirmation, le compte existant est rattaché et reçoit un e-mail d'information (DEC-006).
7. Classe existante et active dans l'école ; groupe existant dans cette classe.
8. Langue (si fournie) = langue de la classe et activée dans l'école ; niveau ∈ A1–C2 (par défaut niveau de la classe).
9. Protection contre l'injection de formules (cellules commençant par `= + - @` neutralisées dans les exports/rapports).
**Confirmation** : possible uniquement si aucune erreur bloquante (l'admin peut exclure les lignes en erreur). Création en masse par job, transactionnelle par lot, idempotente ; e-mails de bienvenue envoyés ; rapport final téléchargeable ; audit `csv.confirm`. Accessible à l'admin et au professeur ayant `students.import_csv` (limité à ses classes).

### 8.4 Codes d'invitation [CDC §27, DEC-005]
- Paramètres : école (implicite), classe (obligatoire), groupe (optionnel), date d'expiration (≤ 90 jours), nombre maximal d'utilisations (1–500), statut actif/inactif.
- Actions : créer, copier (code + lien `/join?code=…`), désactiver, régénérer (désactive l'ancien, crée un nouveau aux mêmes paramètres).
- Utilisation : à l'inscription (`/join`) ou depuis un compte élève existant (paramètres → « Rejoindre une classe »). Un code expiré, inactif ou épuisé est refusé avec un message générique. Consommation atomique (pas de dépassement en concurrence). Limitation de débit des tentatives (anti-énumération).
- Effet : appartenance école (`joined_via=invitation_code`) + inscription classe (+ groupe) + `learner_languages` (niveau de la classe si la langue n'est pas encore suivie).

### 8.5 Paramètres d'école (MVP)
Nom, e-mail de contact, fuseau horaire, langues proposées, logo optionnel. Seuils pédagogiques non modifiables par l'école (DEC-020).

## 9. Contenus pédagogiques

### 9.1 Portées [CDC §9–§11, DEC-004]
| Portée | Auteur | Visible par |
|---|---|---|
| `global` | Super-Admin | Écoles auxquelles il est mis à disposition (§35), puis classes auxquelles l'école l'affecte ; apprenants autonomes si publié (DEC-009) |
| `school` | Admin, ou professeur avec `content.publish_school` | Tous les enseignants de l'école (pour affectation), élèves des classes/groupes affectés |
| `class` | Professeur | Ses classes affectées (par défaut, §11) |

- Une école peut **copier** un cours global pour l'adapter (copie école, l'original n'est jamais modifié) (§10, DEC-004).
- Cycle de vie : `draft` → `published` → `archived`. Un cours archivé n'est plus proposé mais reste dans l'historique des élèves.

### 9.2 Structure d'une leçon [CDC §12]
Objectif ; blocs de contenu (texte riche sanitisé, exemples, liste de vocabulaire, document PDF, extrait audio TTS) ; exercices d'entraînement ; évaluation ; notions rattachées (révision programmée).

### 9.3 Dépôt de PDF [DEC-003]
PDF ≤ 20 Mo, ≤ 100 pages, type vérifié par signature ; stockage privé (URL signées courtes) ; extraction du texte en tâche de fond ; PDF scanné sans texte → statut « pas de texte détecté » (OCR hors MVP), le PDF reste consultable mais ne permet pas la génération IA.

### 9.4 Génération IA de contenu [DEC-026]
- L'auteur choisit une leçon (texte saisi et/ou PDF extrait) et demande des **exercices**, des **flashcards** ou des **notions**.
- Les propositions sont des **brouillons** (`origin=ai_generated`, `review_status=draft`) validés par schéma ; l'auteur les modifie, supprime ou publie.
- Seuls les éléments publiés comptent pour l'évaluation (70 %) et le suivi professeur.
- L'élève peut lancer un **entraînement IA à la volée** sur une leçon suivie : exercices générés marqués « générés par IA », non comptés dans la validation ni dans le suivi professeur, mais alimentant son SRS.

### 9.5 Types d'exercices [DEC-025]
`mcq`, `fill_blank`, `matching`, `ordering`, `short_answer`, `free_text` (correction IA), `listening_mcq` (TTS), `flashcard`. Chaque exercice : compétence (DEC-013), difficulté 1–5, notions évaluées. Correction déterministe côté serveur, sauf `free_text`.

## 10. Parcours 1 — École

### 10.1 Accès
Élève d'école : cours affectés à ses classes/groupes actifs. Autonome : cours globaux publiés pour sa langue/niveau (DEC-009) ; sinon « indisponible pour le moment ».

### 10.2 Cycle d'une leçon [CDC §12–§13, DEC-020]
1. Leçon `available` (première leçon du cours, ou précédente validée, ou cours sans verrouillage séquentiel).
2. Consultation du contenu → exercices d'entraînement (feedback immédiat).
3. Évaluation : score = points obtenus / points totaux des exercices `assessment` publiés.
4. **Score ≥ 70 %** → leçon `validated`, suivante débloquée, notions de la leçon intégrées au SRS.
5. **Score < 70 %** → `needs_reinforcement` : identification des notions échouées (exercices d'évaluation ratés → `exercise_notions`), proposition d'exercices de renforcement (existants `reinforcement`/`practice` sur ces notions, ou entraînement IA) ; l'évaluation peut être repassée sans limite ; le meilleur score est conservé.
6. Le seuil de 70 % est distinct des règles de changement de niveau (§13).

### 10.3 Correction des réponses ouvertes [CDC §7]
L'IA détermine si la réponse est correcte, identifie et explique les erreurs, distingue erreur grammaticale/lexicale/syntaxique d'une formulation moins naturelle, propose une formulation plus naturelle, identifie les notions à mémoriser. **Le score est calculé par le backend** à partir de cette classification (DEC-036, DEC-022 par analogie : erreur → 0, moins naturel → plein score). Si l'IA est indisponible : réponse enregistrée « en attente de correction », recorrigée automatiquement, non bloquante pour l'entraînement ; pour une évaluation, l'élève est informé que le score sera disponible plus tard.

## 11. Test de niveau initial [CDC §19–§20, DEC-027]
- Proposé à l'ajout d'une langue par un apprenant autonome ; facultatif pour l'élève d'école (niveau fixé par l'école, §24) mais accessible.
- Écran d'accueil du test : bouton explicite **« Je suis débutant complet (A1) »** → test ignoré, niveau A1, démarrage immédiat (§20).
- Test adaptatif : départ A2, blocs de 5 items (vocabulaire, grammaire, compréhension, phrases, situations, écoute TTS) ; ≥ 70 % → palier supérieur ; < 50 % → palier inférieur ; arrêt quand le niveau est encadré ; max 30 items. Résultat A1…C2 ; reprise possible si interrompu.

## 12. Parcours 2 — Communication

### 12.1 Situations [CDC §14–§15]
Catalogue par catégorie : vie quotidienne (se présenter, famille, habitudes, journée), voyage (aéroport, hôtel, restaurant, transport, demander son chemin), travail (entretien, réunion, présentation, collègue), communication générale (opinion, accord/désaccord, raconter une expérience, expliquer un problème, demander des informations). Chaque situation : objectif, niveaux min/max. L'utilisateur choisit une situation ou accepte une **situation recommandée** (pont, erreurs récurrentes, niveau).

### 12.2 Conversation [CDC §6, §6.1, §14]
- Conversation textuelle avec l'IA qui joue un rôle dans la situation, pose des questions, relance.
- **Adaptation au niveau** (§6.1) : A1–A2 vocabulaire courant, phrases courtes, structures du niveau ; B1 intermédiaire ; B2–C2 vocabulaire riche, structures complexes, idiomes, nuances. Longueur de réponse bornée selon le niveau.
- **Corrections** de chaque message utilisateur : catégorie (`correct`, `grammar`, `lexical`, `syntax`, `less_natural`), extrait, correction, explication en français, formulation plus naturelle. Affichage non intrusif sous le message.
- Fin de conversation (manuelle ou objectif atteint) : récapitulatif (erreurs, expressions apprises, notions mémorisées) et score (DEC-022).
- Quota quotidien de messages (paramètre global, 60 par défaut) ; message clair quand il est atteint.
- IA indisponible : message d'erreur explicite, possibilité de réessayer, conversation préservée ; bascule vers le fournisseur de secours si configuré.

### 12.3 Synthèse vocale [CDC §8]
Bouton « Écouter » sur chaque réponse de l'IA ; audio généré à la demande, mis en cache ; repli sur la voix du navigateur (DEC-038). Pas de saisie vocale (hors MVP).

### 12.4 Mémorisation depuis le P2 [CDC §18, §38]
Les corrections validées (structure conforme) créent ou renforcent des notions (vocabulaire rencontré, expressions, structures, formulations naturelles, erreurs répétées) dans le SRS de l'élève, avec provenance `conversation`/`correction`. Doublons évités (DEC-024).

## 13. Pont P1 → P2 [CDC §5, §38, DEC-028]
Notions P1 étudiées ces 14 derniers jours (paramétrable), priorisées par fragilité × récence (max 5) → recommandation d'une situation et injection comme notions cibles (ex. Past Simple → « Tell me about your last weekend. »). L'IA rapporte l'usage correct/incorrect de chaque notion cible ; le backend convertit en événements de révision. La conversation affiche discrètement « Notions travaillées : … ».

## 14. Mémorisation et répétition espacée [CDC §16–§18, DEC-023, DEC-024]
- Notions suivies séparément par parcours d'origine mais **un seul état SRS** par élève × notion (provenances multiples).
- Algorithme SM-2 adapté (détail `docs/SRS_ALGORITHM.md`) prenant en compte réussite, échec, hésitation, fréquence des erreurs, historique, délai depuis la dernière révision, difficulté estimée. Calendrier individuel (§17).
- **Session de révisions du jour** : flashcards et mini-exercices des notions dues, auto-évaluation (À revoir / Difficile / Bien / Facile), feedback immédiat.
- **Courbe de mémorisation** : par langue, nombre de notions par état (nouvelle, en apprentissage, révision, maîtrisée, fragile), prévision des révisions des 7 prochains jours, rétention observée.
- Objectif de réutilisation active (§18) : privilégier les formats de rappel actif (saisie, remise en ordre) aux formats de reconnaissance quand la notion progresse.

## 15. Adaptation dynamique du niveau [CDC §21, DEC-021]
- Fenêtres : 5 dernières leçons évaluées (P1), 3 dernières conversations notées (P2), paramétrables.
- Moyenne > 90 % (fenêtre complète, aucune activité < 70 %) → proposition « Passer au niveau supérieur ? ».
- Moyenne < 50 % → proposition « Renforcer le niveau inférieur ? » (renforcement ; baisse de niveau seulement si l'élève la choisit, DEC-012).
- **Jamais de changement automatique** : l'élève accepte ou refuse ; refus → pas de nouvelle proposition avant renouvellement complet de la fenêtre.
- Seul le niveau personnel change ; le niveau de la classe reste géré par l'école ; le professeur voit les propositions issues du P1 (DEC-007).

## 16. Plusieurs langues [CDC §22]
Chaque langue apprise a son propre niveau, sa progression, son historique, ses notions, ses révisions et sa courbe de mémorisation. Un sélecteur de langue est présent dans l'espace élève ; les deux parcours peuvent être activés indépendamment pour chaque langue (§4).

## 17. Progression et historique
- **Élève** (§31) : progression générale, par langue, par compétence (DEC-013), notions maîtrisées / à revoir, résultats, régularité des révisions, évolution dans le temps.
- **Historique** (§32) : cours suivis, exercices, résultats, révisions, erreurs, notions apprises/oubliées, corrections, conversations IA, progression. Filtrable par langue, parcours, période. L'élève peut supprimer ses conversations (DEC-042).
- **Professeur** (§30) — périmètre P1 de ses classes uniquement (DEC-007) : progression de la classe, résultats, activité, erreurs fréquentes, notions difficiles, notions à revoir, évolution individuelle, révisions des notions de ses contenus, historique autorisé.

## 18. Notifications [CDC §33, DEC-039]
- Types : révisions du jour disponibles (« 10 notions t'attendent aujourd'hui »), nouvelle activité de communication recommandée, proposition de niveau.
- Web Push (fonctionne application fermée selon plateforme) + centre de notifications in-app ; opt-in explicite ; heure de rappel réglable ; au plus 1 rappel de révision par jour et par utilisateur.

## 19. Hors-ligne et synchronisation [CDC §34, DEC-039]
- Téléchargeable : flashcards dues + 7 jours, vocabulaire, révisions programmées, exercices à correction déterministe des leçons en cours.
- Fonctions IA (conversation, correction `free_text`, génération, TTS non mis en cache) : indisponibles hors-ligne, affichées comme telles.
- Résultats hors-ligne enregistrés localement puis synchronisés automatiquement à la reconnexion ; indicateur d'état (hors-ligne, N éléments en attente, synchronisé).
- Multi-appareils : rejeu chronologique des événements côté serveur, pas de conflit.
- Données locales effacées à la déconnexion.

## 20. Super-Admin [CDC §35, §41]
Tableau de bord global (écoles, utilisateurs actifs, activité, usage IA et coûts estimés) ; CRUD écoles et espaces isolés (création = espace vide prêt) ; suspension/archivage d'école ; association/dissociation d'administrateurs ; référentiel des langues (activation) et des niveaux (libellés) ; bibliothèque globale (cours, leçons, exercices, situations, banque du test de niveau) et mise à disposition par école ; paramètres globaux (seuils, fenêtres, quotas IA, rétention) ; journal d'audit.

## 21. Exigences non fonctionnelles (synthèse)
Sécurité OWASP ASVS niveau 2 visé (`docs/SECURITY.md`) ; WCAG 2.2 AA ; responsive mobile-first (élève) ; temps de réponse API p95 < 300 ms hors IA ; premier jeton de réponse IA visible < 3 s (streaming) [REC] ; disponibilité dégradée gracieuse si l'IA est indisponible ; conformité loi 18-07 (DEC-001, DEC-043) ; interface en français, prête pour l'arabe RTL (DEC-050).
