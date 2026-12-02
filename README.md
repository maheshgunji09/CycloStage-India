# Cyclone Atlas · SIH26070

Cyclone Atlas is a historical Indian cyclone dashboard with a Flask web application, an offline presentation export and a retained Streamlit interface. CycloStage-India is its experimental image-stage research engine.

## Run the upgraded dashboard

From the project directory using Python 3.11:

    python -m pip install -r requirements.txt
    python app.py

Open **http://127.0.0.1:5000**. Start in Overview, select a storm in Track explorer, then open Multi-image analysis and click Analyze images for the four Amphan observations. Presentation mode downloads a self-contained HTML map and four archived model briefings. Open that file directly before disconnecting from the internet. Voice playback uses an installed English or Hindi browser voice. A transcript is available if a matching voice is missing.

The existing Windows launcher **Start Dashboard.cmd** opens the earlier Streamlit interface. Its dependencies and command are:

    python -m pip install -r requirements-local.txt
    python -m streamlit run streamlit_app.py

## Workspaces

| Module | Operation |
| --- | --- |
| Overview | Inspect archive coverage beside the interactive India map. |
| Track explorer | Select a storm, inspect observed position, pressure and wind, pan or zoom, and play its stage-coloured track. |
| Multi-image analysis | Select an image model and compare up to four frames. Inspect recorded labels, estimates and probabilities, or download a JSON report. Exact archive-file matches recover their provenance; unrelated uploads receive image-only estimates. |
| Weather broadcaster | Select a storm, observation time and language. Read or listen to the briefing generated from the historical record. |
| Cyclone time machine | Jump to an observation and replay subsequent observations at an adjustable speed. Satellite frames appear only at matched times. |
| Cyclone comparison | Compare recorded wind and pressure by elapsed hours since each storm's first observation. |
| Transition analysis | Inspect intervals when the recorded stage changed. The wind slider is an educational classification exercise. |
| AI research laboratory | Compare storm-disjoint experiments, inspect per-stage metrics, confusion and ResNet-specific Grad-CAM overlays. |
| Dataset explorer | Filter IMD records by storm, stage and image availability and export CSV. |
| Presentation mode | Enter full screen or download the offline demonstration. New image uploads require a running Flask server. |

## Dataset and model boundaries

207 IMD track records cover Fani, Amphan, Tauktae, Yaas and Nivar. The collection contains 112 timestamp-matched INSAT infrared frames plus four Amphan presentation panels. Nivar's 26 November 2020 06:00 UTC source entry reports CS with a 30 kt wind. Its source annotation is retained and this row is excluded from image training.

The record source URLs accompany each observation in tracks.json. Infrared frames are from Arindam Ghosh and Inderpreet Singh's [INCYDE](https://doi.org/10.5281/zenodo.8015544) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The four Amphan panels come from the IMD report listed in samples.json. Map terrain is NASA Blue Marble distributed with Matplotlib Basemap v1.3.9, with Natural Earth public-domain coastlines. BMKG's Invest 91W and 90S are regional reference markers with approximate positions and are excluded from training.

The research experiment fits on Fani and Nivar (71 frames), validates on Tauktae (20) and tests on Yaas (21). Amphan is reserved for demonstration. SuCS has zero training examples. The archive contains intensity labels; separate structural annotations and probability calibration are unavailable. The terrain is a historical reference basemap. Current warnings and forecast weather layers are outside this dataset.

| Model on Yaas | Correct / 21 | Macro F1 | Mean absolute stage error |
| --- | ---: | ---: | ---: |
| Balanced logistic regression | 3 | 0.109 | 1.95 |
| Ordinal image classifier | 3 | 0.103 | 1.52 |
| Transition-aware ordinal classifier | 3 | 0.103 | 1.52 |
| Frozen ResNet-18 plus balanced linear head | 4 | 0.176 | 1.43 |

The original deployed logistic baseline still serves the default image analysis. Its separate Fani evaluation was 16/44. The six-hour wind-change baseline has 6.53 kt mean absolute error on Fani versus 5.82 kt for unchanged wind. None of these results establishes forecasting skill. [Research methods and reproduction](RESEARCH.md)

## Source layout

- app.py handles Flask routing, image recognition by hash, batch inference, lazy thumbnails, caching and the offline export. The original /explorer, /api/analyze and /api/health routes remain available.
- templates/ and public/static/ implement responsive workspaces, charts, audio controls and downloadable reports. explorer.html renders the shared interactive map.
- model.py serves legacy models and probabilities. research.py, resnet_experiment.py and models/ contain the fitted research pipeline, evaluation and Grad-CAM assets. Torch and scikit-learn are training-time dependencies.
- tracks.json, prepare_images.py, incyde_probe.py and training/incyde/ provide sourced track data, verified downloads and image joins. python prepare_images.py refreshes the included subset from the published archive.
- tests/ and test_research.py cover model behavior, dataset integrity, Flask endpoints, browser interactions and the offline demonstration.

## Verification

    python -m unittest discover -s tests -p "test_*.py"
    python -m unittest test_research

Seven dashboard/data tests and four research tests passed. Browser checks used local Chrome at 1440×900 and 390×844. The offline map also passed at 1366×768 and 375×667. The four-image baseline returned results in approximately 60 ms on the local test machine in a warm browser run. The downloaded deck showed its fourth frame with network emulation set to offline. Hosting cold starts, slower devices and installed speech voices can change presentation behavior.

To repeat browser checks, install websockets 15 or newer in the testing environment and run:

    python tests/map_browser.py "C:/Program Files/Google/Chrome/Application/chrome.exe"
    python tests/dashboard_browser.py "C:/Program Files/Google/Chrome/Application/chrome.exe"

## Deploy to the existing Vercel project

1. From the repository root, commit the source, templates, public/static files, models, Grad-CAM images and matched dataset assets to a feature branch. Push the branch to the existing GitHub remote.
2. Use the Vercel Git integration's preview deployment with the repo root as project root. Keep the existing Flask WSGI app.py entry point, vercel.json and lightweight requirements.txt. The checked-in artifacts serve predictions without model training or an external archive download.
3. Check /api/health, open the map, analyze four samples with each classifier and download the offline presentation on the preview URL.
4. Merge the reviewed branch into the production branch configured for cycloneproject-black.vercel.app, or promote the verified preview in Vercel.

The production deployment has not been updated by these local changes.
