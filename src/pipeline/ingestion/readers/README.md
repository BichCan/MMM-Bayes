# Ingestion Readers Package

Modular file readers for the MMM ingestion pipeline supporting CSV, TSV, modern Excel (.xlsx), and Apache Parquet (.parquet).

---

## 1. Supported Formats

| Extension | Reader Class | Engine / Backend | Special Capabilities |
|---|---|---|---|
| `.csv`, `.tsv`, `.txt` | `CSVReader` | `pandas` + `chardet` | Auto-encoding detection with fallback cascade (`[detected, utf-8, utf-8-sig, latin-1]`), UTF-8 BOM stripping. |
| `.xlsx` | `ExcelReader` | `openpyxl` | Multi-sheet support, sheet listing via `list_sheets()`. |
| `.parquet` | `ParquetReader` | `pyarrow` | Column projection (`columns=[...]`) for fast I/O and low memory footprint. |

> [!NOTE]
> Legacy `.xls` (Excel 97-2003) is intentionally **not** supported. Users must convert legacy workbooks to `.xlsx` first.

---

## 2. Usage Examples

### a. Read CSV with Auto-Encoding
```python
from src.pipeline.ingestion.readers import CSVReader

reader = CSVReader("data/raw/weekly_spend.csv")
df = reader.read()
print(df.head())
```

### b. Read CSV with Forced Encoding
```python
from src.pipeline.ingestion.readers import CSVReader

reader = CSVReader("data/raw/legacy_latin1.csv")
df = reader.read(encoding="latin-1", sep=";")
```

### c. Read Specific Excel Sheet
```python
from src.pipeline.ingestion.readers import ExcelReader

reader = ExcelReader("data/raw/marketing_plan.xlsx")
sheets = reader.list_sheets()
print("Available sheets:", sheets)

df = reader.read(sheet_name="Q4_Spend")
```

### d. Read Parquet with Column Selection
```python
from src.pipeline.ingestion.readers import ParquetReader

reader = ParquetReader("data/raw/large_events.parquet")
df = reader.read(columns=["date", "channel", "spend", "conversions"])
```

### e. Use Factory Function (`get_reader`)
```python
from src.pipeline.ingestion.readers import get_reader

reader = get_reader("data/raw/any_dataset.parquet")
# Automatically chooses ParquetReader
df = reader.read_cached()  # Re-uses memory cache on repeated calls
```

---

## 3. Migration Guide from `loader.py`

`loader.py` is now deprecated and serves as a backward-compatible wrapper.

**Before:**
```python
from src.pipeline.ingestion.loader import load_csv

df = load_csv("data/raw/spend.csv")
```

**After (Recommended):**
```python
from src.pipeline.ingestion.readers import CSVReader

df = CSVReader("data/raw/spend.csv").read()
```
*or dynamically:*
```python
from src.pipeline.ingestion.readers import get_reader

df = get_reader("data/raw/spend.csv").read()
```
