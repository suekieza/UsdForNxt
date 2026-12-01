"""Compatibility entry point for the asset assembly command."""

from usd_for_nxt.asset_workflow import assemble_asset, inspect_stage, main

__all__ = ["assemble_asset", "inspect_stage", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
