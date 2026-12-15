# Containts bugs to solve

**open**
- no bug but: understand the impfact of different constraints

**solved (v2.1, December 2026)**
- map plz: plz5 cells show very low customers per plz
    - mostly by design: 4% rural customers are spread over all PLZ, 1-2 per PLZ. In a run with 90,000 customers, 80% of PLZ had 10 or fewer.
    - real bug found on the way: Hamburg's PLZ 20038 in the city list has no map shape. Customers that found no valid PLZ nearby were placed at a random PLZ anywhere in Germany: 4,283 customers (5%) in one run. 4,201 of them were Hamburg's 5,650, so Hamburg kept only a quarter of its demand.
    - fix: customers are drawn evenly from the valid PLZ in range. If there is none, they go to the numerically closest valid PLZ. Nobody is scattered.
- map plz: sum of plz5 cells inside a location's circle does not match the popup total
    - cause 1: a customer inside two circles counts once, at the closest opened location. So cells inside overlapping circles add up to more than one popup.
    - cause 2 (bug): popups only counted customers the solver flagged "served". That flag costs nothing, so the solver may leave it at 0 for a customer an opened location reaches anyway.
    - fix: every customer within reach of an opened location is counted, once, at the closest one. CSV, popups and legend now report the same total. Weighted customers follow the decay curve exactly instead of a proportional estimate.

**solved (earlier)**
- locations stats between results on map and exported CSV are consistent, BUT: sum of total customers AND total weighted customers 
    - does not match to legend sums
    - does not sum up to 90k total and 81k goal
- customers.csv
    - redundancy? yes, party. but data is deduplicated before it hits the solver
    - no solution implemented because only test data.

# Insight

- the data which is saved in the csv file shows up in map location pop ups (THIS MATCHES)

- the data which is saved in csv file (does not sum up correctly)
    - example: 1000 customers generated
    - list cities coverage of 1039!!! -> doppelzählungen ??? -> wir haben "überschneidungen"

      HYPOTHESE: es liegt an doppelzählungen durch Überschneidungen. 
      RESULTAT: Ja, Doppelzählungen.
      SOLUTION: Function actualizes locations_stats by deduplication.
      RESULT: csv export sum customers = stats in visualized map (totals) and also stats in maps (locations totals)

# Unit Tests

- sollen die funktionen (input > funktion > output) testen
- nicht einfach einzelne bestandteile einer funktion 
- evtl. größere funktionen in kleinere helper funktionen zerlegen und diese testen

# Ideas for picking the right cities

- running couple of different constraint sets
- identify cities which are always showing up (minimum)
- rest discuss advantages, adjust constraint sets
