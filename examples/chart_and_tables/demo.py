"""Run the QuantRig VIZ gallery with the original example output directory."""

from pathlib import Path

from quantrig_viz.gallery import (
    build_views, create_demo_data, gallery_html, main as run_gallery,
)

__all__ = ["build_views", "create_demo_data", "gallery_html", "main"]
OUTPUT = Path(__file__).resolve().parent / "output"


def main(argv=None):
    return run_gallery(argv, output=OUTPUT)


if __name__ == "__main__":
    main()
