# Test suite package (English version)

The `tests/` folder holds a test suite with 85 tests, and the guides to run it.

## Files

The folder has four files. The dependencies are in `requirements.txt` in the project root.

```
tests/
├── README.md                     ← This overview
├── quick_start.md                ← Setup guide
├── test_suite.py                 ← 85 tests
└── tests_readme.md               ← Complete documentation
```

### requirements.txt

One dependencies file, for a 1-command install. It also supports HTML coverage reports:

```
Core data processing: pandas, numpy
Optimization: pulp
Geocoding: pgeocode
Visualization: folium, branca
Distance calculations: scikit-learn
Excel support: openpyxl
Testing: pytest
Coverage reports: coverage
```

### quick_start.md

The English quick start guide covers:

- installation steps
- running tests
- understanding output
- common commands
- troubleshooting
- next steps

### test_suite.py

The complete English test suite, ready to run:

- 85 tests: 77 in 18 test classes, plus 2 parametrized functions with 4 cases each
- Critical Fix #3 validation tests
- end-to-end integrity checks
- fixtures for test data
- full English documentation

## Get started in 2 minutes

### Step 1: Install dependencies
```bash
pip install -r requirements.txt
```

### Step 2: Run all tests

Run this from the project root, because the tests import `config` and `modules` from there:

```bash
python -m pytest tests/test_suite.py -v
```

The run collects 85 tests:
```
collected 85 items
```

## Generate an HTML coverage report

```bash
python -m pytest tests/test_suite.py --cov=modules --cov-report=html
```

Then open `htmlcov/index.html` in your browser.

## Test categories

The 85 tests fall into 18 test classes and 2 parametrized functions:

| Test class or function | Tests | Purpose |
|----------|-------|---------|
| `TestDataLoader` | 8 | German format handling, including the decimal comma (1.234,56) |
| `TestCustomerGenerator` | 5 | Duplicate aggregation (PLZ) |
| `TestOptimizerCoverage` | 5 | Distance & reachability |
| `TestOptimizerDeduplication` | 2 | Overlap resolution (`resolve_customer_overlap`) |
| **`TestExportResults`** | **7** | **Fix #3 validation** |
| **`TestE2EIntegrity`** | **9** | **4900 = 4900 check** |
| `TestDataConsistency` | 3 | Pipeline flow |
| `TestValidator` | 2 | Schema validation |
| `TestDataTypes` | 3 | Type correctness |
| `TestVisualizer` | 2 | Map creation |
| `TestVisualizerChoropleth` | 2 | Choropleth data |
| `test_plz_formatting_parametrized` | 4 | PLZ formatting |
| `test_distance_weight_decay_parametrized` | 4 | Weight decay by distance |
| `TestEdgeCases` | 4 | Edge cases and boundary conditions |
| `TestIntegration` | 2 | Several modules combined |
| `TestPerformanceQuality` | 2 | Performance |
| `TestSolverOutputTracking` | 6 | Solver output structure and counts |
| `TestExportIntegrityTracking` | 6 | CSV export keeps all data |
| `TestVisualizerInputValidation` | 4 | Map receives the exported data |
| `TestDataFlowIntegrityChain` | 5 | Solver → export → map |

## 3 critical tests

These three tests must pass.

### 1. Fix #3 validation
```bash
python -m pytest tests/test_suite.py::TestExportResults::test_fix3_customers_served_lte_reachable -v
```
**Must pass:** customers_served ≤ customers_reachable

### 2. Data integrity (4900 = 4900)
```bash
python -m pytest tests/test_suite.py::TestE2EIntegrity::test_e2e_4900_equals_4900 -v
```
**Must pass:** no data loss through the pipeline

### 3. Reachability
```bash
python -m pytest tests/test_suite.py::TestOptimizerCoverage::test_coverage_calculation_all_customers_reachable -v
```
**Must pass:** all customers have reachable locations

## Common commands

```bash
# Run all tests
python -m pytest tests/test_suite.py -v

# Run with timing
python -m pytest tests/test_suite.py -v --durations=10

# Only show failures
python -m pytest tests/test_suite.py -q

# Generate coverage report
python -m pytest tests/test_suite.py --cov=modules --cov-report=html

# Debug specific test
python -m pytest tests/test_suite.py::TestExportResults -vv

# Stop on first failure
python -m pytest tests/test_suite.py -x
```

## Expected performance

| Metric | Value |
|--------|-------|
| Total tests | 85 |
| Expected runtime | 2-3 seconds |
| Code coverage | ~85% |
| Installation time | < 2 minutes |

## Troubleshooting

- **Installation issues:** see the troubleshooting section in `quick_start.md`.
- **Test failures:** run with `-vv --tb=short` for details.

---

**Version:** 2.0 English  
**Date:** 2026-01-16  
**Status:** Ready to use
