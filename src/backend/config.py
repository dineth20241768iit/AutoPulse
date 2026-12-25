import os
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(os.path.dirname(BASE_DIR))
DATABASE_PATH = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "data", "carprice.db"))
# folder where the data pipeline saves its results
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(PROJECT_ROOT, "data", "processed"))
