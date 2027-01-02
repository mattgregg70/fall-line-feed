# Fall Line feed

Ski conditions for the Fall Line app, gathered four times a day for about 160 ski areas in the United States and Canada.

The `feed` branch holds two files:

- `weather.json`: hourly forecasts, snowfall estimates and snow gauges from public weather services (National Weather Service, NOAA National Snowfall Analysis, MET Norway, Environment Canada, USDA SNOTEL). The snow forecast covers the next seven mornings. National Weather Service amounts come first. They stop after about a week in the West and three and a half days in the East, and MET Norway carries on from there.
- `status.json`: lifts, trails, grooming and snow figures that resorts publish on their own pages. `seen` keeps what was open on each of the last 14 days, and `seen.py` explains its letters. A source that refuses automated reading is skipped.

Each carries a version (`v`) and the time it was gathered (`at`). `refresh.py` gathers, `publish.py` checks and splits. A gathering that mostly failed is not published.

Estimates can be wrong. Check with the resort before you go. This project is personal, non-commercial and not connected to any resort.
