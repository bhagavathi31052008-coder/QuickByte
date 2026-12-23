from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
SUBMISSION = ROOT / "08_Final_Submission"
SUBMISSION.mkdir(parents=True, exist_ok=True)

orders = pd.read_csv(ROOT / "02_Cleaned_Data" / "QuickBite_Orders_Clean.csv")
restaurants = pd.read_csv(ROOT / "01_Raw_Data" / "p2_restaurants.csv")
riders = pd.read_csv(ROOT / "01_Raw_Data" / "p2_riders.csv")

source = orders.merge(
    restaurants[["restaurant_id", "city"]],
    on="restaurant_id",
    how="left",
    validate="many_to_one",
).merge(
    riders[["rider_id", "vehicle_type"]],
    on="rider_id",
    how="left",
    validate="many_to_one",
)
source = source.rename(columns={"city": "restaurant_city"})

source.to_csv(SUBMISSION / "Pivot_Source.csv", index=False)
print(f"Prepared pivot source: {len(source):,} rows x {len(source.columns)} columns")
