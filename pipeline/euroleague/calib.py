"""Eurolega: taratura delle probabilità sulle partite passate dell'Eurolega (pipeline/euroleague/backtest.py).
Stessa forma della taratura NBA (model2.CAL): p = sigmoide(a + b·logit(curva) + c·logit(quota nelle ultime 20))."""
CAL: dict = {}
SAFE_MIN = 20.0
