# Problèmes, limites et risques connus — Lingua AI

| ID | Type | Description | Impact | Mitigation / statut |
|---|---|---|---|---|
| KI-001 | Contenu | La bibliothèque générique et la banque du test de niveau démarrent avec un contenu minimal (démo en/de A1–A2 ; items A1–C1 non validés par un pédagogue). | Test de niveau peu fiable aux niveaux élevés ; P1 autonome souvent indisponible (DEC-009). | Activité éditoriale à planifier ; items marqués « à valider ». |
| KI-002 | Plateforme | Notifications : sur iOS, le Web Push exige iOS ≥ 16.4 et une PWA installée sur l'écran d'accueil. Les notifications « locales » au sens strict (§33) nécessitent une app native. | Certains élèves iPhone sans rappel. | Centre de notifications in-app + enveloppe Capacitor envisagée (DEC-039). |
| KI-003 | Juridique | Loi 18-07 : transferts de données hors d'Algérie (hébergement, IA, TTS, e-mail) à valider ; âge de la majorité numérique/consentement à confirmer. | Possible blocage de mise en production. | Avis juridique avant Phase 15 (DEC-040, DEC-043). |
| KI-004 | Fonctionnel | E-mail obligatoire pour tout compte ; élèves sans e-mail non gérés au MVP. | Certaines écoles. | DEC-052, évolution à valider. |
| KI-005 | Contenu | PDF scannés (sans couche texte) : pas d'OCR au MVP → pas de génération IA possible. | Génération indisponible pour ces PDF (message explicite). | OCR = évolution. |
| KI-006 | Sécurité | Mot de passe temporaire par e-mail (§24) conservé mais moins sûr qu'un lien d'activation. | Risque de fuite via boîte mail. | Durcissement (DEC-034) ; alternative documentée dans SECURITY.md, à valider. |
| KI-007 | IA | Fournisseur et budget IA non choisis ; tout le développement utilise un fournisseur simulé jusqu'à la Phase 10. | Qualité réelle des conversations/corrections non vérifiée avant Phase 10. | Suite d'évaluation pédagogique (AI_ARCHITECTURE.md). |
| KI-008 | Outillage | Context7 non authentifié ; Chrome DevTools MCP, PR Review Toolkit, Feature Dev, Claude MD Management absents de la session. | Vérification des docs de bibliothèques plus lente. | Docs officielles via web ; Playwright ; `code-review` ; `/simplify`. |
| KI-009 | Réseau | En hors-ligne, l'expiration de session empêche la synchronisation jusqu'à reconnexion ; les révisions restent possibles localement. | Faible. | OFFLINE_SYNC.md. |
