# Cyclone Atlas · SIH26070

Cyclone Atlas is a historical Indian cyclone dashboard with a Flask web application and an offline presentation export. CycloStage-India is its experimental image-stage research engine.

## December 2026 research release

The archive contains 768 track observations across 18 cyclones and 431 matched images. The expanded image study assigns 247 frames to training, 66 to validation and 40 to historical testing. Another 74 frames from three 2026 storms form the external cohort. Four Amphan images are reserved for presentation.

Open **AI research laboratory** to compare the classification objectives and select a confusion-matrix cell to inspect its images. Open **Intensity forecast** to compare persistence, ridge regression and a time-delay neural network at six, twelve and twenty-four hours. Dataset Explorer exports observation metadata, including provenance and storm assignments.

See the [source inventory and import workflow](DATASET_SOURCES.md), [model evaluation and reproduction instructions](MODEL_EVALUATION.md) and [problem statement compliance report](PROBLEM_STATEMENT_COMPLIANCE.md). Earlier experiment summaries below describe their original datasets and splits.

## Run the dashboard

From the project directory using Python 3.11:

    python -m pip install -r requirements.txt
    python app.py

Open **http://127.0.0.1:5000**. Start in Overview, select a storm in Track explorer, then open Multi-image analysis and click Analyze images for the four Amphan observations. Presentation mode downloads a self-contained HTML map and four archived model briefings. Open that file directly before disconnecting from the internet. Voice playback uses an installed English or Hindi browser voice. A transcript is available if a matching voice is missing.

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

## 2026 IMD operational archive

The overview opens the 2026 archive through three cyclone cards. Choose **Analyze cyclone** for four chronological sample images, **View track** for playback, or **Explore dataset** for records and CSV export. The comparison slider displays the latest available scan of each cyclone at the selected elapsed hour. The research laboratory links the external evaluation report.

| Cyclone | IMD positions | Unique thermal infrared scans | Stages with images |
| --- | ---: | ---: | --- |
| Akvan | 33 | 29 | D, DD, CS, SCS |
| Murasu | 26 | 24 | D, DD, CS, SCS |
| Arnab | 27 | 21 | D, DD, CS, SCS, VSCS |

Each storm directory under `datasets` contains the reviewed source table, original panels, 256-pixel WebP crops, operational track, transition intervals, metadata, source URLs and external evaluation. Presentation files under `Sample Images` reference the same canonical crops. `datasets/recent.json` summarizes coverage and missing fields. `datasets/evaluation.json` includes per-scan predictions, class probabilities, confusion matrices, class support, weighted and macro F1, ordinal error, neighbouring-stage accuracy, transition subsets, historical comparison and model hashes.

These are preliminary IMD national bulletins, RSMC advisories and press releases. Each row links its source. Image metadata includes a separate source, PDF page, scan start and scan end. Original embedded satellite panels are retained locally. Crops omit product headers and bulletin intensity annotations. Geographical overlays from the satellite product remain visible. These images are rendered bulletin products. Calibrated MOSDAC radiance files and final IMD best tracks were unavailable in this collection.

The reference stage belongs to the IMD position observation. Scan starts differ by up to three hours. Stage-change flags compare consecutive archived positions across the reported interval. A stable endpoint pair cannot rule out changes within a gap. Wind ranges retain their published endpoints. Scalar wind and pressure columns are populated where available from advisories. A quality note identifies conflicting wind estimates. Landfall times describe crossing windows. The remnant date records weakening to a low-pressure system.

### Reproduce or extend the archive

Run from the project root using Python 3.11 and the existing local dependencies.

```powershell
python -m pip install -r requirements-local.txt
python build_recent.py
python evaluate_recent.py
python -m unittest discover -s tests
python -m unittest test_research
python app.py
```

To import additional official bulletins, install the optional local packages with `python -m pip install requests pypdf`. Run `python import_imd_bulletins.py` and `python import_imd_pressure.py`, inspect changes in each storm's `reviewed.csv`, then rebuild and evaluate. Both importers match the analysis timestamp. The pressure importer also matches the coordinates. The source PDF cache stays under the ignored `datasets/source_documents` directory.

For a manual import, register the official URL in `datasets/bulletins.json`, retain the original embedded satellite panel in the storm's `original_images` directory under the source PDF basename, and append a reviewed row in UTC order. Record the image document, PDF page, sensor, scan window and day offset where the scan crosses a UTC date relative to the position report. Check the panel's geographical extent before applying the crop for its domain. Rebuild with `build_recent.py` to validate times, spatial coordinates, wind fields and image uniqueness. Review the exported crops and missing-field counts. Use a separate dataset version if a subsequent final best track revises an operational label.

Both deployed classifiers were frozen for external scoring. The baseline classified 19 of 74 images correctly, and the ordinal model classified 17 of 74 correctly. The ordinal model used its temporal prior on 17 frames with supported scan intervals. Research metrics describe this three-storm sample. They measure agreement with operational labels and do not establish operational forecasting skill.

### Changed files and deployment

Data preparation is in `build_recent.py`, `import_imd_bulletins.py`, `import_imd_pressure.py` and `evaluate_recent.py`. The Flask integration is in `app.py`. The views and interactions are in `explorer.html`, `templates/atlas.html`, `templates/presentation.html` and `public/static/atlas.{js,css}`. The new archive and demonstration files live under `datasets` and `Sample Images`. Regression coverage is in `tests/test_recent.py` and `tests/dashboard_browser.py`. The ignore files and Vercel function configuration exclude local acquisition caches and full-size originals from deployment. The repository retains the originals for offline research. Follow the existing Vercel deployment steps above with the generated data and model artifacts included.

Local verification on 4 December 2026 passed nine dashboard and dataset tests, four research tests, the desktop and mobile browser suite, and the offline map playback suite. In one warm Chrome run, the overview document loaded in 342 ms and four Akvan images took 62 ms from click to rendered results. Hosted latency and device voice availability vary.
