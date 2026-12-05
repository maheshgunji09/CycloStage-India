# Cyclone Atlas dataset sources

## Archive inventory

| Cyclone | Track observations | Matched scans | Study assignment |
|---|---|---|---|
| Fani | 64 | 44 | train |
| Amphan | 44 | 4 | presentation |
| Tauktae | 40 | 20 | validation |
| Yaas | 31 | 21 | test |
| Nivar | 28 | 27 | train |
| Hudhud | 51 | 42 | train |
| Phailin | 44 | 26 | train |
| Vardah | 54 | 49 | train |
| Ockhi | 52 | 46 | validation |
| Gaja | 63 | 59 | train |
| Nisarga | 23 | 19 | test |
| Biparjoy | 97 | 0 | train |
| Michaung | 34 | 0 | train |
| Remal | 30 | 0 | test |
| Dana | 27 | 0 | validation |
| Arnab | 27 | 21 | external |
| Murasu | 26 | 24 | external |
| Akvan | 33 | 29 | external |

The partition denotes the storm assignment. An image experiment uses only rows with verified frames. A forecast additionally requires the exact wind history and future verification time. Amphan is reserved for presentation. Dates and identifiers in /dataset-metadata.csv identify individual observations.

## Provenance

Fani, Amphan, Tauktae, Yaas and Nivar retain their existing IMD report links in tracks.json. Hudhud adds 51 positions from Table 1. The date column and report lifecycle identify October 2014 despite the table caption’s year typo. [IMD Hudhud report](https://rsmcnewdelhi.imd.gov.in/uploads/report/26/26_fac6af_hud.pdf#page=7)

Phailin, Vardah, Ockhi, Gaja, Nisarga, Biparjoy, Michaung, Remal and Dana use NEWDELHI agency fields in NOAA’s IBTrACS v04r01 mirror. The importer filters the original-position indicator, cyclone name, season and official grade. It retains reported three-minute winds and central pressure. NOAA distributes these records. IMD is the observing agency. The four 2023–24 storms contribute track and wind records. Their years fall outside the INCYDE release. [IBTrACS data and technical documentation](https://www.ncei.noaa.gov/products/international-best-track-archive) · [IMD animation archive](https://rsmcnewdelhi.imd.gov.in/Sat_Radar_Animation.php)

Historical classification inputs are original INCYDE infrared crops. This research dataset uses INSAT-3D/3DR Indian Ocean imagery from 2013–21 and is distributed under CC BY 4.0 by Arindam Ghosh and Inderpreet Singh. Only original archive names ending in _1.jpg are eligible. The import verifies ZIP CRC and image decoding. New mirrored-track joins additionally exclude timestamps shared with a second storm. A per-frame platform assignment is unavailable for these crops. [INCYDE v1](https://doi.org/10.5281/zenodo.8015544)

Akvan, Murasu and Arnab use the previously verified 2026 IMD bulletins and 74 INSAT panels. Their manifests contain scan times, instrument, source document and page. Labels correspond to the matched bulletin. Scan starts can differ by up to three hours. The original panels and separate cropped images preserve provenance. See each storm’s sources.json.

NASA terrain and Natural Earth coastline imagery are display resources. Training uses satellite observation crops. Structural eye and band labels are unavailable. The indexed metadata retains missing wind, pressure and imagery explicitly.

## Additional imports

Download the North Indian Ocean CSV from the official IBTrACS v04r01 access directory and run python import_historical.py PATH_TO_CSV. Run python prepare_images.py --hudhud and python prepare_images.py --historical to reproduce the new exact-time joins. These commands require requests and access to Zenodo byte ranges. Historical archive revisions can change results. The checked-in manifests fix the evaluated version.

The direct RSMC best-track landing-page request timed out during this run. No authenticated MOSDAC Level-1 product was imported. To add a verified export, supply a local JSON manifest to python import_reviewed_ir.py MANIFEST.json. Each row needs file, storm, time (ISO with timezone), official image_source URL, product_id, sensor, channel, crop_box [left, top, right, bottom] and annotation_free set to true after visual inspection. Use a thermal-infrared image with a documented scan time. The importer rejects unverified track joins and external storms, then stores the cropped image under training/mosdac. Rerun all three study scripts after importing. [MOSDAC archive](https://www.mosdac.gov.in/)
