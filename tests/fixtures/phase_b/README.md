# Phase B fixtures

The SQLite fixture in `seed_incidents.py` creates deterministic synthetic incidents across eight cameras and four lifecycle states. The browser smoke test uses a temporary SQLite file, a generated Viewer account, and a generated evidence image. The frame benchmark runs YOLO inference on the checked-in `recordings/input/sample_short.mp4` using local weights.

The fixtures contain no camera credentials or live recordings from the pilot host.
