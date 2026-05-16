"""
Generate a portfolio Excel template.
Run: python create_template.py
"""
import pandas as pd
from pathlib import Path

template_data = {
    "Ticker":     ["AAPL", "MSFT", "ASML.AS", "TSM",  "BRK-B", ""],
    "Shares":     [100,    50,    20,         30,    10,      0],
    "Cost_Basis": [180.00, 320.00, 680.00,    95.00, 380.00,  0],
    "Buy_Date":   ["2024-01-15", "2024-03-20", "2024-06-10",
                   "2024-08-05", "2024-11-12", ""],
    "Currency":   ["USD", "USD", "EUR", "USD", "USD", ""],
    "Category":   ["Core", "Core", "Core", "Satellite", "Core", ""],
    "Notes":      [
        "Replace with your own holdings",
        "Currency column accepts USD/EUR/SEK/HKD/...",
        "European listing example",
        "ADR example",
        "Core/Satellite is free-form text",
        "Add as many rows as you need",
    ],
}

df = pd.DataFrame(template_data)
output_path = Path(__file__).parent / "portfolio_template.xlsx"
df.to_excel(output_path, index=False, sheet_name="Holdings")
print(f"Template created: {output_path}")
print("Edit this file with your real holdings before running portfolio.py.")
print("Required columns: Ticker, Shares. All others optional but recommended.")
