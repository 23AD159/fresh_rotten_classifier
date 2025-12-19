## Real-Time Weather & Price Intelligence

This service now combines live Open-Meteo signals, configurable market metadata, and an auto-refreshing dataset so both buyers and sellers see the same synchronized rates.

### Configure your market cluster

1. Edit `backend/config/market_config.json`.
2. Add/update entries under `markets` (name, latitude, longitude, neighbour list).
3. Extend the `crops` list to include `{ "name", "category", "base_price" }` entries for any additional commodities.
4. Optionally tweak `dataset_refresh_hours` (default 24h) to control how often the synthetic training dataset is regenerated.

> Changes to this JSON apply without touching Python/React code.

### Auto-generated dataset

- The Flask price service writes the latest dataset to `backend/generated/market_dataset.csv`.
- On startup the service generates the file immediately (if it does not exist) and then refreshes it on the configured interval via a background thread.
- Each record captures city, crop, weather features, demand/supply indices, weather quality index, and the derived market price. The RandomForest model (when `scikit-learn` is available) retrains after every regeneration.
- Use `POST http://localhost:5001/refresh_dataset` to force a manual rebuild (helpful for demos or after editing the JSON).

### Live APIs

- `GET /market_prices` — realtime buyer/seller synchronized prices, weather, and dataset metadata for the selected market chain.
- `GET /predict_price` — single crop/unit quote with live weather, totals for both actors, and dataset timestamp.
- `GET /weather_snapshot` — ready-to-use payload for the Weather Insights page, including forecast slices for every configured city and a computed weather quality index.
- `GET /markets/config` — exposes the active market list + crop catalog to the frontend so dropdowns stay in sync with your configuration file.

### Frontend integration

- `MarketPrices` fetches the config list on load, letting you supply any custom city list (Coimbatore & up to 10 nearby APMC hubs by default).
- `WeatherInsights` now reads directly from `GET /weather_snapshot`, surfaces forecast data, and generates farming tips based on the live weather quality signals.

> Set the same port on both ends using the `PRICE_SERVICE_PORT` (backend) and `REACT_APP_PRICE_SERVICE_PORT` (frontend) environment variables. Default is `5002` to avoid clashing with the image-classification Express server.

### Operational checklist

1. Start MongoDB (unchanged), the Flask `price_service.py` (`PRICE_SERVICE_PORT=5002 python price_service.py`), and the React dev server (`REACT_APP_PRICE_SERVICE_PORT=5002 npm start`).
2. Hit `http://localhost:5001/markets/config` to ensure the JSON was parsed correctly.
3. Optional: trigger `POST /refresh_dataset` to rebuild the CSV instantly.
4. From the React UI, visit **Market Prices** and **Weather Insights** pages to see synced weather + pricing.

