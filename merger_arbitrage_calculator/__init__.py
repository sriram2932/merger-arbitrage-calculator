"""Merger arbitrage spread calculator.

Sample data only. This is a learning model with simplified assumptions,
not financial advice and not connected to any live market.
"""

from .analysis import Analysis, analyse, rank
from .model import Deal, DealBook, load_deals

__all__ = ["Analysis", "Deal", "DealBook", "analyse", "load_deals", "rank"]
