# Parcours utilisateurs, écrans et critères d'acceptation — Lingua AI

> Références : `docs/PRODUCT_SPEC.md`, `docs/DECISIONS.md` (DEC-xxx), CDC (§n), préfixes de routes `docs/ARCHITECTURE.md` §4.
> États standard de chaque écran (sauf mention) : **chargement** (squelettes), **vide** (message + action utile), **erreur** (message + réessayer), **hors-ligne** (bandeau ; actions réseau désactivées avec explication). Tout élément non disponible est visible et explicitement marqué « indisponible » avec la raison — jamais de bouton mort.
> Critères d'acceptation au format *Étant donné / Quand / Alors* (abrégé **E / Q / A**).

---

## 0. Écrans publics et d'authentification

| Route | Écran | Actions | États / règles |
|---|---|---|---|
| `/login` | Connexion | e-mail ou identifiant + mot de passe ; lien mot de passe oublié ; lien inscription ; lien « J'ai un code d'invitation » | Erreur générique « identifiants invalides » ; compte verrouillé temporairement ; étape TOTP si MFA |
| `/signup` | Inscription autonome (§26) | identifiant, e-mail, mot de passe, date de naissance, consentement parental si mineur, CGU | Vérification e-mail envoyée |
| `/verify-email` | Vérification e-mail | consommer le lien ; renvoyer | Lien expiré → renvoi |
| `/join` | Inscription par code (DEC-005) | saisir code (pré-rempli via `?code=`) → formulaire compte → rattachement classe | Code invalide/expiré/épuisé → message générique |
| `/first-login` | Première connexion (§24) | nouveau mot de passe → vérification des infos → accès espace | Seule page accessible tant que `must_change_password` |
| `/forgot-password`, `/reset-password` | Récupération | demander lien ; définir nouveau mot de passe | Réponse identique que le compte existe ou non |

**Critères**
- E un élève créé par l'école avec un mot de passe temporaire valide / Q il se connecte / A il est redirigé vers `/first-login` et toute autre API renvoie 403 `password_change_required`.
- E un mot de passe temporaire de plus de 7 jours / Q connexion / A refus avec invitation à contacter l'école ; l'admin peut le réémettre.
- E un super-admin / Q il se connecte sans TOTP configuré / A il doit configurer le TOTP avant tout accès.
- E 10 échecs de connexion / Q nouvelle tentative / A verrouillage temporaire progressif + entrée d'audit.

### Flux — Première connexion d'un élève d'école (§24, DEC-034)
```mermaid
flowchart TD
  A[Admin/prof crée l'élève ou import CSV] --> B[Compte pending_activation + mot de passe temporaire 7 j]
  B --> C[E-mail de bienvenue : identifiant + mot de passe temporaire + lien]
  C --> D[/login avec identifiants temporaires/]
  D -->|expiré| X[Message : contacter l'école] --> R[Admin réémet] --> C
  D -->|valide| E[/first-login : nouveau mot de passe/]
  E --> F[Vérification des informations : nom, prénom, langue, classe]
  F --> G[Compte active, temporaire invalidé]
  G --> H[/app : niveau = niveau de la classe, pas de test obligatoire/]
```

### Flux — Inscription autonome + test de niveau (§19, §20, §26)
```mermaid
flowchart TD
  A[/signup/] --> B{Mineur ?}
  B -->|oui| C[Consentement représentant légal obligatoire]
  B -->|non| D
  C --> D[Compte créé, e-mail de vérification]
  D --> E[Lien vérifié] --> F[Onboarding : choix des langues]
  F --> G[Par langue : choix des parcours P2 et P1 si disponible DEC-009]
  G --> H[Écran test de niveau]
  H -->|Je suis débutant complet A1| I[Niveau A1, test ignoré]
  H -->|Passer le test| J[Test adaptatif ≤ 30 items]
  J --> K[Niveau estimé A1…C2 + explication]
  I --> L[/app : tableau de bord/]
  K --> L
```

### Flux — Inscription par code d'invitation (§27, DEC-005)
```mermaid
flowchart TD
  A[Élève reçoit code ou lien /join?code=] --> B[Saisie du code]
  B --> C{Code actif, non expiré, usages restants ?}
  C -->|non| D[Message générique, tentative comptée rate-limit]
  C -->|oui| E{Déjà connecté ?}
  E -->|oui, élève| F[Confirmation : rejoindre la classe X de l'école Y]
  E -->|non| G[Formulaire compte : identité, e-mail, mot de passe, naissance, consentement]
  G --> H[Vérification e-mail]
  F --> I[Transaction : use_count+1, appartenance école, inscription classe+groupe, learner_language au niveau de la classe]
  H --> I
  I --> J[/app : cours de la classe visibles/]
```

---

## 1. Espace Élève (`/app/*`) — mission §8.1

L'espace est identique pour l'élève d'école et l'apprenant autonome ; seules les données diffèrent (cours de classe vs bibliothèque globale, niveau d'origine). Navigation mobile : barre inférieure (Accueil, Apprendre, Réviser, Parler, Profil) ; sélecteur de langue en en-tête.

| Route | Écran | Objectif / actions | Règles et états |
|---|---|---|---|
| `/app` | Tableau de bord | révisions du jour (compteur), leçon à continuer, situation recommandée (pont), propositions de niveau en attente, régularité | Vide (nouvelle langue) → « Commencer » ; hors-ligne → révisions téléchargées seulement |
| `/app/onboarding` | Onboarding | langues, parcours, test ou A1 | Obligatoire tant qu'aucune langue |
| `/app/languages` | Mes langues | ajouter une langue, activer/désactiver P1/P2 par langue, niveau par langue | P1 « indisponible pour le moment » si aucun contenu (DEC-009) |
| `/app/:lang/placement` | Test de niveau | bouton « Je suis débutant complet (A1) », test adaptatif, reprise | Abandon → reprise possible |
| `/app/:lang/school` | Parcours 1 — cours | liste des cours (classes ou bibliothèque), progression par cours | Leçons verrouillées affichées avec cadenas + raison |
| `/app/:lang/school/courses/:courseId` | Cours | leçons ordonnées, statuts (verrouillée, disponible, en cours, validée, à renforcer) | |
| `/app/:lang/school/lessons/:lessonId` | Leçon | objectif, contenu, exemples, PDF, écoute TTS des exemples, exercices d'entraînement, « M'entraîner avec l'IA » | IA hors-ligne indisponible |
| `/app/:lang/school/lessons/:lessonId/assessment` | Évaluation | répondre, soumettre, résultat | ≥ 70 % validée ; < 70 % renforcement |
| `/app/:lang/school/lessons/:lessonId/reinforcement` | Renforcement ciblé | notions échouées, exercices supplémentaires, repasser l'évaluation | |
| `/app/:lang/communication` | Parcours 2 — situations | situations par catégorie, situation recommandée (pont), reprendre une conversation | Hors-ligne : indisponible (§34) |
| `/app/:lang/communication/conversations/:id` | Conversation | écrire, lire, écouter (TTS), voir corrections et formulations naturelles, terminer | Quota atteint, IA indisponible → message + réessayer |
| `/app/:lang/communication/conversations/:id/summary` | Récapitulatif | erreurs, expressions apprises, notions ajoutées au SRS, score | |
| `/app/:lang/reviews` | Révisions | session du jour (flashcards + mini-exercices), auto-évaluation, télécharger pour hors-ligne | Vide → « Rien à réviser, prochaine révision le … » |
| `/app/:lang/memory` | Mémorisation | courbe, notions par état, prévision 7 jours, liste des notions (recherche, provenance) | |
| `/app/progress` | Progression | générale, par langue, par compétence, maîtrisées/à revoir, régularité, évolution | |
| `/app/history` | Historique | chronologie filtrable ; suppression de conversations | |
| `/app/notifications` | Notifications | liste, marquer lu | |
| `/app/settings` | Paramètres | profil, mot de passe, notifications (opt-in push, heure), « Rejoindre une classe » (code), mes écoles, données hors-ligne, suppression du compte | |

**Critères d'acceptation (élève)**
- E un élève avec anglais B1 et allemand A2 / Q il change de langue / A tableau de bord, révisions, progression et historique ne montrent que la langue choisie (§22).
- E une langue avec P1 et P2 activés / Q tableau de bord / A les deux parcours sont accessibles simultanément (§4).
- E l'écran du test / Q « Je suis débutant complet (A1) » / A niveau A1, `level_source=complete_beginner`, aucun item présenté (§20).
- E une évaluation à 70 % pile / Q soumission / A leçon `validated` et suivante `available` (§13).
- E une évaluation à 69 % / Q soumission / A `needs_reinforcement`, notions échouées listées, au moins un exercice de renforcement proposé (§13).
- E une conversation / Q l'élève écrit « I go to the beach yesterday » / A correction catégorie `grammar`, correction « I went », explication en français, notion ajoutée au SRS (§7).
- E une réponse de l'IA / Q « Écouter » / A l'audio est lu ; si le TTS cloud échoue, la voix du navigateur est utilisée (§8, DEC-038).
- E l'élève a étudié le Past Simple il y a 3 jours / Q il ouvre le P2 / A une situation mobilisant le passé est recommandée et la notion est indiquée comme cible (§5).
- E 5 leçons consécutives à > 90 % / Q la 5e est validée / A proposition « Passer au niveau supérieur ? » ; le niveau ne change qu'après acceptation (§21).
- E révisions téléchargées / Q l'élève révise hors-ligne puis se reconnecte / A les révisions sont synchronisées sans perte ni doublon et les échéances sont mises à jour (§34).
- E notifications activées et révisions dues / Q heure de rappel / A une notification « Tes révisions du jour sont disponibles » est reçue même application fermée (plateformes supportées) (§33).
- E un élève ayant quitté l'école / Q il ouvre un cours de cette école via URL / A 404 ; ses notions et son P2 restent accessibles (DEC-008).

### Flux — Cycle d'une leçon P1 (§12, §13, DEC-020)
```mermaid
flowchart TD
  A[Leçon available] --> B[Contenu : objectif, blocs, exemples]
  B --> C[Exercices d'entraînement, feedback immédiat]
  C --> D[Évaluation]
  D --> E{Score ≥ 70 % ?}
  E -->|oui| F[validated + notions → SRS + leçon suivante débloquée]
  E -->|non| G[needs_reinforcement : notions échouées identifiées]
  G --> H[Exercices de renforcement / entraînement IA]
  H --> D
  F --> I[Révisions programmées]
  F --> J[Mise à jour fenêtre de niveau P1]
```

### Flux — Conversation P2 et pont (§5, §14, DEC-028)
```mermaid
flowchart TD
  A[/app/:lang/communication/] --> B[Backend : notions P1 récentes et fragiles ≤ 5]
  B --> C[Situation recommandée + situations au choix]
  C --> D[Conversation créée : niveau, situation, notions cibles]
  D --> E[Message élève]
  E --> F{Quota OK ?}
  F -->|non| Q[Quota atteint : revenir demain]
  F -->|oui| G[LLM : réponse adaptée au niveau + feedback structuré]
  G -->|échec / timeout| H[Fournisseur de secours ou erreur + réessayer]
  G --> I[Backend valide le schéma, enregistre corrections]
  I --> J[Notions/erreurs → SRS, usage des notions cibles → événements de révision]
  J --> K[Affichage réponse + corrections + Écouter TTS]
  K --> E
  K --> L[Terminer] --> M[Récapitulatif + score + fenêtre de niveau P2]
```

### Flux — Session de révisions en ligne / hors-ligne (§16, §17, §34, DEC-039)
```mermaid
flowchart TD
  A[/app/:lang/reviews/] --> B{En ligne ?}
  B -->|oui| C[Charger notions dues depuis l'API]
  B -->|non| D[Charger paquet IndexedDB]
  C --> E[Carte / mini-exercice]
  D --> E
  E --> F[Réponse + auto-évaluation : à revoir, difficile, bien, facile]
  F --> G[Événement review UUID v7 : note, temps, indice]
  G -->|en ligne| H[POST /sync immédiat]
  G -->|hors-ligne| I[File locale] --> J[Reconnexion] --> H
  H --> K[Serveur rejoue les événements par ordre chronologique, idempotent]
  K --> L[Nouvel état SRS + échéances renvoyés et mis en cache]
```

### Flux — Proposition de changement de niveau (§21, DEC-021)
```mermaid
flowchart TD
  A[Activité notée : leçon ou conversation] --> B[Fenêtre du parcours complète ?]
  B -->|non| Z[Rien]
  B -->|oui| C{Moyenne > 90 % et aucune < 70 % ?}
  C -->|oui| D[Proposition : Passer au niveau supérieur ?]
  C -->|non| E{Moyenne < 50 % ?}
  E -->|oui| F[Proposition : Renforcer le niveau inférieur ?]
  E -->|non| Z
  D --> G{Élève}
  F --> G
  G -->|accepte| H[Niveau personnel modifié ou renforcement activé, historisé]
  G -->|refuse| I[Pas de nouvelle proposition avant renouvellement de la fenêtre]
```

---

## 2. Espace Professeur (`/teach/*`) — mission §8.2

Accès strictement limité aux classes affectées (§30). Aucune donnée du P2 (DEC-007).

| Route | Écran | Actions | Permission |
|---|---|---|---|
| `/teach` | Tableau de bord | classes, activité récente, notions difficiles transverses, élèves en difficulté | teacher |
| `/teach/classes` | Mes classes | liste des classes affectées | teacher |
| `/teach/classes/:classId` | Classe | progression de la classe, résultats, activité, erreurs fréquentes, notions difficiles, notions à revoir, groupes | affecté à la classe |
| `/teach/classes/:classId/students` | Élèves de la classe | liste, statut, dernière activité ; **ajouter / importer** (si permission) ; codes d'invitation (si permission) | `students.create`, `students.import_csv`, `students.invite` |
| `/teach/classes/:classId/students/:studentId` | Fiche élève | évolution individuelle, résultats par leçon, révisions des notions de la classe, historique autorisé (P1), propositions de niveau P1 | élève inscrit dans une classe affectée |
| `/teach/content` | Mes contenus | cours `class` personnels, cours `school` disponibles, créer, dupliquer | teacher |
| `/teach/content/courses/:courseId` | Éditeur de cours | leçons, ordre, verrouillage séquentiel, affectation à classes/groupes, publier, partager au niveau école | publier école : `content.publish_school` |
| `/teach/content/lessons/:lessonId` | Éditeur de leçon | objectif, blocs, dépôt PDF, exercices, notions, **générer avec l'IA**, relire les brouillons | auteur du cours (ou admin d’école pour les cours de portée `school`) |
| `/teach/imports/:importId` | Rapport d'import | voir erreurs, confirmer | `students.import_csv` |

**Critères**
- E un professeur affecté à la classe A seulement / Q il appelle l'API de la classe B (même école) en changeant l'identifiant / A 404, aucune donnée retournée, accès journalisé.
- E un professeur sans `students.create` / Q écran élèves / A le bouton « Ajouter » est masqué et l'API renvoie 403.
- E un contenu créé par un professeur / Q par défaut / A il n'est visible que des élèves des classes/groupes auxquels il l'affecte (§11).
- E `content.publish_school` accordé / Q « Partager à l'école » / A le cours passe en portée `school` et devient affectable par les autres enseignants autorisés (§11).
- E la fiche d'un élève / Q le professeur la consulte / A aucune conversation IA ni statistique du P2 n'apparaît (DEC-007).
- E des évaluations / Q onglet « erreurs fréquentes » / A les notions classées par taux d'échec dans la classe, avec effectif concerné (§30).

### Flux — Création de contenu avec brouillons IA (DEC-003, DEC-026)
```mermaid
flowchart TD
  A[Créer cours : langue, niveau, titre] --> B[Ajouter leçon : objectif, contenu]
  B --> C{PDF ?}
  C -->|oui| D[Upload PDF ≤ 20 Mo → extraction texte en tâche de fond]
  D -->|pas de texte| E[PDF consultable, génération IA indisponible]
  D -->|texte extrait| F
  C -->|non| F[Générer avec l'IA : exercices / flashcards / notions]
  F --> G[Job IA → sortie validée par schéma]
  G -->|échec| H[Erreur + réessayer, aucun brouillon partiel]
  G --> I[Brouillons draft marqués IA]
  I --> J[Relecture : modifier, supprimer, publier]
  J --> K[Publier la leçon / le cours]
  K --> L[Affecter à mes classes/groupes]
  L --> M[Élèves voient le contenu ; exercices publiés comptent pour 70 %]
```

---

## 3. Espace Administrateur d'école (`/school/*`) — mission §8.3

| Route | Écran | Actions |
|---|---|---|
| `/school` | Tableau de bord établissement | effectifs, classes, activité (7/30 j), élèves actifs, imports récents, codes actifs |
| `/school/teachers` | Enseignants | créer (e-mail de bienvenue), modifier, suspendre, réémettre mot de passe temporaire, gérer permissions |
| `/school/teachers/:teacherId` | Fiche enseignant | classes affectées, permissions (`students.create`, `students.import_csv`, `students.invite`, `content.publish_school`) |
| `/school/students` | Élèves | recherche, filtres (classe, statut), créer, importer CSV, désinscrire, retirer de l'école (DEC-008), réémettre l'accès |
| `/school/students/:studentId` | Fiche élève | classes, groupes, langues et niveau de départ, résultats P1 dans l'école |
| `/school/students/import` | Import CSV | télécharger modèle, déposer fichier, rapport de validation, exclure lignes, confirmer |
| `/school/imports/:importId` | Suivi d'import | progression, rapport final téléchargeable |
| `/school/classes` | Classes | créer (nom, langue, niveau, année), archiver |
| `/school/classes/:classId` | Classe | professeurs affectés, élèves inscrits, groupes, cours affectés, codes de la classe |
| `/school/invitations` | Codes d'invitation | créer (classe, groupe, expiration, max usages), copier code/lien, désactiver, régénérer, usages |
| `/school/content` | Contenus | bibliothèque globale mise à disposition (copier pour adapter), contenus école, contenus des professeurs (lecture), affectations |
| `/school/settings` | Paramètres | nom, contact, fuseau, langues proposées, niveaux proposés |
| `/school/audit` | Activité sensible | journal des opérations de l'école |

**Critères**
- E un fichier CSV contenant un e-mail en double et une classe inexistante / Q validation / A les deux lignes sont signalées avec la colonne en cause et **aucun compte n'est créé** avant confirmation (§25).
- E un fichier valide de 300 lignes / Q confirmation / A 300 comptes/rattachements créés, e-mails de bienvenue envoyés, rapport final, entrée d'audit (§25).
- E un e-mail d'élève existant dans une autre école / Q validation / A la ligne est « valide », sans indication de l'autre école (DEC-006).
- E un code avec `max_uses=1` déjà utilisé / Q nouvelle utilisation / A refus ; deux utilisations concurrentes → une seule réussit (§27).
- E « Régénérer » / Q sur un code actif / A l'ancien code est désactivé et un nouveau code aux mêmes paramètres est affiché (§27).
- E un admin de l'école A / Q il appelle une ressource de l'école B avec son identifiant / A 404 (§28).

### Flux — Import CSV (§25)
```mermaid
flowchart TD
  A[Télécharger le modèle CSV] --> B[Déposer le fichier ≤ 2 Mo / 2000 lignes]
  B --> C[Job de validation]
  C --> D[Rapport : colonnes, e-mails, doublons fichier et école, classes, groupes, langues, niveaux]
  D --> E{Erreurs bloquantes ?}
  E -->|oui| F[Corriger le fichier et redéposer, ou exclure les lignes]
  F --> B
  E -->|non| G[Récapitulatif : N créations, M rattachements, K ignorées]
  G --> H[Confirmer]
  H --> I[Job de création par lots, idempotent]
  I --> J[E-mails de bienvenue + audit + rapport final]
```

---

## 4. Espace Super-Admin (`/platform/*`) — mission §8.4

MFA obligatoire. Aucun accès aux conversations IA des élèves.

| Route | Écran | Actions |
|---|---|---|
| `/platform` | Tableau de bord global | écoles (actives/suspendues), utilisateurs par rôle, activité, usage IA et coût estimé, erreurs IA |
| `/platform/schools` | Écoles | créer (espace isolé), modifier, suspendre, archiver |
| `/platform/schools/:schoolId` | École | administrateurs (associer = créer compte admin ou réémettre accès, dissocier/suspendre), langues activées, bibliothèque mise à disposition, statistiques agrégées |
| `/platform/languages` | Langues | activer/désactiver, voix TTS par défaut |
| `/platform/levels` | Niveaux | libellés et descriptions A1–C2 |
| `/platform/library` | Bibliothèque globale | cours globaux, leçons, exercices, génération IA, publication, mise à disposition par école |
| `/platform/situations` | Situations de communication | créer/modifier/activer (§15) |
| `/platform/placement` | Banque du test de niveau | items par langue/niveau/compétence, validation pédagogique |
| `/platform/settings` | Paramètres globaux | seuils 70/90/50, fenêtres 5/3, pont 14 j, quotas IA, rétention, fournisseurs IA/TTS actifs |
| `/platform/audit` | Audit | journal global filtrable |

**Critères**
- E une école créée / Q consultation par un admin d'une autre école / A invisible (§28).
- E un administrateur associé à l'école A / Q il se connecte / A il ne voit que l'école A ; e-mail de bienvenue avec mot de passe temporaire reçu (§41).
- E un cours global publié et mis à disposition de l'école A seulement / Q un admin de l'école B parcourt la bibliothèque / A le cours n'apparaît pas (§35).
- E le seuil de validation modifié à 75 % / Q une évaluation à 72 % / A leçon non validée ; l'historique conserve le seuil appliqué à chaque tentative.
- E une école suspendue / Q un de ses utilisateurs staff se connecte / A accès refusé ; ses élèves gardent leur espace personnel mais pas les cours de l'école.
