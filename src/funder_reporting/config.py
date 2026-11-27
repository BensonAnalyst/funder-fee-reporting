"""Load the YAML config and expose the subsidy rule used everywhere."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Config:
    settings: dict
    programmes: dict
    funders: dict
    root: Path = ROOT

    def path(self, key: str) -> Path:
        return self.root / self.settings["paths"][key]


def load_config(root: Path = ROOT) -> Config:
    def read(name: str) -> dict:
        with open(root / "config" / name, encoding="utf-8") as fh:
            return yaml.safe_load(fh)

    return Config(
        settings=read("settings.yaml"),
        programmes=read("subsidy_tiers.yaml")["programmes"],
        funders=read("funders.yaml")["funders"],
        root=root,
    )


def subsidy_pct(programme_cfg: dict, pchi: float | None) -> float | None:
    """Return the subsidy rate for a household income, or None if income is unknown.

    Tiers are ordered; each max_pchi is inclusive and null means "and above".
    """
    if pchi is None:
        return None
    for tier in programme_cfg["tiers"]:
        if tier["max_pchi"] is None or pchi <= tier["max_pchi"]:
            return float(tier["subsidy_pct"])
    return 0.0


def expected_subsidy(programme_cfg: dict, pchi: float | None) -> float | None:
    pct = subsidy_pct(programme_cfg, pchi)
    if pct is None:
        return None
    return round(programme_cfg["gross_monthly_fee"] * pct, 2)
