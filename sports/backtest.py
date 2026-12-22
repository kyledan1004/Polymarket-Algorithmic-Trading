"""Replay one regulation-clock decision per game using public historical snapshots."""
import concurrent.futures
import datetime as dt
import hashlib
import json
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".cache"
CUTOFF = dt.datetime(2026, 12, 19, tzinfo=dt.timezone.utc).timestamp()
SPORTS = {"nba": ("basketball", 4, 180), "nhl": ("hockey", 3, 120)}
ALIASES = {"gs": "gsw", "sa": "sas", "ny": "nyk", "no": "nop", "utah": "uta",
           "wsh": "was", "nj": "njd", "tb": "tbl", "sj": "sjs", "la": "lak"}


def fetch(url, **params):
    if params:
        url += "?" + urlencode(params)
    path = CACHE / hashlib.sha256(url.encode()).hexdigest()
    if path.exists():
        return json.loads(path.read_text())
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={"User-Agent": "SportsResearch/1.0"}), timeout=15) as response:
                data = json.load(response)
            path.write_text(json.dumps(data))
            return data
        except OSError:
            if attempt == 2:
                raise
            time.sleep(1 + attempt)


def epoch(value):
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def inspect(game):
    league, day, event = game
    result = {"league": league, "date": day, "event": event["id"]}
    try:
        sport, period, target = SPORTS[league]
        teams = sorted(event["competitions"][0]["competitors"], key=lambda t: t["homeAway"] == "home")
        codes = [t["team"]["abbreviation"].lower() for t in teams]
        options = [codes, [ALIASES.get(c, c) for c in codes]]
        for pair in options:
            slug = "-".join([league, *pair, day])
            markets = fetch("https://gamma-api.polymarket.com/markets", closed="true", slug=slug)
            if markets:
                break
        if not markets:
            raise ValueError("unmatched slug")
        market = markets[0]
        result["slug"] = slug
        payouts = list(map(float, json.loads(market["outcomePrices"])))
        if sorted(payouts) != [0,1] or market["sportsMarketType"] != "moneyline" or not market["closed"]:
            raise ValueError("unresolved moneyline")
        summary = fetch(f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/summary", event=event["id"])
        for play in sorted((p for p in summary["plays"] if p.get("wallclock")), key=lambda p:p["wallclock"]):
            if play["period"]["number"] != period:
                continue
            parts = play["clock"]["displayValue"].split(":")
            clock = sum(float(v)*60**i for i,v in enumerate(reversed(parts)))
            remaining = 1200-clock if league=="nhl" else clock
            if target-30 <= remaining <= target:
                entry = int(epoch(play["wallclock"]))
                break
        else:
            raise ValueError("missing game-clock trigger")
        prices = []
        timestamps = []
        for token in market["positionIds"]:
            page = fetch("https://data-api.polymarket.com/v2/prices-history", token_id=token,
                         start=entry-180, end=entry, bucket_seconds=60)
            usable = [p for p in page["data"] if p["resolution_seconds"]==60 and
                      entry-120 <= p["timestamp"] <= entry-60]
            if not usable:
                raise ValueError("missing recent completed price bucket")
            point = max(usable,key=lambda p:p["timestamp"])
            prices.append(float(point["price"]))
            timestamps.append(point["timestamp"])
        if len(prices)!=2 or any(not 0<p<1 for p in prices) or abs(sum(prices)-1)>.10:
            raise ValueError("invalid paired prices")
        side = prices.index(max(prices))
        fee = market["feeSchedule"]["rate"] if market["feesEnabled"] else 0
        if fee and market["feeSchedule"].get("exponent")!=1:
            raise ValueError("unsupported fee")
        result.update(entry=entry, remaining=remaining, quote=prices[side], quotes=prices,
                      quote_times=timestamps, side=json.loads(market["outcomes"])[side],
                      won=payouts[side], resolved=epoch(market["closedTime"]), fee=fee)
    except Exception as exc:
        result["excluded"] = str(exc)
    return result


def evaluate(rows):
    results = []
    for league in SPORTS:
        for threshold in (.75,.8,.85):
            eligible = [r for r in rows if r["league"]==league and "entry" in r and r["quote"]>=threshold]
            prior = [r for r in eligible if r["resolved"]<CUTOFF]
            later = sorted((r for r in eligible if r["entry"]>=CUTOFF),key=lambda r:r["entry"])
            # Estimate the favorite's historical excess win probability, shrunk toward zero.
            adjustment = sum(r["won"]-r["quote"] for r in prior)/(20+len(prior))
            cash = 1000
            pending = []
            trades = 0
            unit_pnl = 0
            for r in later:
                cash += sum(pay for when,pay in pending if when<=r["entry"])
                pending = [(when,pay) for when,pay in pending if when>r["entry"]]
                ask = min(1,r["quote"]+.01)
                cost = ask+r["fee"]*ask*(1-ask)
                unit_pnl += r["won"]-cost
                probability = min(1,max(0,r["quote"]+adjustment))
                fraction = max(0,(probability-cost)/(1-cost)) if cost<1 else 0
                stake = cash*min(.01,.25*fraction)
                if stake:
                    trades += 1
                    cash -= stake
                    pending.append((r["resolved"],stake/cost*r["won"]))
            results.append(dict(league=league,threshold=threshold,train=len(prior),test=len(later),
                                wins=sum(r["won"] for r in later),one_share_pnl=round(unit_pnl,4),
                                probability_adjustment=adjustment,kelly_trades=trades,
                                kelly_pnl=round(cash+sum(pay for _,pay in pending)-1000,4)))
    return results


if __name__=="__main__":
    CACHE.mkdir(exist_ok=True)
    games=[]
    for league,(sport,_,_) in SPORTS.items():
        for d in range(16,22):
            day=f"2026-12-{d}"
            board=fetch(f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/scoreboard",dates=day.replace("-",""))
            games.extend((league,day,e) for e in board["events"] if e["status"]["type"]["completed"])
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        rows=list(pool.map(inspect,games))
    report={"games":rows,"results":evaluate(rows)}
    (ROOT/"results.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report["results"],indent=2))
