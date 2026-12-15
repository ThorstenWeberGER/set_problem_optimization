"""Tests for modules/optimizer.py: coverage, solver, overlap resolution, export."""

import numpy as np
import pandas as pd
import pytest

import config
from modules import optimizer, validator

R = config.OPTIMIZATION['earth_radius_km']
MIN_W = config.OPTIMIZATION['min_weight_at_max']


def km_east(km: float) -> float:
    """Longitude in radians that lies `km` east of (0, 0) on the equator."""
    return km / R


def points(lon_km: list, counts: list = None, index=None) -> pd.DataFrame:
    """Points on the equator at the given distances (km) east of (0, 0)."""
    df = pd.DataFrame({'lat_rad': 0.0, 'lon_rad': [km_east(k) for k in lon_km]}, index=index)
    df['lat'] = 0.0
    df['lon'] = np.degrees(df['lon_rad'])
    if counts is not None:
        df['customer_count'] = counts
    return df


def candidates(lon_km: list, index=None) -> pd.DataFrame:
    df = points(lon_km, index=index)
    df['city_name'] = [f'Loc{i}' for i in range(len(df))]
    df['plz'] = [f'{10000 + i}' for i in range(len(df))]
    df['population_total'] = 1000
    df['is_top_200'] = True
    return df


# ------------------------------------------------------------------ decay weight

@pytest.mark.parametrize("dist, expected", [
    (0.0, 1.0),
    (20.0, 1.0),                        # decay starts here
    (35.0, 1.0 - 0.5 * (1.0 - MIN_W)),  # halfway between decay start and max
    (50.0, MIN_W),                      # at max distance
    (50.1, 0.0),                        # out of reach
])
def test_decay_weight(dist, expected):
    weight = optimizer.decay_weight(np.array([dist]), max_distance_km=50.0, decay_start_km=20.0)
    assert weight[0] == pytest.approx(expected)


# ------------------------------------------------------------------ coverage

def test_calculate_coverage_reach_and_counts(constraint_set):
    # Customers at 0, 30 and 70 km; locations at 0 and 60 km. Reach is 50 km.
    demand = points([0, 30, 70], counts=[100, 10, 1])
    cands = candidates([0, 60])

    cust_to_loc, stats = optimizer.calculate_coverage(demand, cands, constraint_set)

    assert cust_to_loc == {0: [0], 1: [0, 1], 2: [1]}
    assert stats[0]['customers_total'] == 110
    assert stats[1]['customers_total'] == 11
    w30 = 1.0 - (30 - 20) / (50 - 20) * (1.0 - MIN_W)
    assert stats[0]['customers_weighted'] == pytest.approx(100 + 10 * w30)
    assert stats[1]['customers_weighted'] == pytest.approx(10 * w30 + 1 * 1.0)
    assert stats[0]['customer_factor'] == 1.0 and stats[1]['customer_factor'] == 0.0


def _reference_coverage(demand, cands, cs):
    """The original nested-loop implementation, kept as a reference."""
    from sklearn.metrics.pairwise import haversine_distances
    dist = haversine_distances(demand[['lat_rad', 'lon_rad']].to_numpy(),
                               cands[['lat_rad', 'lon_rad']].to_numpy()) * R
    totals, weighted, cover = [], [], {k: [] for k in range(len(demand))}
    for s in range(len(cands)):
        c_sum = w_sum = 0.0
        for k in range(len(demand)):
            d = dist[k, s]
            if d <= cs['max_distance_km']:
                cover[k].append(cands.index[s])
                if d <= cs['decay_start_km']:
                    w = 1.0
                else:
                    w = 1.0 - (d - cs['decay_start_km']) / (cs['max_distance_km'] - cs['decay_start_km']) * (1.0 - MIN_W)
                c_sum += demand['customer_count'].iloc[k]
                w_sum += demand['customer_count'].iloc[k] * w
        totals.append(c_sum)
        weighted.append(w_sum)
    return cover, totals, weighted


def test_calculate_coverage_matches_reference_on_random_data():
    cs = {'name': 'Wide', 'max_distance_km': 200.0, 'decay_start_km': 80.0,
          'cost_top_city': 0.8, 'cost_standard': 1.0}
    rng = np.random.default_rng(3)
    demand = pd.DataFrame({'lat_rad': np.radians(rng.uniform(48, 54, 300)),
                           'lon_rad': np.radians(rng.uniform(7, 14, 300)),
                           'customer_count': rng.integers(1, 50, 300)})
    cands = candidates([0] * 40)
    cands['lat_rad'] = np.radians(rng.uniform(48, 54, 40))
    cands['lon_rad'] = np.radians(rng.uniform(7, 14, 40))

    cust_to_loc, stats = optimizer.calculate_coverage(demand, cands, cs)
    cover, totals, weighted = _reference_coverage(demand, cands, cs)

    assert cust_to_loc == cover
    assert [stats[i]['customers_total'] for i in cands.index] == pytest.approx(totals)
    assert [stats[i]['customers_weighted'] for i in cands.index] == pytest.approx(weighted)


def test_calculate_coverage_raises_when_service_level_is_impossible(constraint_set):
    # Only 10 of 110 customers are within reach of the single location
    demand = points([0, 500], counts=[10, 100])
    with pytest.raises(validator.ValidationError):
        optimizer.calculate_coverage(demand, candidates([0]), constraint_set)


# ------------------------------------------------------------------ solver

def test_run_optimization_opens_the_cheapest_sufficient_set(constraint_set):
    # 95 customers near location 0, 5 customers near location 1 (far away).
    # 90% service level is reachable with location 0 alone.
    demand = points([0, 1000], counts=[95, 5])
    cands = candidates([0, 1000])
    coverage, stats = optimizer.calculate_coverage(demand, cands, constraint_set)

    problem, is_opened, is_served = optimizer.run_optimization(
        demand, cands, coverage, stats, constraint_set)

    assert optimizer.opened_location_ids(is_opened) == [0]
    assert is_served[0].value() == pytest.approx(1.0)


def test_opened_location_ids_uses_threshold_and_ignores_unset(make_vars):
    is_opened = make_vars({0: 1.0, 1: 0.0, 2: 0.9999, 3: 0.2, 4: None})
    assert optimizer.opened_location_ids(is_opened) == [0, 2]


# ------------------------------------------------------------------ overlap resolution

def test_resolve_overlap_assigns_each_customer_once_to_the_closest_open_location(
        constraint_set, make_vars):
    # Customer at 0 km is reachable by both locations (10 km and 30 km away)
    demand = points([0], counts=[100])
    cands = candidates([10, 30])
    _, stats = optimizer.calculate_coverage(demand, cands, constraint_set)

    stats = optimizer.resolve_customer_overlap(
        demand, cands, stats, make_vars({0: 1.0, 1: 1.0}), constraint_set)

    assert stats[0]['customers_total'] == 100
    assert stats[1]['customers_total'] == 0
    assert stats[0]['customers_reachable'] == 100
    assert stats[1]['customers_reachable'] == 100


def test_resolve_overlap_ignores_a_closer_closed_location(constraint_set, make_vars):
    demand = points([0], counts=[100])
    cands = candidates([10, 30])
    _, stats = optimizer.calculate_coverage(demand, cands, constraint_set)

    stats = optimizer.resolve_customer_overlap(
        demand, cands, stats, make_vars({0: 0.0, 1: 1.0}), constraint_set)

    assert stats[0]['customers_total'] == 0
    assert stats[1]['customers_total'] == 100


def test_resolve_overlap_weighted_count_uses_the_assigned_distance(constraint_set, make_vars):
    """Weighted customers must follow the decay curve, not a proportional estimate."""
    # Location at 0 km covers a customer at 5 km (weight 1) and one at 35 km.
    # A second open location at 40 km is closer to the 35 km customer.
    demand = points([5, 35], counts=[10, 10])
    cands = candidates([0, 40])
    _, stats = optimizer.calculate_coverage(demand, cands, constraint_set)

    stats = optimizer.resolve_customer_overlap(
        demand, cands, stats, make_vars({0: 1.0, 1: 1.0}), constraint_set)

    assert stats[0]['customers_total'] == 10
    assert stats[0]['customers_weighted'] == pytest.approx(10.0)   # 5 km: full weight
    assert stats[1]['customers_total'] == 10
    assert stats[1]['customers_weighted'] == pytest.approx(10.0)   # 5 km: full weight


def test_resolve_overlap_counts_every_reachable_customer(constraint_set, make_vars):
    """
    The solver may leave a reachable customer flagged as 'not served' because that
    flag costs nothing. Reported coverage must count every customer within reach of
    an opened location.
    """
    demand = points([0, 10, 200], counts=[50, 40, 10])
    cands = candidates([0])
    _, stats = optimizer.calculate_coverage(demand, cands, constraint_set)

    stats = optimizer.resolve_customer_overlap(
        demand, cands, stats, make_vars({0: 1.0}), constraint_set)

    assert stats[0]['customers_total'] == 90    # 200 km customer is out of reach


def test_resolve_overlap_works_with_non_range_index(constraint_set, make_vars):
    demand = points([0, 30], counts=[7, 3], index=[100, 200])
    cands = candidates([0, 25], index=['a', 'b'])
    coverage, stats = optimizer.calculate_coverage(demand, cands, constraint_set)

    stats = optimizer.resolve_customer_overlap(
        demand, cands, stats, make_vars({'a': 1.0, 'b': 1.0}), constraint_set)

    assert coverage == {100: ['a', 'b'], 200: ['a', 'b']}
    assert stats['a']['customers_total'] == 7
    assert stats['b']['customers_total'] == 3


# ------------------------------------------------------------------ export

def test_export_results_writes_one_row_per_opened_location(
        tmp_outputs, sample_cities_df, constraint_set, make_vars):
    stats = {i: {'customers_total': t, 'customers_weighted': t * 0.9}
             for i, t in zip(sample_cities_df.index, [500, 400, 0, 250, 0])}
    is_opened = make_vars({0: 1.0, 1: 1.0, 2: 0.0, 3: 1.0, 4: 0.0})

    df = optimizer.export_results(sample_cities_df, is_opened, stats, 'Test')

    saved = pd.read_csv(tmp_outputs / 'optimized_locations_Test.csv', dtype={'plz': str})
    assert list(saved['city_name']) == ['Berlin', 'Munich', 'Cologne']   # sorted by customers
    assert saved['customers_covered_total'].sum() == 1150
    assert list(saved['plz']) == ['10115', '80331', '50667']
    assert saved.notna().all().all()
    assert len(df) == 3
