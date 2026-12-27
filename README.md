# Avant Protocol: Backing, Yield and Risk

What backs Avant's tokens, where does the yield come from, and how much protection does the senior tranche have?

Live: https://ali3n110.github.io/avant-protocol-dashboard/

An independent dashboard, not affiliated with Avant. A static page and a Python pipeline with no third-party packages. A GitHub Action refreshes the data once a day, with a second try a few hours later, and publishes only if every required check passes.

## What it shows

| Section | Content |
|---|---|
| Overview | The first-loss cushion against net backing and against gross assets, KPIs with 7 and 30 day changes, findings written from the data |
| Tranches | Base, senior and junior over time, the junior buffer, the junior price, the reserve fund |
| Stress table | Who absorbs a hypothetical loss of 1, 2, 5, 10 and 15% |
| Backing | Gross assets, debt, net NAV and leverage, as reported by Avant, with the snapshot date and an archive |
| Independent check | Positions found in Avant's published wallets next to the reported ones, and what could not be read |
| Deployment | Reported exposure by asset, protocol and chain |
| Yield | Vault rate growth, Avant's weekly figure next to the same week onchain, junior against senior |
| TVL, Flows | By product and chain, token flows apart from price moves, daily mints, redemptions, stakes and unstakes |
| Exit and peg | Waiting times, tokens in cooldown, the avUSD price and the cost of a sale on Curve |
| Holders and use | Holders, top-10 share, savUSD by chain and in Morpho, links between Avant's products |
| Fees, Control | Fees by product, contract owners, delays and limits, audits |

Products: avUSD (default), avBTC, avETH, avkBTC.

## Sources

| Data | Source | Second path |
|---|---|---|
| Supply, vault assets, balances | Token contracts at the last block of each UTC day (Avalanche, Ethereum, Ink) | Every mint, burn and transfer since launch, replayed from event logs |
| Senior yield | totalAssets / totalSupply of the vault | Rewards paid into the vault; Avant's weekly figure |
| Junior value | Supply x price in Avant's PriceStorage contract | single source for the price |
| Bridged tokens | Lock balances on the native chain | Supply of the copies on the other chains; Stellar's own supply |
| TVL | Supply x Chainlink price | Avant's TVL API; DefiLlama |
| Gross assets, debt, net NAV, exposures | Avant's metrics API (team-reported) | Published wallets read in Aave, Spark and Morpho, partial |
| Holders | Replayed transfers | Explorer count |
| Fees | DefiLlama | Rewards paid into the senior vaults / 0.9, from vault events |
| avUSD market price | Curve frxUSD/avUSD pool | single source |

Contract, wallet and reserve addresses come from [Avant's docs](https://docs.avant.capital) and are listed in `scripts/avant/config.py`.

## Formulas

| Figure | Formula |
|---|---|
| Junior value | junior token supply x PriceStorage price |
| Junior buffer | junior value / senior vault assets |
| First-loss cushion | (reserve fund + junior value) / base token supply |
| Cushion against gross assets | (reserve fund + junior value) / reported gross assets, all on the snapshot date |
| Senior yield | (rate today / rate N days earlier) ^ (365 / N) - 1 |
| Leverage | reported gross assets / reported net NAV |
| Net NAV / claims | reported net NAV / (base supply x price) on the snapshot date |

Loss order, from Avant's docs: reserve fund, junior, then senior and base together. Junior therefore protects base holders too.

## Validation

The run fails, and the last good data stays live, if any of these does not hold:

- supply of all 12 tokens equals all mints minus all burns, exactly, on every day since launch
- balances of the 250 largest holders of each token, rebuilt from events, equal `balanceOf`, exactly
- vault totalAssets equals the tokens in the vault minus unvested rewards, exactly
- tokens locked for bridging match the bridged supply on the other chains
- 30-day yield from the vault rate matches the rewards released to stakers (paid in, less what is still unvested), within 8%
- total TVL is within 3% of Avant's own figure, and each chain within 5% of DefiLlama
- 30-day fees match the senior rewards before Avant's 10% fee within 5%
- BTC and ETH prices match a second source within 1.5%
- reported assets minus debt equal the reported NAV, and the parts add up
- no missing day, no negative value, no 10x move in the last 30 days

Results are in `data/validation.json` and `data/health.json`. When a refresh fails, the page says that its data is stale.

`python scripts/verify_headlines.py [live URL]` recomputes the KPIs with separate code from fresh queries. `python scripts/audit_history.py [days] [live URL]` does the same for random past days of the charts.

## Limits

- Backing data is a periodic snapshot by the team. Only part of it can be checked onchain. A gap is not proof of a shortfall.
- Curvance, Dolomite, Jupiter, Kamino, Maple, and positions on Stacks, Solana and Movement are not read. Aave deposits that are not switched on as collateral are missed.
- Pending redemptions of base tokens are offchain.
- savUSD has no liquid market, so no market price is shown.
- The snapshot archive starts with the first snapshot this repo saved. Wallet readings start on October 1, 2026, the split by chain on July 1, 2026.
- The stress table is arithmetic. It ignores liquidations, slippage and withdrawals.
- An address is not a person.

Choices made while building are in [docs/DECISIONS.md](docs/DECISIONS.md).

## Run it

```
python scripts/build_data.py          # fetch what is new, validate, publish to data/
python -m unittest discover -s tests  # unit tests and page/data contract
python scripts/check_render.py        # draws every chart in headless Chrome or Edge
python -m http.server                 # then open http://localhost:8000
```

`data/cache` holds one record per finished day, so a daily run only fetches the new day. `scripts/backfill.py` rebuilds it from the chain.

Built by [Ali3N](https://x.com/0x_Ali3N). Not financial advice. MIT license.