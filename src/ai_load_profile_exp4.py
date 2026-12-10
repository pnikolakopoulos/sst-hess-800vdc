"""Experiment #4 load profiles (new module; ai_load_profile.py is frozen and only imported).

All profiles are CLOSED periodic profiles of the Exp #3 convention: n_per + 1 samples (n_per = T/dt), last sample == first
sample, so `run_experiment3_sim.tile_profile` (which drops the last sample) repeats them back-to-back without a seam.
Peak (incl. noise) never exceeds P_IT_MW. Random parts use fixed seeds from config.py.

  baseline()        Exp #1 sync-training profile (generate(), unchanged)
  async_training()  N clusters, each = baseline shape scaled to P_IT/N, circular random phase offsets, periodic OU jitter
  inference()       slow periodic filtered noise + request bursts, mean load = baseline mean, no checkpoints
  b2b_profile()     deterministic back-to-back checkpoint (drops) or step-up + checkpoint (mixed) stress profile
Units: MW and s.
"""
from __future__ import annotations

import numpy as np

import config as C
from ai_load_profile import LoadProfileConfig, _trapezoid, generate


def _n_per() -> int:
    return int(round(C.PROFILE_T_END_S / C.DT_S))


def _close(p_mw: np.ndarray, dt_s: float):
    """Append the first sample so the profile is closed: (t_s, p_mw) with n_per + 1 samples."""
    p_mw = np.append(p_mw, p_mw[0])
    return np.arange(len(p_mw)) * dt_s, p_mw


def periodic_noise_mw(n: int, dt_s: float, sigma_mw: float, tau_s: float, rng: np.random.Generator,
                      order: int = 1) -> np.ndarray:
    """Exactly periodic, zero-mean Gaussian noise of std sigma_mw over n samples, low-pass filtered with `order` cascaded
    first-order stages (order 1 = OU spectrum as in the Exp #1 jitter; order 2 = differentiable, smoother)."""
    spec = np.fft.rfft(rng.standard_normal(n))
    f_hz = np.fft.rfftfreq(n, dt_s)
    spec *= (1.0 + (2.0 * np.pi * f_hz * tau_s) ** 2) ** (-order / 2.0)
    spec[0] = 0.0
    x_mw = np.fft.irfft(spec, n)
    return x_mw / x_mw.std() * sigma_mw


def baseline():
    return generate(LoadProfileConfig())


def baseline_mean_mw() -> float:
    _, p_mw = baseline()
    return float(p_mw[:-1].mean())


def async_phase_offsets_s() -> np.ndarray:
    """Fixed-seed phase offsets [s] of the clusters, rejection sampled so that every circular pairwise separation
    is >= ASYNC_MIN_PHASE_SEPARATION_S. Cluster 0 has offset 0 (reference)."""
    rng = np.random.default_rng(C.ASYNC_PHASE_SEED)
    while True:
        off_s = np.concatenate(([0.0], rng.uniform(0.0, C.PROFILE_T_END_S, C.ASYNC_N_CLUSTERS - 1)))
        d_s = np.abs(off_s[:, None] - off_s[None, :])
        d_s = np.minimum(d_s, C.PROFILE_T_END_S - d_s)
        d_s[np.diag_indices_from(d_s)] = np.inf
        if d_s.min() >= C.ASYNC_MIN_PHASE_SEPARATION_S:
            return off_s


def async_training():
    """4 x (P_IT/4) asynchronous training clusters. Each cluster: Exp #1 shape with every level scaled to P_IT/N
    (base, burst, checkpoint, clip at its own rating), shifted circularly by its offset; plus its own periodic jitter."""
    n, dt_s = _n_per(), C.DT_S
    p_cl_it_mw = C.P_IT_MW / C.ASYNC_N_CLUSTERS
    shape_cfg = LoadProfileConfig(p_it_mw=p_cl_it_mw, base_mw=C.LOAD_BASE_FRAC * p_cl_it_mw,
                                  step_up_mw=C.LOAD_STEP_UP_FRAC * p_cl_it_mw,
                                  checkpoint_drop_mw=C.LOAD_CHECKPOINT_DROP_FRAC * p_cl_it_mw, jitter_pct=0.0)
    _, shape_mw = generate(shape_cfg)
    shape_mw = shape_mw[:n]
    offsets_s = async_phase_offsets_s()
    total_mw = np.zeros(n)
    for i, off_s in enumerate(offsets_s):
        p_mw = np.roll(shape_mw, int(round(off_s / dt_s)))
        rng = np.random.default_rng(C.ASYNC_JITTER_SEED_BASE + i)
        sigma_mw = C.LOAD_JITTER_PCT_OF_BASE / C.PCT * shape_cfg.base_mw
        p_mw = np.minimum(p_mw + periodic_noise_mw(n, dt_s, sigma_mw, C.LOAD_JITTER_TAU_S, rng), p_cl_it_mw)
        total_mw += p_mw
    total_mw = np.minimum(total_mw, C.P_IT_MW)
    return _close(total_mw, dt_s)


def inference():
    """Inference load: slow filtered noise + request bursts (smooth trapezoids), no synchronized checkpoint.
    The mean over one period equals the Sync-training baseline mean (same average-load level); peak <= P_IT."""
    n, dt_s = _n_per(), C.DT_S
    t_s = np.arange(n) * dt_s
    rng = np.random.default_rng(C.INFER_SEED)
    shape_mw = periodic_noise_mw(n, dt_s, C.INFER_NOISE_SIGMA_FRAC_OF_IT * C.P_IT_MW, C.INFER_NOISE_TAU_S, rng,
                                 order=C.INFER_NOISE_FILTER_ORDER)
    starts_s = rng.uniform(0.0, C.PROFILE_T_END_S, C.INFER_BURST_COUNT)
    amps_mw = rng.uniform(*C.INFER_BURST_AMP_FRAC_RANGE_OF_IT, C.INFER_BURST_COUNT) * C.P_IT_MW
    durs_s = rng.uniform(*C.INFER_BURST_DURATION_S_RANGE, C.INFER_BURST_COUNT)
    for s_s, a_mw, d_s in zip(starts_s, amps_mw, durs_s):
        pulse = _trapezoid(t_s, 0.0, d_s, C.INFER_BURST_EDGE_S)             # pulse at t = 0, then circular shift
        shape_mw += a_mw * np.roll(pulse, int(round(s_s / dt_s)))
    p_mw = baseline_mean_mw() + shape_mw - shape_mw.mean()
    p_mw = np.minimum(p_mw, C.P_IT_MW)
    p_mw += baseline_mean_mw() - p_mw.mean()                                # restore the mean after the (rare) clip
    assert p_mw.max() <= C.P_IT_MW
    return _close(p_mw, dt_s)


def b2b_profile(kind: str):
    """Deterministic stress profile on the base load (no jitter), dt = DT_S.
      'drops' : N checkpoint drops (-LOAD_CHECKPOINT_DROP_FRAC x P_IT for LOAD_CHECKPOINT_DURATION_S), gap B2B_GAP_S
      'mixed' : N x [step-up (+LOAD_STEP_UP_FRAC x P_IT, LOAD_STEP_UP_DURATION_S), gap, checkpoint drop, gap]
    Lead-in B2B_LEAD_IN_S and tail B2B_TAIL_S at the base load."""
    assert kind in ("drops", "mixed")
    base_mw = C.LOAD_BASE_FRAC * C.P_IT_MW
    drop_mw = C.LOAD_CHECKPOINT_DROP_FRAC * C.P_IT_MW
    up_mw = C.LOAD_STEP_UP_FRAC * C.P_IT_MW
    events, t0_s = [], C.B2B_LEAD_IN_S                      # (start_s, duration_s, signed amplitude_mw)
    for _ in range(C.B2B_N_EVENTS):
        if kind == "mixed":
            events.append((t0_s, C.LOAD_STEP_UP_DURATION_S, up_mw))
            t0_s += C.LOAD_STEP_UP_DURATION_S + C.B2B_GAP_S
        events.append((t0_s, C.LOAD_CHECKPOINT_DURATION_S, -drop_mw))
        t0_s += C.LOAD_CHECKPOINT_DURATION_S + C.B2B_GAP_S
    t_end_s = t0_s - C.B2B_GAP_S + C.B2B_TAIL_S
    n = int(round(t_end_s / C.DT_S)) + 1
    t_s = np.arange(n) * C.DT_S
    p_mw = np.full(n, base_mw)
    for s_s, d_s, a_mw in events:
        p_mw += a_mw * _trapezoid(t_s, s_s, d_s, C.LOAD_EDGE_TIME_S)
    assert p_mw.max() <= C.P_IT_MW
    return t_s, p_mw


def load_stats(t_s: np.ndarray, p_mw: np.ndarray) -> dict:
    """Profile statistics over one period (the closed last sample is excluded from mean / std)."""
    dt_s = float(t_s[1] - t_s[0])
    per_mw = p_mw[:-1]
    k_win = int(round(C.LOAD_RAMP_WINDOW_S / dt_s))
    return {"p_load_mean_mw": float(per_mw.mean()), "p_load_peak_mw": float(p_mw.max()),
            "p_load_min_mw": float(p_mw.min()), "p_load_std_mw": float(per_mw.std()),
            "p_load_swing_mw": float(p_mw.max() - p_mw.min()),
            "p_load_ramp_max_mw_per_s": float(np.abs(np.diff(p_mw)).max() / dt_s),
            "p_load_ramp_1s_max_mw_per_s": float(np.abs(p_mw[k_win:] - p_mw[:-k_win]).max() / C.LOAD_RAMP_WINDOW_S),
            "p_load_peak_to_it_frac": float(p_mw.max() / C.P_IT_MW)}


PROFILES = {C.BASELINE_PROFILE_NAME: baseline, "async_4x5mw": async_training, "inference": inference}

if __name__ == "__main__":
    for name, fn in PROFILES.items():
        t_s, p_mw = fn()
        print(name, len(t_s), load_stats(t_s, p_mw))
    print("offsets", async_phase_offsets_s())
