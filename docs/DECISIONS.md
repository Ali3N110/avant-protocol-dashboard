# Decisions

Choices made while building this dashboard, December 23 and 24, 2026. Each one says what was unclear and what was done.

## Counting

1. **TVL is base token supply on the native chain.** savUSD, avUSDx and bridged copies are claims on tokens that are already counted. The same tokens also appear in the TVL of Aave, Morpho or Curvance, and the page says so.
2. **avUSD is valued at $1 for TVL.** Avant and DefiLlama do the same. The market price is shown apart, in frxUSD.
3. **"Other chains" in the savUSD split is a remainder.** Movement had no supply reading that was reliable enough.
4. **Sei is worked out from the bridge lock.** Its public nodes drop old state. Without it the bridge check showed a gap of up to 2.6M savUSD in late November 2026, and the oldest block still available showed 4.59M savUSD there on November 10. The bridge pool on Avalanche serves a known set of chains, so Sei is the lock minus all other copies. Direct readings since November 20 are compared with that.
5. **Junior value is supply x PriceStorage price.** Not all of it can be found in one place. On December 22, 2026, wallets on Avant's junior list held 8.33M avUSD, and one of them owned a Pharaoh pool position with 4.00M more, against a claim of 13.43M.

## Protection

6. **Junior protects senior and base.** Avant's docs give both the same seniority. The buffer is therefore shown three ways: against senior assets, against everything junior protects, and with the reserve fund against all supply.
7. **Two stress tables.** A loss on net backing and a loss on gross assets are very different events under leverage. Both are shown, each with its own denominator and date.
8. **NAV above supply is ignored in the stress tables.** It was under 1% for avUSD and comes from a team figure.
9. **The planned governance backstop is not counted.** Avant's docs call it a future component.
10. **avkBTC has no reserve of its own.** The docs say the BTC reserve fund covers it. It is not added to avkBTC, so nothing is counted twice.

## Reported figures

11. **Avant's "coverage" is not used as a backing ratio.** It is gross assets / debt. The page shows it once, with that explanation.
12. **No earlier snapshots.** A manual check before this build had seen a snapshot dated October 6, 2026. By December 24 the API served December 22 for three products and December 15 for avkBTC. No older copy of the API was found in public archives, so the archive starts with the first snapshot saved here. Nothing was filled in.
13. **Weekly yields are lined up with onchain weeks by test.** The senior figure fits the seven days that start on its date. The junior figure fits the seven days that end on it.

## Independent check

14. **Only Aave, Spark, Morpho and major stablecoin balances are read.** Each position counts only up to the reported amount, so extra value in one place cannot hide a gap in another. Aave's account view leaves out deposits that are not switched on as collateral. One such deposit, 171K USDC on Avalanche, was found by hand on December 24, 2026 and matched the reported figure. It is still shown as not found, to keep one rule for all lines.
15. **Positions are read at the end of the snapshot day**, not live, so both sides describe the same moment.
16. **Morpho markets are found through Morpho's API, but read from the contract.** That API closes on January 31, 2027. Known markets stay in the repo and keep working. New markets would then need another way to be found.

## Sources that were dropped or limited

17. **Explorer event logs are not used.** Routescan returned rows with empty data and missed at least one transfer. Events come straight from RPC nodes, and the result must match the contracts exactly.
18. **savUSD market price: dropped.** Its pools have no real volume or are one-sided. The largest holds about 5M avUSD and about 1 savUSD.
19. **DEX liquidity: one pool.** Only the Curve frxUSD/avUSD pool had liquidity on both sides.
20. **Pending base redemptions: dropped.** They are signed offchain.
21. **What DefiLlama's fees mean.** They equal the rewards paid into the senior vaults / 0.9, so they include Avant's 10% fee and leave out junior yield. This is checked on every run. avkBTC is not covered yet.
22. **Holder counts cover native chains only.**
23. **The yield check counts rewards when they are released, not when they are paid in.** On December 26, 2026 one wallet staked 191.25 avkBTC, which took the vault from 24.8 to 216.0 avkBTC. A larger reward was paid in on the same day and was still locked at midnight. The first version of the check divided that whole reward by the vault size of the day before and stopped the update, although the published yield was right. The limit is still 8%. Run over the full history, the new version goes over it only while the 30 days still include a vault's first real deposits.

## Control

24. **"One address owns every contract" is stated because it was read.** The same address answers `owner()` on every listed contract on three chains, and it has no code. Avant's docs mention MPC wallets. That is quoted as the team's statement, because it cannot be seen onchain.

## Running it

25. **Several keyless RPC nodes per chain.** The public Avalanche node limits heavy use. Requests are spaced and move to another node on errors.
26. **Two runs a day.** The second commits nothing if the first one worked.
