"""
Customer Generator Module
Generates synthetic customer data or loads existing data.
"""

import logging
import os
import json
import pandas as pd
import numpy as np
import pgeocode
import config
from modules import validator
from modules.data_loader import normalize_plz

logger = logging.getLogger(__name__)


def load_or_generate_customers(df_cities: pd.DataFrame, force_regenerate: bool = False) -> pd.DataFrame:
    """
    Load existing customer data if available, otherwise generate new data.
    
    Args:
        df_cities: DataFrame with city data
        force_regenerate: If True, always generate new data
        
    Returns:
        DataFrame with customer data (plz5, city_name, customer_count)
    """
    logger.info("="*60)
    logger.info("CUSTOMER DATA PREPARATION")
    logger.info("="*60)
    
    customer_path = config.PATHS['customers']
    
    # Check if existing file should be used
    if not force_regenerate and os.path.exists(customer_path):
        logger.info(f"Loading existing customer data from: {customer_path}")
        try:
            df_customers = pd.read_csv(customer_path, dtype={'plz5': str})
            logger.info(f"  ✓ Loaded {len(df_customers)} rows")
            validator.check_file_structure(df_customers, ['plz5', 'customer_count'], "Customer data")
            logger.info(f"  ✓ Total customers: {df_customers['customer_count'].sum():,}")
            return _validate_customers(df_customers)
            
        except Exception as e:
            logger.warning(f"Failed to load existing customer data: {e}")
            logger.info("Generating new customer data instead...")
    
    # Generate new customer data
    logger.info("Generating new synthetic customer data...")
    df_customers = _validate_customers(generate_customer_data(df_cities))
    
    # Save for future use
    df_customers.to_csv(customer_path, index=False, encoding='utf-8')
    logger.info(f"  ✓ Customer data saved to: {customer_path}")
    
    return df_customers


def _validate_customers(df_customers: pd.DataFrame) -> pd.DataFrame:
    """Merge duplicate PLZ (Validation #10), then check uniqueness (#11) and distribution (#8)."""
    df_customers = _handle_duplicate_plz(df_customers)
    validator.check_customer_uniqueness(df_customers)
    validator.check_customer_distribution(df_customers)
    return df_customers


def generate_customer_data(df_cities: pd.DataFrame) -> pd.DataFrame:
    """
    Generate synthetic customer data using validated ZIP codes.
    
    Args:
        df_cities: DataFrame with city data
        
    Returns:
        DataFrame with columns: plz5, city_name, customer_count
    """
    logger.info("Starting customer generation with validated ZIP codes...")
    
    # Get valid German postal codes (sorted, so a fixed random seed gives the same result)
    valid_plzs = sorted(_get_valid_german_plzs())
    valid_numbers = _to_plz_numbers(valid_plzs)
    
    settings = config.CUSTOMER_GENERATION
    total_customers = settings['total_customers']
    distribution = settings['distribution']
    
    customer_list = []
    
    # Sort cities by population
    df_cities = df_cities.sort_values(by='population_total', ascending=False)
    top10 = df_cities.head(10)
    top11_200 = df_cities.iloc[10:200]
    
    # A. Segment: Top 10 Metropolises (40%), larger PLZ radius
    logger.info(f"  Generating customers for top 10 cities ({distribution['top10']:.0%})...")
    quota_top10 = int(total_customers * distribution['top10'])
    total_pop_top10 = top10['population_total'].sum()
    
    for row in top10.itertuples():
        # Target customer share for this city based on population
        city_customers = int((row.population_total / total_pop_top10) * quota_top10)
        plzs = _pick_nearby_plzs(row.plz, settings['plz_radius_top10'], valid_numbers, city_customers)
        customer_list.extend((plz, row.city_name) for plz in plzs)
    
    # B. Segment: Cities 11-200 (56%), smaller PLZ radius
    logger.info(f"  Generating customers for cities 11-200 ({distribution['top200']:.0%})...")
    quota_rest = int(total_customers * distribution['top200'])
    total_pop_rest = top11_200['population_total'].sum()
    
    for row in top11_200.itertuples():
        city_customers = int((row.population_total / total_pop_rest) * quota_rest)
        plzs = _pick_nearby_plzs(row.plz, settings['plz_radius_top200'], valid_numbers, city_customers)
        customer_list.extend((plz, row.city_name) for plz in plzs)
    
    # C. Segment: Rural Areas (4%), anywhere in Germany
    quota_rural = total_customers - len(customer_list)
    logger.info(f"  Generating customers for rural areas ({distribution['rural']:.0%})...")
    customer_list.extend((plz, "Rural Area") for plz in np.random.choice(valid_plzs, size=quota_rural))
    
    # Aggregate: Count customers per PLZ and city
    df = pd.DataFrame(customer_list, columns=['plz5', 'city_name'])
    df_final = df.groupby(['plz5', 'city_name']).size().reset_index(name='customer_count')
    
    logger.info(f"  ✓ Generated {len(df_final)} unique PLZ records")
    logger.info(f"  ✓ Total customers: {df_final['customer_count'].sum():,}")
    
    return df_final


def _get_valid_german_plzs() -> list:
    """
    Load all German postal codes that have geographic coordinates.
    """
    logger.info("  Loading reference database for valid German ZIP codes...")
    nomi = pgeocode.Nominatim('de')
    
    # Filter to keep only PLZs with valid coordinates
    all_data = nomi._data
    valid_data = all_data.dropna(subset=['latitude', 'longitude'])
    geo_plzs = set(valid_data['postal_code'].unique())
    
    # Filter against TopoJSON to ensure map compatibility
    try:
        with open(config.PATHS['plz_topojson'], 'r', encoding='utf-8') as f:
            topo_data = json.load(f)
            
        map_plzs = set()
        if 'objects' in topo_data and 'data' in topo_data['objects']:
             geometries = topo_data['objects']['data'].get('geometries', [])
             for geom in geometries:
                 props = geom.get('properties', {})
                 plz = props.get('plz') or props.get('postal_code') or props.get('plz5')
                 if plz:
                     map_plzs.add(normalize_plz(plz))
        
        valid_plzs = list(geo_plzs.intersection(map_plzs))
        logger.info(f"  Database loaded: {len(geo_plzs)} Geo-PLZs -> Filtered to {len(valid_plzs)} Map-Compatible PLZs")
        return valid_plzs
        
    except (OSError, ValueError) as e:
        logger.warning(f"  ⚠ Could not filter PLZs against map file: {e}")
        return list(geo_plzs)


def _to_plz_numbers(plzs) -> np.ndarray:
    """Sorted, unique PLZ as integers, for range lookups."""
    return np.unique(np.array([int(p) for p in plzs], dtype=int))


def _pick_nearby_plzs(base_plz: str, radius: int, valid_numbers: np.ndarray, size: int) -> list:
    """
    Pick `size` real PLZ near a city's PLZ.

    Draws evenly from the valid PLZ within +/- radius PLZ numbers of base_plz.
    If there is none (for example Hamburg's 20038 has no map shape), every
    customer goes to the numerically closest valid PLZ, so they stay near the city.
    
    Args:
        base_plz: The city's postal code
        radius: Search radius (in numeric PLZ units)
        valid_numbers: Output of _to_plz_numbers()
        size: Number of customers to place
        
    Returns:
        List of 5-digit PLZ strings
    """
    base = int(base_plz)
    in_range = valid_numbers[(valid_numbers >= base - radius) & (valid_numbers <= base + radius)]
    if in_range.size == 0:
        in_range = valid_numbers[[np.abs(valid_numbers - base).argmin()]]
    return [str(plz).zfill(5) for plz in np.random.choice(in_range, size=size)]


def _handle_duplicate_plz(df: pd.DataFrame) -> pd.DataFrame:
    """
    Handle duplicate PLZ codes by summing customer counts (Validation #10).
    """
    duplicates = df[df.duplicated(subset=['plz5'], keep=False)]
    
    if len(duplicates) > 0:
        unique_plz_count = duplicates['plz5'].nunique()
        logger.warning(f"  ⚠ Found {len(duplicates)} duplicate PLZ entries ({unique_plz_count} unique PLZ codes)")
        logger.info("  Summing customer counts for duplicate PLZ codes...")
        
        # Group by PLZ and sum customer counts
        df_aggregated = df.groupby('plz5').agg({
            'customer_count': 'sum',
            'city_name': 'first'  # Keep first city name
        }).reset_index()
        
        logger.info(f"  ✓ Aggregated to {len(df_aggregated)} unique PLZ records")
        return df_aggregated
    
    return df
