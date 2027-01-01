# Fall Line feed

Ski conditions for the Fall Line app, gathered three times a day for about 160 ski areas in the United States and Canada.

The `feed` branch holds two files:

- `weather.json`: hourly forecasts, snowfall estimates and snow gauges from public weather services (National Weather Service, NOAA National Snowfall Analysis, MET Norway, Environment Canada, USDA SNOTEL).
- `status.json`: lifts, trails, grooming and snow figures that resorts publish on their own pages. Resorts whose terms rule out automated reading or republishing are listed in `closed_sites.json` and are never read; those areas carry weather-service figures only.

Each carries a version (`v`) and the time it was gathered (`at`). `refresh.py` gathers, `publish.py` checks and splits. A gathering that mostly failed is not published.

Estimates can be wrong. Check with the resort before you go. This project is personal, non-commercial and not connected to any resort.
