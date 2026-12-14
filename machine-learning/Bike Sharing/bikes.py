"""I'm hoping I interpreted the assignment correctly. The most recent presentation was on 
Wide and Deep NNs, so I took the 'wide_and_deep_adult' Python file on Canvas and edited all
the parameters to work with the bikes dataset instead. Doesn't make a lot of sense to use
Deep and Wide architecture on a small dataset, hence my skepticism here. The 'hour' dataset
probably would have worked better.
"""
import argparse
import copy
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch import nn
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from torch.utils.data import DataLoader, TensorDataset

# ----------------------------------------------------------------------------
# Column definitions
# ----------------------------------------------------------------------------
TARGET = "cnt"  # total bikes rented that day
DROP = ["instant", "dteday", "casual", "registered"]
NUMERIC = ["temp", "atemp", "hum", "windspeed"]  # already scaled 0-1 in the file
CATEGORICAL = ["season", "yr", "mnth", "holiday", "weekday", "workingday", "weathersit"]
# Bucketized numeric columns
TEMP_BINS = [0, 10, 15, 20, 25, 30, 45]
HUM_BINS = [-1, 40, 55, 70, 85, 101]
WIND_BINS = [0, 10, 15, 20, 25, 70]

CROSSES = [
    ("yr", "mnth"),                # each month's level in each year
    ("workingday", "weathersit"),  # riding in various weather
    ("season", "temp-bucket"),     # temperature vs season
    ("weathersit", "hum-bucket"),  # muggy / rainy vs. clear / dry
]


# ----------------------------------------------------------------------------
# Data loading
# ----------------------------------------------------------------------------
def load_bikes(path):
    """Return (features DataFrame, target ndarray of daily counts, dates ndarray)."""
    df = pd.read_csv(path)
    dates = df["dteday"].to_numpy()  # kept only to label the biggest misses in the report
    y = df[TARGET].astype(float).to_numpy()
    df = df.drop(columns=DROP + [TARGET])
    # These columns are numbers in the file but are really categories (month 12 isn't
    # "twice" month 6), so treat them as labels: embeddings in the deep part, one-hot in the wide part.
    for col in CATEGORICAL:
        df[col] = df[col].astype(int).astype(str)
    for col in NUMERIC:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    keep = df[NUMERIC].notna().all(axis=1).to_numpy()
    return df[NUMERIC + CATEGORICAL][keep].reset_index(drop=True), y[keep], dates[keep]


# ----------------------------------------------------------------------------
# Preprocessing: everything is fit on the training split only
# ----------------------------------------------------------------------------
def build_vocab(series, min_count):
    """Map each value seen at least min_count times to 1, 2, ...; index 0 is 'unseen/rare'."""
    counts = series.value_counts()
    return {v: i + 1 for i, v in enumerate(counts[counts >= min_count].index)}


def encode(series, vocab):
    return series.map(vocab).fillna(0).astype(np.int64).to_numpy()


class Preprocessor:
    def __init__(self, deep_min_count=2, wide_min_count=3):
        self.deep_min_count = deep_min_count
        self.wide_min_count = wide_min_count

    @staticmethod
    def _numeric(df):
        return df[NUMERIC].astype(float).to_numpy()

    @staticmethod
    def _wide_fields(df):
        """All sparse fields for the wide part: categoricals, buckets and crosses."""
        f = {c: df[c] for c in CATEGORICAL}
        f["temp-bucket"] = pd.cut(df["temp"] * 41, TEMP_BINS).astype(str)
        f["hum-bucket"] = pd.cut(df["hum"] * 100, HUM_BINS).astype(str)
        f["wind-bucket"] = pd.cut(df["windspeed"] * 67, WIND_BINS).astype(str)
        for a, b in CROSSES:
            f[f"{a} x {b}"] = f[a].astype(str) + " | " + f[b].astype(str)
        return f

    def fit(self, df, y):
        num = self._numeric(df)
        self.mean, self.std = num.mean(axis=0), num.std(axis=0) + 1e-6
        # The target is scaled too (to mean 0, std 1): counts in the thousands would make the
        # loss and gradients huge. Predictions are converted back to bikes with unscale().
        self.y_mean, self.y_std = float(y.mean()), float(y.std())
        self.deep_vocab = {c: build_vocab(df[c], self.deep_min_count) for c in CATEGORICAL}
        fields = self._wide_fields(df)
        self.wide_vocab = {n: build_vocab(s, self.wide_min_count) for n, s in fields.items()}
        # Each wide field gets its own block of rows in one shared weight table
        sizes = [len(v) + 1 for v in self.wide_vocab.values()]
        self.wide_offsets = np.concatenate([[0], np.cumsum(sizes)[:-1]])
        self.wide_size = int(sum(sizes))
        self.cat_cardinalities = [len(self.deep_vocab[c]) + 1 for c in CATEGORICAL]
        return self

    def transform(self, df, y):
        num = (self._numeric(df) - self.mean) / self.std
        cat = np.stack([encode(df[c], self.deep_vocab[c]) for c in CATEGORICAL], axis=1)
        fields = self._wide_fields(df)
        wide = np.stack(
            [encode(fields[n], self.wide_vocab[n]) + off
             for (n, off) in zip(self.wide_vocab, self.wide_offsets)], axis=1)
        y_scaled = (y - self.y_mean) / self.y_std
        return (torch.from_numpy(wide).long(), torch.from_numpy(cat).long(),
                torch.from_numpy(num).float(), torch.from_numpy(y_scaled).float())

    def unscale(self, y_scaled):
        """Model output (or scaled target) back to bikes per day."""
        return y_scaled * self.y_std + self.y_mean


# ----------------------------------------------------------------------------
# Model
# ----------------------------------------------------------------------------
def embedding_dim(cardinality):
    return int(min(16, max(2, round(1.6 * cardinality ** 0.56))))


class WideAndDeep(nn.Module):
    """mode = 'wide' | 'deep' | 'both'."""

    def __init__(self, wide_size, cat_cardinalities, n_numeric, hidden, dropout, mode="both"):
        super().__init__()
        self.mode = mode
        if mode in ("wide", "both"):
            # A linear model over one-hot features is a table of one weight per feature;
            # summing the looked-up weights is the same as one-hot @ weights.
            self.wide = nn.Embedding(wide_size, 1)
            nn.init.zeros_(self.wide.weight)
            self.wide_bias = nn.Parameter(torch.zeros(1))
        if mode in ("deep", "both"):
            dims = [embedding_dim(c) for c in cat_cardinalities]
            self.embeddings = nn.ModuleList(nn.Embedding(c, d) for c, d in zip(cat_cardinalities, dims))
            layers, width = [], sum(dims) + n_numeric
            for h in hidden:
                layers += [nn.Linear(width, h), nn.BatchNorm1d(h), nn.ReLU(), nn.Dropout(dropout)]
                width = h
            layers.append(nn.Linear(width, 1))
            self.deep = nn.Sequential(*layers)

    def forward(self, wide_idx, cat_idx, num):
        out = 0
        if self.mode in ("wide", "both"):
            out = out + self.wide(wide_idx).sum(dim=(1, 2)) + self.wide_bias
        if self.mode in ("deep", "both"):
            parts = [emb(cat_idx[:, i]) for i, emb in enumerate(self.embeddings)] + [num]
            out = out + self.deep(torch.cat(parts, dim=1)).squeeze(1)
        return out  # scaled bike count; Preprocessor.unscale turns it into bikes


# ----------------------------------------------------------------------------
# Training and evaluation
# ----------------------------------------------------------------------------
@torch.no_grad()
def predict(model, tensors, device, loss_fn=None, batch_size=4096):
    """Return (scaled predictions, scaled targets, loss) for a whole split."""
    model.eval()
    wide, cat, num, y = tensors
    preds = torch.cat([
        model(wide[i:i + batch_size].to(device), cat[i:i + batch_size].to(device),
              num[i:i + batch_size].to(device)).cpu()
        for i in range(0, len(y), batch_size)])
    loss = loss_fn(preds, y).item() if loss_fn is not None else None
    return preds.numpy(), y.numpy(), loss


def train_model(model, data, args, device, name, y_std):
    model.to(device)
    loss_fn = nn.MSELoss()
    wide_params = [p for n, p in model.named_parameters() if n.startswith("wide")]
    deep_params = [p for n, p in model.named_parameters() if not n.startswith("wide")]
    groups = []
    if wide_params:
        groups.append({"params": wide_params, "lr": args.wide_lr, "weight_decay": args.wide_decay})
    if deep_params:
        groups.append({"params": deep_params, "lr": args.lr, "weight_decay": 1e-5})
    optimizer = torch.optim.AdamW(groups)

    loader = DataLoader(TensorDataset(*data["train"]), batch_size=args.batch_size,
                        shuffle=True, drop_last=True)  # drop_last: BatchNorm needs batches > 1
    history, best_rmse, best_state, bad_epochs = [], float("inf"), None, 0
    for epoch in range(1, args.epochs + 1):
        model.train()
        total = 0.0
        for wide, cat, num, y in loader:
            wide, cat, num, y = (t.to(device) for t in (wide, cat, num, y))
            optimizer.zero_grad()
            loss = loss_fn(model(wide, cat, num), y)
            loss.backward()
            optimizer.step()
            total += loss.item() * len(y)
        train_loss = total / (len(loader) * args.batch_size)
        _, _, val_loss = predict(model, data["val"], device, loss_fn)
        # MSE on the scaled target x y_std^2 = MSE in bikes, so this is the RMSE in bikes per day
        val_rmse = val_loss ** 0.5 * y_std
        history.append({"train_loss": train_loss, "val_loss": val_loss, "val_rmse": val_rmse})
        if epoch == 1 or epoch % args.log_every == 0:
            print(f"  [{name:>5}] epoch {epoch:3d}  train loss {train_loss:.4f}  "
                  f"val loss {val_loss:.4f}  val RMSE {val_rmse:,.0f} bikes")
        if val_rmse < best_rmse - 1:  # count it as better only if it improves by over 1 bike
            best_rmse, best_state, bad_epochs = val_rmse, copy.deepcopy(model.state_dict()), 0
        else:
            bad_epochs += 1
            if bad_epochs >= args.patience:
                print(f"  [{name:>5}] early stop at epoch {epoch}: no validation gain for {args.patience} epochs "
                      f"(best val RMSE {best_rmse:,.0f})")
                break
    model.load_state_dict(best_state)  # restore the best epoch
    return history


def summarize(y, p):
    """Regression metrics in bikes per day (y and p are already unscaled)."""
    return {"rmse": float(np.sqrt(mean_squared_error(y, p))), "mae": mean_absolute_error(y, p),
            "r2": r2_score(y, p)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(Path(__file__).with_name("day.csv")),
                    help="path to day.csv (default: next to this script)")
    ap.add_argument("--epochs", type=int, default=500)
    ap.add_argument("--patience", type=int, default=50, help="early-stopping patience in epochs")
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-3, help="learning rate for the deep part")
    # Defaults are much smaller than the Adult script's (512 batch, 256-128-64 layers): this dataset
    # has 731 rows instead of ~48,000, so a big network or a fast-learning wide part just memorizes
    # the 511 training days. These values were picked by validation RMSE, not test.
    ap.add_argument("--wide-lr", type=float, default=1e-3, help="learning rate for the wide part")
    ap.add_argument("--wide-decay", type=float, default=1e-2, help="weight decay for the wide part")
    ap.add_argument("--hidden", type=int, nargs="+", default=[64, 32])
    ap.add_argument("--dropout", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--log-every", type=int, default=25, help="print progress every N epochs")
    ap.add_argument("--plot", action="store_true", help="save wide_deep_bikes_eval.png (needs matplotlib)")
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    # ---- data: 70 / 15 / 15 split, balanced across 2011 and 2012; preprocessing fit on train only
    X, y, dates = load_bikes(args.data)
    print(f"Loaded {len(X):,} days, {y.mean():,.0f} bikes per day on average "
          f"(range {y.min():,.0f}-{y.max():,.0f}), device = {device}")
    idx = np.arange(len(X))
    idx_tr, idx_rest = train_test_split(idx, test_size=0.30, stratify=X["yr"], random_state=args.seed)
    idx_val, idx_te = train_test_split(idx_rest, test_size=0.50, stratify=X["yr"].iloc[idx_rest],
                                       random_state=args.seed)
    X_tr, X_val, X_te = (X.iloc[i].reset_index(drop=True) for i in (idx_tr, idx_val, idx_te))
    y_tr, y_val, y_te = y[idx_tr], y[idx_val], y[idx_te]
    pre = Preprocessor().fit(X_tr, y_tr)
    data = {"train": pre.transform(X_tr, y_tr), "val": pre.transform(X_val, y_val),
            "test": pre.transform(X_te, y_te)}
    print(f"Split: {len(y_tr):,} train / {len(y_val):,} validation / {len(y_te):,} test days")
    print(f"Wide part: {pre.wide_size:,} one-hot and cross features | "
          f"Deep part: {len(CATEGORICAL)} embeddings + {len(NUMERIC)} numeric columns")

    # ---- train the three variants from the same seed so the comparison is fair
    results, preds_test, histories = {}, {}, {}
    for mode in ("wide", "deep", "both"):
        print(f"\nTraining {mode.upper() if mode != 'both' else 'WIDE & DEEP'}")
        torch.manual_seed(args.seed)
        model = WideAndDeep(pre.wide_size, pre.cat_cardinalities, len(NUMERIC),
                            args.hidden, args.dropout, mode)
        n_params = sum(p.numel() for p in model.parameters())
        start = time.time()
        histories[mode] = train_model(model, data, args, device, mode, pre.y_std)
        p_test, _, _ = predict(model, data["test"], device)
        p_test = pre.unscale(p_test)
        results[mode] = {"params": n_params, **summarize(y_te, p_test)}
        preds_test[mode] = p_test
        print(f"  [{mode:>5}] trained in {time.time() - start:.0f}s")

    # ---- report
    names = {"wide": "Wide only", "deep": "Deep only", "both": "Wide & Deep"}
    baseline = summarize(y_te, np.full_like(y_te, y_tr.mean()))
    print("\n" + "=" * 66)
    print(f"TEST SET RESULTS ({len(y_te):,} days). Errors are in bikes per day.")
    print("=" * 66)
    print(f"{'Model':<24}{'Params':>9}{'RMSE':>9}{'MAE':>9}{'R^2':>9}")
    print(f"{'Baseline (train mean)':<24}{'-':>9}{baseline['rmse']:>9,.0f}{baseline['mae']:>9,.0f}"
          f"{baseline['r2']:>9.3f}")
    for mode, r in results.items():
        print(f"{names[mode]:<24}{r['params']:>9,}{r['rmse']:>9,.0f}{r['mae']:>9,.0f}{r['r2']:>9.3f}")
    print("RMSE punishes big misses more; MAE is the typical miss; R^2 = share of the day-to-day "
          "variation explained (1 is perfect, 0 is no better than the baseline).")

    errors = preds_test["both"] - y_te
    worst = np.argsort(-np.abs(errors))[:5]
    print("\nWide & Deep: biggest misses on the test set (often storms, holidays or other events)")
    print(f"  {'date':<12}{'actual':>8}{'predicted':>11}{'error':>9}")
    for i in worst:
        print(f"  {dates[idx_te[i]]:<12}{y_te[i]:>8,.0f}{preds_test['both'][i]:>11,.0f}{errors[i]:>+9,.0f}")

    if args.plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
        for mode in results:
            axes[0].plot([h["val_rmse"] for h in histories[mode]], label=names[mode])
            axes[1].scatter(y_te, preds_test[mode], s=12, alpha=0.7,
                            label=f"{names[mode]} (R^2 {results[mode]['r2']:.3f})")
        axes[0].set(title="Validation RMSE", xlabel="epoch", ylabel="bikes per day")
        lims = [0, max(y_te.max(), max(p.max() for p in preds_test.values())) * 1.05]
        axes[1].plot(lims, lims, "k--", lw=0.8)
        axes[1].set(title="Test set: predicted vs actual", xlabel="actual bikes", ylabel="predicted bikes",
                    xlim=lims, ylim=lims)
        for ax in axes:
            ax.legend()
            ax.grid(alpha=0.3)
        fig.tight_layout()
        out = Path(__file__).with_name("wide_deep_bikes_eval.png")
        fig.savefig(out, dpi=150)
        print(f"\nSaved {out.name}")


if __name__ == "__main__":
    main()