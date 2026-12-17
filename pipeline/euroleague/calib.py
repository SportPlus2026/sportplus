"""Eurolega: taratura delle probabilità sulle partite passate dell'Eurolega (pipeline/euroleague/backtest.py).
Stessa forma della taratura NBA (model2.CAL): p = sigmoide(a + b·logit(curva) + c·logit(quota nelle ultime 20)).

Tarata su 231.264 casi (stagioni 2024-25, 2025-26 e 2026-27, tutte le linee dalla stimata in giù).
Verifica sulla seconda metà di questa stagione (taratura sul resto): previsto e reale entro 1–3 punti sui mercati
principali (fascia 50–85%). Le sicure invece NON tengono: sulle linee che i siti offrono (almeno metà della
proiezione) 116 giocate all'86% contro il 91% promesso; quindi per l'Eurolega non si pubblicano (SAFE_N = 0)."""
CAL: dict = {"pts": [-0.0984, 0.6141, 0.2502], "reb": [-0.2022, 0.8433, 0.205], "ast": [-0.227, 0.8105, 0.2499], "pr": [-0.1024, 0.65, 0.2308], "pa": [-0.0819, 0.634, 0.232], "ra": [-0.1864, 0.8321, 0.2123], "pra": [-0.0769, 0.6318, 0.2316], "stl": [-0.3579, 0.5837, 0.1483], "blk": [-0.481, 0.695, 0.3897], "sb": [-0.3026, 0.7142, 0.1798], "fga": [-0.144, 0.8636, 0.1693], "fgm": [-0.1825, 0.8245, 0.1986], "fg2a": [-0.1897, 0.8348, 0.2178], "fg2m": [-0.2078, 0.8208, 0.1982], "tpa": [-0.2425, 0.993, 0.1869], "tpm": [-0.3161, 0.758, 0.3602], "fta": [-0.2718, 0.4834, 0.4057], "ftm": [-0.3401, 0.5807, 0.3343]}
SAFE_MIN = 18.0
SAFE_N = 0          # sicure spente finché il test non le conferma
