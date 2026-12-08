# Sources de données, conditions d'accès et limites

Toutes les sources utilisées sont **publiques et gratuites** ; aucune clé API n'est nécessaire pour le
MVP. Aucune permission de trading n'est demandée nulle part.

| Donnée | Source | Endpoint | Marché | Notes |
|---|---|---|---|---|
| Bougies + **volume acheteur agressif** | Binance USDⓈ-M | `GET /fapi/v1/klines` (champ 9 = taker buy base volume) | perp, CEX | Base du CVD par timeframe |
| Prix, variation 24h, volume | Binance | `/fapi/v1/ticker/24hr` | perp | |
| Mark / index / funding courant | Binance | `/fapi/v1/premiumIndex` | perp | basis = mark/index − 1 |
| Open interest courant | Binance | `/fapi/v1/openInterest` | perp | |
| Historique OI (5 min, 30 j max) | Binance | `/futures/data/openInterestHist` | perp | |
| Historique funding | Binance | `/fapi/v1/fundingRate` | perp | |
| Ratio long/short (comptes) | Binance | `/futures/data/globalLongShortAccountRatio` | perp | part de **comptes**, pas de volume |
| Carnet d'ordres (500 niveaux) | Binance | `/fapi/v1/depth` | perp | sondé toutes les 3 s |
| Trades agressifs temps réel | Binance WS | `<sym>@aggTrade` | perp | CVD live, gros ordres, absorption |
| Liquidations | Binance WS | `<sym>@forceOrder` | perp | **1 liquidation max / s / symbole diffusée → borne basse** |
| Ticker / funding / OI | Bybit v5 | `/v5/market/tickers` | perp, CEX | comparaison inter-plateformes |
| Bougies / carnet / OI / funding | Bybit v5 | `/v5/market/kline`, `orderbook`, `open-interest`, `funding/history` | perp | utilisé si `PRIMARY_VENUE=bybit` (pas de taker-buy dans les klines) |
| Trades + liquidations | Bybit WS | `publicTrade.<SYM>`, `allLiquidation.<SYM>` | perp | |
| Contexte de tous les perps | Hyperliquid | `POST /info {"type":"metaAndAssetCtxs"}` | perp, **DEX** | funding horaire, OI, mark, oracle |
| Bougies / carnet / funding | Hyperliquid | `candleSnapshot`, `l2Book`, `fundingHistory` | perp, DEX | pas d'historique d'OI public |
| TVL Solana | DefiLlama | `/v2/historicalChainTvl/Solana` | on-chain | |
| Volume DEX Solana | DefiLlama | `/overview/dexs/solana` | on-chain | |
| Soldes de wallets surveillés | RPC Solana | `getBalance` | on-chain | wallets fournis par vous |
| Actualités | RSS | CoinDesk, Cointelegraph, Decrypt, The Block, Solana, Federal Reserve, BLS | — | modifiable via `NEWS_FEEDS` |

## Limites connues (importantes)

1. **Restrictions géographiques.** Binance Futures et Bybit refusent les connexions depuis certains
   pays (ex. serveurs aux États-Unis → HTTP 451/403). Hébergez le serveur dans une région autorisée
   (ex. Europe, selon les conditions d'utilisation des plateformes et la réglementation qui
   s'applique à vous), ou utilisez `PRIMARY_VENUE=hyperliquid`. L'état de chaque source est visible dans
   l'app (Réglages → État des sources).
2. **Liquidations.** Les flux publics ne diffusent qu'une partie des liquidations (Binance : la plus
   récente par seconde). Les montants sont des **minimums observés**.
3. **Heatmap de liquidations.** Aucune source publique gratuite et fiable. Elle n'est **pas** affichée
   (les services type Coinglass sont payants). Les « zones de liquidité » de l'app sont une
   estimation structurelle (plus hauts/bas égaux), clairement étiquetée comme telle.
4. **Spoofing.** Impossible à prouver avec des données publiques. L'app signale une *suspicion* quand
   des murs sont retirés à répétition sans être touchés.
5. **On-chain whales.** Identifier les wallets d'exchanges ou de whales exige des données
   d'étiquetage (Arkham, Nansen, Helius…). L'app surveille uniquement les adresses que **vous**
   avez vérifiées et ne présente jamais un transfert comme une intention d'achat/vente.
6. **News.** Classification par règles transparentes (mots-clés), pas par IA. Le sentiment est
   indicatif ; l'importance est évaluée séparément de la direction ; les rumeurs sont marquées et
   exclues du score. Les flux RSS peuvent changer d'URL : les erreurs sont visibles dans l'app.
7. **Spot vs perp.** Le MVP analyse le **perp** (mark/index fournissent le basis). Un connecteur spot
   dédié n'est pas encore branché.
8. **Calendrier macro.** Les publications Fed/BLS sont captées via leurs flux RSS au moment de la
   publication ; un calendrier prévisionnel (dates FOMC/CPI à venir) n'est pas encore intégré.
9. **Pas de backtest calibré.** Les scores ne sont pas des probabilités. Le suivi automatique des
   signaux en paper trading (« Suivi auto ») sert à mesurer leur performance réelle hors échantillon
   avant toute calibration.
