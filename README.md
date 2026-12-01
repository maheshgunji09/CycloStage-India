# Cyclone Atlas · SIH26070

- **Vercel deployment**: `app.py` exposes the Flask WSGI `app` entrypoint using `requirements.txt` and `vercel.json`.
- **Local Streamlit dashboard**: Double-click **Start Dashboard.cmd** on Windows, or run `python -m streamlit run streamlit_app.py`. For a fresh Python 3.11 environment install the full local packages with `python -m pip install -r requirements-local.txt` first. The dashboard reads local files and requires no map service, API key, or internet connection once installed.

## Presentation

1. In **Track explorer**, select Fani, Amphan, or Tauktae. Move the timeline or select a track observation to view its IMD record. Matched frames display beside the map.
2. Open **Image briefing**, leave the four Amphan observations selected, and choose **Analyze images**. Alternatively upload up to four satellite images. Exact copies of presentation files recover the corresponding archive metadata. For other files the classifier supplies only a stage estimate.
3. Open **Model evaluation** for storm-disjoint metrics, confusion counts and neighbouring-stage errors.

## Data and interpretation

The archive contains 148 IMD observations. Source report links accompany each row in tracks.json. The four IMD Amphan presentation frames and their records are in Sample Images and samples.json. Treat these as historical reconstructions.

The 64 storm-centred training/evaluation frames are from Arindam Ghosh and Inderpreet Singh, [INCYDE](https://doi.org/10.5281/zenodo.8015544), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Filenames were matched to exact IMD observation times for the selected storm periods. training/incyde/manifest.json records both sources. Coastlines are a clipped extract of Natural Earth's public-domain 1:110m land polygons.

## Reproduce the baselines

    python model.py train-images training/incyde/manifest.json
    python model.py train-change tracks.json

To fetch the included INCYDE subset again, run `python prepare_images.py` with internet access. The image model uses grayscale spatial brightness and texture features with balanced logistic regression. It estimates IMD intensity categories. Separate structural labels have not been collected.

The split trains on 20 Tauktae images and evaluates on 44 Fani images. Accuracy is 36.4%. Five ESCS frames were called VSCS and four VSCS frames were called ESCS. The training set has six stages. Amphan is reserved in full, including its super cyclonic storm frame. All four enhanced-colour Amphan report panels receive incorrect estimates from this infrared baseline. This implementation demonstrates the workflow; the sample sizes and product mismatch limit its skill.

The wind-change ridge regression predicts the six-hour difference from current wind using exact-time pairs. Its Fani mean absolute error is 6.53 kt versus 5.82 kt for unchanged wind. The displayed estimates are experimental.

## Regional map references

The 1 December 2026 regional view includes Invest 91W northwest of Aceh and Invest 90S west of Bengkulu from BMKG's 1–7 December outlook. regional_systems.json stores the cited regions and approximate display anchors. These records are excluded from training. Select an IMD storm to play its observed track or inspect matched images. The offline terrain is a cropped NASA Blue Marble Next Generation composite distributed with Matplotlib Basemap v1.3.9. Cloud evolution and live weather layers are unavailable.
