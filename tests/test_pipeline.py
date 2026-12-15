"""
End-to-end test on small data: coverage -> solver -> overlap -> export -> map.

The three outputs must agree: the CSV, the map popups and the map legend all
report the same number of covered customers, and that number is every customer
within reach of an opened location.
"""

import re

import pandas as pd

import config
from modules import optimizer, visualizer


def test_pipeline_outputs_agree(tmp_outputs, sample_cities_df, sample_customers_df, constraint_set):
    # Two extra customer rows: one between Cologne and Frankfurt (in reach of neither),
    # one 10 km from Berlin (in reach of Berlin only).
    extra = pd.DataFrame({
        'plz5': ['57000', '10999'], 'city_name': ['Rural Area', 'Berlin'],
        'customer_count': [20, 30], 'lat': [50.5, 52.52], 'lon': [7.9, 13.55],
    })
    customers = pd.concat([sample_customers_df, extra], ignore_index=True)
    customers[['lat_rad', 'lon_rad']] = customers[['lat', 'lon']].apply(lambda c: c * 3.141592653589793 / 180)
    total = customers['customer_count'].sum()

    coverage, stats = optimizer.calculate_coverage(customers, sample_cities_df, constraint_set)
    problem, is_opened, is_served = optimizer.run_optimization(
        customers, sample_cities_df, coverage, stats, constraint_set)
    stats = optimizer.resolve_customer_overlap(
        customers, sample_cities_df, stats, is_opened, constraint_set)
    exported = optimizer.export_results(sample_cities_df, is_opened, stats, constraint_set['name'])
    visualizer.create_comprehensive_map(
        sample_cities_df, customers, is_opened, stats, constraint_set)

    opened = set(optimizer.opened_location_ids(is_opened))
    in_reach = sum(customers.at[k, 'customer_count'] for k, locs in coverage.items()
                   if opened.intersection(locs))
    html = (tmp_outputs / 'optimization_map_Test.html').read_text(encoding='utf-8')
    legend = int(re.search(r'Covered Customers: <b>([\d,]+)</b>', html).group(1).replace(',', ''))
    popups = sum(float(v) for v in re.findall(r'Customers \(Total\):</strong></td><td[^>]*>([\d.]+)<', html))

    assert in_reach >= config.OPTIMIZATION['service_level'] * total
    assert exported['customers_covered_total'].sum() == in_reach
    assert legend == in_reach
    assert popups == in_reach
    assert len(exported) == len(opened)
