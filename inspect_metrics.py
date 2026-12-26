
import pandas as pd

df = pd.read_csv("reports/model_comparison.csv")

print("\nMODEL COMPARISON")
print(df.to_string(index=False))

print("\nBEST MODEL FOR EACH TASK (PR-AUC)")

for task in df["task"].unique():
    subset = df[df["task"] == task]

    best = subset.loc[subset["pr_auc"].idxmax()]

    print("\nTask:", task)
    print("Best model:", best["model"])
    print("PR-AUC:", round(best["pr_auc"], 4))
    print("Precision:", round(best["precision"], 4))
    print("Recall:", round(best["recall"], 4))
    print("F1:", round(best["f1"], 4))
