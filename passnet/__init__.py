"""passnet: directed pass networks for football matches, focused on upsets.

Modules:
    sources     download and cache StatsBomb Open Data and Football-Data files
    matching    turn odds into probabilities and pair StatsBomb matches with odds rows
    events      parse a StatsBomb event file into completed passes and match markers
    network     the PassNetwork class (directed weighted graph of passes)
    windows     pass networks over sliding time windows (incremental and naive)
    algorithms  weighted betweenness centrality and the per-player count baseline
    catalog     the UpsetCatalog of matched matches and its filters
    load        command-line data loader that reports record counts
"""
