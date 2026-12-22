# Polymarket Algorithmic Trading

Three local paper-research projects:

- [Sports favorite threshold study](sports/) compares 75%, 80%, and 85% favorites with Kelly sizing.
- [Bitcoin monitor and historical backtest](btc/README.md) tracks 15-minute BTC markets.
- [Current-rule BTC walk-forward research](btc/research_report.md) compares market-implied, Brownian, Markov, time-of-week, and price/target-state forecasts with simulated Kelly and Martingale sizing.
- [BTC late-entry rule study](btc/entry_rule_report.md) tests the spot-versus-target rule at 5 minutes before 1-hour close and 2 minutes before 15-minute close, with rolling-origin ML comparisons.
- [BTC, sports, and independent-market comparison](strategy-comparison/README.md) audits strategy overlap and screens temperature-market pricing consistency.
- [Regime Lab](regime-lab/README.md) studies Japan 225 and natural gas. The initial frozen evaluation is included. Run python run.py serve from regime-lab, then use Download history to populate the local archive.
