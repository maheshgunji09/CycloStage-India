# SIH26070 implementation and evidence

The supervised target is the ordered IMD intensity grade. The archive has seven possible grades. The availability of labelled satellite frames determines which grades an experiment can learn and evaluate. The data do not provide expert annotations for eye formation, band structure or cloud organization.

| Problem statement requirement | Implementation and evidence | Dashboard and limitations |
| --- | --- | --- |
| Prepare labelled samples | `prepare_images.py`, `import_historical.py`, `build_recent.py` and `import_reviewed_ir.py` join Indian satellite scans to IMD observations. There are 353 historical study frames, 74 external frames and four presentation images. | Dataset Explorer links observations to images and sources and exports CSV. Four 2023–24 storms have track data only. Bulletin scan and reporting times can differ. |
| Train a supervised classifier | `model.py` retains the original image classifier. `stage_study.py` fits image-only categorical and transition-weighted ordinal objectives. `expanded_resnet.py` fits a balanced linear head on frozen ResNet-18 embeddings. All splits group complete storms. | Multi-image analysis runs the deployed image heads on up to four images. The expanded ResNet benchmark and its Grad-CAM examples are available in the laboratory. Test support is limited to two historical storms. |
| Report per-class metrics | `models/study.json` contains stage-level support, precision, recall, F1, confusion matrices and per-image results. `templates/study.html` renders the results. | The full hybrid scores 7.5% accuracy and 0.080 macro F1 on 40 historical test images. Frozen ResNet scores 40.0% and 0.408. ESCS and SuCS have zero historical test support. |
| Predict intensity change | `forecast_study.py` constructs issuance-time wind histories and scores exact future observations. `models/forecast_study.json` contains individual forecasts and verification. | Intensity Forecast displays historical winds and retrospective predictions. Validation-selected ridge MAE is 5.78, 10.34 and 18.21 kt at 6, 12 and 24 h. Missing intervals reduce sample counts. |
| Analyze neighbouring-stage errors | `stage_study.py` records signed stage labels, absolute ordinal distance, transition flags and scores by storm and period. | The laboratory links confusion cells to the corresponding scans and stage timelines. Hybrid within-one-stage accuracy is 30.0% historically and 54.1% externally. Transition times are bounded by the cadence of IMD reporting. |

## Interpretation

The original classifier reproduced 16 correct labels on 44 Fani images. The expanded study tests different storms. Comparisons between objectives use the same expanded test cohort. Removing transition weighting improved historical macro F1 from 0.080 to 0.142. This experiment supplies no evidence of a performance gain from that weighting. The external cohort uses preliminary operational labels and bulletin imagery. Its scores measure agreement under those conditions.

## Verification and implementation files

Run `python -m unittest discover -s tests` and `python -m unittest test_research`. The desktop/mobile interaction suite is in `tests/dashboard_browser.py`. It exercises archive navigation, playback, four-image inference, research interactions, forecasts and the offline presentation. Warm local browser timings from this release were 240 ms for the overview document and 61 ms from requesting four Akvan classifications to rendered results. Production cold starts and network latency require a deployed measurement.

The Flask routes and CSV export live in `app.py`. Dashboard integration uses `templates/atlas.html`, `templates/study.html`, `templates/forecast.html` and `public/static/atlas.js`. New tracks are in `datasets/historical_tracks.json` and `datasets/hudhud_track.json`; matched images and manifests are in `training/historical` and `training/hudhud`. Model outputs are in `models/study.json`, `models/hybrid.json`, `models/map_estimates.json`, `models/forecast_study.json`, `models/expanded_resnet*.json` and `models/gradcam`. Additional regression coverage lives in `tests/test_compliance.py`.

See [source inventory](DATASET_SOURCES.md) for storm-level coverage and import requirements, [model evaluation](MODEL_EVALUATION.md) for exact experiments and [README](README.md) for local setup and Vercel preview deployment.
