# Test suite package (English version)

This package holds a test suite with 75 tests across 9 categories, and everything you need to run it.

## Files

The package has three files:

```
test_suite_package/
├── requirements.txt              ← Install dependencies
├── quick_start_en.md             ← Setup guide
└── test_suite_final_en.py        ← 75 tests (copy to ./tests/)
```

### requirements.txt

One dependencies file, for a 1-command install. It also supports HTML coverage reports:

```
Core data processing: pandas, numpy
Optimization: scikit-learn, pulp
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

- 75 tests in 9 test classes
- Critical Fix #3 validation tests
- end-to-end integrity checks
- fixtures for test data
- full English documentation

## Get started in 2 minutes

### Step 1: Install dependencies
```bash
pip install -r requirements.txt
```

### Step 2: Copy the test file
```bash
cp test_suite_final_en.py ./tests/test_suite_final.py
```

### Step 3: Run all tests
```bash
pytest tests/test_suite_final.py -v
```

Expected output:
```
======================== 75 passed in 2.34s ========================
```

## Generate an HTML coverage report

```bash
pytest tests/test_suite_final.py --cov=modules --cov-report=html
```

Then open `htmlcov/index.html` in your browser.

## Test categories

The 75 tests fall into 9 categories:

| Category | Tests | Purpose |
|----------|-------|---------|
| Data Loader | 8 | German format handling, including the decimal comma (1.234,56) |
| Customer Generator | 5 | Duplicate aggregation (PLZ) |
| Optimizer Coverage | 5 | Distance & reachability |
| **Export Results** | **8** | **Fix #3 validation** |
| **End-to-End Integrity** | **9** | **4900 = 4900 check** |
| Data Consistency | 3 | Pipeline flow |
| Validator | 2 | Schema validation |
| Data Types | 3 | Type correctness |
| Visualizer | 2 | Choropleth data |

## 3 critical tests

These three tests must pass.

### 1. Fix #3 validation
```bash
pytest tests/test_suite_final.py::TestOptimizerExportResults::test_customers_served_lte_customers_reachable -v
```
**Must pass:** customers_served ≤ customers_reachable

### 2. Data integrity (4900 = 4900)
```bash
pytest tests/test_suite_final.py::TestEndToEndCustomerCountIntegrity::test_customer_generation_matches_fixture -v
```
**Must pass:** no data loss through the pipeline

### 3. Reachability
```bash
pytest tests/test_suite_final.py::TestOptimizerCoverage::test_coverage_calculation_all_customers_reachable -v
```
**Must pass:** all customers have reachable locations

## Common commands

```bash
# Run all tests
pytest tests/test_suite_final.py -v

# Run with timing
pytest tests/test_suite_final.py -v --durations=10

# Only show failures
pytest tests/test_suite_final.py -q

# Generate coverage report
pytest tests/test_suite_final.py --cov=modules --cov-report=html

# Debug specific test
pytest tests/test_suite_final.py::TestOptimizerExportResults -vv

# Stop on first failure
pytest tests/test_suite_final.py -x
```

## Expected performance

| Metric | Value |
|--------|-------|
| Total tests | 75 |
| Expected runtime | 2-3 seconds |
| Code coverage | ~85% |
| Installation time | < 2 minutes |

## Troubleshooting

- **Installation issues:** see the troubleshooting section in `quick_start_en.md`.
- **Test failures:** run with `-vv --tb=short` for details.

---

**Version:** 2.0 English  
**Date:** 2026-01-16  
**Status:** Ready to use
