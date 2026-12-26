# Gold Watch
A gold (XAUUSD) monitor that runs by itself every 15 minutes on GitHub Actions and publishes a page on GitHub Pages. It uses no Claude and no paid AI.

1. Settings > Pages > Source: **GitHub Actions**.
2. Settings > Secrets and variables > Actions > New repository secret: `TWELVE_DATA_KEY`.
3. Optional phone messages: `TELEGRAM_TOKEN` and `TELEGRAM_CHAT`.
4. Actions > Gold Watch > Run workflow.

`model.json` holds two small logistic models trained on gold from 2007 to 2026. Tested on data they had not seen: level holds (AUC 0.60) and unusually large days (AUC 0.68). Direction one day ahead was close to a coin flip, so the page says so. The news rules are hand written and have not been tested for prediction.
For learning, not trade advice.
