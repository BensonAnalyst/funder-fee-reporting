"""Pull data from NetSuite with SuiteQL over the REST API, using token-based authentication.

Set these environment variables (create the integration record and access token in NetSuite
first, with a role that can only read the records you query):
    NS_ACCOUNT_ID, NS_CONSUMER_KEY, NS_CONSUMER_SECRET, NS_TOKEN_ID, NS_TOKEN_SECRET
"""
from __future__ import annotations

import csv
import os
from pathlib import Path

import requests
from requests_oauthlib import OAuth1

from .config import Config


class SuiteQLClient:
    def __init__(self, account_id: str, consumer_key: str, consumer_secret: str,
                 token_id: str, token_secret: str, page_size: int = 1000):
        host = account_id.lower().replace("_", "-")
        self.url = f"https://{host}.suitetalk.api.netsuite.com/services/rest/query/v1/suiteql"
        self.page_size = min(page_size, 1000)
        self.auth = OAuth1(
            client_key=consumer_key,
            client_secret=consumer_secret,
            resource_owner_key=token_id,
            resource_owner_secret=token_secret,
            signature_method="HMAC-SHA256",
            realm=account_id.upper(),
        )

    @classmethod
    def from_env(cls, page_size: int = 1000) -> "SuiteQLClient":
        missing = [k for k in ("NS_ACCOUNT_ID", "NS_CONSUMER_KEY", "NS_CONSUMER_SECRET",
                               "NS_TOKEN_ID", "NS_TOKEN_SECRET") if not os.getenv(k)]
        if missing:
            raise RuntimeError(f"Missing NetSuite credentials: {', '.join(missing)}")
        return cls(os.environ["NS_ACCOUNT_ID"], os.environ["NS_CONSUMER_KEY"],
                   os.environ["NS_CONSUMER_SECRET"], os.environ["NS_TOKEN_ID"],
                   os.environ["NS_TOKEN_SECRET"], page_size)

    def query(self, sql: str) -> list[dict]:
        """Run a SuiteQL query and return every row, following pagination."""
        rows, offset = [], 0
        while True:
            resp = requests.post(
                self.url,
                params={"limit": self.page_size, "offset": offset},
                json={"q": sql},
                headers={"Prefer": "transient", "Content-Type": "application/json"},
                auth=self.auth,
                timeout=120,
            )
            resp.raise_for_status()
            body = resp.json()
            for item in body.get("items", []):
                item.pop("links", None)
                rows.append(item)
            if not body.get("hasMore"):
                return rows
            offset += self.page_size


def extract(cfg: Config) -> dict[str, int]:
    """Write each configured SuiteQL query to data/raw/<name>.csv.

    Clients and attendance usually live in the case-management system, not NetSuite:
    drop those exports into data/raw as clients.csv and attendance.csv.
    """
    ns = cfg.settings["netsuite"]
    client = SuiteQLClient.from_env(ns.get("page_size", 1000))
    out = cfg.path("raw")
    out.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name, sql_file in ns["queries"].items():
        sql = Path(cfg.root / sql_file).read_text(encoding="utf-8")
        sql = "\n".join(line for line in sql.splitlines() if not line.strip().startswith("--"))
        rows = client.query(sql)
        if rows:
            with open(out / f"{name}.csv", "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
        counts[name] = len(rows)
    return counts
