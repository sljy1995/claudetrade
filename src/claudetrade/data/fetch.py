"""Fetch source data into immutable snapshots.

uv run python -m claudetrade.data.fetch yahoo --tickers AAPL MSFT --start 2005-01-01
uv run python -m claudetrade.data.fetch yahoo --universe config/universes/us_large_cap_static.yaml \
    --extra SPY --start 2000-01-01
uv run python -m claudetrade.data.fetch yahoo --crypto --name yahoo_crypto \
    --tickers BTC-USD ETH-USD --start 2014-09-01 --end 2026-12-26
uv run python -m claudetrade.data.fetch fred --series DGS10 CPIAUCSL UNRATE
uv run python -m claudetrade.data.fetch fred --market --name fred_market --series DTB3 BAA10Y
"""

from __future__ import annotations

import argparse
import json

from claudetrade.data.snapshots import SnapshotStore

DEFAULT_ROOT = "data/snapshots"


def main(argv=None):
    p = argparse.ArgumentParser(prog="claudetrade.data.fetch")
    p.add_argument("--root", default=DEFAULT_ROOT)
    sub = p.add_subparsers(dest="source", required=True)
    y = sub.add_parser("yahoo")
    g = y.add_mutually_exclusive_group(required=True)
    g.add_argument("--tickers", nargs="+")
    g.add_argument("--universe", help="universe YAML; tickers are its YF: members")
    y.add_argument("--extra", nargs="*", default=[], help="extra tickers, e.g. benchmarks")
    y.add_argument("--start", required=True)
    y.add_argument("--end")
    y.add_argument("--name", default="yahoo_us_equities")
    y.add_argument(
        "--crypto", action="store_true", help="UTC daily crypto bars (e.g. BTC-USD), no actions"
    )
    f = sub.add_parser("fred")
    f.add_argument("--series", nargs="+", required=True)
    f.add_argument("--name", default="alfred_macro")
    f.add_argument(
        "--market", action="store_true", help="daily market quotes (no vintages), next-day lag"
    )
    args = p.parse_args(argv)

    store = SnapshotStore(args.root)
    out = {}
    if args.source == "yahoo":
        from claudetrade.data.sources import yahoo

        tickers = list(args.tickers or [])
        if args.universe:
            from claudetrade.data.universe import Universe

            uni = Universe.from_yaml(args.universe)
            tickers = [s.split(":", 1)[1] for s in uni.members_df["security_id"].unique()]
        tickers = sorted(set(tickers) | set(args.extra))
        bars, actions = yahoo.fetch(tickers, args.start, args.end, crypto=args.crypto)
        meta = {
            "source": "yahoo",
            "tickers": tickers,
            "universe": args.universe,
            "start": args.start,
            "end": args.end,
            "calendar": "crypto_utc_365" if args.crypto else "us_equity",
            "flags": [] if args.crypto else sorted(yahoo.FLAGS),
        }
        out["bars"] = store.write(bars, "bars", args.name, meta).content_hash
        out["actions"] = store.write(actions, "actions", args.name, meta).content_hash
    else:
        from claudetrade.data.sources import fred

        obs = fred.fetch(args.series, market=args.market)
        src = "fred_market" if args.market else "alfred"
        out["observations"] = store.write(
            obs, "observations", args.name, {"source": src, "series": sorted(args.series)}
        ).content_hash
    print(json.dumps({"name": args.name, **out}, indent=2))


if __name__ == "__main__":
    main()
