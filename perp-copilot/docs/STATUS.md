# État des fonctionnalités

Légende : ✅ opérationnel (code complet + testé) · 🟡 partiel · ⏳ en attente

**Vérification effectuée** : 56 tests backend (unitaires + intégration API + cycle complet du worker
contre une API Binance simulée au format réel), tests unitaires mobile, type-check TypeScript strict,
bundle Metro Android + iOS réussi.
**Non vérifié dans l'environnement de développement** : connexion réelle aux exchanges (réseau
sortant bloqué dans le conteneur de build), build de l'image Docker (pas de démon Docker), exécution
sur un téléphone. Ces trois points sont à valider lors du premier déploiement (voir README, §
« Premier démarrage : checklist »).

## MVP

| Fonctionnalité | État | Détail |
|---|---|---|
| App mobile Expo Router, 5 onglets + pages détail | ✅ | Dashboard, Signals, Order Flow, News & On-chain, Alerts ; pages actif, fiche signal, risque, paper, réglages |
| Authentification privée mono-admin | ✅ | argon2id, TOTP optionnel, lockout, rate-limit IP, pas d'inscription |
| Sessions révocables, refresh rotatif | ✅ | testé : rotation, révocation immédiate, « révoquer les autres » |
| Face ID / Touch ID, verrouillage auto | ✅ | expo-local-authentication ; fallback mot de passe |
| Prix SOL temps réel | ✅ | ticker REST 5 s + trades WebSocket + relai WS vers l'app |
| Volume (24h, relatif, delta) | ✅ | |
| Open interest + historique + quadrant prix/OI | ✅ | Binance / Bybit ; Hyperliquid : OI courant uniquement |
| Funding multi-plateformes, normalisé 8h, z-score | ✅ | |
| Order book : déséquilibre, murs, liquidité retirée | ✅ | |
| Suspicion de spoofing | 🟡 | heuristique (murs retirés sans être touchés), étiquetée comme indice |
| CVD (bougies + live) | ✅ | bougies : Binance uniquement (taker-buy) ; live : flux trades Binance ou Bybit |
| Analyse multi-timeframe 1m → 1d | ✅ | |
| Structure (HH/HL, BOS, CHoCH, FVG, OB, S/R, sweeps, Fibonacci) | ✅ | |
| Volume profile POC / VAH / VAL | ✅ | calculé sur bougies (approximation sans tick data) |
| Détection de tendance + régime | ✅ | |
| Signaux LONG/SHORT WATCH/SETUP/CONFIRMED/NO TRADE | ✅ | 4 stratégies, invariants testés |
| Fiches d'opportunité complètes | ✅ | zone, SL, TP1-3, R/R, score détaillé, justification, contradictions, invalidation, déclencheur |
| Scénarios haussier / baissier / neutre | ✅ | |
| News (RSS, dédup, rumeurs, importance, réaction du marché) | ✅ | classification par règles (pas d'IA) |
| Notifications push discrètes, anti-spam | ✅ | Expo Push ; nécessite un projectId EAS (voir install) |

## Modules suivants

| Fonctionnalité | État | Détail |
|---|---|---|
| Liquidations observées (long/short, clusters) | ✅ | borne basse (limites des flux publics) |
| Heatmap de liquidations | ⏳ | aucune source publique fiable ; nécessiterait une API payante (ex. Coinglass) |
| Calculateur de risque (frais, slippage, funding, liquidation) | ✅ | |
| Paper trading (manuel + suivi auto des signaux) | ✅ | win rate, profit factor, drawdown, par stratégie / UT |
| Solana : TVL, volume DEX | ✅ | DefiLlama |
| Solana : wallets surveillés | 🟡 | variations de solde des adresses que vous configurez ; pas d'étiquetage automatique des whales |
| Solana : flux DeFi détaillés, liquidité des pools | ⏳ | nécessite Helius / Birdeye (clé API) |
| Spot vs perp (connecteur spot dédié) | ⏳ | basis mark/index disponible en attendant |
| Calendrier macro prévisionnel (FOMC, CPI, NFP) | ⏳ | publications captées via RSS Fed/BLS au moment de leur sortie |
| Probabilités calibrées | ⏳ | volontairement absentes : à calibrer sur l'historique du suivi auto (hors échantillon) |
| Lecture de compte exchange en lecture seule | ⏳ | non développé (et ne le sera qu'en lecture seule) |
| Migrations de schéma (Alembic) | ⏳ | `create_all` au démarrage pour le MVP |
| Exécution d'ordres | ❌ interdit | non développé, et un test bloque toute introduction |
