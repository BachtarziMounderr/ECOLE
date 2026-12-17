# État d'avancement réel — Lingua AI

> Mettre à jour à la fin de chaque tâche/phase. Progression calculée sur les exigences de `docs/REQUIREMENTS_MATRIX.md` au statut **Validé**, jamais sur une appréciation.
> Statuts : Non commencé · En cours · Implémenté · Testé · Validé · Bloqué.

## Phase courante
**Phase 5 — Admin d'école** : Non commencé (Phase 4 testée).

| Phase | Statut | Notes |
|---|---|---|
| 0 | Validé | Docs validés par le PO le 2026-12-17 |
| 1 | Testé | Monorepo, compose (Postgres 17 + rôles owner/app, Redis, SeaweedFS S3, Mailpit, API, worker, Caddy), squelettes API/SPA, CI écrite (non exécutée : pas de remote) |
| 2 | Testé | Schéma identité/écoles/organisation + RLS (lecture/écriture séparées), auth complète, RBAC, audit, rate limit, moteur SRS pur ; revue de sécurité indépendante traitée (DEC-058) |
| 3 | Testé | Design system « Encre & Safran », écrans d'auth complets, 4 espaces avec navigation, i18n FR, client API généré, données de démo, E2E + axe |
| 4 | Testé | Écoles, administrateurs, langues, niveaux, paramètres, tableau de bord, audit (DEC-060) ; bibliothèque → 6A, IA → 10 |
| 5–15 | Non commencé | |

## Progression MVP
Exigences MVP validées : 0 / 293 (275 Must + 18 Should ; 13 Futur hors MVP) — **0 %**.

## Journal
- **2026-12-17** — Phase 4 terminée (espace Super-Admin, DEC-060). Corrigé en route : la transaction SQL était validée **après** l'envoi de la réponse (DEC-059) ; nouvelle dépendance de pagination par curseur ; création de comptes invités partagée (réutilisée en Phase 5). Tests exécutés : **API 291 passés** (dont 16 plateforme et 1 test de transaction qui échoue avec l'ancien réglage), ruff + mypy strict OK ; web eslint + tsc + build OK, vitest 5/5 ; **Playwright 27 passés, 1 ignoré volontairement, deux exécutions consécutives sans échec** (création d'école → admin → e-mail Mailpit → mot de passe temporaire → activation → suspension qui coupe la session ; paramètres ; langues ; audit ; axe WCAG 2.2 AA sur chaque écran).
- **2026-12-17** — Phase 3 terminée. Écrans : connexion, inscription autonome (mineurs : consentement), confirmation d'e-mail, mot de passe oublié/réinitialisation, première connexion, MFA (enrôlement QR + codes de secours, vérification, code de secours) ; shells élève (barre d'onglets mobile) et personnel (barre latérale), entrées non livrées marquées « Bientôt » (désactivées, annoncées aux lecteurs d'écran) ; thème clair/sombre ; écran d'erreur et 404. Corrigés en route : Argon2 exécuté hors de la boucle d'événements (connexions simultanées d'une classe), `Button asChild` (crash de l'inscription), cache de session après MFA, polices bloquées par la CSP (plus d'inlining `data:`), tri des écoles insensible aux accents. Tests exécutés : **API 274 passés**, ruff + mypy strict OK ; **web vitest 5/5**, eslint + tsc OK, build OK ; **Playwright 23 passés, 1 ignoré volontairement** (enrôlement MFA en desktop seulement), axe WCAG 2.2 AA sans violation sur connexion (clair + sombre), inscription, MFA et espaces élève/prof/admin.
- **2026-12-17** — Revue de sécurité indépendante (sous-agent) : 3 failles élevées confirmées et corrigées (verrouillage réutilisable + énumération, session survivant à la première connexion, politiques RLS en écriture trop larges) + 5 points moyens/faibles ; jetons d'accès révoqués immédiatement à la déconnexion. Les relectures automatiques suivantes ont oscillé entre « verrou trop court » et « verrou = déni de service » : arbitrage documenté (DEC-058, KI-013).
- **2026-12-17** — Phase 2 (backend) : migrations (2 révisions, up/down/up vérifié, `alembic check` propre), RLS sur 16 tables, rôle app sans BYPASSRLS, audit append-only (DELETE refusé testé). Auth : login e-mail/identifiant, verrouillage, mot de passe temporaire + première connexion, inscription autonome + vérification e-mail + consentement mineur, mot de passe oublié, refresh rotatif + détection de réutilisation, TOTP super-admin (+ codes de récupération), CSRF double-submit. SRS pur livré par sous-agent et revérifié (234 tests, 100 %). Tests exécutés : **260 passés** (pytest), ruff + mypy strict OK, e2e smoke 3/3 sur pile Docker reconstruite.
- **2026-12-17** — Phase 1 terminée. Tests exécutés : API pytest 1/1 ; ruff + mypy strict OK ; web vitest 2/2, eslint + tsc OK, build OK ; Playwright 6/6 (desktop + mobile, smoke + axe WCAG + /api/ready) sur la pile Docker complète. Écarts : SeaweedFS au lieu de MinIO, TS 6.0, redis-py 5, ports 8088/55432 (DEC-057). CI GitHub Actions non exécutée (aucun remote configuré).
- **2026-12-17** — Phase 0 : lecture intégrale du CDC (extraction pdftotext, 23 pages lisibles) ; dépôt vide (branche `master` sans commit, PDF non suivi, dossier `.qodo` vide). Questions posées ; réponses PO reçues ; décisions consignées dans `docs/DECISIONS.md` ; documentation de conception produite.
