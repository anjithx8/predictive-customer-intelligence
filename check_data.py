
import pandas as pd
from pathlib import Path

file = Path("ml_data/temporal_training_data.csv.gz")

if not file.exists():
    print("Training dataset not found:", file)
else:
    df = pd.read_csv(file)

    print("Dataset shape:", df.shape)
    print("\nColumns:")
    print(df.columns.tolist())

    for col in [
        "label_purchase_intent",
        "label_conversion",
        "label_churn"
    ]:
        if col in df.columns:
            print("\n", col)
            print(df[col].value_counts())
