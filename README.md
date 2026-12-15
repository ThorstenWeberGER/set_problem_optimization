![Set Coverage Optimizer: where to open a store. A binary linear program picks the fewest locations that serve 90% of 90,000 simulated customers across Germany, with 3 constraint sets and 9 validation checks. The right side shows the project's real output map: customer density per postal code, the opened store locations with their catchment circles, and the Moderate constraint set](docs/hero-banner.png)

# Set Coverage Optimizer: where to open a store?

    Optimizing store locations using linear programming and geospatial analytics

## Project overview

This pet project solves a classical facility location problem. A real-world business problem from a recent internship inspired it, along with my love for data, optimization and visualization.

    Min-Max-Problem: How can we serve most customers with as few outlets as possible?

I built the solution for real-world use. It:

- simulates 90,000 customers across Germany from real-world postal code and city data, plus geocoding
- supports diverse constraints and multiple constraint sets, so you can model different scenarios
- finds optimal outlet locations with linear programming (PuLP) and geospatial analytics
- delivers results as interactive maps (Folium) and CSV files with location data

**Key outcome:** an automated recommendation tool for business scenario analysis.

The business case has two parts:

* Serving more customers generates more revenue.
* Every location you don't open avoids a large investment.

## Example business question

> "What is the minimum number of stores required to serve 90% of customers within 50 km?"

The system answers this automatically, including:

* Locations
* Coverage metrics
* Visual explanation

## Tech stack

The project runs on:

* Python 3.10+ (CI tests 3.10 and 3.13)
* PuLP (Linear Optimization)
* Pandas, NumPy
* Scikit-learn (distance calc)
* Folium (geospatial visualization)
* pgeocode (PLZ geocoding)
* Logging + custom validation framework

**Runtime:** almost all of a run is the PuLP solver. In a test run (December 2026, 4-core cloud machine), all three constraint sets took 16 minutes: Conservative 14.5, Moderate 1.5, Aggressive a quarter of a minute. Solver time depends on the generated customers, so it varies between runs: in a second run, Aggressive alone took 8 minutes. Everything else takes under a minute.

## Quick start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the system

```bash
python main.py
```

### 3. System workflow

<img src="collaterals/workflow.png" width="400" alt="Workflow: validate input files, load and clean city data, load or generate customers, ask for constraints, create maps, open results in the browser">

## Configuration (config.py)

### Key parameters

These are the main business parameters:

```python
OPTIMIZATION = {
    'service_level': 0.90,  # 90% of customers must be covered
    # ...
}

CUSTOMER_GENERATION = {
    'total_customers': 90000,
    # ...
}

CONSTRAINT_SETS = [
    {
        'name': 'Conservative',
        'max_distance_km': 100.0,
        'decay_start_km': 90.0,
        'cost_top_city': 0.8,
        'cost_standard': 1.0,
    },
    # 'Moderate' and 'Aggressive' follow, with the same keys
]
```

Change values and add new constraint sets to run different business scenarios.

Two more settings matter for day-to-day use:

* `CUSTOMER_GENERATION['force_regenerate']`: `True` makes new customers every run, `False` reuses `results/customers.csv`.
* `MAP['tiles']`: the base map. The default, OpenStreetMap, needs no key. The grey `CartoDB Positron` now needs an API key from Carto.
* `MAP['plz_shading']`: which postal-code shading the map shows when it opens: `'off'`, `'citizens'` or `'customers'`. Radio buttons in the map switch between all three.

The app checks all settings at startup and stops with a clear message if a value is out of range.

## Optimization logic

Each run follows these steps:

1. Generate or load customers, with cleaning.
2. Compute the distance matrix (customer -> city).
3. Build a binary LP model (minimize costs subject to constraints).
4. Solve it with PuLP.
5. Assign every customer within reach of an opened store to the closest one, so each customer counts once.
6. Visualize and export the results. The CSV, the map popups and the map legend report the same totals.

## Architecture

The code is laid out like this:

```
project_root/
│
├── main.py                    # Orchestration
├── config.py                  # Business parameters
├── modules/
│   ├── validator.py           # 9 data & logic checks
│   ├── data_loader.py         # City data + geocoding
│   ├── customer_generator.py
│   ├── optimizer.py           # LP solver
│   └── visualizer.py          # Interactive maps
├── sources/                   # Input data
├── results/                   # Outputs
├── tests/                     # Test suite (pytest, runs on every pull request)
└── optimization_process.log
```

## Delivery objects

Each run delivers data files and an interactive HTML map:

| Aspect | Object |
| :-- | :-- |
| Data | `customers.csv`<br>`optimized_locations_<scenario>.csv` |
| Interactive HTML map | PLZ shading: off, citizens or customers (switch in the map)<br>Store locations<br>Catchment areas<br>KPI Legends |

`<scenario>` is the name of the constraint set, for example `Moderate`.

<img src="collaterals/visualization.png" width="400" alt="Output map of Germany for the Moderate constraint set: customers per postal code, opened store locations with catchment circles, and legends for the constraint set and the results">

## Data quality and validation

The system runs 9+ automated checks during runtime:

|  |  |
| :-- | :-- |
| * Config value ranges<br>* File existence<br>* Schema validation<br>* Constraint logic<br>* Geocoding quality<br>* Coverage feasibility<br>* Optimization status<br>* Duplicate PLZ handling<br>* Critical errors stop execution.<br>* Warnings are logged and reported.| <img src="collaterals/logging.png" width="300" alt="Console log of a run: validation of the input files, then loading of the city data">

## Engineering highlights

The project uses production-ready analytics engineering practices:

|  |  |
| -- | -- |
| - Modular architecture<br>- Centralized config<br>- Defensive validation<br>- Smart caching<br>- Structured logging<br>- Synthetic data generation<br>- Interactive map| <img src="collaterals/best_practices.png" width="300" alt="Infographic of the engineering practices: defensive validation, modular architecture and centralized configuration">

## License

MIT License, copyright (c) 2026 Thorsten Weber. See [LICENSE](LICENSE).

For improvements or bug reports, contact me.

---

**Version**: 2.1  
**Last Updated**: December 2026  
**Python**: 3.10+
