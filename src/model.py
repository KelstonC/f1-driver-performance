import arviz as az
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pymc as pm
import pytensor.tensor as pt

from config import ProjectPaths
from data import RaceResults

RANDOM_SEED = 42

rr = RaceResults(ProjectPaths)
rr.load_data("results")
rr.clean()
rr.factorize()
X = rr.collect()

coords = rr.coordinates
model_inputs = rr.to_rank_arrays()


# def rol_loglik(theta, order_idx, mask):
#     """
#     theta     : (n_competitors,) ability for each driver–team–season entry
#     order_idx : (n_races, max_field) int, competitor indices sorted by finish position (padded)
#     mask      : (n_races, max_field) bool, True where a real competitor sits
#     returns   : (n_races,) log-likelihood of each race's finishing order
#     """
#     th = theta[order_idx] # abilities in finishing order
#     th = pt.where(mask, th, -1e9) # padding: big negative, NOT -inf

#     # log Σ_{j>=i} exp(θ_j): reverse cumulative log-sum-exp, done stably
#     m = pt.max(th, axis=1, keepdims=True) # ability of leader (global leader across races)
#     rev = pt.exp(th - m)[:, ::-1] # reverse ability order; subtract ``m`` to avoid overflow in exp(.)
#     cs = pt.cumsum(rev, axis=1)[:, ::-1]
#     log_denom = pt.log(pt.where(mask, cs, 1.0)) + m 

#     return pt.sum(pt.where(mask, th - log_denom, 0.0), axis=1)
def rol_logp(value, theta, mask):
    """
    theta     : (n_competitors,) ability for each driver–team–season entry
    order_idx : (n_races, max_field) int, competitor indices sorted by finish position (padded)
    mask      : (n_races, max_field) bool, True where a real competitor sits
    returns   : (n_races,) log-likelihood of each race's finishing order
    """
    theta = pt.broadcast_to(theta, (value.shape[0], theta.shape[-1]))
    th = pt.take_along_axis(theta, value, axis=-1)   # abilities in finishing order

    th = pt.where(mask, th, -1e9) # padding: big negative, NOT -inf

    # log Σ_{j>=i} exp(θ_j): reverse cumulative log-sum-exp, done stably
    m = pt.max(th, axis=1, keepdims=True) # ability of leader (global leader across races)
    rev = pt.exp(th - m)[:, ::-1] # reverse ability order; subtract ``m`` to avoid overflow in exp(.)
    cs = pt.cumsum(rev, axis=1)[:, ::-1]
    log_denom = pt.log(pt.where(mask, cs, 1.0)) + m 

    return pt.sum(pt.where(mask, th - log_denom, 0.0), axis=1)


with pm.Model(coords=coords) as model:
    # driver = pm.Data("driver_idx", X["driver_idx"], dims="obs")
    # driver_season = pm.Data("driver_season_idx", X["driver_season_idx"], dims="obs")
    # team = pm.Data("constructor_idx", X["constructor_idx"], dims="obs")
    # team_season = pm.Data("constructor_season_idx", X["constructor_season_idx"], dims="obs")

    driver = pm.Data("driver_idx", model_inputs.competitors["driver_idx"], dims="competitor")
    driver_season = pm.Data("driver_season_idx", model_inputs.competitors["driver_season_idx"], dims="competitor")
    team = pm.Data("constructor_idx", model_inputs.competitors["constructor_idx"], dims="competitor")
    team_season = pm.Data("constructor_season_idx", model_inputs.competitors["constructor_season_idx"], dims="competitor")

    # Priors
    sigma_d = pm.HalfStudentT("sigma_d",  nu=3, sigma=2.5)
    sigma_ds = pm.HalfStudentT("sigma_ds", nu=3, sigma=2.5)
    sigma_t = pm.HalfStudentT("sigma_t",  nu=3, sigma=2.5)
    sigma_ts = pm.HalfStudentT("sigma_ts", nu=3, sigma=2.5)
    
    theta_d = pm.Normal("theta_d", 0, sigma_d, dims="driver")
    theta_ds = pm.Normal("theta_ds", 0, sigma_ds, dims="driver_season")
    theta_t = pm.Normal("theta_t", 0, sigma_t, dims="constructor")
    theta_ts = pm.Normal("theta_ts", 0, sigma_ts, dims="constructor_season")

    theta_c = pm.Deterministic(
        "theta_c",
        theta_d[driver] + theta_ds[driver_season] + theta_t[team] + theta_ts[team_season],
        dims="competitor"
    )

    pm.CustomDist(
        "finish_order", theta_c, model_inputs.mask,
        logp=rol_logp,
        observed=model_inputs.order_idx,
        signature="(c),(f)->(f)",
        dtype="int64",
        dims=("race", "slot"),
    )
    idata = pm.sample(random_seed=RANDOM_SEED)
    pm.compute_log_likelihood(idata)
 

print(az.summary(idata))

