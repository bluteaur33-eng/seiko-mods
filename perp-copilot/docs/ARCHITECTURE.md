# Architecture technique

```
┌──────────────────────── Téléphone (Expo / React Native) ────────────────────────┐
│  Expo Router · 5 onglets · Face ID / Touch ID · verrouillage auto              │
│  Access token en mémoire · refresh token dans SecureStore (this-device-only)   │
└───────────────▲───────────────────────────────▲─────────────────────────────────┘
          HTTPS │ REST (JWT)              WSS   │ /ws/live (auth au 1er message)
┌───────────────┴───────────────────────────────┴─────────────────────────────────┐
│ Caddy (TLS Let's Encrypt, HSTS) — seuls /api, /ws, /healthz sont exposés        │
├─────────────────────────────────────────────────────────────────────────────────┤
│ API FastAPI (process 1)            │ Worker asyncio 24/7 (process 2)            │
│ - auth mono-admin, sessions        │ - tickers (Binance, Bybit, Hyperliquid)    │
│ - lit les snapshots Redis          │ - carnet d'ordres + suivi des murs         │
│ - lit/écrit Postgres               │ - WebSocket trades + liquidations          │
│ - relai temps réel (pub/sub)       │ - OI / funding / long-short                │
│ - calculateur de risque            │ - moteur d'analyse → signaux / scénarios   │
│ - paper trading                    │ - news RSS, on-chain Solana                │
│                                    │ - alertes + push Expo (discrètes)          │
│                                    │ - évaluation paper trading                 │
├────────────────────────────┬───────┴────────────────────────────────────────────┤
│ Redis: snapshots temps réel│ PostgreSQL: admin, sessions, signaux, alertes,      │
│ + pub/sub + rate limit     │ news, paper trades, audit log  (+ backup pg_dump)   │
└────────────────────────────┴────────────────────────────────────────────────────┘
```

## Principes

1. **Aucune exécution d'ordre.** Les connecteurs n'appellent que des endpoints publics de données de
   marché. Il n'existe aucun code de signature, aucune gestion de clé API de trading, aucun endpoint
   d'ordre. `backend/tests/test_no_execution.py` échoue si un tel code apparaît.
2. **Traçabilité des sources.** Chaque donnée porte sa plateforme (`venue`), son type (`cex`/`dex`) et
   son marché (`perp`/`spot`/`onchain`). Les volumes/OI de plateformes différentes ne sont jamais
   additionnés.
3. **Rien d'inventé.** Pas de donnée → champ `null` et composant de score déclaré manquant
   (`missing_components`). Pas de setup → `NO_TRADE` avec les raisons. Les zones de liquidité sont
   étiquetées « estimation structurelle », les liquidations affichées sont uniquement celles
   observées.
4. **Moteur pur et testable.** `app/analysis/*` ne fait aucune I/O : il reçoit des bougies / carnets /
   flux et renvoie un dict JSON. Le worker s'occupe des I/O.

## Pipeline d'analyse (par actif, toutes les 30 s)

| Étape | Module | Sortie |
|---|---|---|
| Indicateurs | `indicators.py` | EMA 9/21/50/200, RSI, MACD, ATR, Bollinger, ADX, VWAP de session |
| Structure | `structure.py` | swings HH/HL/LH/LL, BOS / CHoCH, FVG, order blocks, S/R, liquidity pools, sweeps, Fibonacci |
| Volume | `volume.py` | delta / CVD (taker-buy volume), volume relatif, divergence CVD, volume profile (POC/VAH/VAL) |
| Tendance | `trend.py` | score de tendance −100…+100 par UT, phases (consolidation, breakout potentiel…), alignement multi-UT |
| Order flow | `orderflow.py` | déséquilibre carnet ±0,1/0,5/1 %, murs, liquidité retirée, suspicion de spoofing, delta agressif, absorption, gros trades, liquidations |
| Dérivés | `derivatives.py` | variations d'OI, quadrant prix/OI (lectures possibles), funding normalisé 8h, z-score, écart inter-plateformes, crowding |
| Régime | `regime.py` | Strong Bullish…Strong Bearish, Sideways, Accumulation/Distribution (hypothèses), volatilité ; multiplicateur par stratégie |
| Score | `scoring.py` | LONG /100 et SHORT /100 avec composition détaillée (ce n'est pas une probabilité) |
| Signaux | `signals.py` | WATCH / SETUP / CONFIRMED / NO TRADE ; zone, SL, TP1-3, R/R, justification, contradictions, invalidation |
| Scénarios | `scenarios.py` | haussier / baissier / neutre avec déclencheur, confirmation, zone, objectifs, invalidation |

### Score (sur 100)

Chaque composant directionnel renvoie `v ∈ [-1, 1]` (+ = haussier) :

| Composant | Poids |
|---|---|
| Tendance multi-UT | 20 |
| Order flow (carnet + delta agressif + absorption) | 15 |
| Structure (biais + dernier BOS/CHoCH) | 10 |
| Volume / CVD | 10 |
| Open interest (quadrant) | 10 |
| Contexte BTC / ETH | 10 |
| Funding (lecture contrariante) | 5 |
| Liquidité (sweeps) | 5 |
| News (confirmées, pondérées importance × fiabilité) | 5 |
| Qualité de volatilité (non directionnel) | 10 |

`LONG = Σ poids × max(0, v)`, `SHORT = Σ poids × max(0, −v)`, renormalisés sur les composants
disponibles. Un marché indécis donne donc des scores **bas des deux côtés**.

### Signaux

Générateurs de setups (UT 15m avec contexte 1h, UT 1h avec contexte 4h) :

- **trend_pullback** — tendance HTF + retour dans la zone EMA21–EMA50 (affinée par FVG / order block)
- **breakout_retest** — BOS récent, entrée sur retest du niveau cassé
- **sweep_reversal** — balayage d'un swing puis réintégration (+ divergence CVD)
- **range_reversion** — marché latéral, bord de range / VAL-VAH

Filtres : stop entre 0,4 et 4 ATR, R/R(TP2) ≥ 1,5, score ≥ 45. TP = niveaux structurels
(résistances/supports, liquidity pools, POC/VAH/VAL) sinon multiples de R (indiqué comme tel).
`score_setup = (0,7 × score directionnel + 0,3 × qualité de la stratégie) × adéquation au régime`.

- **WATCH** ≥ 45 · **SETUP** ≥ 60 et prix à ≤ 1 ATR de la zone · **CONFIRMED** ≥ 70 + déclencheur 5m
  (clôture de reprise avec delta favorable, ou CHoCH 5m) dans la zone.

Persistance : un signal garde son identité (empreinte instrument/direction/stratégie/UT/zone) ;
son statut ne régresse pas ; il est clos après 3 cycles sans re-détection ou si le stop est franchi.

## Sécurité

| Mesure | Implémentation |
|---|---|
| Compte unique | table `admin_user` avec colonne singleton unique ; création uniquement via CLI serveur ; aucune route d'inscription |
| Mot de passe | argon2id, ≥ 12 caractères |
| 2FA | TOTP optionnel (fortement recommandé) |
| Anti brute-force | verrouillage du compte après 5 échecs (15 min) + limitation par IP |
| Sessions | JWT d'accès 15 min + refresh token opaque, rotation à chaque usage, stocké haché (HMAC) en base |
| Révocation | par session, « toutes les autres », ou CLI ; vérifiée à **chaque** requête |
| Biométrie | Face ID / Touch ID au déverrouillage (fallback mot de passe), verrou après 5 min d'inactivité ou 30 s en arrière-plan |
| Transport | HTTPS obligatoire (Caddy), HSTS ; WS authentifié au 1er message (jamais de token dans l'URL) |
| Surface | docs OpenAPI désactivées en production ; seuls `/api`, `/ws`, `/healthz` sont routés |
| Secrets | `.env` serveur (chmod 600) ou gestionnaire de secrets ; aucun secret dans l'app mobile |
| Notifications | mode discret : l'écran verrouillé affiche « Nouvelle alerte » ; le push ne transporte qu'un id |
| Crypto | aucune clé privée, aucune phrase de récupération, aucune clé API de trading |
