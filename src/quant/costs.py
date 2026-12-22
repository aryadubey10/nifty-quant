"""What one delivery order costs, in rupees."""
from __future__ import annotations

from enum import Enum

from . import ETF
from .config import Config


class Side(Enum):
    BUY = "BUY"
    SELL = "SELL"


class Kind(Enum):
    STOCK = "stock"
    EQUITY_ETF = "equity_etf"


def kind_of(cid: str) -> Kind:
    return Kind.EQUITY_ETF if cid == ETF else Kind.STOCK


def charge_rate(side: Side, kind: Kind, cfg: Config) -> float:
    c = cfg.costs
    rate = (c.nse_txn + c.sebi) * (1 + c.gst)
    if kind is Kind.STOCK:
        rate += c.stt_stock
    elif side is Side.SELL:
        rate += c.stt_etf_sell
    if side is Side.BUY:
        rate += c.stamp_buy
    return rate


def delivery_charges(side: Side, kind: Kind, value: float, cfg: Config) -> float:
    """One order, one company, one day."""
    flat = cfg.costs.dp_per_sell if side is Side.SELL else 0.0
    return value * charge_rate(side, kind, cfg) + flat
