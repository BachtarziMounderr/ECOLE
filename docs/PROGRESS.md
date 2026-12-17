# État d'avancement réel — Lingua AI

> Mettre à jour à la fin de chaque tâche/phase. Progression calculée sur les exigences de `docs/REQUIREMENTS_MATRIX.md` au statut **Validé**, jamais sur une appréciation.
> Statuts : Non commencé · En cours · Implémenté · Testé · Validé · Bloqué.

## Phase courante
**Phase 2 — Base de données, multi-tenant, authentification, RBAC, SRS** : En cours.

| Phase | Statut | Notes |
|---|---|---|
| 0 | Validé | Docs validés par le PO le 2026-12-17 |
| 1 | Testé | Monorepo, compose (Postgres 17 + rôles owner/app, Redis, SeaweedFS S3, Mailpit, API, worker, Caddy), squelettes API/SPA, CI écrite (non exécutée : pas de remote) |
| 2 | En cours | Schéma identité/écoles/organisation + RLS, auth complète (API), RBAC deps, audit, rate limit, moteur SRS pur ; revue sécurité indépendante en cours |
| 3–15 | Non commencé | |

## Progression MVP
Exigences MVP validées : 0 / 293 (275 Must + 18 Should ; 13 Futur hors MVP) — **0 %**.

## Journal
- **2026-12-17** — Phase 2 (backend) : migrations (2 révisions, up/down/up vérifié, `alembic check` propre), RLS sur 16 tables, rôle app sans BYPASSRLS, audit append-only (DELETE refusé testé). Auth : login e-mail/identifiant, verrouillage, mot de passe temporaire + première connexion, inscription autonome + vérification e-mail + consentement mineur, mot de passe oublié, refresh rotatif + détection de réutilisation, TOTP super-admin (+ codes de récupération), CSRF double-submit. SRS pur livré par sous-agent et revérifié (234 tests, 100 %). Tests exécutés : **260 passés** (pytest), ruff + mypy strict OK, e2e smoke 3/3 sur pile Docker reconstruite.
- **2026-12-17** — Phase 1 terminée. Tests exécutés : API pytest 1/1 ; ruff + mypy strict OK ; web vitest 2/2, eslint + tsc OK, build OK ; Playwright 6/6 (desktop + mobile, smoke + axe WCAG + /api/ready) sur la pile Docker complète. Écarts : SeaweedFS au lieu de MinIO, TS 6.0, redis-py 5, ports 8088/55432 (DEC-057). CI GitHub Actions non exécutée (aucun remote configuré).
- **2026-12-17** — Phase 0 : lecture intégrale du CDC (extraction pdftotext, 23 pages lisibles) ; dépôt vide (branche `master` sans commit, PDF non suivi, dossier `.qodo` vide). Questions posées ; réponses PO reçues ; décisions consignées dans `docs/DECISIONS.md` ; documentation de conception produite.
