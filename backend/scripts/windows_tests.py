"""Run from backend with python -m scripts.windows_tests. Separate test server only."""
import os
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from pymongo import MongoClient


class Scratch:
    @pytest.fixture
    def tmp_path(self):
        path = Path.cwd().parents[1] / "work" / "test-tmp" / uuid4().hex
        path.mkdir(parents=True)
        return path.resolve()


if __name__ == "__main__":
    secondary = os.environ.get("COMPASS_TEST_SECONDARY") == "1"
    port = 27149 if secondary else 27139
    expected = "work/testdb2" if secondary else "work/testdb"
    uri = f"mongodb://127.0.0.1:{port}/css_compass_regression_test"
    with MongoClient(uri, serverSelectionTimeoutMS=3000) as client:
        root = Path(client.admin.command("getCmdLineOpts")["parsed"]["storage"]["dbPath"])
        if not root.is_absolute():
            root = Path.cwd().parent / root
        if root.resolve() != (Path.cwd().parents[1] / expected).resolve():
            raise SystemExit("Unexpected test storage. No changes made.")
    os.environ.update(MONGODB_URI=uri, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      OMP_NUM_THREADS="2", SEMANTIC_MODEL_ENABLED="false")
    sys.exit(pytest.main(["-q", "-p", "no:cacheprovider", "--tb=short", *sys.argv[1:]], plugins=[Scratch()]))
