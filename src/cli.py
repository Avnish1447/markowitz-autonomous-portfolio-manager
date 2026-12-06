"""One-command CLI entrypoint for simulation, verification, and dashboard generation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.market.clients import generate_50_clients, load_clients, save_clients
from src.market.data_feed import MarketDataFeed
from src.market.generator import generate_market_data
from src.market.universe import get_universe_map, infer_universe_from_tickers, load_universe
from src.reporting.dashboard import generate_dashboard
from src.simulation.engine import SimulationEngine


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Autonomous Multi-Agent Portfolio Management System")
    parser.add_argument("--market-data", default="data/market_data.csv", help="Path to historical market CSV")
    parser.add_argument("--clients", default="data/clients_50.json", help="Path to client profiles JSON")
    parser.add_argument("--universe", default=None, help="Optional path to custom asset universe JSON")
    parser.add_argument("--output", default="output", help="Directory for simulation artifacts")
    parser.add_argument("--days", type=int, default=504, help="Trading days if generating default market data")
    args = parser.parse_args(argv)

    if args.days < 1:
        print(f"ERROR: --days must be >= 1 (got {args.days})", file=sys.stderr)
        return 2

    market_path = Path(args.market_data)
    clients_path = Path(args.clients)

    if not market_path.exists():
        generate_market_data(days=args.days, output_path=market_path)
    if not clients_path.exists():
        save_clients(generate_50_clients(), clients_path)

    clients = load_clients(clients_path)
    feed = MarketDataFeed.from_csv(market_path)
    if args.universe:
        universe = load_universe(args.universe)
    else:
        universe = infer_universe_from_tickers(feed.tickers, get_universe_map())

    engine = SimulationEngine(clients=clients, feed=feed, universe=universe, output_dir=args.output)
    summary = engine.run()
    dash_path = generate_dashboard(args.output, summary)

    print(json.dumps(summary, indent=2))
    print(f"\nInteractive dashboard written to: {dash_path}")

    if summary["executed_compliance_breaches"] > 0:
        print("ERROR: Compliance breach invariant violated!", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
