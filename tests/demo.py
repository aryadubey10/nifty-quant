"""Builds the public demo: the real simulator and the real engine, on invented companies and prices.

    uv run python tests/demo.py demo.html

It needs no download and no account. Real prices may not be republished, so the demo has none."""
import sys
import tempfile
from datetime import date
from pathlib import Path

from made_up import COMPANIES, LAST, PROJECT, build_world, made_up_config
from quant.dataset import open_dataset
from quant.simexport import add_check, build_data, build_page


def build_demo(out: Path) -> Path:
    with tempfile.TemporaryDirectory() as folder:
        data = open_dataset(made_up_config(), LAST, build_world(Path(folder)))
        doc = build_data(data, date(2021, 6, 15), LAST, f"made up by a random number generator, for {len(COMPANIES)} companies that do not exist")
        add_check(doc, data)
    doc["made_up"] = True
    out.parent.mkdir(parents=True, exist_ok=True)
    return build_page(doc, PROJECT / "sim", PROJECT / "vendor/lightweight-charts/lightweight-charts.standalone.production.js", out)


if __name__ == "__main__":
    print(f"Written: {build_demo(Path(sys.argv[1] if len(sys.argv) > 1 else 'demo.html').resolve())}. Every price in it is made up.")
