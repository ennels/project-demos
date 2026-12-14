# Bike Sharing: Wide & Deep Networks

AICC 210 · Machine Learning · Fall 2026

Predicts bike rentals in Washington, D.C. from weather and calendar data with a Wide & Deep network (Cheng et al., 2016). Each script trains three models on the same split, so you can see what each part adds: wide only, deep only, and both together.

- `bikes.py` predicts the count for each **day** (731 rows).
- `wide_and_deep_hour.py` predicts the count for each **hour** (17,379 rows) and can compare against gradient-boosted trees.

## Approach

1. **Wide part** — a linear model over one-hot features and hand-made cross features, such as hour × working day. It learns specific combinations.
2. **Deep part** — an embedding for each categorical column, joined with the numeric columns and passed through a small MLP. It can generalize to combinations it has not seen.
3. **Joint model** — prediction = wide output + deep output, trained together with mean squared error.
4. **Leakage** — `casual` and `registered` add up to the target, so both are dropped.
5. **Split** — 70/15/15 train/validation/test, balanced across the two years. The hourly script splits by whole days. A random split of hours would let the model fill in 9am from 8am and 10am of the same day.
6. **Training** — early stopping on validation RMSE. The hourly script models log(1 + count).

## Results

One run of each script with the default settings (seed 42, CPU). Errors are in bikes.

Daily, test set of 110 days:

| Model | Parameters | RMSE | MAE | R² |
|---|---|---|---|---|
| Baseline (training mean) | – | 1,832 | 1,493 | 0.000 |
| Wide only | 120 | 611 | 484 | 0.889 |
| Deep only | 4,607 | 532 | 411 | 0.916 |
| Wide & Deep | 4,727 | 576 | 445 | 0.901 |

Hourly, test set of 2,622 hours:

| Model | Parameters | RMSE | MAE | R² |
|---|---|---|---|---|
| Baseline (training mean) | – | 180.0 | 140.6 | 0.000 |
| Wide only | 357 | 55.3 | 33.2 | 0.905 |
| Deep only | 14,785 | 50.7 | 31.4 | 0.921 |
| Wide & Deep | 15,142 | 45.7 | 27.7 | 0.936 |
| Boosted trees | – | 45.2 | 27.0 | 0.937 |

What I take from this:

- On the daily data, Wide & Deep is worse than the deep part alone. I expected that: 731 rows is a small dataset for this architecture.
- On the hourly data, Wide & Deep is the best of the three networks. The hour × working day cross is the kind of pattern the wide part is for: sharp commute peaks on working days, one midday hump on weekends.
- Boosted trees match it. The gap of 0.5 bikes per hour comes from one run, so it does not show that one is better.
- The biggest miss in both runs is 2012-11-23, the day after Thanksgiving. The data marks it as a normal working day, so the model predicted one.

![Hourly evaluation](wide_deep_hour_eval.png)

![Daily evaluation](wide_deep_bikes_eval.png)

## Run

```
pip install -r requirements.txt
python bikes.py --plot
python wide_and_deep_hour.py --compare --plot
```

`--plot` saves the figure next to the script. `--compare` adds the boosted trees. With uv: `uv run bikes.py --plot`.

## Credits

- **Starting point** — my instructor's Wide & Deep script for the Adult Census dataset, a yes/no classifier. These scripts port it to regression on bike counts, with new columns, buckets, and cross features.
- **AI help** — I used Claude as a coding assistant for the port and for the hourly version.
- **Data** — the UCI Bike Sharing dataset (`day.csv`, `hour.csv`). See `dataset_readme.txt`. Citation: Fanaee-T, H. and Gama, J., "Event labeling combining ensemble detectors and background knowledge", *Progress in Artificial Intelligence* (2013).
