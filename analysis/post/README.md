# National Aquatic Barrier Inventory & Prioritization Tool Data Processing - Post-Processing

Once all data have been processed from the network analysis and prioritization steps, they can be summarized for each of the summary units used in the tool.

Vector tiles are created to display the summary statistics by summary unit, as well as to show points for the barrier inventory.

### Summary statistics

Run `analysis/post/extract_summary_stats.py` to generate an overall summary file used by the user interface in the tool and data file used to create the API database and vector tiles.

### API Database

We create a [DuckDB](https://duckdb.org/) database to store data queried by the API. This includes tables for each barrier type as well as a table for searching barriers by SARPID (indexed) and name. It also includes a table of map unit summary statistics.

Run `analysis/post/create_api_db.py` to create this database.

### Vector tiles

Final tiles for deployment are output to `/tiles`

Run the following Python scripts to generate barrier, summary, and network vector tiles:

- `analysis/post/create_barrier_tiles.py`
- `analysis/post/create_summary_tiles.py`
- `analysis/post/create_network_tiles.py`

### Region and state maps

Run `analysis/post/create_static_maps.py` to generate thumbnails of the ranked dams in each region and state. This depends on the vector tiles created above.

This does not need to be done for every data release. It should be done when there is a large change in the number of barriers by state or region, or when adding new states / regions.

Note: generating maps uses `pymgl` to render the maps, which is only available for MacOS or Ubuntu 20.04 / 22.04.
