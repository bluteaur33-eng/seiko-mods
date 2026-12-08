# Perp Copilot — assistant privé de trading Perpetual Futures (priorité SOL)

Application mobile **personnelle** (un seul administrateur) qui surveille en permanence les marchés
perpétuels SOL, BTC, ETH, analyse tendance / structure / order flow / open interest / funding /
liquidations / news / on-chain, et signale des opportunités LONG / SHORT avec zone d'entrée, stop,
objectifs, contradictions et invalidation.

> **L'application ne passe jamais d'ordre.** Elle ne contient aucun code d'exécution, aucune clé API
> de trading, aucune clé privée. Vous décidez et exécutez vous-même sur votre exchange.
> Les scores sont des scores de confluence, pas des probabilités de réussite.

- Architecture & méthodologie : [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- Sources de données, conditions d'accès, limites : [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md)
- État de chaque fonctionnalité : [`docs/STATUS.md`](docs/STATUS.md)
- Installation privée sur iPhone / Android : [`docs/PRIVATE_INSTALL.md`](docs/PRIVATE_INSTALL.md)

## Structure

```
perp-copilot/
├── backend/                 Python 3.12 · FastAPI · SQLAlchemy async · Redis · numpy
│   ├── app/
│   │   ├── api/             routes REST + WebSocket (toutes authentifiées sauf /login, /refresh, /healthz)
│   │   ├── analysis/        moteur d'analyse pur (indicateurs, structure, order flow, scoring, signaux…)
│   │   ├── connectors/      Binance / Bybit / Hyperliquid — données PUBLIQUES uniquement
│   │   ├── services/        risque, paper trading, news, on-chain, alertes/push
│   │   ├── worker/main.py   processus 24/7
│   │   └── cli.py           gestion de l'admin (serveur uniquement)
│   └── tests/               56 tests (unitaires, intégration API, cycle complet du worker)
├── mobile/                  Expo SDK 58 · Expo Router · TypeScript strict
├── infra/                   Caddyfile (HTTPS), script de sauvegarde
├── docker-compose.yml       api, worker, postgres, redis, caddy, backup
└── .env.example
```

## Déploiement (serveur distant 24/7)

Prérequis : un VPS Linux (2 vCPU / 2 Go RAM suffisent) **dans une région où Binance Futures et Bybit
sont accessibles** (voir limites), Docker + Docker Compose, un nom de domaine pointant vers le serveur,
ports 80/443 ouverts (tout le reste fermé).

```bash
git clone <ce dépôt> && cd seiko-mods/perp-copilot
cp .env.example .env && chmod 600 .env
# Éditez .env : DOMAIN, JWT_SECRET, POSTGRES_PASSWORD, REDIS_PASSWORD (+ reporter dans DATABASE_URL / REDIS_URL)
python3 -c "import secrets;print(secrets.token_urlsafe(48))"   # pour générer chaque secret

docker compose up -d --build
docker compose exec api python -m app.cli create-admin          # votre compte unique
docker compose exec api python -m app.cli enable-totp           # 2FA (recommandé) -> scannez l'URI
```

Pare-feu conseillé : `ufw default deny incoming && ufw allow 22,80,443/tcp && ufw enable`
(+ connexion SSH par clé uniquement).

### Premier démarrage : checklist

```bash
curl https://$DOMAIN/healthz                          # {"ok": true}
docker compose logs -f worker                         # pas d'erreur "refused access" (restriction géographique)
```

Puis dans l'app : *Réglages (bouclier) → État des sources* — chaque boucle (tickers, orderbook, flows,
derivatives, analysis, news, onchain) doit être **OK**. Les premières analyses apparaissent après
~1 minute.

### Commandes utiles

| Action | Commande |
|---|---|
| Logs | `docker compose logs -f api worker` |
| Redémarrer | `docker compose restart api worker` |
| Mise à jour | `git pull && docker compose up -d --build` |
| Changer le mot de passe (révoque tout) | `docker compose exec api python -m app.cli reset-password` |
| Déconnecter tous les appareils | `docker compose exec api python -m app.cli revoke-all-sessions` |
| Désactiver la 2FA | `docker compose exec api python -m app.cli disable-totp` |
| Sauvegarde manuelle | `docker compose exec postgres pg_dump -U copilot copilot \| gzip > backup.sql.gz` |
| Restauration | `gunzip -c backups/<fichier>.sql.gz \| docker compose exec -T postgres psql -U copilot copilot` |

Les sauvegardes quotidiennes sont écrites dans `./backups` (rétention `BACKUP_RETENTION_DAYS`).
Copiez-les hors du serveur (ex. `rsync` / `rclone` vers un stockage chiffré).

### Surveillance

- Logs JSON sur stdout (rotation Docker 5 × 20 Mo).
- `SENTRY_DSN` optionnel pour la remontée d'erreurs (aucune donnée personnelle envoyée).
- Healthcheck Docker sur l'API ; état de chaque source de données dans l'app.

### Secrets

`.env` n'est jamais commité (`.gitignore`). Pour aller plus loin : Docker secrets, SOPS ou le
gestionnaire de secrets de votre hébergeur. Aucun secret n'est embarqué dans l'application mobile.

## Développement local

```bash
# Backend + tests
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q                                  # 56 tests, sans réseau ni Postgres/Redis

# Stack locale (API exposée sur le LAN pour le téléphone)
cd ..
cp .env.example .env    # DOMAIN=localhost suffit en dev
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build api worker postgres redis
docker compose exec api python -m app.cli create-admin

# Mobile
cd mobile
npm install
npm run typecheck && npm test
npx expo start            # serveur : http://<IP-de-votre-PC>:8000 sur l'écran de connexion
```

## Plan de développement par étapes

1. ✅ **MVP** — auth privée, temps réel SOL, OI, funding, carnet, CVD, multi-timeframe, tendance,
   signaux + fiches, scénarios, news, notifications push.
2. ✅ **Risque & simulation** — calculateur (frais, slippage, funding, liquidation), paper trading
   manuel + suivi automatique de chaque signal SETUP/CONFIRMED.
3. 🟡 **On-chain Solana** — TVL / volume DEX ✅, wallets surveillés ✅ ; flux DeFi détaillés et
   étiquetage des whales ⏳ (nécessite Helius/Birdeye).
4. ⏳ **Calibration** — après quelques semaines de suivi auto : performance par stratégie / UT /
   régime, ajustement des seuils et, seulement alors, probabilités calibrées hors échantillon.
5. ⏳ **Extensions** — connecteur spot, calendrier macro prévisionnel, altcoins liquides
   (ajout par `WATCHLIST`), lecture de compte exchange en **lecture seule**, migrations Alembic.

Voir [`docs/STATUS.md`](docs/STATUS.md) pour le détail opérationnel / partiel / en attente.
