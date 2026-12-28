### Changed

- **Test suite runs across CPU cores when pytest-xdist is installed.** The dev extra now includes `pytest-xdist` and `conftest.py` enables it automatically, cutting the commit gate's full suite from about seven minutes to about one. CI, which installs only `pytest`, keeps running the suite serially.
