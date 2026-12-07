"""AI training-cluster load profile on the 800 V DC bus, built from the 20 MW IT contract.

All levels are fractions of `config.P_IT_MW` (the contract IT power):
  * base load                 LOAD_BASE_FRAC * P_IT        (15.6 MW)
  * synchronous compute bursts +LOAD_STEP_UP_FRAC * P_IT   (+4 MW, 18 s) -> <= P_IT
  * checkpoint events          -LOAD_CHECKPOINT_DROP_FRAC * P_IT (-5 MW, 10 s) -> ~10.6 MW
  * band-limited jitter (fixed seed) on top, then clipped so max(P) <= P_IT.

Edges are fast but not ideal steps (default 20 ms linear rise/fall).
Units: MW and s (see CLAUDE.md); `generate` returns (t_s, p_load_mw).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

import config as cfgmod


@dataclass
class LoadProfileConfig:
    t_end_s: float = cfgmod.PROFILE_T_END_S
    dt_s: float = cfgmod.DT_S
    p_it_mw: float = cfgmod.P_IT_MW
    base_mw: float = cfgmod.LOAD_BASE_FRAC * cfgmod.P_IT_MW
    step_up_mw: float = cfgmod.LOAD_STEP_UP_FRAC * cfgmod.P_IT_MW
    step_up_duration_s: float = cfgmod.LOAD_STEP_UP_DURATION_S
    step_up_starts_s: tuple = cfgmod.LOAD_STEP_UP_STARTS_S
    checkpoint_drop_mw: float = cfgmod.LOAD_CHECKPOINT_DROP_FRAC * cfgmod.P_IT_MW
    checkpoint_duration_s: float = cfgmod.LOAD_CHECKPOINT_DURATION_S
    checkpoint_starts_s: tuple = cfgmod.LOAD_CHECKPOINT_STARTS_S
    edge_time_s: float = cfgmod.LOAD_EDGE_TIME_S
    jitter_pct: float = cfgmod.LOAD_JITTER_PCT_OF_BASE   # 1-sigma jitter, % of base load
    jitter_tau_s: float = cfgmod.LOAD_JITTER_TAU_S
    seed: int = cfgmod.SEED
    events: list = field(default_factory=list, init=False)


def _trapezoid(t_s: np.ndarray, start_s: float, pulse_duration_s: float, edge_time_s: float) -> np.ndarray:
    """Unit pulse with linear edges: 0 -> 1 at `start`, 1 -> 0 at `start+duration`."""
    rise_frac = np.clip((t_s - start_s) / edge_time_s, 0.0, 1.0)
    fall_frac = np.clip((t_s - (start_s + pulse_duration_s)) / edge_time_s, 0.0, 1.0)
    return rise_frac - fall_frac


def generate(cfg: LoadProfileConfig | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Return (t_s, p_load_mw) with max(p_load_mw) <= cfg.p_it_mw."""
    cfg = cfg or LoadProfileConfig()
    n = int(round(cfg.t_end_s / cfg.dt_s)) + 1
    t_s = np.arange(n) * cfg.dt_s
    p_mw = np.full(n, cfg.base_mw)

    cfg.events = []
    for start_s in cfg.step_up_starts_s:
        p_mw += cfg.step_up_mw * _trapezoid(t_s, start_s, cfg.step_up_duration_s, cfg.edge_time_s)
        cfg.events.append(("step_up", start_s, cfg.step_up_duration_s))
    for start_s in cfg.checkpoint_starts_s:
        p_mw -= cfg.checkpoint_drop_mw * _trapezoid(t_s, start_s, cfg.checkpoint_duration_s, cfg.edge_time_s)
        cfg.events.append(("checkpoint", start_s, cfg.checkpoint_duration_s))

    # Band-limited jitter: first-order filtered white noise (Ornstein-Uhlenbeck)
    if cfg.jitter_pct > 0:
        rng = np.random.default_rng(cfg.seed)
        a_frac = np.exp(-cfg.dt_s / cfg.jitter_tau_s)
        sigma_mw = cfg.jitter_pct / cfgmod.PCT * cfg.base_mw
        w_mw = rng.standard_normal(n) * sigma_mw * np.sqrt(1 - a_frac * a_frac)
        j_mw = np.empty(n)
        j_mw[0] = 0.0
        for k in range(1, n):
            j_mw[k] = a_frac * j_mw[k - 1] + w_mw[k]
        p_mw += j_mw
    # IT contract: absolute peak (including jitter) never exceeds P_IT
    p_mw = np.minimum(p_mw, cfg.p_it_mw)
    return t_s, p_mw


def duration_s(t_s: np.ndarray) -> float:
    """Profile duration = n_samples * dt (one definition everywhere)."""
    return float(len(t_s) * (t_s[1] - t_s[0]))


def stats(p_mw: np.ndarray) -> dict:
    return {"p_load_mean_mw": float(p_mw.mean()), "p_load_peak_mw": float(p_mw.max()),
            "p_load_min_mw": float(p_mw.min())}


if __name__ == "__main__":
    t_s, p_mw = generate()
    stats_mw = stats(p_mw)
    print(f"{len(t_s)} samples, dt={t_s[1]-t_s[0]:.3g} s, P_load: min {stats_mw['p_load_min_mw']:.2f} MW, "
          f"mean {stats_mw['p_load_mean_mw']:.2f} MW, max {stats_mw['p_load_peak_mw']:.2f} MW")
