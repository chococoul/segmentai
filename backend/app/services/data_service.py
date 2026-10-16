from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent

CSV_PATH = BASE_DIR / "malibaara_modele_test_complet.csv"

def load_data():
    return pd.read_csv(CSV_PATH)