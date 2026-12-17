# Moteur de répétition espacée (SRS) — Lingua AI

> CDC §16 (courbe de l'oubli), §17 (SRS type SM-2), §18 (éléments mémorisables), §22 (séparation par langue), §33 (notifications), §34 (hors-ligne).
> Décisions : DEC-023 (SM-2 adapté), DEC-024 (notions sans doublon), DEC-028 (pont), DEC-039 (événements append-only).
> Tables : `notions`, `learner_notions`, `notion_sources`, `review_events`, `learner_error_stats`, `platform_settings` (`docs/DATABASE_SCHEMA.md`).

## 1. Principes

1. **Déterministe** : même historique d'événements + mêmes paramètres ⇒ même état. Aucune lecture d'horloge système dans le module : l'instant courant est **injecté** (`Clock`).
2. **Pur** : module `apps/api/app/domain/srs/` sans I/O, sans ORM, sans appel IA. Entrées = dataclasses, sorties = dataclasses.
3. **Indépendant du fournisseur IA** : l'IA peut *produire des signaux* (ex. « notion cible utilisée correctement »), mais c'est le backend qui les convertit en notes 0–5 selon les règles ci-dessous.
4. **Projection d'événements** : `learner_notions` est une projection recalculable de `review_events` (append-only). Le rejeu complet d'une notion est toujours possible (hors-ligne, multi-appareils).
5. **Séparé par langue** (§22) : chaque `learner_notion` porte `language_code` ; files, statistiques et courbes sont calculées par langue.

## 2. Rappel : SM-2 (SuperMemo 2, 1987)

Pour une note de qualité `q ∈ [0..5]` :
- `EF' = EF + (0.1 − (5 − q) × (0.08 + (5 − q) × 0.02))`, borné à `EF ≥ 1.3` ; EF initial = 2.5.
- Si `q < 3` : `n = 0`, `I = 1` jour (on recommence).
- Sinon : `n = n + 1` ; `I(1) = 1`, `I(2) = 6`, `I(n) = I(n−1) × EF'`.

Variation d'EF selon q (SM-2 pur) : q=5 → +0.10 ; q=4 → 0 ; q=3 → −0.14 ; q=2 → −0.32 ; q=1 → −0.54 ; q=0 → −0.80.

## 3. Adaptations Lingua AI (écarts documentés vs SM-2)

| # | Adaptation | Motif (CDC) |
|---|---|---|
| A1 | Note `q` **dérivée** des signaux (succès, échec, hésitation, indice, temps de réponse, auto-évaluation), jamais saisie librement | §17 réussite / échec / hésitation |
| A2 | EF initial dépend de la **difficulté de base** de la notion | §17 difficulté estimée |
| A3 | **Pénalité de fréquence d'erreurs** récente sur la croissance de l'intervalle | §17 fréquence des erreurs |
| A4 | Prise en compte du **délai réel** depuis la dernière révision (révision en retard ou anticipée) | §17 délai depuis la dernière révision |
| A5 | Facteur d'hésitation/facilité sur l'intervalle (q=3 → ×0.8, q=5 → ×1.15) et 2e intervalle réduit (3 j) si q=3 | §16 intervalle plus court si fragile |
| A6 | **Étapes de réapprentissage intra-session** sans double pénalité | cohérence pédagogique |
| A7 | **Plafond** d'intervalle (`srs.max_interval_days`, 365 par défaut) et plancher 1 jour | maîtrise du calendrier |
| A8 | **Fuzz déterministe** ±5 % (seedé) pour étaler les révisions | éviter les pics |
| A9 | **Statuts pédagogiques** (`new`, `learning`, `review`, `mastered`, `fragile`, `suspended`) | §31 notions maîtrisées / à revoir |
| A10 | Signaux issus des **conversations** (P2) et des **exercices** (P1) en plus des flashcards | §5, §18 |

Objectif §17 « ne pas appliquer le même calendrier à tous » : atteint via EF individuel par élève × notion (A1–A5).

## 4. Paramètres (`platform_settings`, valeurs par défaut)

| Clé | Défaut | Rôle |
|---|---|---|
| `srs.initial_ef` | 2.5 | EF de référence (difficulté 3) |
| `srs.min_ef` / `srs.max_ef` | 1.3 / 2.8 | bornes d'EF |
| `srs.max_interval_days` | 365 | A7 |
| `srs.hesitation_factor` | 0.8 | A5 (q=3) |
| `srs.easy_bonus` | 1.15 | A5 (q=5) |
| `srs.error_window_days` | 30 | A3 |
| `srs.error_penalty_per_error` | 0.15 | A3 |
| `srs.error_penalty_cap` | 4 | A3 |
| `srs.relearn_window_minutes` | 10 | A6 |
| `srs.fuzz_ratio` | 0.05 | A8 (intervalles ≥ 7 j) |
| `srs.mastered_min_interval_days` | 21 | A9 |
| `srs.fragile_lapses` | 2 (en 60 j) | A9 |
| `srs.daily_new_limit` | 10 / langue | file |
| `srs.daily_review_limit` | 100 / langue | file |
| `srs.timing.<exercise_type>` | voir §5.2 | seuils de temps |

Les paramètres utilisés pour un calcul sont **figés dans l'appel** (objet `SrsParams`) afin que le rejeu reste déterministe ; une modification de paramètres s'applique aux révisions futures (le rejeu complet d'une notion utilise les paramètres courants — acceptable et documenté).

## 5. Dérivation de la note `q` (A1)

### 5.1 Flashcards (auto-évaluation)
| Bouton | `self_rating` | q | `outcome` |
|---|---|---|---|
| « Je ne savais pas » | `again` | 1 | failure |
| « Difficile » | `hard` | 3 | hesitation |
| « Bien » | `good` | 4 | success |
| « Facile » | `easy` | 5 | success |

Si un indice a été affiché (`hint_used`), `q = min(q, 3)`.

### 5.2 Exercices à correction déterministe (P1, entraînement, hors-ligne)
Seuils par type (`t_fast`, `t_slow`, en secondes) : `mcq` 6/15, `listening_mcq` 10/25, `fill_blank` 10/25, `short_answer` 12/30, `matching` 20/45, `ordering` 15/40.

```
si incorrect :
    q = 2 si score_partiel ≥ 0.5 sinon 1            → outcome = failure
sinon (correct) :
    si hint_used ou response_time > t_slow : q = 3  → outcome = hesitation
    sinon si response_time ≤ t_fast       : q = 5  → outcome = success
    sinon                                 : q = 4  → outcome = success
```
`response_time_ms` est borné à [0, 600 000] ; une valeur absente ⇒ traité comme « normal » (q = 4 si correct).

### 5.3 Réponses libres corrigées par l'IA (`free_text`)
Le backend calcule `q` à partir de la classification validée (voir `docs/AI_ARCHITECTURE.md`), **par notion concernée** :
- notion présente dans une erreur `grammar` / `lexical` / `syntax` → q = 1 (failure) ;
- notion seulement en `less_natural` → q = 3 (hesitation) ;
- notion évaluée sans erreur → q = 4 (success).

### 5.4 Conversations (P2, pont DEC-028)
Pour chaque notion cible rapportée par l'IA (`target_notion_usage`) et chaque notion rattachée à un `message_feedback` :
- utilisée correctement, spontanément → q = 4 ;
- utilisée avec erreur → q = 2 ;
- erreur détectée sur la notion (feedback `grammar/lexical/syntax`) → q = 1 ;
- `less_natural` → q = 3 ;
- non utilisée → **aucun événement** (l'absence n'est pas un échec).
Au plus **un événement par notion et par conversation** (le pire q observé) pour éviter de sur-pondérer une conversation.

## 6. Algorithme

### 6.1 État
```
LearnerNotionState:
  easiness: float          # EF
  interval_days: float
  repetitions: int         # n (succès consécutifs)
  lapses: int              # échecs cumulés
  error_count: int         # erreurs cumulées (toutes sources)
  recent_errors: list[datetime]   # dérivé des événements (fenêtre error_window_days)
  status: Status
  due_at: datetime | None
  last_reviewed_at: datetime | None
  last_event_outcome: Outcome | None
  consecutive_successes: int
```

### 6.2 État initial (A2)
```
EF0 = clamp(initial_ef − 0.15 × (base_difficulty − 3), min_ef, max_ef)
# difficulté 1 → 2.8 ; 3 → 2.5 ; 5 → 2.2
status = new ; repetitions = 0 ; interval = 0 ; due_at = first_seen_at (disponible immédiatement, soumis au quota de nouvelles notions)
```

### 6.3 Application d'un événement
```python
def apply(state, event, params) -> state:
    q = event.grade                          # déjà dérivé (§5)
    t = event.reviewed_at                     # horloge client bornée (§8)
    elapsed = days_between(state.last_reviewed_at, t) if state.last_reviewed_at else None

    # A6 — étape de réapprentissage intra-session
    if (state.last_event_outcome == "failure" and elapsed is not None
            and elapsed * 1440 < params.relearn_window_minutes):
        state.last_reviewed_at = t
        state.last_event_outcome = outcome(q)
        if q < 3: state.error_count += 1; state.recent_errors.append(t)
        return recompute_status(state, t, params)   # EF, n, intervalle inchangés

    # Mise à jour EF (SM-2)
    state.easiness = clamp(state.easiness + (0.1 - (5-q)*(0.08 + (5-q)*0.02)),
                           params.min_ef, params.max_ef)

    if q < 3:                                  # échec (lapse)
        state.repetitions = 0
        state.lapses += 1
        state.error_count += 1
        state.recent_errors.append(t)
        state.consecutive_successes = 0
        interval = 1.0
    else:                                      # succès ou hésitation
        state.repetitions += 1
        state.consecutive_successes += 1
        if state.repetitions == 1:
            interval = 1.0
        elif state.repetitions == 2:
            interval = 6.0 if q >= 4 else 3.0   # A5
        else:
            base = effective_base(state.interval_days, elapsed)   # A4
            h = {3: params.hesitation_factor, 4: 1.0, 5: params.easy_bonus}[q]
            interval = base * state.easiness * h
            interval = max(interval, state.interval_days)          # jamais de régression sur un succès
        # A3 — pénalité de fréquence d'erreurs récente
        k = min(count_within(state.recent_errors, t, params.error_window_days),
                params.error_penalty_cap)
        interval = interval / (1 + params.error_penalty_per_error * k)

    interval = clamp(interval, 1.0, params.max_interval_days)       # A7
    interval = deterministic_fuzz(interval, seed=(learner_notion_id, state.repetitions, state.lapses),
                                  ratio=params.fuzz_ratio)          # A8 (si interval ≥ 7)
    state.interval_days = interval
    state.due_at = t + timedelta(days=interval)
    state.last_reviewed_at = t
    state.last_event_outcome = outcome(q)
    return recompute_status(state, t, params)

def effective_base(scheduled, elapsed):        # A4
    if elapsed is None: return scheduled
    if elapsed > scheduled:                    # révision en retard réussie : crédit partiel
        return scheduled + 0.5 * (elapsed - scheduled)
    return max(elapsed, 1.0)                   # révision anticipée : base = délai réel
```

`deterministic_fuzz` : `r = (sha256(f"{id}:{n}:{lapses}") mod 10_001) / 10_000` ∈ [0,1] ; `interval × (1 + ratio × (2r − 1))`, arrondi à 0.01 jour. Aucun aléa non seedé.

### 6.4 Statuts (A9)
```
recompute_status(state, now):
  si status == suspended                                  → suspended (manuel uniquement)
  si lapses dans les 60 derniers jours ≥ fragile_lapses
     ou erreurs récentes (30 j) ≥ 3                        → fragile
       (sortie de fragile : 2 succès consécutifs)
  sinon si repetitions == 0 et last_reviewed_at is None    → new
  sinon si repetitions < 2                                 → learning
  sinon si interval_days ≥ mastered_min_interval_days
       et last_event_outcome == success                    → mastered
  sinon                                                    → review
```
```mermaid
stateDiagram-v2
  [*] --> new
  new --> learning: 1re révision
  learning --> review: 2 succès
  review --> mastered: intervalle ≥ 21 j et dernier succès
  mastered --> review: hésitation
  review --> learning: échec
  mastered --> learning: échec
  learning --> fragile: échecs répétés
  review --> fragile: échecs répétés
  fragile --> review: 2 succès consécutifs
```
Usage UI (§31) : « notions maîtrisées » = `mastered` ; « notions à revoir » = `fragile` + dues aujourd'hui ; « notions oubliées » (§32) = événements `failure` sur une notion précédemment `review`/`mastered`.

## 7. Exemples chiffrés (params par défaut, sans fuzz pour la lisibilité)

**Ex. 1 — notion facile (difficulté 2, EF0 = 2.65), flashcards « Bien » à l'heure.**
| Révision | q | EF | n | Intervalle |
|---|---|---|---|---|
| J0 | 4 | 2.65 | 1 | 1 j |
| J1 | 4 | 2.65 | 2 | 6 j |
| J7 | 4 | 2.65 | 3 | 6 × 2.65 = 15.9 j |
| J23 | 5 | 2.75 | 4 | 15.9 × 2.75 × 1.15 = 50.3 j → `mastered` |

**Ex. 2 — « Past Simple » (difficulté 3, EF0 = 2.5) avec erreur en conversation.**
| Événement | q | EF | n | Lapses | Intervalle |
|---|---|---|---|---|---|
| Exercice P1 correct, rapide | 5 | 2.60 | 1 | 0 | 1 j |
| Exercice correct, lent | 3 | 2.46 | 2 | 0 | 3 j |
| Conversation : « I go to the beach yesterday » → erreur | 1 | 1.92 | 0 | 1 | 1 j |
| Flashcard 5 min plus tard « Bien » (A6, réapprentissage) | 4 | 1.92 | 0 | 1 | 1 j (inchangé) |
| J+1 flashcard « Bien » | 4 | 1.92 | 1 | 1 | 1 / (1 + 0.15×1) = 1 j (plancher) |
| J+2 exercice correct | 4 | 1.92 | 2 | 1 | 6 / 1.15 = 5.2 j |

**Ex. 3 — révision en retard.** Intervalle prévu 10 j, révisée à 20 j, q=4, EF 2.5 : base = 10 + 0.5 × 10 = 15 → 15 × 2.5 = 37.5 j.

## 8. Rejeu des événements (hors-ligne, multi-appareils — DEC-039)

- Événements triés par `(reviewed_at, id)` ; `id` = UUID v7 client (départage stable).
- `reviewed_at` borné côté serveur à `[received_at − 30 j, received_at + 5 min]` (voir `docs/OFFLINE_SYNC.md`) ; hors bornes → ramené à la borne, événement marqué `clock_adjusted`.
- Ajout d'un événement **plus ancien** que le dernier appliqué ⇒ **rejeu complet** de la notion depuis l'état initial (coût faible : quelques dizaines d'événements par notion). Sinon application incrémentale.
- Idempotence : `review_events.id` unique ; un doublon est ignoré.
- `learner_notions.state_version` incrémenté à chaque projection ; sert de curseur de synchronisation.
- Propriété testée : `fold(shuffle(events) trié) == fold(events triés)` et `apply incrémental == rejeu complet`.

## 9. Courbe de mémorisation (§16, §36 « courbe de l'oubli »)

Modèle de rétention exponentielle : `R(t) = exp(−t / S)` où `t` = jours depuis la dernière révision et `S` = stabilité.
On calibre `S` pour que la rétention prévue soit de 90 % à l'échéance : `S = I / ln(1/0.9) ≈ 9.49 × I`.
- **Par notion** : courbe en dents de scie (chute exponentielle, remontée à chaque révision réussie) affichée dans le détail d'une notion.
- **Par langue** : rétention moyenne prévue `R̄(d) = moyenne des R_i(d)` sur les notions `learning/review/mastered/fragile`, projetée sur 30 jours « si tu ne révises pas » vs « si tu suis ton planning ».
- Calcul dans `domain/srs/retention.py` (pur), exposé par l'API de progression. C'est une **estimation pédagogique**, présentée comme telle dans l'UI.

## 10. Notions : déduplication et provenance (DEC-024, §18)

- Clé normalisée `normalized_key` :
  - `vocabulary`, `expression`, `natural_phrasing`, `sentence_structure` : `NFKC → casefold → espaces réduits → ponctuation de bord supprimée` (ex. « Take a photo! » → `take a photo`).
  - `grammar_rule`, `concept`, `error_pattern` : **slug d'une taxonomie contrôlée par langue** (ex. `en.past_simple`, `en.third_person_s`, `de.perfekt_sein`, `de.verb_final_subordinate`) seedée en portée `global`. L'IA doit choisir parmi les slugs fournis ; un slug inconnu crée une notion de portée personnelle `scope=…` à normaliser plus tard.
- Résolution : recherche dans l'ordre `global` → `school` (écoles de l'élève) → personnelle ; création seulement si absente.
- Un élève × une notion = **un seul** `learner_notion` ; chaque rencontre ajoute une ligne `notion_sources` (leçon, exercice, flashcard, conversation, correction, entraînement IA, parcours `school`/`communication`).
- Départ d'une école (DEC-008) : les `learner_notions` restent à l'élève ; les sources gardent leur `school_id` historique.

## 11. Construction de la file quotidienne (par langue)

```
reviews = learner_notions dues avant la fin de la journée locale de l'élève (timezone),
          status ∉ {suspended, new}
          ordonnées par : fragile d'abord, puis ratio de retard (now − due_at) / interval_days décroissant
          limitées à daily_review_limit
new     = learner_notions status = new, ordonnées par (source P1 récente d'abord, first_seen_at)
          limitées à daily_new_limit − nouvelles déjà vues aujourd'hui
session = entrelacement : 1 nouvelle pour 4 révisions ; les échecs sont reproposés en fin de session (A6)
```
Le nombre de notions dues alimente les notifications (§33 « 10 notions t'attendent aujourd'hui ») et le paquet hors-ligne (révisions dues sur 7 jours).

## 12. Tests (Pytest + Hypothesis)

Unitaires :
1. SM-2 de référence : avec adaptations désactivées (params neutres), les intervalles reproduisent SM-2 (1, 6, 6×EF…).
2. Table de dérivation de q (§5) — chaque cas de la table.
3. EF borné à [1.3, 2.8] quelle que soit la suite de notes.
4. Échec ⇒ `repetitions = 0`, `interval = 1`, `lapses + 1`.
5. Réapprentissage < 10 min après un échec ne modifie ni EF ni intervalle.
6. Pénalité d'erreurs : intervalle décroissant en fonction du nombre d'erreurs récentes, plafonné.
7. Révision en retard / anticipée (A4) — exemples §7.
8. Plafond 365 j et plancher 1 j.
9. Fuzz : déterministe (même seed ⇒ même valeur), borné à ±5 %, inactif < 7 j.
10. Transitions de statut (diagramme §6.4), dont sortie de `fragile`.
11. Conversation : au plus un événement par notion et par conversation ; notion non utilisée ⇒ aucun événement.

Propriétés (Hypothesis) :
- Déterminisme : `replay(events) == replay(events)`.
- Ordre : rejeu insensible à l'ordre d'arrivée (tri canonique).
- Incrémental ≡ rejeu complet.
- Monotonie : à état égal, une note plus élevée ne produit jamais un intervalle plus court.
- `due_at > last_reviewed_at` toujours ; `interval ∈ [1, max]`.
- Isolation par langue : des événements sur la langue A ne modifient aucune notion de la langue B.

Intégration : idempotence de l'insertion d'événements dupliqués ; file quotidienne respectant les limites et le fuseau horaire ; courbe de rétention par langue.
