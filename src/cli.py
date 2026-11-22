"""Mini A CLI — Notional system · self-directed practice."""
import argparse

def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m src.cli", description=__doc__)
    p.add_argument("command", choices=["passes", "schedule", "outage", "all"])
    p.add_argument("--config", default="config")
    p.add_argument("--out", default="out")
    args = p.parse_args(argv)
    print(f"[stub] {args.command}: config={args.config} out={args.out} (not implemented yet)")

if __name__ == "__main__":
    main()
