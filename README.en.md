# day-trader-skill-kr

[![tests](https://github.com/sinkytiger/day-trader-skill-kr/actions/workflows/tests.yml/badge.svg)](https://github.com/sinkytiger/day-trader-skill-kr/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-1F6B4A.svg)](LICENSE)

[한국어](README.md) | **English**

Seventeen Claude Code skills that check one Korean stock day trade (KOSPI and KOSDAQ) with numbers before you buy.
Ask Claude "오늘 장 봐 줘" ("how does the market look today?") and it looks for a signal on the charts, sets the stop
and the target first, replays the rest of the day 10,000 times, sizes the position from your maximum loss, and BLOCKs
trades that break your limits. Python does the math; Claude does not make the decision. Orders go only to a Korea
Investment & Securities paper-trading account, and each buy needs three approvals. Standard library only: nothing to
pip install.

It is a Korean-market port of [Jakeschincariol/day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill)
(MIT, US stocks only), on Korean rules: session hours, tick sizes, the ±30% daily price limits, transaction tax,
and exchange warnings and halts.

![Offline demo: real output of the eight steps and the one-card view on three synthetic stocks](docs/demo.en.gif)

**Try it without keys.** Three synthetic stocks, no network, no API keys, about 30 seconds (a minute on a machine with few cores). The scripts print Korean;
`--en` adds an English summary after each step.

```bash
git clone https://github.com/sinkytiger/day-trader-skill-kr.git && cd day-trader-skill-kr && python krcommon/demo.py --en
```

Or try it in the browser with nothing installed: the button opens a GitHub Codespace and runs the demo when it starts
(needs a GitHub account; personal accounts get a monthly free allowance).

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/sinkytiger/day-trader-skill-kr?quickstart=1)

**Or just look at the results.** [sinkytiger.github.io/day-trader-skill-kr](https://sinkytiger.github.io/day-trader-skill-kr/) shows the demo's chart pages
(synthetic data): the eight steps, the one-card view, the lab with a forward test, and the CSV check below; the English version is at [/en/](https://sinkytiger.github.io/day-trader-skill-kr/en/). GitHub Actions
rebuilds them on every push to main.

**Check your own backtest.** If you tried several rules and kept the best one, this asks whether luck alone could have produced
it. One CSV is enough: dates in the first column, then one column of daily returns after costs for each rule. Any market works,
no keys are needed, and the script does not use the network.

Nothing to install: open **[Test your CSV](https://sinkytiger.github.io/day-trader-skill-kr/en/csv.html)** and pick the file. The same Python code runs inside your
browser and the file does not leave your device (the first run downloads the Pyodide runtime, about 6 MB, from cdn.jsdelivr.net).
Or use the command:

```bash
python trader-kr-lab/csvcheck.py yourfile.csv --en
```

Put `trader-kr-lab/example-returns.csv` in place of yourfile.csv to run twelve synthetic rules whose true mean is zero. The best one
shows a Sharpe ratio of 1.80 a year, and the verdict is still that this cannot be told apart from luck (part of the output):

```text
   rule         daily mean    Sharpe    active days    Holm p
   rule_05         +0.106%     +1.80            249     0.433
   Romano-Wolf            Does any rule pass a joint test?        none                largest t +1.75, cut-off +2.60
   Harvey-Liu haircut     How much do all the tries cut Sharpe?   92% off             +1.80 to +0.15 a year (Holm)
Verdict: This cannot be told apart from luck. That is not proof of no edge: even a true Sharpe of 3.4 is missed about 2 times in 10 at this length, and a smaller one more often.
```

Blank cells count as days off. `--unit pct` reads 1 as 1%, `--equity` reads equity curves instead of returns, `--bench NAME` subtracts
one column from every rule, and `--tried N` gives the total number of rules you tried, dropped ones included. The file cannot show whether costs are taken out.

**Install in Claude Code.**

```
/plugin marketplace add sinkytiger/day-trader-skill-kr
/plugin install day-trader-skill-kr@day-trader-skill-kr
```

**It tells you when nothing is left after costs.** The day-trade lab picks rules on earlier sessions and scores them
on later ones, after costs. Sixteen long-term rules were written down before testing them on KRX daily data since 2010
(delisted stocks included). After correcting for multiple tests, none could be said to beat holding the top 300 stocks
by market cap, weighted by market cap (price returns, dividends left out). The day-trading tests used Toss Securities
minute bars, which may only be used for the account holder's own trading, so those results are not published. The
sixteen rules ship in `/trader-kr-invest`, so you can rerun each one against that benchmark with your own KRX key.

> Education and tooling, not financial advice. Most people who day trade lose money.

## What the demo prints

These are the step summaries (the `EN:` lines) of one `python krcommon/demo.py --en` run, copied as printed: one per
step, one for the forward test at the end of step 8 and one for the one-card view.
In the terminal each one follows the Korean output of its step; the GIF above shows both.

```text
EN: Scanner: 1 of 3 synthetic stocks closed a 5-minute bar above the 15-minute opening range by
    10:15. SYN001 at 30,450 (range 29,900 to 30,300). A list of charts that match a rule, not a list
    of stocks to buy.

EN: Entry timer: signal at 10:15, 30,450. The 10:10 bar closed above the range high 30,300. No order
    was placed.

EN: Exit plan, made before buying: stop 30,100 (opening-range midpoint), target 31,150 (2R), out by
    15:15 win or lose. Risk 350 won a share; reward:risk 2.00, or 1.50 after the 0.015% commission
    and the 0.20% sell tax.

EN: Time machine: the rest of the day (61 five-minute bars to 15:20) replayed 10,000 times, each bar
    drawn from the same time of day in the last 60 sessions. Target first 23.0%, stop first 61.2%,
    neither 15.8%. Average R after costs -0.273. At 2R the target has to come first in 33% of the
    replays that touch either side to break even; here it is 27%. The same rule on the past 61
    sessions: 49 signals, 12 targets, 35 stops.

EN: Position size: 119 shares (3,623,550 won at 30,450). The most one trade may lose is 50,000 won,
    fees, tax and the order book included; at the stop this one would lose about 49,893 won. A
    proposal only: nothing was sent.

EN: Risk check: PASS. It checks the stock's status (exchange warnings, volatility interruptions,
    halts), the entry window (09:15 to 14:50), the per-trade and daily limits and whether costs eat
    too much of the risk. Loss at the stop 49,893 won against a 50,000 won limit. A PASS is not an
    order: a buy still needs your "yes" in chat and Claude Code's approval card, and only the
    paper-trading broker sends it.

EN: Journal: bought at 30,500 (10:15; the plan said 30,450), sold at 31,150 at 12:46 (target). The
    report counts late entries, stops not honored, missed flat-by times and what the costs took. One
    trade, won or lost, says nothing about whether the rule is good.

EN: Strategy lab: 48 opening-range rules on 2 stocks and 62 sessions. Each round picks the best rule
    on 30 sessions and scores it on the next 10. Out of sample: 24 trades, average R after costs
    -0.295 (95% CI -0.671 to +0.119). Over the whole period, rules with a positive average after
    costs: 0 of 48; significant after the Holm correction: 0. The prices are a seeded random walk,
    so this is the right answer: nothing is left after costs.
    At a glance (the verdict uses the first two lines; the rest is for reference)
    Did the picked rules make money later?  cannot say         -0.295R (95% CI -0.671 to +0.119)
    Is any rule above zero overall?         none               48 rules: 0 above, 0 after Holm
    How much did costs take?                57% of the gains   -0.311R before, -0.535R after
    Did one half's pick earn on the other?  half or more lost  lost in 100%, PBO 28%
    Is the best Sharpe more than luck?      zero or below      chance above 0 is 0.0%, needs 95%
    Does any rule pass a joint test?        none               largest t -1.94, cut-off +3.36
    Does any rule beat not trading?         cannot say         p 1.000, needs 5% or less
    Is not trading ruled out as the best?   no                 37 of 48 rules also still in
    How much do all the tries cut Sharpe?   nothing to cut     best Sharpe a year is -3.27
    Would a real +0.2R edge be noticed?     mostly missed      62 sessions 22%, 250 sessions 85%
    Each test has a chart and a plain explanation in trader-kr/lab.en.html.

EN: Forward test: round 1 of the lab picked ORB15 mid-stop 1R cost-filter from data up to
    2026-09-08. The demo locks that rule the same evening and applies it only to later sessions
    (2026-09-09 to 2026-10-28): 15 trades. The verdict waits until 30 trades are in (the count was
    fixed at the lock).

EN: One card: the same data at 10:15, as when you ask Claude "오늘 장 봐 줘" (how does the market look
    today?). 1 candidate. SYN001 PASS: 119 shares, stop 30,100 / target 31,150, out by 15:15; of the
    replays that touched either side, 28% hit the target first (break-even 33%). No order was sent.
```

The synthetic data is a seeded random walk on weekdays minus the 2026 KRX holidays, so the numbers mean nothing
about any real stock. They are there to show
what each step checks. The GIF is drawn from this same run by `docs/make_demo_gif.py`, which needs Pillow; the skills
and the demo do not.

**What the lab checks.** The table looks at the result from ten sides, one method a line: walk-forward,
the Holm correction, costs, the probability of backtest overfitting (Bailey et al. 2017), the deflated Sharpe ratio
(Bailey and López de Prado 2014), the Romano-Wolf stepdown test (2005), Hansen's test for superior predictive ability (2005),
the model confidence set (Hansen, Lunde and Nason 2011), the Sharpe ratio haircut (Harvey and Liu 2015), and an edge planted
on purpose. The lines ask different things, so the lab does not count how many were passed.

- **"None" gets checked too.** It can mean there is no edge or that the data is too short to see one. With +0.2R a trade
  planted, the joint test noticed it in 22% of samples at 62 sessions and 85% at 250.
- **The test itself makes mistakes.** With no edge added, some rule still passes the joint test in 6.3% of 62-session samples
  (10,080 samples), a little over the 5% target. In v0.22.0 and v0.23.0 it was 9 to 10%, because the test kept using the
  original data's standard error on every redraw; it is now recomputed each time. The price is that it misses more real
  edges on short data: at 62 sessions it finds +0.3R a trade in 50% of samples, down from 60%.

The [lab page](https://sinkytiger.github.io/day-trader-skill-kr/en/lab.html) shows a chart for each test.

**The same results as charts.** The demo also writes `trader-kr-demo/trader-kr/report.html`, and the lab and the forward test of
the locked rule separately to `lab.html`; `--en` adds English copies, `report.en.html` and `lab.en.html`. The pages load no
outside fonts or scripts, so they open offline.

- **What is on them.** The price band of the replays, the R of each trade when the same rule is applied to past sessions and
  its target share (95% CI against break-even), the limit that set the share count, the risk check, the journal, and the
  lab's table with ten charts. Most charts also have a table view.
- **Reading them.** Hover a dot or bar, or tab to a chart and use the arrow keys, to see its numbers (on a phone, tap it).
  If your computer is set to dark mode, the charts turn dark too. On a phone, wide charts scroll sideways instead of
  shrinking until the text is unreadable.
- **Where the numbers come from.** Verdict sentences and 95% CIs are copied from the files each skill wrote (so the verdicts
  stay in Korean); the page only adds sums, counts, ratios, means per setting and chart titles. When one 5-minute bar
  touches both the stop and the target, its 1-minute bars decide which came first.
- **Example journal.** Journal trends (cumulative R after costs, rule breaks per week, what the costs took) need many trades,
  so the demo builds a synthetic journal from the 49 trades the time machine got by applying the same rule to past sessions,
  with six late entries, two ignored stops and one missed flat-by time mixed in on purpose.
- **Your own data.** Asking Claude "오늘 장 봐 줘" on live data writes `trader-kr/today/report.html` in the same layout.
  `python krcommon/htmlreport.py journal --en` draws your journal to `trader-kr/journal.html`, and
  `python krcommon/htmlreport.py lab --en` your lab results and locked rules to `trader-kr/lab.html`. All of these hold your
  own data, so keep them to yourself. A today page run from saved files is treated as market data and carries a do-not-share
  note, unless every file is marked synthetic (`"source": "synthetic"`).

In a Codespace, open the file and press Show Preview at the top right of the editor (the Live Preview extension is installed
with the Codespace).

[![Top of the demo's chart page in English: price band of the replays and which side was hit first (synthetic data)](docs/report.en.png)](https://sinkytiger.github.io/day-trader-skill-kr/en/)

## The seventeen skills

| Command | What it does |
| --- | --- |
| `/trader-kr-today` | Runs the skills below that fit the time of day. During the session: one card per candidate with signal, stop and target, size and PASS / BLOCK, plus replays for the first two that pass |
| `/trader-kr-scanner` | Opening-range breakouts, 20-day highs, flags and oversold bounces among the top 100 by trading value (or all stocks) |
| `/trader-kr-news` | New DART filings for the watchlist (scanner hits, plans, open trades), tagged. Marks preliminary earnings, rights issues and halts with `!`; shows each filing once. `market` lists `!` filings market-wide, `read` shows the full text with birth dates, addresses and phone numbers masked |
| `/trader-kr-insider` | Officer and major-shareholder ownership reports and the trade plans filed 30 days ahead, for the watchlist or the whole market. Reads reason, settlement date, quantity, price and plan window from the filing. Public reports, not inside information |
| `/trader-kr-earnings` | Quarterly sales, operating profit, net income and EPS from DART reports against the same quarter a year earlier. Q4 is derived from the annual report minus nine months; flags quarters where net income tops operating profit (often one-off gains), preliminary results newer than the last report and the next legal deadline |
| `/trader-kr-entry` | Tells you the moment a 5-minute bar closes above the opening-range high |
| `/trader-kr-exit` | Sets the stop and the target on the tick grid before you buy and shows reward:risk after costs |
| `/trader-kr-alerts` | Stop, target and flat-by alerts from the plan in one go, plus price, % move from the base price, time and market-open alerts, each fired once. Toss market hours and prices. Alerts never place orders |
| `/trader-kr-notes` | Weekly market-note data: ETFs for 24 countries, commodities and Korean ETFs; a US watchlist check (new SEC filings, P/E over the last four quarters); five years of statements for 20 study companies (SEC, DART, checked against Naver); pushed to your own Telegram. Keeps the previous numbers and stops if any source fails. No buy or sell calls |
| `/trader-kr-timemachine` | Replays the rest of the day 10,000 times from the last 60 sessions' 5-minute bars, and applies the same rule to past sessions (a 5-minute bar that touches both stop and target is settled with its 1-minute bars there; in the replays it counts as a stop, and how often that happened is printed) |
| `/trader-kr-budget` | How many shares to buy from your maximum loss, with commission and the sell tax counted |
| `/trader-kr-risk` | PASS / BLOCK: exchange warnings, volatility interruptions, halts, entries outside the window, limit breaches, risk too small for the costs |
| `/trader-kr-broker` | Paper orders on Korea Investment & Securities only. A buy needs a risk-check PASS, a "yes" in chat and a tool approval card. Rests a limit order at the target after the fill; `watch` guards the stop and the flat-by time |
| `/trader-kr-journal` | Logs real entries and exits and counts late entries, stops not honored, missed flat-by times and costs. Reads fills placed in the Toss app from your own account (read-only) and shows how far holdings are from their stops |
| `/trader-kr-lab` | Picks among 48 rules on 120 sessions and checks the pick on the next 20, with the Holm correction for luck, and reports the probability of backtest overfitting (PBO, CSCV) next to how often the pick lost, the deflated Sharpe ratio (DSR) and minimum track record length (MinTRL) of the best-looking rule, a Romano-Wolf stepdown test of the rules together, Hansen's test for superior predictive ability (SPA) of whether the best rule beats not trading, the model confidence set (MCS) of candidates that cannot be told apart from the best, and the Harvey-Liu Sharpe ratio haircut for the number of rules tried. With `--planted`, also counts how often it finds an edge planted on purpose. Can lock one rule and score only the sessions after the lock. `csvcheck.py` runs the same tests on your own CSV of daily returns, no keys needed |
| `/trader-kr-invest` | Sixteen strategies rebalanced monthly or quarterly (momentum, low volatility, small caps, 52-week highs, trend timing and more) on survivorship-free KRX daily data since 2010, against a cap-weighted top-300 benchmark after costs. `value.py` tests 17 value, quality and risk-flag rules on DART annual reports as they were filed at the time, dividends included, rebalanced each April; `value.py forward` locks rules now and scores only later months. Never prints what to buy now |
| `/trader-kr-masters` | Scores one company against 8 Graham, 7 Buffett and 6 Lynch criteria from DART annual reports (2015 on) and KRX market caps, with a thesis tracker. `implied.py` backs out what today's market cap assumes: P/E, P/B and yield bands, a reverse DCF, the required ROE. No buy or sell signals |

There is also an analyst subagent, `@agent-day-trader-skill-kr:trader-kr-analyst`, that runs the checklist, the
implied assumptions and the thesis check for one company and returns one page. It does not suggest buys, sells or
price targets and does not edit files itself (its tools are Bash, Read, Glob and Grep).

## What changed from the US original

| | US original | Korean port |
| --- | --- | --- |
| Intraday data | Yahoo 5-minute bars, 60 days (unofficial) | Toss Securities 1-minute bars grouped into 5-minute bars (domestic 1-minute bars from 2022-11-23) |
| Daily data | Yahoo daily | KRX Open API daily trading data (official exchange close). Without a key: Toss daily bars and a warning |
| Session | 09:30 to 16:00, 78 five-minute bars | Continuous trading 09:00 to 15:20, 76 five-minute bars. The 15:20 to 15:30 closing auction is not used for day-trade decisions |
| Default window | Entries 09:45 to 15:30, exit 15:55 | Entries 09:15 to 14:50, exit 15:15 |
| Prices | Cents | Tick sizes (1 won under 2,000 won up to 1,000 won from 500,000 won). Stops round down, targets round, between-tick entries round up |
| Price limits | None | ±30% of the base price. A target above the upper limit is refused; simulated prices are clipped |
| Costs | Not in P&L | Commission and the 0.20% sell tax in every maximum loss and reward:risk figure |
| Stock status | Stock or ETF check | Blocks investment warning, investment risk, short-term overheating, liquidation trading, VI, halts, preferred shares and ETFs. Blocks when the status cannot be fetched |
| Execution cost | None | Market-order fill, midpoint saving and stop slippage from the Toss order book, in size and maximum loss |
| Events | News headlines, SEC 8-K | DART filings only (no headlines) |
| Insider trades | US House members' periodic transaction reports | Officer and major-shareholder ownership reports and 30-day-ahead trade plans |
| Orders | Alpaca, IBKR (paper by default, bracket orders) | Korea Investment & Securities paper account only. Target as a resting limit order; the stop is watched by `broker.py watch` and sold at market |
| Record and test | None | Trade journal and walk-forward strategy lab |

## Keys and data

All keys are entered in your own terminal and stored outside the repo; never paste them into chat.
`python krcommon/keys.py status` shows which keys are set without printing them.

- **Toss Securities Open API** (`python krcommon/keys.py toss`, then `python krcommon/doctor.py`): intraday bars,
  quotes, market hours, order book, and read-only access to your own account for the journal. Create a client in the
  Toss web trading system (Settings > Open API) and allow your public IP. Apart from the token request, every Toss call
  in this repo is a GET; no script calls the Toss order, modify, cancel or conditional-order endpoints, and a test fails
  if one appears. Toss data may only be used for your own trading, so the cache stays in `trader-kr/` (gitignored) and all tests use synthetic data.
- **KRX Open API** (`python krcommon/keys.py krx`, optional): official daily closes for the pre-market scan and the
  long-term lab. The Toss daily close is the 20:00 after-market price on the alternative exchange (NXT), not the KRX
  close.
- **OpenDART** (`python krcommon/keys.py dart`, optional): same-day filing warnings, filings, earnings and annual
  reports.
- **Korea Investment & Securities paper trading** (`python krcommon/keys.py kis`, optional): only for
  `/trader-kr-broker`. The live-trading host is not in this repo.

Then copy `trader-kr-budget/config.example.json` to `trader-kr/config.json` and set your own numbers.
Python 3.8 or later; use `python3` on macOS and Linux.

## Orders: paper only, three approvals

`/trader-kr-broker` sends a buy only when the risk check passed that exact order today, you said "yes" to that one
order in chat (recorded word for word, valid for 10 minutes, once), and you allowed the tool call in Claude Code's
approval card. `"send_orders"` in `trader-kr/config.json` must also be `true`, and only you change it. That one "yes"
also covers the limit sell at the target for the filled shares and the market sell `watch` sends at the stop or the
flat-by time; every new buy needs a new "yes". `flatten` (sell a holding now) needs its own "yes" and the approval card.
Keep the approval card on with two `ask` rules in your own Claude Code settings (a plugin cannot ship permission rules):

```json
{
  "permissions": {
    "ask": [
      "Bash(*broker.py* place *)",
      "Bash(*broker.py* flatten *)"
    ]
  }
}
```

The stop is not held at the broker: `broker.py watch` sells at market when the price reaches the stop or the flat-by
time arrives. If `watch` is not running, the stop is not protected.

## Tests

```bash
python -m unittest discover -s tests -v
```

Offline, on synthetic stocks (`krcommon/synth.py`) and a fake Toss server (`tests/fake_toss.py`). GitHub Actions runs
the tests and the demo on Linux, Windows and macOS with Python 3.12, and on Linux with Python 3.8.

## Caveats

- **A simulation, not a forecast.** Replays reuse recent 5-minute bars. Earnings, filings, halts, VI auctions and
  limit-up or limit-down queues that are not in those bars cannot appear.
- **A stop is not a promise.** Gaps, crashes, limit-down and VI auctions can fill worse than the stop or not at all.
- **Taxes.** Gains on Korean listed stocks are usually untaxed for non-major shareholders, but the transaction tax is
  paid on every sale. Not tax advice.

The [Korean README](README.md) has the full setup steps, every changed rule and the file list. What changed in each
version is in [CHANGELOG.md](CHANGELOG.md), and [VERSIONING.md](VERSIONING.md) is a draft of what will stay the same
through every 1.x release (both in Korean, with a short English note).

## License

MIT. The original copyright notice is kept in [LICENSE](LICENSE). The thesis tracker is adapted from the thesis-tracker
skill in anthropics/financial-services (Apache-2.0); that part follows Apache-2.0. Sources and changes are in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); the full text is in [LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt).
