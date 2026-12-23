"""Stage A read-only compatibility API. Historical model training is disabled."""

import math

from backend.config import settings

from .data.features import features
from .data.repository import Repository


class FeatureEngineer:
    extract_features = staticmethod(features)


class ModelLearner:
    model = None

    def train(self, *args, **kwargs):
        raise RuntimeError("Stage B disabled")


def sanitize_dict_for_json(v):
    if isinstance(v, dict):
        return {k: sanitize_dict_for_json(x) for k, x in v.items()}
    if isinstance(v, list):
        return [sanitize_dict_for_json(x) for x in v]
    return None if isinstance(v, float) and not math.isfinite(v) else v


class TradeMemory:
    def __init__(self, db_path=None, scope="sandbox:paper:stage-a-1"):
        self.db_path = str(db_path or settings.trade_db_path)
        self.repo = Repository(self.db_path, scope, settings.initial_cash)

    def get_statistics(self):
        with self.repo.tx(False) as db:
            n, w, p = db.execute(
                "SELECT count(*),avg(is_profitable),avg(profit_rate) FROM trades WHERE scope=? AND status='closed'",
                (self.repo.scope,),
            ).fetchone()
            return {
                "total_trades": n,
                "win_rate": 100 * (w or 0),
                "avg_profit_pct": 100 * (p or 0),
            }

    def get_open_positions(self):
        return [dict(p, ticker=m[4:]) for m, p in self.repo.snapshot()[0].items()]
