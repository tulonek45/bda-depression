import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path
# pymc and bambi compile error fix
import pymc as pm
if not hasattr(pm, "compile_pymc"):
    pm.compile_pymc = None
import preliz as pz

from src.config import DatasetConfig, CONFIG_PATH
from src.evaluation_io import FIGURE_DIR
from src.load import load_df, prepare_df, prepare_model_df
from src.models import MODELS, build_model, get_priors

"""Run prior predictive checks for the configured models."""

# Plot probability density curves for the priors, image to PDF format
def plot_prior_densities(out_dir: Path) -> None:
    # get prior hyperparameters from M2 that includes all four prior types
    # example: mu=-2.2 -> logit^-1(-2.2) ≈ 10% baseline rate
    priors = get_priors("M2")
    intercept_args = priors["Intercept"].args
    linear_args = priors["common"].args
    sleep_sq_args = priors["I(sleep_c ** 2)"].args
    cluster_sd_args = priors["1|stratum_psu"].args["sigma"].args

    # convert to preliz
    prior_intercept = pz.Normal(mu=intercept_args["mu"], sigma=intercept_args["sigma"])
    prior_linear = pz.Normal(mu=linear_args["mu"], sigma=linear_args["sigma"])
    prior_sleep_sq = pz.Normal(mu=sleep_sq_args["mu"], sigma=sleep_sq_args["sigma"])
    prior_cluster_sd = pz.Exponential(lam=cluster_sd_args["lam"])

    fig, axes = plt.subplots(1, 4, figsize=(13, 3.8))

    prior_intercept.plot_pdf(ax=axes[0])
    axes[0].set_title("Baseline Intercept\nNormal(-2.2, 0.75)")

    prior_linear.plot_pdf(ax=axes[1])
    axes[1].set_title("Linear predictors\nNormal(0, 0.5)")

    prior_sleep_sq.plot_pdf(ax=axes[2])
    axes[2].set_title("Quadratic Sleep (sleep_c**2)\nNormal(0, 0.1)")

    prior_cluster_sd.plot_pdf(ax=axes[3])
    axes[3].set_title("Hierarchical Cluster SD (1 | stratum_psu)\nExponential(1)")

    # fix plot by removing legends
    for ax in axes:
            ax.get_legend().remove()

    # save and plot
    axes[0].set_ylabel("Density")
    plt.tight_layout()
    out_dir.mkdir(parents=True, exist_ok=True)
    plot_path = out_dir / "preliz_prior_predictive.png"
    plt.savefig(plot_path, dpi=150)
    plt.close(fig)
    print(f"Preliz plots created: {plot_path}")



def run_prior_checks() -> None:
    config = DatasetConfig.from_file(CONFIG_PATH)
    df = prepare_df(load_df(config), config)
    model_df = prepare_model_df(df, config)

    # dummy values for keeping the prior check not seeing the real outcomes
    df_x = model_df.drop(
        columns=["y", "depression_binary", "depression_status_int", "phq_score"],
        errors="ignore",
    ).copy()
    df_x["y"] = np.arange(len(df_x)) % 2

    plot_prior_densities(FIGURE_DIR)

    fig, axes = plt.subplots(1, len(MODELS), figsize=(13, 3.8), sharex=True, sharey=True)

    # sample from priors of each model
    for i, name in enumerate(MODELS):
        # use the dummy df_x
        model = build_model(name, df_x)
        idata = model.prior_predictive(draws=500, random_seed=42)
        sim_prev = idata.prior_predictive["y"].values.mean(axis=-1).ravel()
        mean_prev = sim_prev.mean()
        lo, hi = np.quantile(sim_prev, [0.05, 0.95])
        print(f"{name}: mean prior P(y=1) = {sim_prev.mean():.3f} (90% CI: [{lo:.3f}, {hi:.3f}])")

        # figure for the combined effect of parameters for each model
        axes[i].hist(sim_prev, bins=25, color="steelblue", edgecolor="white")
        axes[i].axvline(mean_prev, color="black", linestyle="--", label=f"Mean = {mean_prev:.3f}")
        axes[i].set_title(f"{name} Prior Predictive")
        axes[i].set_xlabel("Simulated depression rate")
        axes[i].legend()

    axes[0].set_ylabel("Number of simulations")
    plt.tight_layout()
    ppc_path = FIGURE_DIR / "prior_predictive_prevalence.png"
    plt.savefig(ppc_path, dpi=150)
    plt.close(fig)
    print(f"Prior predictive prevalence plot saved: {ppc_path}")

if __name__ == "__main__":
    run_prior_checks()