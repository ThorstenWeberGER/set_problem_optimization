"""
OPTIMIZATION ENGINE MODULE
--------------------------
Solves the optimal location-allocation problem to maximize customer coverage at minimum cost.

Key Capabilities:
* Spatial Auditing: Computes Haversine distance matrices between customers and candidates.
* Weighted Decay: Models service quality drop-off using distance-based linear decay.
* Linear Programming: Employs PuLP to minimize costs while hitting 'Service Level' targets.
* Multi-Scenario Testing: Supports iterative runs across various constraint sets (e.g., Aggressive vs. Conservative).
* Result Synthesis: Assigns each customer to one opened location and exports the result as CSV.

The engine ensures logical site selection based on hard criteria.
"""

import logging
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import pulp
from sklearn.metrics.pairwise import haversine_distances

import config
from modules import validator

logger = logging.getLogger(__name__)


def distance_matrix_km(df_from: pd.DataFrame, df_to: pd.DataFrame) -> np.ndarray:
    """Great-circle distances in km. Shape: (rows of df_from, rows of df_to)."""
    return haversine_distances(
        df_from[['lat_rad', 'lon_rad']].to_numpy(),
        df_to[['lat_rad', 'lon_rad']].to_numpy()
    ) * config.OPTIMIZATION['earth_radius_km']


def decay_weight(dist_km, max_distance_km: float, decay_start_km: float,
                 min_weight: float = None) -> np.ndarray:
    """
    Service weight of a customer at a given distance from a location.

    1.0 up to decay_start_km, then falling linearly to min_weight at
    max_distance_km, and 0.0 beyond max_distance_km (out of reach).
    """
    if min_weight is None:
        min_weight = config.OPTIMIZATION['min_weight_at_max']
    dist_km = np.asarray(dist_km, dtype=float)
    dist_ratio = (dist_km - decay_start_km) / (max_distance_km - decay_start_km)
    weight = 1.0 - dist_ratio * (1.0 - min_weight)
    weight = np.where(dist_km <= decay_start_km, 1.0, weight)
    return np.where(dist_km <= max_distance_km, weight, 0.0)


def calculate_coverage(df_demand: pd.DataFrame, df_candidates: pd.DataFrame,
                       constraint_set: Dict) -> Tuple[Dict, Dict]:
    """
    Calculate which customers can be reached by each candidate location.

    Args:
        df_demand: Customer demand data (one row per PLZ, with customer_count)
        df_candidates: Candidate city locations
        constraint_set: Constraint parameters (max_distance, decay_start, etc.)

    Returns:
        Tuple of (customer_to_locations_map, location_statistics).
        Keys are the index labels of df_demand and df_candidates.
    """
    logger.info("Calculating coverage matrix and location statistics...")

    max_distance = constraint_set['max_distance_km']
    dist = distance_matrix_km(df_demand, df_candidates)
    logger.info(f"  Distance matrix: {len(df_demand)} PLZ areas /w customers × {len(df_candidates)} candidates cities")

    # Every (customer row, candidate column) pair within reach
    cust_pos, cand_pos = np.nonzero(dist <= max_distance)
    weights = decay_weight(dist[cust_pos, cand_pos], max_distance, constraint_set['decay_start_km'])
    counts = df_demand['customer_count'].to_numpy(dtype=float)[cust_pos]

    # Sum reachable customers per candidate (plain and distance-weighted)
    n_candidates = len(df_candidates)
    customers_total = np.bincount(cand_pos, weights=counts, minlength=n_candidates)
    customers_weighted = np.bincount(cand_pos, weights=counts * weights, minlength=n_candidates)

    population = df_candidates['population_total'].to_numpy(dtype=float)
    pop_factor = population / population.max()

    location_stats = {}
    for pos, loc_id in enumerate(df_candidates.index):
        location_stats[loc_id] = {
            'city_name': df_candidates['city_name'].iloc[pos],
            'plz': df_candidates['plz'].iloc[pos],
            'customers_total': float(customers_total[pos]),
            'customers_weighted': float(customers_weighted[pos]),
            'pop_factor': float(pop_factor[pos]),
        }

    # Customer factor (0 to 1): how many weighted customers a location reaches,
    # relative to the best and worst candidate
    mx, mn = customers_weighted.max(), customers_weighted.min()
    for pos, loc_id in enumerate(df_candidates.index):
        location_stats[loc_id]['customer_factor'] = \
            float((customers_weighted[pos] - mn) / (mx - mn)) if mx > mn else 1.0

    # Customer-to-locations mapping. np.nonzero returns pairs sorted by customer row.
    cand_labels = df_candidates.index.to_numpy()
    per_customer = np.split(cand_pos, np.searchsorted(cust_pos, np.arange(1, len(df_demand))))
    cust_to_loc = {
        cust_id: cand_labels[positions].tolist()
        for cust_id, positions in zip(df_demand.index, per_customer)
    }

    logger.info(f"  ✓ Coverage calculation complete")

    # Validate coverage feasibility
    validator.check_coverage_feasibility(cust_to_loc, df_demand, constraint_set)

    return cust_to_loc, location_stats


def run_optimization(df_demand: pd.DataFrame, df_candidates: pd.DataFrame,
                     coverage: Dict, location_stats: Dict,
                     constraint_set: Dict) -> Tuple[pulp.LpProblem, Dict, Dict]:
    """
    Solve the location optimization problem using linear programming.

    Args:
        df_demand: Customer demand data
        df_candidates: Candidate locations
        coverage: Customer-to-locations mapping
        location_stats: Statistics for each location
        constraint_set: Constraint parameters

    Returns:
        Tuple of (problem, is_opened, is_served) - PuLP problem and decision variables
    """
    logger.info(f"Starting PuLP optimization for '{constraint_set['name']}'...")

    # Create optimization problem (Minimization)
    problem = pulp.LpProblem("Location_Optimization", pulp.LpMinimize)

    # Decision variables (binary: 0 or 1)
    is_opened = pulp.LpVariable.dicts("loc", df_candidates.index, cat=pulp.LpBinary)
    is_served = pulp.LpVariable.dicts("cust", df_demand.index, cat=pulp.LpBinary)

    # Objective function: Minimize cost with bonuses for attractive locations
    logger.info("  Building objective function...")
    costs = []
    for i in df_candidates.index:
        base_cost = constraint_set['cost_top_city'] if df_candidates.at[i, 'is_top_200'] \
                    else constraint_set['cost_standard']

        bonus = (location_stats[i]['customer_factor'] * config.OPTIMIZATION['customer_bonus']) + \
                (location_stats[i]['pop_factor'] * config.OPTIMIZATION['prestige_bonus'])

        costs.append(is_opened[i] * (base_cost - bonus))

    problem += pulp.lpSum(costs)

    # Constraint 1: Each customer can only be served if at least one location covers them
    logger.info("  Adding coverage constraints...")
    for k in df_demand.index:
        problem += pulp.lpSum(is_opened[s] for s in coverage.get(k, [])) >= is_served[k]

    # Constraint 2: Service level requirement (e.g., 90% of customers must be covered)
    logger.info("  Adding service level constraint...")
    min_required = df_demand['customer_count'].sum() * config.OPTIMIZATION['service_level']
    problem += pulp.lpSum(
        is_served[i] * df_demand.at[i, 'customer_count']
        for i in df_demand.index
    ) >= min_required

    # Solve the problem
    logger.info("  Solving optimization problem...")
    problem.solve(pulp.PULP_CBC_CMD(msg=True))

    logger.info(f"  ✓ Optimization complete: Status = {pulp.LpStatus[problem.status]}")

    # Validate results
    validator.check_optimization_result(problem, is_opened, is_served, df_demand, constraint_set)

    return problem, is_opened, is_served


def opened_location_ids(is_opened: Dict) -> List:
    """Ids of the locations the solver opened, in the order of is_opened."""
    threshold = config.OPTIMIZATION['binary_threshold']
    return [idx for idx, var in is_opened.items() if (var.value() or 0) > threshold]


def resolve_customer_overlap(df_demand: pd.DataFrame, df_candidates: pd.DataFrame,
                             location_stats: Dict, is_opened: Dict,
                             constraint_set: Dict) -> Dict:
    """
    Post-optimization step: assigns every customer within reach of an opened
    location to exactly one of them (the closest) to eliminate double counting.

    The solver's 'is_served' flag is not used here: it costs nothing, so the solver
    may leave it at 0 for a customer an opened location reaches anyway. A store
    serves everyone within reach.

    Updates location_stats in-place:
    - 'customers_reachable' keeps the potential count from calculate_coverage.
    - 'customers_total' becomes the number of customers assigned to the location.
    - 'customers_weighted' becomes the distance-weighted count of those customers.
    Closed locations get 0 for both.
    """
    logger.info("Resolving customer overlaps (assigning to closest location)...")

    for stats in location_stats.values():
        stats['customers_reachable'] = stats['customers_total']
        stats['customers_total'] = 0.0
        stats['customers_weighted'] = 0.0

    opened = opened_location_ids(is_opened)
    if not opened:
        logger.warning("  ⚠ No opened locations: no customers assigned")
        return location_stats

    # Distances from every customer to every opened location
    dist = distance_matrix_km(df_demand, df_candidates.loc[opened])
    in_reach = dist <= constraint_set['max_distance_km']
    assigned = in_reach.any(axis=1)
    closest = np.where(in_reach, dist, np.inf).argmin(axis=1)

    counts = df_demand['customer_count'].to_numpy(dtype=float)
    weights = decay_weight(dist[np.arange(len(dist)), closest],
                           constraint_set['max_distance_km'], constraint_set['decay_start_km'])

    for pos, loc_id in enumerate(opened):
        mine = assigned & (closest == pos)
        location_stats[loc_id]['customers_total'] = float(counts[mine].sum())
        location_stats[loc_id]['customers_weighted'] = float((counts[mine] * weights[mine]).sum())

    total_unique_customers = counts[assigned].sum()
    logger.info(f"  Total uniquely assigned customers after deduplication: {total_unique_customers:,.0f}")
    logger.info("  ✓ Customer overlaps resolved")

    return location_stats


EXPORT_COLUMNS = ['city_name', 'plz', 'lat', 'lon', 'city_type',
                  'customers_covered_weighted', 'customers_covered_total']


def export_results(df_candidates: pd.DataFrame, is_opened: Dict,
                   location_stats: Dict, constraint_name: str) -> pd.DataFrame:
    """
    Export optimization results to CSV file.

    Args:
        df_candidates: Candidate locations
        is_opened: Decision variables for opened locations
        location_stats: Statistics for each location (after resolve_customer_overlap)
        constraint_name: Name of constraint set used

    Returns:
        DataFrame with one row per opened location
    """
    results_path = config.PATHS['optimized_locations'].format(constraint_name)
    logger.info(f"Exporting results to: {results_path}")

    export_data = []
    for idx in opened_location_ids(is_opened):
        row = df_candidates.loc[idx]
        export_data.append({
            'city_name': row['city_name'],
            'plz': row['plz'],
            'lat': row['lat'],
            'lon': row['lon'],
            'city_type': 'Top 200' if row['is_top_200'] else 'Standard',
            'customers_covered_weighted': round(location_stats[idx]['customers_weighted'], 2),
            'customers_covered_total': int(round(location_stats[idx]['customers_total']))
        })

    df_results = pd.DataFrame(export_data, columns=EXPORT_COLUMNS)
    df_results = df_results.sort_values(by='customers_covered_total', ascending=False)
    df_results.to_csv(results_path, index=False, encoding='utf-8')

    logger.info(f"  ✓ Exported {len(df_results)} opened locations")

    return df_results
