"""
MAIN ORCHESTRATOR SCRIPT
------------------------
The central control hub for the Geographic Location Optimization System.

Workflow Management:
* Stage 1: Pre-flight validation of input schemas and file integrity.
* Stage 2: ETL pipeline execution (City cleaning & Customer synthesis).
* Stage 3: Interactive scenario selection and logic verification.
* Stage 4: Multi-run optimization loop with customer overlap resolution.
* Stage 5: Structured export of geocoded optimization results.
* Stage 6: Generation and automated launch of geospatial dashboards.

Usage: 
    Run via 'python main.py' for interactive mode. 
    Ensure config.py is updated with correct file paths.
"""

import logging
import sys
import os
import webbrowser
from typing import List

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
from modules import validator, data_loader, customer_generator, optimizer, visualizer


def setup_logging():
    """Configure logging for the entire application from config.LOGGING."""
    handlers = [logging.FileHandler(config.PATHS['log_file'], mode='a', encoding='utf-8')]
    if config.LOGGING['console']:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=config.LOGGING['level'],
        format=config.LOGGING['format'],
        datefmt=config.LOGGING['datefmt'],
        handlers=handlers,
        force=True,
    )


def print_banner():
    """Display application banner."""
    banner = """
    ╔════════════════════════════════════════════════════════════╗
    ║                                                            ║
    ║          LOCATION OPTIMIZATION SYSTEM v2.1                 ║
    ║          Optimizing Customer Service Locations             ║
    ║          (C) Thorsten Weber, 2026                          ║
    ╚════════════════════════════════════════════════════════════╝
    """
    print(banner)


def parse_constraint_selection(user_input: str, num_sets: int) -> List[int]:
    """
    Turn user input like '1,3' or 'all' into 0-based indices.
    Duplicates are dropped. Raises ValueError that names the bad entry.
    """
    text = user_input.strip().lower()
    if not text:
        raise ValueError("Input is empty. Enter numbers like 1,3 or 'all'.")
    if text == 'all':
        return list(range(num_sets))
    
    indices = []
    for entry in text.split(','):
        entry = entry.strip()
        if not entry.isdigit() or not 1 <= int(entry) <= num_sets:
            raise ValueError(f"'{entry}' is not a number between 1 and {num_sets}.")
        if int(entry) - 1 not in indices:
            indices.append(int(entry) - 1)
    return indices


def select_constraint_sets():
    """
    Interactive selection of constraint sets to run.
    Returns list of selected constraint sets.
    """
    print("\n" + "="*60)
    print("AVAILABLE CONSTRAINT SETS:")
    print("="*60)
    
    for i, cs in enumerate(config.CONSTRAINT_SETS, 1):
        print(f"{i}. {cs['name']}")
        print(f"   Max Distance: {cs['max_distance_km']}km | Decay Start: {cs['decay_start_km']}km")
        print(f"   Top City Cost: {cs['cost_top_city']} | Standard Cost: {cs['cost_standard']}")
        print()
    
    while True:
        user_input = input("Enter constraint set numbers to run (comma-separated, or 'all'): ")
        try:
            indices = parse_constraint_selection(user_input, len(config.CONSTRAINT_SETS))
        except ValueError as e:
            print(f"Error: {e}")
            continue
        
        selected = [config.CONSTRAINT_SETS[i] for i in indices]
        print(f"\n✓ Selected {len(selected)} constraint set(s): {[cs['name'] for cs in selected]}\n")
        return selected


def main():
    """Main execution function."""
    logger = logging.getLogger(__name__)
    
    # Setup
    setup_logging()
    print_banner()
    
    logger.info("="*60)
    logger.info("LOCATION OPTIMIZATION PROCESS STARTED")
    logger.info("="*60)
    
    try:
        # ============================================================
        # STAGE 1: PRE-FLIGHT VALIDATION
        # ============================================================
        logger.info("[STAGE 1/6] PRE-FLIGHT VALIDATION")
        validator.check_input_files()
        validator.check_config()
        
        # ============================================================
        # STAGE 2: DATA LOADING & PREPARATION
        # ============================================================
        logger.info("[STAGE 2/6] DATA LOADING & PREPARATION")
        
        # Load and clean city data
        df_cities = data_loader.load_and_clean_cities()
        df_cities = data_loader.add_coordinates(df_cities, 'plz')
        
        # Load or generate customer data
        df_customers = customer_generator.load_or_generate_customers(
            df_cities, force_regenerate=config.CUSTOMER_GENERATION['force_regenerate'])
        df_customers = data_loader.add_coordinates(df_customers, 'plz5')
        df_customers.to_csv(config.PATHS['customers'], index=False, encoding='utf-8')
        # ============================================================
        # STAGE 3: CONSTRAINT SET SELECTION
        # ============================================================
        logger.info("[STAGE 3/6] CONSTRAINT SET SELECTION")
        selected_constraint_sets = select_constraint_sets()
        
        # ============================================================
        # STAGE 4: OPTIMIZATION LOOP
        # ============================================================
        logger.info("[STAGE 4-6/6] RUNNING OPTIMIZATIONS, EXPORTING & VISUALIZING")
        logger.info(f"Processing {len(selected_constraint_sets)} constraint set(s)...\n")
        
        results = []
        map_paths = []
        
        for iteration, constraint_set in enumerate(selected_constraint_sets, 1):
            logger.info("="*60)
            logger.info(f"ITERATION {iteration}/{len(selected_constraint_sets)}: {constraint_set['name']}")
            logger.info("="*60)
            
            # Validate constraint logic
            validator.check_constraint_logic(constraint_set)
            
            # Calculate coverage
            coverage, location_stats = optimizer.calculate_coverage(
                df_customers, df_cities, constraint_set
            )
            
            # Run optimization
            problem, is_opened, _ = optimizer.run_optimization(
                df_customers, df_cities, coverage, location_stats, constraint_set
            )
            
            # Assign every customer in reach to the closest opened location (no double counts)
            location_stats = optimizer.resolve_customer_overlap(
                df_customers, df_cities, location_stats, is_opened, constraint_set
            )
            
            # Export Results Immediately
            logger.info(f"Exporting results for {constraint_set['name']}...")
            optimizer.export_results(
                df_cities,
                is_opened,
                location_stats,
                constraint_set['name']
            )

            # Create Visualization Immediately
            logger.info(f"Creating visualization for {constraint_set['name']}...")
            visualizer.create_comprehensive_map(
                df_cities,
                df_customers,
                is_opened,
                location_stats,
                constraint_set
            )
            
            map_path = config.PATHS['map_output'].format(constraint_set['name'])
            map_paths.append(map_path)

            # Store results for summary
            results.append({
                'constraint_set': constraint_set,
            })
            
            logger.info(f"Iteration {iteration} completed successfully.\n")
        
        # ============================================================
        # COMPLETION
        # ============================================================
        logger.info("\n" + "="*60)
        logger.info("✓ ALL OPTIMIZATIONS COMPLETED SUCCESSFULLY")
        logger.info("="*60)
        
        print("\n" + "="*60)
        print("PROCESS COMPLETED SUCCESSFULLY")
        print("="*60)
        print(f"\nProcessed {len(results)} constraint set(s)")
        print(f"\nResults saved to: {config.RESULTS_DIR}")
        print("\nGenerated files:")
        for result in results:
            print(f"  • optimized_locations_{result['constraint_set']['name']}.csv")
            print(f"  • optimization_map_{result['constraint_set']['name']}.html")
        
        # Open map in browser
        if map_paths:
            print(f"\nOpening map in browser: {os.path.basename(map_paths[0])}")
            webbrowser.open('file://' + os.path.realpath(map_paths[0]))
        
        print("\n" + "="*60 + "\n")
        
    except validator.ValidationError as e:
        logger.error(f"\n✗ VALIDATION ERROR: {e}")
        print(f"\n✗ Process failed due to validation error. Check log for details.")
        sys.exit(1)
        
    except Exception as e:
        logger.error(f"\n✗ UNEXPECTED ERROR: {e}", exc_info=True)
        print(f"\n✗ Process failed with unexpected error. Check log for details.")
        sys.exit(1)


if __name__ == "__main__":
    main()
