# Test suite

The tests call the real functions in `modules/` and `main.py` with small, hand-checkable data. They need no network, write only to a temp folder and open no browser.

## Run the tests

Run from the project root:

```bash
pip install -r requirements.txt
python -m pytest            # all tests, about 5 seconds
python -m pytest -x -q      # stop at the first failure
python -m pytest tests/test_optimizer.py -v
```

Coverage report:

```bash
python -m pytest --cov=modules --cov-report=html   # then open htmlcov/index.html
```

GitHub Actions runs the suite on every pull request and push to `main`, on Python 3.10 and 3.13 (`.github/workflows/tests.yml`).

## What each file covers

| File | Tests | What it proves |
|---|---|---|
| `test_data_loader.py` | 18 | PLZ become 5-digit strings, German number formats convert, exactly 200 cities are flagged top 200, geocoding drops unknown PLZ and leaves the caller's data unchanged |
| `test_customer_generator.py` | 6 | Generated customers hit the configured total, land on valid PLZ near their city (never scattered across Germany), and duplicate PLZ are merged |
| `test_optimizer.py` | 16 | Coverage matches a slow reference implementation, the decay curve, the solver picks the cheapest sufficient locations, each customer is counted once at the closest opened location, the CSV export |
| `test_validator.py` | 17 | Missing files, columns, rows and constraint keys stop the run; costs that bonuses wipe out and out-of-range config values are rejected |
| `test_visualizer.py` | 14 | PLZ shading switch (off, citizens, customers): only the configured one shows on opening, each colors by its own value and scale and has its own legend; one marker per opened location, legend totals, escaped city names, base map without API key and outside the switch |
| `test_main.py` | 13 | Constraint set input parsing, logging honours `config.LOGGING` |
| `test_pipeline.py` | 1 | End to end on small data: CSV, map popups and map legend report the same covered customers, and that number is every customer within reach of an opened location |

Shared fixtures live in `conftest.py`. `pytest.ini` puts the project root on the import path, so plain `pytest` works too.

## Add a test

Call the function under test with a small input and assert on its output. Use the `tmp_outputs` fixture whenever the code writes files, and `fake_pgeocode` when it geocodes.
