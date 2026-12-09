import duckdb

from api.logger import log
from api.settings import API_DATA_PATH

try:
    db = duckdb.connect(str(API_DATA_PATH / "api.db"), read_only=True)

except Exception as e:
    print("ERROR: not able to load data")
    log.error(e)
