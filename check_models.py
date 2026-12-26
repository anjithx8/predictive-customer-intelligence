
from pathlib import Path
import joblib

model_dir = Path("models")

if not model_dir.exists():
    print("Models folder not found!")
else:
    files = list(model_dir.glob("*.joblib"))

    print("Models found:", len(files))

    for file in sorted(files):
        print("\n-------------------------")
        print("File:", file.name)

        try:
            saved = joblib.load(file)

            print("Task:", saved.get("task"))
            print("Model:", type(saved.get("model")).__name__)
            print("Features:", saved.get("feature_columns"))

        except Exception as e:
            print("ERROR:", e)
