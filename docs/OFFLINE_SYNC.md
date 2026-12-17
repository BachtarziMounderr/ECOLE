# Hors-ligne, synchronisation et notifications — Lingua AI

> CDC §33 (notifications push locales), §34 (mode hors ligne), §36 (« mode hors ligne pour les révisions », « synchronisation », « notifications »), §22 (séparation par langue).
> Décisions : DEC-039 (PWA, événements append-only, Web Push), DEC-031 (Vite PWA, Workbox, Dexie), DEC-023/024 (SRS), DEC-008 (départ d'école), DEC-033 (auth), DEC-040/042 (mineurs, conservation).
> Algorithme de révision : `docs/SRS_ALGORITHM.md`. Tables : `review_events`, `exercise_attempts`, `learner_notions`, `push_subscriptions`, `notification_preferences`, `notifications`.

## 1. Périmètre hors-ligne

| Fonction | Hors-ligne | Remarque |
|---|---|---|
| Flashcards / révisions programmées (§34) | ✅ | file du jour + révisions dues dans les 7 jours |
| Vocabulaire (§34) | ✅ | listes `vocabulary_list` des leçons en cours + notions de l'élève |
| Exercices d'entraînement et de renforcement (§34 « certains exercices ») | ✅ | **uniquement** les types à correction déterministe : `mcq`, `fill_blank`, `matching`, `ordering`, `short_answer`, `listening_mcq` (audio pré-téléchargé) |
| Lecture du contenu texte des leçons téléchargées | ✅ | blocs `text`, `example`, `vocabulary_list` (pas les PDF, trop lourds) |
| Évaluations de leçon (seuil 70 %) | ❌ | **en ligne uniquement** : les clés de réponse d'évaluation ne quittent jamais le serveur (intégrité de la validation et du suivi professeur) |
| `free_text`, conversations P2, TTS à la demande, génération IA | ❌ | « Les fonctions nécessitant l'IA nécessitent une connexion » (§34) |
| Test de niveau, gestion (prof/admin/super-admin) | ❌ | en ligne uniquement |
| Consultation progression / historique | 🟡 | dernier instantané en cache (lecture seule, horodaté « au … ») |

Dans l'UI, toute fonction indisponible hors-ligne est **désactivée avec une mention explicite** (« Nécessite une connexion »), jamais un bouton mort. Un indicateur global affiche l'état : *En ligne* / *Hors ligne* / *N résultats en attente de synchronisation*.

## 2. Architecture côté client

```mermaid
flowchart LR
  UI[Composants React] --> Q[TanStack Query]
  Q -->|en ligne| API[/api/v1/*]
  UI --> OS[offline store\nlib/offline]
  OS --> DX[(IndexedDB\nDexie)]
  OS --> OB[Outbox\névénements]
  OB -->|reconnexion / intervalle / Background Sync| SYNC[/api/v1/sync]
  SW[Service Worker\nWorkbox] --> CS[(Cache Storage\napp shell · assets · audio)]
  SW --> PUSH[Événements push\nnotifications]
```

Principe : le **serveur reste l'autorité** (SRS, notes, statuts). Le client ne recalcule pas les intervalles SM-2 hors-ligne (pas de duplication de la logique métier en TypeScript) : il présente les cartes dues du paquet, enregistre des **événements**, et reçoit le nouvel état à la synchronisation.

## 3. Service Worker (Workbox via `vite-plugin-pwa`, stratégie `injectManifest`)

| Ressource | Stratégie | Détail |
|---|---|---|
| App shell (HTML, JS, CSS, polices, icônes) | **Precache** (révisionné au build) | mise à jour : bannière « Nouvelle version disponible — Recharger » (`registerType: 'prompt'`) |
| Navigation SPA | `NavigationRoute` → `index.html` précaché | fonctionne hors-ligne |
| Images statiques du design | `CacheFirst`, expiration 30 j | |
| Audio TTS des paquets (`listening_mcq`, blocs audio) | `CacheFirst` dans le cache `lingua-audio-<userId>`, max 300 entrées / 50 Mo, expiration 14 j | URL signées → la clé de cache est normalisée sans la signature |
| **API `/api/*`** | **NetworkOnly** (aucune mise en cache par le SW) | évite toute fuite de données entre comptes et toute réponse périmée ; les données hors-ligne passent exclusivement par Dexie, sous contrôle applicatif |
| Background Sync | file Workbox `sync-outbox` (si supporté — Chromium) | déclenche le vidage de l'outbox ; repli : vidage à l'événement `online`, au focus et toutes les 5 min |

Le manifeste PWA (nom, icônes, `display: standalone`, `start_url: /app`, couleurs du thème) rend l'application installable (requis pour les notifications iOS, §9).
`navigator.storage.persist()` est demandé lors du premier téléchargement d'un paquet (réduit le risque d'éviction par le navigateur).

## 4. Schéma IndexedDB (Dexie)

Base `lingua-<userId>` (une base par utilisateur → isolation et effacement simples).

```ts
db.version(1).stores({
  meta:          'key',                                   // deviceId, userId, lastSyncAt, syncCursor, serverClockOffsetMs, schemaVersion
  profile:       'userId',                                // instantané /me non sensible (prénom, langues, niveau, préférences)
  packages:      'language, generatedAt, expiresAt',      // un paquet actif par langue
  notions:       'id, language, dueAt, status, [language+dueAt]',   // learner_notions (état serveur) + contenu (front, back, examples, kind)
  lessons:       'id, language, courseId',                // blocs texte des leçons téléchargées
  exercises:     'id, lessonId, language, type',          // prompt + answer_key (entraînement uniquement)
  sessionQueue:  '[language+notionId], language, presentedAt, doneAt',  // file du jour locale (cartes déjà vues hors-ligne)
  outbox:        'id, type, createdAt, status',           // événements à envoyer (status: pending | sending | rejected)
  snapshots:     'key'                                    // progression/historique en lecture seule
});
```

Événements d'outbox :
```ts
type OutboxEvent =
  | { id: UUIDv7; type: 'review_event'; createdAt: string; status: 'pending'|'sending'|'rejected';
      payload: { learnerNotionId: string; selfRating?: 'again'|'hard'|'good'|'easy';
                 outcome?: 'success'|'failure'|'hesitation'; responseTimeMs?: number; hintUsed: boolean;
                 source: 'flashcard'|'offline'; reviewedAtDevice: string; clockOffsetMs: number } }
  | { id: UUIDv7; type: 'exercise_attempt'; createdAt: string; status: …;
      payload: { exerciseId: string; answer: unknown; responseTimeMs?: number; hintUsed: boolean;
                 context: 'offline_practice'; answeredAtDevice: string; clockOffsetMs: number } };
```
- `id` = UUID v7 généré au moment de l'action → **clé d'idempotence** (devient `review_events.id` / `exercise_attempts.client_event_id`).
- `deviceId` : UUID aléatoire généré à l'installation, stocké dans `meta` (aucune empreinte matérielle).
- Le client n'envoie **jamais** de note `q`, d'intervalle ni de verdict : seulement les faits observés (réponse, auto-évaluation, temps, indice). Le serveur dérive tout (SRS_ALGORITHM §5) et **recorrige** les réponses d'exercice à partir de l'`answer_key` en base (la correction locale ne sert qu'à l'affichage immédiat).

## 5. Paquets de téléchargement

`GET /api/v1/memory/en/offline-package`

| Contenu | Règle |
|---|---|
| Notions | `learner_notions` dues d'ici 7 jours (statuts `learning/review/mastered/fragile`) + nouvelles notions dans la limite du quota journalier × 7, avec contenu (front, back, exemples, kind), `due_at`, `status`, `state_version` |
| Vocabulaire | listes `vocabulary_list` des leçons `in_progress` / `available` et des 3 dernières leçons validées |
| Leçons | blocs texte des leçons ci-dessus |
| Exercices | exercices `usage ∈ {practice, reinforcement}`, `review_status = published`, types déterministes (§1), de ces leçons — max 150 — **avec `answer_key`** |
| Audio | URLs signées (24 h) des audios `listening_mcq` / blocs `audio_tts` → préchargées dans le cache audio |
| Métadonnées | `generated_at`, `server_time`, `expires_at` (= +7 j), `package_version`, `language` |

Plafonds : JSON ≤ 5 Mo (compressé gzip), audio ≤ 30 Mo par langue. Paquets **par langue** (§22) ; l'élève choisit les langues à rendre disponibles hors-ligne dans *Paramètres → Hors ligne* (activé par défaut pour la langue la plus active). Rafraîchissement automatique : à l'ouverture de l'application en ligne si le paquet a plus de 24 h, et après chaque synchronisation modifiant > 20 notions. Paquet expiré : les révisions restent possibles (lecture), avec invitation à se reconnecter.

**Clés de réponse** : présentes en clair dans IndexedDB **uniquement pour les exercices d'entraînement**. Un élève techniquement averti peut les lire : c'est accepté, car ces exercices n'entrent ni dans la validation de leçon (70 %), ni dans le suivi professeur, et le serveur recorrige. Aucun « chiffrement » côté client n'est présenté comme une protection (une clé présente sur l'appareil ne protège rien) — cela remplace la mention « paquet hors-ligne chiffré » de `docs/DATABASE_SCHEMA.md` (§4, `exercises.answer_key`).

Contrôle d'accès : le paquet ne contient que des contenus auxquels l'élève a accès au moment de la génération (inscriptions actives, DEC-008) ; les autorisations sont revérifiées à la synchronisation (§6.4).

## 6. Protocole de synchronisation

### 6.1 Envoi des événements — `POST /api/v1/sync`
```json
{
  "device_id": "0193…",
  "client_time": "2026-12-17T18:02:11.120Z",
  "sync_cursor": 18234,
  "events": [ { "id": "0193…", "type": "review_event", "payload": { … } } ]
}
```
Contraintes : ≤ 500 événements par requête (le client découpe) ; corps ≤ 1 Mo ; authentification et CSRF normaux ; limitation de débit dédiée.

Traitement serveur (une transaction par lot de notions) :
1. **Validation** du schéma de chaque événement (Pydantic) ; type inconnu → rejet de l'événement.
2. **Horodatage** : `t = reviewedAtDevice + clockOffsetMs` ; borné à `[received_at − 30 jours, received_at + 5 min]` ; hors bornes → ramené à la borne et marqué `clock_adjusted` (SRS_ALGORITHM §8). Événement antérieur à la création du `learner_notion` → ramené à `first_seen_at`.
3. **Autorisation** : la `learner_notion` appartient à l'utilisateur ; l'exercice est accessible (inscription active ou contenu personnel) — sinon rejet `access_revoked` (l'événement de révision d'une notion déjà acquise reste accepté : les notions appartiennent à l'élève, DEC-008).
4. **Idempotence** : `INSERT … ON CONFLICT (id) DO NOTHING` (`review_events.id`, `exercise_attempts.client_event_id`) → doublon = `duplicate`, sans effet.
5. **Recorrection** des tentatives d'exercice à partir de `answer_key` ; dérivation de `q` ; création des `review_events` associés aux notions de l'exercice (`exercise_notions`).
6. **Projection SRS** : pour chaque notion touchée, application incrémentale, ou **rejeu complet** si un événement est antérieur au dernier appliqué ; `state_version` incrémenté.
7. Mise à jour des projections dépendantes (`learner_error_stats`, progression) et de l'activité (`learner_languages.last_activity_at`).

Réponse :
```json
{
  "server_time": "2026-12-17T18:02:11.480Z",
  "results": [
    { "id": "0193…", "status": "accepted" },
    { "id": "0193…", "status": "duplicate" },
    { "id": "0193…", "status": "rejected", "reason": "access_revoked" }
  ],
  "changes": { "notions": [ { "id": "…", "status": "review", "due_at": "…", "state_version": 18240 } ] },
  "next_cursor": 18240,
  "has_more": false
}
```
Côté client : `accepted`/`duplicate` → suppression de l'outbox ; `rejected` → conservé en `rejected` (visible dans *Paramètres → Hors ligne → Éléments non synchronisés*, purgé après 30 jours) ; erreur réseau/5xx → retry avec backoff exponentiel (max 15 min) ; 401 → tentative de refresh (§7).

### 6.2 Récupération des changements — `GET /api/v1/sync/changes?since=<cursor>&language=<code>`
Renvoie les `learner_notions` dont `state_version > cursor` (modifiées par un autre appareil, une conversation, une leçon en ligne), paginé (500), + `next_cursor`. Appelé après chaque `POST /sync` réussi et à l'ouverture de l'application. Le curseur est global à l'utilisateur (séquence `state_version` monotone par utilisateur).

### 6.3 Horloge
`serverClockOffsetMs` est estimé à chaque réponse (`server_time` − heure locale au milieu de l'aller-retour), lissé, stocké dans `meta`, et joint à chaque événement. Le serveur ne fait jamais confiance aveuglément à l'horloge du client (bornes §6.1).

### 6.4 Conflits et multi-appareils
- **Aucun conflit d'écriture possible** : les clients n'écrivent jamais l'état, ils ajoutent des événements immuables ; l'état est une fonction pure de l'ensemble des événements triés `(reviewed_at, id)` (DEC-039).
- Deux appareils révisant la même carte : les deux événements sont conservés et rejoués dans l'ordre ; le second est traité comme une révision anticipée (effet faible, SRS_ALGORITHM A4) ou comme une étape de réapprentissage (< 10 min après un échec).
- Événements arrivant en retard (appareil resté hors-ligne plusieurs jours) : rejeu complet de la notion → résultat identique à une arrivée dans l'ordre.
- Une carte révisée hors-ligne disparaît de la file locale du jour (`sessionQueue.doneAt`) ; sa prochaine échéance n'est connue qu'après synchronisation (affichage « en attente de synchronisation »).

```mermaid
sequenceDiagram
  participant A as Appareil A (hors-ligne)
  participant B as Appareil B (en ligne)
  participant S as Serveur
  A->>A: révision carte X (évt e1, t=10:00) → outbox
  B->>S: révision carte X (évt e2, t=11:00)
  S-->>B: état X v2 (rejeu e2)
  A->>S: POST /sync [e1] (reconnexion 14:00)
  S->>S: e1 antérieur au dernier appliqué → rejeu complet [e1, e2]
  S-->>A: accepted + état X v3
  B->>S: GET /sync/changes?since=v2
  S-->>B: état X v3
```

## 7. Authentification hors-ligne

- Les jetons sont en cookies httpOnly (DEC-033) : le client ne les lit pas. Hors-ligne, aucun appel n'est fait ; l'application s'ouvre grâce au shell précaché et à l'instantané `profile` de Dexie (marqueur « session locale »).
- À la reconnexion : appel `/sync` → si 401, `POST /api/v1/auth/refresh` (refresh token rotatif, durée de vie 30 j glissants) → nouvel essai. Si le refresh a expiré : écran de connexion ; **l'outbox est conservée** dans la base `lingua-<userId>` et vidée dès que **le même utilisateur** se reconnecte. Un autre utilisateur ne voit jamais ni n'envoie les données d'un autre (bases séparées).
- Compte suspendu / supprimé / mot de passe changé (révocation des refresh tokens) : la synchronisation échoue → déconnexion et effacement local.
- Hors-ligne > 30 jours : les événements au-delà de la borne sont ramenés à `received_at − 30 j` (§6.1) ; l'application invite à se reconnecter dès J+7 (expiration du paquet).

## 8. Déconnexion et effacement local

À la déconnexion volontaire :
1. S'il reste des événements `pending` : dialogue « N résultats ne sont pas encore synchronisés » → *Synchroniser maintenant* (si en ligne) / *Se déconnecter quand même (les résultats seront perdus)* / *Annuler*.
2. Suppression de la base Dexie `lingua-<userId>`, du cache audio `lingua-audio-<userId>`, du profil local.
3. Désinscription push de l'appareil (`DELETE /api/v1/notifications/push-subscriptions/{id}`) puis `subscription.unsubscribe()`.
4. Appel `POST /api/v1/auth/logout` (révocation de la famille de refresh tokens).
Option **« Appareil partagé »** (proposée à la connexion, recommandée sur les postes d'école) : désactive les paquets hors-ligne et l'abonnement push pour la session. Données de mineurs (DEC-040) : aucune donnée d'identité au-delà du prénom n'est stockée localement.

## 9. Notifications (§33)

### 9.1 Interprétation (DEC-039)
§33 demande des « notifications push locales ». Dans une PWA, une notification **planifiée localement** n'est pas possible de façon fiable lorsque l'application est fermée (pas d'API standard de déclenchement planifié). Le MVP utilise donc des **notifications système de l'appareil envoyées par le serveur via Web Push (VAPID)**, qui s'affichent application fermée, + un **centre de notifications in-app**. Une enveloppe **Capacitor** (plugin de notifications locales natives, planifiées à partir des `due_at` du paquet) est l'évolution prévue si une vraie planification locale devient nécessaire.

### 9.2 Abonnement
- Proposé après une première session de révision (jamais au premier écran), via un geste utilisateur (exigence iOS/Safari) ; refus respecté (pas de relance avant 30 jours).
- `PushManager.subscribe({ userVisibleOnly: true, applicationServerKey: VAPID_PUBLIC_KEY })` → `POST /api/v1/notifications/push-subscriptions` (`endpoint`, `p256dh`, `auth`) → `push_subscriptions`.
- Clés VAPID : générées une fois, privée en variable d'environnement serveur (`VAPID_PRIVATE_KEY`), publique exposée au frontend ; contact VAPID générique (pas d'adresse personnelle).
- Préférences (`notification_preferences`) : rappel quotidien activé, heure locale (18:00 par défaut), fuseau de l'utilisateur (`Africa/Algiers` par défaut).

### 9.3 Planification (worker arq, cron toutes les 15 min)
```
pour chaque utilisateur dont reminder_local_time ∈ [now_local, now_local + 15 min[
    et daily_reminder_enabled
    et aucune notification daily_reviews envoyée aujourd'hui (date locale) :
  n = nombre de notions dues aujourd'hui (toutes langues, file SRS)
  si n > 0 : notification daily_reviews
     titre « Tes révisions du jour sont disponibles » ; corps « 10 notions t'attendent aujourd'hui. »
  sinon si une activité de communication recommandée (pont, DEC-028) existe et P2 activé :
     notification new_communication_activity « Une nouvelle activité de communication t'attend. »
```
Autres types : `level_proposal` (proposition d'ajustement de niveau §21), `system` (ex. correction d'évaluation disponible). Toujours **une** notification quotidienne maximum hors événements système. Contenu des notifications : aucune donnée sensible (visible sur l'écran verrouillé).
Envoi : bibliothèque Web Push serveur (pywebpush), TTL 12 h, `urgency: normal` ; réponse `404/410` → suppression de l'abonnement ; autres échecs → `failure_count + 1`, suppression après 5 échecs consécutifs. Chaque envoi crée aussi une ligne `notifications` (centre in-app), même sans abonnement push.
Clic sur la notification (Service Worker `notificationclick`) → ouverture/focus de `/app/<lang>/reviews` ou de l'activité recommandée.

### 9.4 Limites par plateforme (à afficher dans l'aide)
| Plateforme | Push application fermée |
|---|---|
| Android (Chrome, Edge, Firefox, Samsung Internet) | ✅ |
| Windows / macOS / Linux (navigateurs Chromium, Firefox ; Safari ≥ 16) | ✅ (navigateur doit tourner en arrière-plan selon l'OS) |
| iOS / iPadOS ≥ 16.4 | ✅ **uniquement si la PWA est installée sur l'écran d'accueil** ; un guide d'installation est affiché aux utilisateurs iOS |
| iOS < 16.4 | ❌ → centre de notifications in-app uniquement |

## 10. Tests

**Unitaires (Vitest + `fake-indexeddb`)** : schéma Dexie et migrations ; outbox (ajout, statuts, découpage par 500, backoff) ; estimation de décalage d'horloge ; file locale du jour (une carte révisée disparaît, les échecs reviennent en fin de session) ; effacement à la déconnexion ; bases séparées par utilisateur.

**Backend (Pytest)** : idempotence (même lot envoyé deux fois → un seul effet) ; bornes d'horloge (futur, > 30 j) ; rejeu complet sur événement en retard ≡ arrivée ordonnée ; recorrection serveur (une réponse fausse marquée « correcte » par le client reste fausse) ; `access_revoked` après départ d'école (DEC-008) ; isolation : un utilisateur ne peut pas envoyer d'événement sur la `learner_notion` d'un autre (404) ; paquet ne contenant que des contenus accessibles et aucune clé d'évaluation ; pagination de `/sync/changes` ; planification des notifications selon le fuseau, une seule par jour, suppression des abonnements 410.

**E2E (Playwright)** :
1. *Révision hors-ligne puis synchronisation* : connexion → téléchargement du paquet → `context.setOffline(true)` → rechargement (l'app s'ouvre) → 5 révisions → indicateur « 5 en attente » → `setOffline(false)` → synchronisation automatique → indicateur vidé → échéances mises à jour (vérifiées via l'API).
2. *Exercice hors-ligne* : correction locale affichée, recorrection serveur cohérente après reconnexion.
3. *Fonctions IA hors-ligne* : conversation et `free_text` désactivées avec mention « Nécessite une connexion ».
4. *Multi-appareils* : deux contextes de navigateur (A hors-ligne, B en ligne) révisent la même carte → état final identique au rejeu ordonné.
5. *Déconnexion avec événements en attente* : dialogue d'avertissement, effacement de IndexedDB vérifié.
6. *Notifications* : abonnement push simulé (permission accordée dans le contexte Playwright) et réception d'un push de test ; centre in-app alimenté.
7. *Mise à jour de l'application* : nouveau service worker → bannière « Recharger ».
