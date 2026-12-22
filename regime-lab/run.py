"""Run with Python 3.11+; standard library only."""
import argparse
import json
from regime_lab import providers, research, store


def main():
    parser = argparse.ArgumentParser(description='Read-only Polymarket research and paper trading')
    parser.add_argument('command', nargs='?', default='serve', choices=('serve','backfill','backtest','status'))
    args = parser.parse_args()
    config = json.loads((store.ROOT/'config.json').read_text())
    store.initialize()
    (store.ROOT/'reports').mkdir(exist_ok=True)
    if args.command == 'serve':
        from regime_lab.server import serve
        serve(config)
    elif args.command == 'backfill':
        result = providers.backfill(config,print)
        (store.ROOT/'reports'/'backfill.json').write_text(json.dumps(result,indent=2))
        print(json.dumps(result,indent=2))
    elif args.command == 'backtest':
        result,_ = research.run(config,print)
        print('Saved run '+result['run_id'])
        for asset,r in result['results'].items():
            print(asset+': '+r['status']+', '+str(r['eligible'])+' eligible windows')
    else:
        print(json.dumps(store.counts(),indent=2))


if __name__ == '__main__':
    main()
