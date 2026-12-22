# Système de design — Lingua AI

> Références : mission §12 (identité premium, WCAG 2.2 AA, 4 expériences), DEC-050 (FR, RTL prêt), DEC-051 (identité propre, clair/sombre, mobile-first élève), CDC §8 (TTS), §7 (corrections), §16-17 (courbe de l'oubli), §31 (progression).
> Implémentation : Tailwind CSS + shadcn/ui (Radix) personnalisés via des **jetons CSS** ; aucun composant shadcn n'est utilisé avec son thème par défaut.

## 1. Concept de marque : « Encre & Safran »

**Idée directrice** : apprendre une langue, c'est écrire, se tromper, être corrigé, retenir. L'interface emprunte au **cahier annoté** plutôt qu'au jeu vidéo ou au tableau de bord générique :

- **L'encre** (indigo nuit `#3A2E8C` / `#17142E`) : la structure, le sérieux pédagogique, la confiance attendue par les écoles.
- **Le papier calque** (`#F6F5FA`, blanc légèrement teinté d'indigo — révisé en Phase 3 pour éviter le cliché « crème + serif + terracotta ») : un fond qui fatigue moins les yeux que le blanc pur et qui prolonge l'encre de la marque.
- **Le safran** (`#E9A23B`) : le **surligneur**. Il marque exclusivement ce qui est **à retenir** : notions à mémoriser, révisions du jour, mots nouveaux. C'est l'élément signature : un trait de surligneur légèrement irrégulier sous les notions.
- **Les marques de correcteur** : les corrections IA s'affichent comme des annotations de relecture — texte fautif barré en terracotta, insertion en sarcelle, note dans la marge. Le vocabulaire visuel de la correction est donc bienveillant et éditorial, pas punitif (pas de rouge vif plein écran).
- **La courbe** : la courbe de l'oubli (CDC §16) est le motif graphique récurrent : fine ligne descendante qui « remonte » à chaque révision ; utilisée dans le logo, les états vides, le chargement et le graphique de mémorisation.

**Pourquoi** : se distinguer des applications ludiques saturées (verts fluo, mascottes) et des LMS austères ; inspirer confiance aux écoles algériennes tout en restant chaleureux pour des élèves, y compris mineurs. Les couleurs évoquent sobrement la lumière méditerranéenne et l'ocre saharien sans folklore.

**Logo (direction)** : monogramme « L » formé par la courbe de l'oubli qui remonte, avec un point safran (la révision au bon moment). Nom de travail « Lingua AI » (DEC-051, à confirmer).

## 2. Couleurs

### 2.1 Jetons sémantiques (clair / sombre)

| Jeton | Clair | Sombre | Usage |
|---|---|---|---|
| `--bg` | `#F6F5FA` papier calque | `#121022` nuit | fond d'application |
| `--surface` | `#FFFFFF` | `#1C1A33` | cartes, panneaux |
| `--surface-sunken` | `#ECEAF4` | `#0D0B1A` | zones de saisie, pistes |
| `--fg` | `#17142E` encre | `#F3EFE6` | texte principal |
| `--fg-muted` | `#57536B` | `#ABA6C2` | texte secondaire |
| `--border` | `#DAD7E6` | `#2E2B48` | séparateurs décoratifs (non porteurs d'information) |
| `--border-strong` | `#7F7990` | `#6E6890` | bordures de champs, contrôles |
| `--primary` | `#3A2E8C` indigo | `#A99DFF` | actions principales, liens |
| `--primary-fg` | `#FFFFFF` | `#17142E` | texte sur primaire |
| `--highlight` | `#E9A23B` safran | `#F0B85C` | surligneur, « à retenir », badge révisions |
| `--highlight-fg` | `#17142E` | `#17142E` | texte sur safran |
| `--success` | `#0E6E61` sarcelle | `#4FC7B0` | correct, validé, insertion de correction |
| `--danger` | `#B03A26` terracotta | `#F2917C` | erreur, suppression, texte barré de correction |
| `--warning` | `#855400` | `#F0B85C` | avertissements (texte) |
| `--info` | `#1D5A93` | `#7DB8F0` | informations, compréhension orale |
| `--focus` | `#C2410C` | `#FDBA74` | anneau de focus (2 px + décalage 2 px) |

### 2.2 Contrastes calculés (formule WCAG 2.x)

> Révision Phase 3 (fond `#F6F5FA`, creux `#ECEAF4`) — recalculé : `--fg` 16,46:1 · `--fg-muted` 6,78:1 · `--primary` 9,93:1 · `--success` 5,66:1 · `--danger` 5,56:1 · `--warning` 5,93:1 · `--info` 6,59:1 · `--focus` 4,77:1 · `--border-strong` (`#7F7990`) 3,6:1 sur fond, 3,3:1 sur creux. Le tableau ci-dessous reste la référence pour les autres paires.

| Paire | Ratio | Seuil | Statut |
|---|---|---|---|
| `--fg` sur `--bg` (clair) | 16,85:1 | 4,5:1 | ✅ |
| `--fg-muted` sur `--bg` / `--surface` (clair) | 6,94:1 / 7,36:1 | 4,5:1 | ✅ |
| `--primary` sur `--bg` (liens, clair) | 10,16:1 | 4,5:1 | ✅ |
| `--primary-fg` sur `--primary` (clair) | 10,77:1 | 4,5:1 | ✅ |
| `--highlight-fg` sur `--highlight` | 8,25:1 | 4,5:1 | ✅ |
| `--success` sur `--bg` / blanc sur `--success` | 5,79:1 / 6,14:1 | 4,5:1 | ✅ |
| `--danger` sur `--bg` / blanc sur `--danger` | 5,69:1 / 6,04:1 | 4,5:1 | ✅ |
| `--warning` sur `--bg` | 6,07:1 | 4,5:1 | ✅ |
| `--info` sur `--bg` | 6,75:1 | 4,5:1 | ✅ |
| `--border-strong` sur `--bg` (composant UI) | 3,31:1 | 3:1 | ✅ |
| `--focus` sur `--bg` (indicateur de focus) | 4,89:1 | 3:1 | ✅ |
| `--fg` sur `--bg` (sombre) | 16,30:1 | 4,5:1 | ✅ |
| `--fg-muted` sur `--bg` / `--surface` (sombre) | 7,98:1 / 7,20:1 | 4,5:1 | ✅ |
| `--primary` sur `--bg` / `--surface` (sombre) | 7,97:1 / 7,19:1 | 4,5:1 | ✅ |
| `--primary-fg` sur `--primary` (sombre) | 7,61:1 | 4,5:1 | ✅ |
| `--success` / `--danger` / `--warning` / `--info` sur `--bg` (sombre) | 9,02 / 8,12 / 10,43 / 8,89:1 | 4,5:1 | ✅ |
| `--border-strong` sur `--bg` (sombre) | 3,60:1 | 3:1 | ✅ |
| `--focus` sur `--bg` (sombre) | 11,09:1 | 3:1 | ✅ |

`--border` (1,41:1) est **purement décoratif** : aucune information ni délimitation de contrôle ne repose uniquement sur lui. Tout nouveau jeton doit être ajouté à ce tableau avec son ratio calculé.

### 2.3 Niveaux CECRL (badges A1–C2)
Fond teinté + texte `--fg` ; la lettre-niveau est toujours écrite (la couleur n'est jamais la seule information).

| Niveau | Clair (fond) | Ratio texte | Sombre (fond) | Ratio texte |
|---|---|---|---|---|
| A1 | `#DCF3EC` | 15,37:1 | `#123D36` | 10,48:1 |
| A2 | `#CDEBF5` | 14,28:1 | `#13364A` | 11,06:1 |
| B1 | `#E1DCFB` | 13,46:1 | `#2A2460` | 12,04:1 |
| B2 | `#F7E3C4` | 14,23:1 | `#4A3512` | 10,12:1 |
| C1 | `#F8D9D0` | 13,46:1 | `#4D2219` | 11,74:1 |
| C2 | `#E6E1D6` | 13,70:1 | `#2E2B3A` | 12,02:1 |

### 2.4 Données (graphiques)
Séries catégorielles dans l'ordre : `--primary`, `--highlight`, `--success`, `--info`, `--danger`, `#8C6FBF`. Chaque série est doublée d'un motif ou d'un libellé direct ; légendes textuelles toujours présentes ; tableaux de données accessibles en alternative (bouton « Voir les données »).

## 3. Typographie

| Rôle | Police | Licence | Raison |
|---|---|---|---|
| Interface et lecture | **Readex Pro** (variable 160–700) | SIL OFL | Extension arabe de **Lexend**, famille conçue pour améliorer la fluidité de lecture ; couvre latin **et arabe** → aucune refonte pour le RTL (DEC-050) |
| Titres éditoriaux (espace élève, latin) | **Fraunces** (variable, axe `SOFT`) | SIL OFL | Serif chaleureuse et expressive, donne le caractère « cahier » ; en arabe, repli sur Readex Pro 600 |
| Codes et données tabulaires | **JetBrains Mono** | SIL OFL | Codes d'invitation lisibles (pas d'ambiguïté 0/O, 1/l) |

Piles : `"Readex Pro", "Noto Sans Arabic", system-ui, sans-serif` ; `"Fraunces", Georgia, serif` ; `"JetBrains Mono", ui-monospace, monospace`. Polices **auto-hébergées** (CSP `font-src 'self'`, `docs/SECURITY.md` §10), sous-ensembles latin + latin-ext (allemand : ä ö ü ß) ; sous-ensemble arabe chargé à la demande.

Échelle (base 16 px, ratio ~1,2 ; `rem`, respect du zoom navigateur) :

| Jeton | Taille / interligne | Usage |
|---|---|---|
| `text-xs` | 12/16 | métadonnées (jamais pour du contenu essentiel) |
| `text-sm` | 14/20 | tableaux staff, aides |
| `text-base` | 16/24 | texte courant |
| `text-lg` | 18/28 | contenu de leçon, bulles de conversation (élève) |
| `text-xl` | 20/28 | titres de cartes |
| `text-2xl` | 24/32 | titres de page staff |
| `text-3xl` | 30/36 | titres de page élève (Fraunces) |
| `text-4xl` | 36/40 | écrans de résultat, accueil |

Le contenu en langue étudiée porte l'attribut `lang` (`en`, `de`) pour la prononciation des lecteurs d'écran et la césure.

## 4. Espacement, rayons, élévation, mouvement

- **Espacement** : grille de 4 px (échelle Tailwind par défaut) ; rythme vertical des pages élève en multiples de 8 ; densité staff « compacte » (lignes de tableau 44 px) et élève « aérée ».
- **Rayons** : `--radius-sm 6px` (badges, champs), `--radius-md 10px` (boutons, cartes staff), `--radius-lg 16px` (cartes élève, modales), `--radius-full` (pastilles, anneaux).
- **Élévation** : ombres teintées d'encre, jamais grises : `--shadow-1: 0 1px 2px rgb(23 20 46 / .06), 0 1px 1px rgb(23 20 46 / .04)` ; `--shadow-2: 0 4px 12px rgb(23 20 46 / .08)` ; `--shadow-3: 0 12px 32px rgb(23 20 46 / .14)` (modales). En sombre : ombres remplacées par des bordures `--border` + surfaces plus claires.
- **Mouvement** : durées `--dur-fast 120ms`, `--dur-base 200ms`, `--dur-slow 320ms` ; courbe `cubic-bezier(.2,.8,.2,1)`. Moments signature : retournement de flashcard (3D, 320 ms), trait de surligneur qui se dessine sous une notion mémorisée, anneau de progression qui se remplit. **`prefers-reduced-motion`** : animations remplacées par des fondus de 0 ms à 120 ms ; aucun mouvement automatique > 5 s.

## 5. Tonalité par espace

| Espace | Ton | Densité | Traits distinctifs |
|---|---|---|---|
| **Élève** (`/app`) | Engageant, encourageant, pédagogique | Aérée, mobile-first | Titres Fraunces, surligneur safran, carte « Aujourd'hui » (révisions dues + leçon suivante + situation recommandée), célébrations sobres (pas de confettis), messages à la 2ᵉ personne du singulier (« Tes révisions du jour », CDC §33) |
| **Professeur** (`/teach`) | Suivi pédagogique, lisible, factuel | Moyenne | Vue classe en premier, cartes de signaux (« 7 élèves bloqués sur Past Simple »), heatmap notions × élèves, aucune donnée P2 (DEC-007) |
| **Admin d'école** (`/school`) | Gestion, efficacité | Compacte, desktop-first | Tableaux filtrables, actions en masse, assistants pas-à-pas (import CSV), bannières de validation |
| **Super-Admin** (`/platform`) | Supervision, sobriété | Compacte | Indicateurs globaux, liste d'écoles avec statut, accent visuel minimal (encre dominante), zone « danger » clairement séparée |

Le vouvoiement est utilisé pour le staff, le tutoiement pour les élèves (conforme aux exemples du CDC §33) — à valider dans la revue UX.

## 6. Navigation

- **Élève, mobile** : barre de navigation **inférieure** (5 entrées max) : Aujourd'hui · Mes cours (P1, ex-« Apprendre », DEC-084) · Parler (P2) · Réviser (badge safran du nombre dû) · Progrès ; sélecteur de langue en en-tête (drapeau + code + niveau, ex. « EN · B1 ») ; Paramètres via l'avatar. Cibles ≥ 44×44 px.
- **Élève, desktop** : même structure en rail latéral gauche (inline-start).
- **Staff (professeur, admin, super-admin)** : **barre latérale** repliable (inline-start) avec sections, fil d'Ariane, recherche globale (⌘K / Ctrl+K) limitée au périmètre autorisé ; sur mobile, la barre latérale devient un tiroir.
- Indicateur de connexion (hors-ligne / synchronisation en attente / synchronisé) visible dans l'en-tête élève (CDC §34).
- Liens d'évitement « Aller au contenu » sur chaque page.

## 7. Composants (avec états)

Chaque composant documente : défaut, survol, focus visible, actif, désactivé (avec raison accessible si pertinent), chargement, erreur, vide, et variantes clair/sombre, LTR/RTL.

### 7.1 Base
- **Bouton** : `primary`, `secondary` (contour `--border-strong`), `ghost`, `danger`, `highlight` (réservé aux actions de révision) ; tailles `sm/md/lg` ; état `loading` (spinner + libellé conservé, `aria-busy`) ; jamais désactivé sans explication — mission §12 : un élément indisponible porte un libellé/tooltip « Indisponible : … ».
- **Champs** : texte, e-mail, mot de passe (afficher/masquer), nombre, zone de texte avec compteur, sélection (Radix Select), combobox avec recherche, cases, radios, interrupteurs, date ; libellé toujours visible (pas de placeholder seul), aide, message d'erreur relié (`aria-describedby`), indicateur « obligatoire » textuel.
- **Formulaires** : validation à la perte de focus puis à la soumission ; résumé d'erreurs focalisé en haut en cas d'échec ; préservation des saisies ; bouton de soumission unique et explicite.
- **Tableaux** : tri, filtres, pagination côté serveur, sélection multiple avec barre d'actions en masse, colonnes figées sur mobile ou bascule en cartes, en-têtes `scope`, ligne vide « Aucun résultat » avec action.
- **Cartes** : `stat` (valeur, tendance, définition au survol/focus), `lesson`, `situation`, `class`, `alert`.
- **Modales et tiroirs** (Radix Dialog) : piège de focus, `Échap`, retour du focus au déclencheur ; **confirmations** destructives : titre explicite (« Désactiver le code ABCD-… ? »), conséquence décrite, bouton `danger` libellé par l'action, saisie du nom pour les actions irréversibles à fort impact (archiver une école).
- **Toasts** (Radix Toast) : `success`, `error`, `info` ; `role=status`/`alert` selon gravité ; ≥ 6 s, pause au survol/focus, jamais seule trace d'une erreur bloquante.
- **Centre de notifications** : liste chronologique, non lus en gras + pastille, « tout marquer comme lu », lien vers l'action (CDC §33).
- **États** : *chargement* = squelettes à la forme du contenu (pas de spinner pleine page) ; *vide* = illustration linéaire de la courbe + phrase + action principale (« Aucune révision aujourd'hui — reviens demain ou entraîne-toi ») ; *erreur* = message humain + code technique repliable + « Réessayer » ; *hors-ligne* = bannière dédiée et fonctions IA marquées « Connexion requise » (CDC §34).
- **Badges** : niveau CECRL (§2.3), statut (`brouillon`, `publié`, `archivé`, `actif`, `expiré`), compétence.

### 7.2 Pédagogiques (élève)
- **Lecteur de leçon** : blocs objectif / contenu / exemples / liste de vocabulaire / document PDF intégré / audio TTS ; progression de la leçon ; notions surlignées en safran, cliquables (« Ajouter à mes révisions »).
- **Lecteurs d'exercices** (DEC-025) : `mcq`, `fill_blank`, `matching` (clic-clic **et** glisser-déposer, alternative clavier obligatoire), `ordering` (boutons monter/descendre en alternative au glisser), `short_answer`, `free_text` (zone + état « correction en cours » IA), `listening_mcq` (lecteur audio avec vitesse 0,75×/1×), `flashcard`. États : non répondu, sélectionné, vérifié correct (sarcelle + icône ✓ + texte), vérifié incorrect (terracotta + icône ✕ + bonne réponse + explication), indice utilisé.
- **Écran de résultat d'évaluation** : score en grand, seuil 70 % visualisé sur une jauge, issue explicite (« Leçon validée — leçon suivante débloquée » / « Renforcement proposé : 3 notions à retravailler ») (CDC §13).
- **Flashcard** : recto/verso avec retournement, bouton audio TTS, auto-évaluation **Again / Hard / Good / Easy** libellée en français (« À revoir », « Difficile », « Bien », « Facile ») avec intervalle prévu affiché sous chaque bouton ; raccourcis clavier 1-4 et Espace.
- **Bulles de conversation** (CDC §7-8, §14) : IA à inline-start (surface), élève à inline-end (primaire léger) ; bouton **Écouter** (TTS) sur chaque réponse IA ; sous le message élève, **annotation de correction** dépliable : texte fautif barré `--danger`, correction insérée `--success`, catégorie (`Grammaire`, `Vocabulaire`, `Syntaxe`, `Moins naturel`, `Correct`) en badge texte, explication en français, formulation plus naturelle, bouton « Mémoriser ». Une formulation `less_natural` utilise `--info` (pas d'erreur) pour respecter la distinction du CDC §7.
- **Carte de situation** : catégorie (CDC §15), niveau recommandé, objectif, notions du P1 réutilisées (« Tu vas pratiquer : Past Simple ») pour rendre visible le pont (CDC §5).
- **Anneau de progression** : SVG, valeur textuelle au centre, `role=img` + `aria-label` (« 64 % de la leçon »).
- **Graphique de courbe de mémorisation** (CDC §16, §31) : rétention estimée dans le temps par notion/ensemble, avec marqueurs de révision ; ligne fine encre, zone « fragile » sous un seuil teintée safran pâle ; alternative tabulaire.
- **Proposition de niveau** (CDC §21) : carte modale non bloquante « Passer au niveau B2 ? » avec justification (moyenne des 5 dernières leçons) et deux choix explicites ; jamais de changement automatique.

### 7.3 Staff
- **Heatmap notions × élèves** (professeur) : cellules avec valeur textuelle au focus/survol et légende ; tri par difficulté.
- **Assistant d'import CSV** : étapes Téléverser → Vérifier (tableau d'erreurs par ligne/colonne, filtres « erreurs seulement ») → Confirmer → Rapport.
- **Gestion des codes d'invitation** : code en JetBrains Mono, bouton copier (feedback « Copié »), expiration, utilisations `3/30`, statut, actions désactiver/régénérer avec confirmation (CDC §27).
- **Éditeur de cours** : liste de leçons réordonnable, éditeur de blocs, éditeur d'exercices par type avec aperçu « vue élève », panneau « Générer avec l'IA » produisant des brouillons clairement badgés « Brouillon IA — à relire » (DEC-026).

## 8. Accessibilité (WCAG 2.2 AA)
- Contrastes : §2.2 ; aucun sens transmis par la couleur seule (icône + texte).
- Focus : anneau `--focus` 2 px + décalage 2 px, jamais supprimé ; **focus non masqué** par les en-têtes collants (2.4.11) via `scroll-padding`.
- Cibles : ≥ 24×24 px partout (2.5.8), 44×44 px sur l'espace élève mobile.
- **Alternatives au glisser** pour toutes les interactions de glisser-déposer (2.5.7).
- Aide cohérente (3.2.6) : lien « Aide » au même emplacement dans chaque espace.
- Authentification accessible (3.3.8) : collage autorisé dans les champs mot de passe/code, pas de test cognitif ; les codes TOTP acceptent le remplissage automatique (`autocomplete="one-time-code"`).
- Pas de ressaisie redondante (3.3.7) : informations déjà saisies préremplies (vérification des informations à la première connexion, CDC §24).
- Formulaires : libellés, erreurs textuelles, `aria-invalid`, regroupements `fieldset/legend`.
- Contenus dynamiques : régions `aria-live` pour les résultats d'exercice et les réponses IA (politesse `polite`).
- Langue : `lang="fr"` sur le document, `lang` du contenu étudié sur les segments concernés.
- TTS : la lecture audio n'est jamais automatique ; contrôles clavier ; texte toujours disponible.
- Zoom 200 % et reflow 320 px sans perte de fonction (1.4.10).
- Thèmes : clair, sombre, et respect de `prefers-color-scheme` ; préférence enregistrée par utilisateur.

## 9. RTL et internationalisation (DEC-050)
- **Propriétés logiques uniquement** : `margin-inline-start`, `padding-inline`, `inset-inline-end`, `border-inline-start`, `text-align: start` ; utilitaires Tailwind `ms-*`, `me-*`, `ps-*`, `pe-*`, `start-*`, `end-*`, `text-start` ; les utilitaires directionnels `ml-*`/`mr-*`/`left-*`/`right-*` sont interdits par une règle ESLint.
- Icônes directionnelles (flèches, chevrons, « suivant ») inversées via `rtl:` / `[dir=rtl]` ; icônes non directionnelles (lecture audio, horloge) jamais inversées.
- Contenu en langue étudiée (anglais/allemand) toujours en `dir="ltr"` isolé (`<bdi>` / `dir="auto"`) même dans une interface arabe.
- Toutes les chaînes via i18next (`src/locales/fr/*.json`), pluriels ICU, dates/nombres via `Intl` avec fuseau utilisateur (`Africa/Algiers` par défaut).

## 10. Correspondance Tailwind / shadcn

Jetons déclarés en variables CSS (format espace RVB pour l'opacité), puis exposés à Tailwind :

```css
:root {
  --bg: 246 245 250; --surface: 255 255 255; --surface-sunken: 236 234 244;
  --fg: 23 20 46; --fg-muted: 87 83 107; --border: 218 215 230; --border-strong: 127 121 144;
  --primary: 58 46 140; --primary-fg: 255 255 255;
  --highlight: 233 162 59; --highlight-fg: 23 20 46;
  --success: 14 110 97; --danger: 176 58 38; --warning: 133 84 0; --info: 29 90 147;
  --focus: 194 65 12;
  --radius-sm: 6px; --radius-md: 10px; --radius-lg: 16px;
}
.dark {
  --bg: 18 16 34; --surface: 28 26 51; --surface-sunken: 13 11 26;
  --fg: 243 239 230; --fg-muted: 171 166 194; --border: 46 43 72; --border-strong: 110 104 144;
  --primary: 169 157 255; --primary-fg: 23 20 46;
  --highlight: 240 184 92; --highlight-fg: 23 20 46;
  --success: 79 199 176; --danger: 242 145 124; --warning: 240 184 92; --info: 125 184 240;
  --focus: 253 186 116;
}
```

Correspondance avec les noms attendus par shadcn/ui : `background → --bg`, `foreground → --fg`, `card → --surface`, `muted → --surface-sunken` / `muted-foreground → --fg-muted`, `primary → --primary`, `accent → --highlight`, `destructive → --danger`, `border`/`input → --border-strong` (les champs utilisent la bordure forte pour respecter 3:1), `ring → --focus`. Les composants shadcn sont copiés dans `apps/web/src/components/ui/` puis adaptés (rayons, états, propriétés logiques, libellés FR).

## 11. Gouvernance
- Toute nouvelle couleur/paire texte-fond est ajoutée au §2.2 avec son ratio calculé.
- Revue `design:accessibility-review` et `design:design-critique` sur les écrans clés de chaque espace avant clôture de la Phase 3, puis en Phase 14.
- Copie UX (micro-textes, erreurs, états vides) relue avec `design:ux-copy`.

## 12. Tableaux de bord et photographies (2026-12-18, DEC-062)
- **Rail de navigation encre** (`--sidebar`, clair et sombre) pour tous les espaces sur ordinateur ; entrée active marquée d'un trait safran côté début (propriété logique, RTL-ready). Mobile inchangé : barre d'onglets (élève), barre défilante (personnel).
- **Bandeau d'accueil** (`features/dashboard/hero.tsx`) : photo sous un voile encre dense côté texte (contraste > 7:1 quelle que soit la photo), date du jour, salutation, chiffres **réels** (jamais de données fictives) séparés par un filet safran.
- **Couvertures de classe** (`features/dashboard/class-cover.tsx`) : photo choisie par langue (anglais : Londres, allemand : Berlin ou Cologne), variante fixée par l'identifiant de la classe, point focal par photo.
- **Colonne latérale** : actions autorisées par les permissions, puis fonctionnalités à venir clairement marquées « Bientôt » et non cliquables.
- **Photos** : auto-hébergées dans `apps/web/public/images` (WebP, 16 à 190 Ko ; aucune requête vers un tiers depuis le navigateur, CSP `img-src 'self'` inchangée). Sources Wikimedia Commons sous licences libres (domaine public, CC BY, CC BY-SA), listées dans `public/images/credits.json` et `components/media/photos.tsx`. **Attribution obligatoire** : `<PhotoCredits>` est affiché à côté de chaque photo (auteur lié à la page source, licence). Toute nouvelle photo : licence vérifiée, auteur et source consignés, image redimensionnée et compressée.
- Unsplash écarté : téléchargement automatisé bloqué par une protection anti-robots, que nous ne contournons pas.

## 13. Refonte d'après les maquettes et apparence par école (2026-12-22, DEC-083)
> Remplace les §1 à §4 et §12 là où ils diffèrent (couleurs, polices, rayons, rail encre). Le reste (accessibilité, RTL, gouvernance) s'applique toujours.

- **Couleurs (clair / sombre)** : fond `#F1F4F5` / `#0D1316`, carte `#FFFFFF` / `#162025`, texte `#12191D` / `#EDF3F4`, texte secondaire `#526068` / `#A5B3B9`, filets `#DAE1E4` / `#2A373D`, soleil `#FFBE45` (mise en avant). Focus : `#B85C00` en clair (4,6:1), soleil en sombre ; contour 3 px, décalage 3 px.
- **Couleur de l'école** : une parmi six (pétrole `#0B4F5E`, indigo `#3A2F7D`, bordeaux `#7A2638`, sapin `#1F5A3A`, outremer `#1B4A9C`, ardoise `#2B3640`). En clair `--primary` = la couleur ; en sombre, teinte à 45 % vers le blanc. `--soft` = mélange léger de la couleur pour les fonds teintés.
- **Variables par école** (`lib/school-theme.ts`, posées sur `<html>`) : `--school-accent`, `--primary-light`, `--primary-dark`, `--school-photo` (`url(...)`), `--school-name`. Réglage : Tableau de bord de l'école → « Apparence de l'école », ou Établissement.
- **Typographie** : Bricolage Grotesque (titres, `font-display`) et Figtree (texte), SIL OFL, auto-hébergées dans `public/fonts` (licence jointe) ; JetBrains Mono pour les codes. Titre d'accueil `clamp(2.75rem, 7vw, 6.5rem)`, `text-wrap: balance` sur h1 à h3.
- **Rayons** 8 / 16 / 28 px ; boutons en pastille (`rounded-full`), petite élévation au survol (seulement sans `prefers-reduced-motion`).
- **Structure des accueils** (`features/dashboard/hero.tsx`) : bandeau photo pleine largeur sous l'en-tête transparent, voile dégradé de la couleur de l'école (voile plein à 82 % sur mobile, sens inversé en RTL), chiffres réels, puis panneaux (`Panel`) qui chevauchent le bas du bandeau. Crédits photo toujours visibles.
- **En-tête** : bande à la couleur de l'école sur les pages internes, logo blanc, nom de l'école (grand écran), navigation en pastilles ; mobile élève : barre d'onglets inférieure ; mobile personnel : rangée défilante.
- **Mouvement** : `rise` (entrée des panneaux), `drift` (lent mouvement de la photo), `grow` (barres) ; tous désactivés sous `prefers-reduced-motion`.
- **Suivi** (`features/dashboard/follow-panels.tsx`) : alertes, notions difficiles (barres du taux d'échec), classes (barre des actifs sur 7 jours) ; tableaux dans une zone défilable au clavier.

