# CycloStage-India model evaluation

## Original artifact audit

The saved image baseline trained on 20 Tauktae frames and matched 16 of 44 Fani labels (36.4%). It learned six stages. Deep Depression and Severe Cyclonic Storm each had three test observations and zero recall. Super Cyclonic Storm had zero training and test support. The original six-hour regression scored 6.533 kt MAE against 5.820 kt for persistence on 61 Fani forecasts. These values come from models/image.json and models/change.json.

## Expanded image study

| Partition | Storms | Unique original scans |
|---|---|---|
| train | Fani, Gaja, Hudhud, Nivar, Phailin, Vardah | 247 |
| validation | Ockhi, Tauktae | 66 |
| test | Nisarga, Yaas | 40 |
| external | Akvan, Arnab, Murasu | 74 |

The split unit is the cyclone. A training-only 180-degree rotation doubles the optimization examples. Input features use pixel intensity, spatial statistics, gradients and a training-fitted standardizer. The categorical head minimizes cross-entropy plus 0.3 times the expected absolute seven-stage distance. Inverse-frequency class weights multiply an additional factor of two within six hours of a recorded grade change. Lineage, wind, timestamps and location are excluded from its inference features. The reference instant is the first archived report with the changed grade. Sparse sampling limits transition timing precision.

Validation cross-entropy selected epoch 12. Temperature 0.75 reduced validation negative log-likelihood from 1.7306 to 1.7299. Confidence remains an experimental score, particularly under a change in image product.

| Experiment | Images | Accuracy | Balanced accuracy | Macro F1 | Weighted F1 | Mean ordinal error | Within one stage |
|---|---|---|---|---|---|---|---|
| Cross-entropy | 40 | 15.0% | 10.8% | 0.091 | 0.117 | 1.700 | 40.0% |
| Without balance | 40 | 12.5% | 9.2% | 0.080 | 0.104 | 1.775 | 37.5% |
| Without ordinal loss | 40 | 7.5% | 7.5% | 0.080 | 0.080 | 2.450 | 30.0% |
| Without transition weights | 40 | 10.0% | 10.8% | 0.142 | 0.130 | 2.425 | 30.0% |
| Full objective | 40 | 7.5% | 7.5% | 0.080 | 0.080 | 2.425 | 30.0% |
| Frozen ImageNet ResNet-18 and balanced linear head | 40 | 40.0% | 42.9% | 0.408 | 0.394 | 1.250 | 62.5% |

Ablations use identical images, augmentations and storm splits, with separate validation stopping for each loss. Removing transition weights raised historical accuracy and macro F1. The full objective underperformed both plain cross-entropy and the frozen ResNet benchmark. Historical baseline scores use different test storms.

## Hybrid results by storm and period

| Experiment | Images | Accuracy | Balanced accuracy | Macro F1 | Weighted F1 | Mean ordinal error | Within one stage |
|---|---|---|---|---|---|---|---|
| test / all | 40 | 7.5% | 7.5% | 0.080 | 0.080 | 2.425 | 30.0% |
| test / transition | 33 | 9.1% | 12.0% | 0.100 | 0.076 | 2.394 | 30.3% |
| test / stable | 7 | 0.0% | 0.0% | 0.000 | 0.000 | 2.571 | 28.6% |
| test / Nisarga | 19 | 15.8% | 15.0% | 0.125 | 0.132 | 2.211 | 26.3% |
| test / Yaas | 21 | 0.0% | 0.0% | 0.000 | 0.000 | 2.619 | 33.3% |
| external / all | 74 | 9.5% | 13.3% | 0.086 | 0.077 | 1.392 | 54.1% |
| external / transition | 42 | 14.3% | 17.5% | 0.112 | 0.128 | 1.262 | 61.9% |
| external / stable | 32 | 3.1% | 5.0% | 0.024 | 0.015 | 1.562 | 43.8% |
| external / Akvan | 29 | 3.4% | 1.9% | 0.029 | 0.053 | 1.586 | 41.4% |
| external / Arnab | 21 | 23.8% | 33.3% | 0.197 | 0.223 | 0.952 | 81.0% |
| external / Murasu | 24 | 4.2% | 3.6% | 0.045 | 0.053 | 1.542 | 45.8% |

## Stage support and errors

| Cohort | IMD | Precision | Recall | F1 | Support |
|---|---|---|---|---|---|
| test | D | 0.429 | 0.375 | 0.400 | 8 |
| test | DD | 0.000 | 0.000 | 0.000 | 6 |
| test | CS | 0.000 | 0.000 | 0.000 | 12 |
| test | SCS | 0.000 | 0.000 | 0.000 | 7 |
| test | VSCS | 0.000 | 0.000 | 0.000 | 7 |
| test | ESCS | 0.000 | 0.000 | 0.000 | 0 |
| test | SuCS | 0.000 | 0.000 | 0.000 | 0 |
| external | D | 0.000 | 0.000 | 0.000 | 7 |
| external | DD | 0.091 | 0.200 | 0.125 | 5 |
| external | CS | 0.231 | 0.130 | 0.167 | 23 |
| external | SCS | 0.000 | 0.000 | 0.000 | 30 |
| external | VSCS | 0.086 | 0.333 | 0.136 | 9 |
| external | ESCS | 0.000 | 0.000 | 0.000 | 0 |
| external | SuCS | 0.000 | 0.000 | 0.000 | 0 |

Zero-support stages are shown with zero-valued precision/recall/F1 by convention. Macro F1 and balanced accuracy average over actual stages with support. Within-one-stage accuracy includes exact matches. The full confusion matrix and scored observations are in models/study.json. The dashboard links each cell to its images. Only 17 chronological external frames in the earlier sequence experiment admitted a temporal prior. The new hybrid head uses single images and transition-weighted training.

## Wind-change forecasting

| Horizon | Model | Test cases | MAE (kt) | RMSE (kt) | Direction accuracy |
|---|---|---|---|---|---|
| 6 h | Persistence | 52 | 7.02 | 9.58 | 23.1% |
| 6 h | Ridge | 52 | 5.78 | 8.15 | 57.7% |
| 6 h | Time-delay neural network | 52 | 5.33 | 7.39 | 57.7% |
| 12 h | Persistence | 52 | 12.69 | 15.32 | 7.7% |
| 12 h | Ridge | 52 | 10.34 | 13.82 | 75.0% |
| 12 h | Time-delay neural network | 52 | 8.35 | 10.89 | 71.2% |
| 24 h | Persistence | 41 | 20.85 | 23.77 | 2.4% |
| 24 h | Ridge | 41 | 18.21 | 21.97 | 65.9% |
| 24 h | Time-delay neural network | 41 | 15.64 | 18.71 | 73.2% |

Each example needs exact wind records at issuance, three and six hours beforehand, and the verification time. Models predict the future change in knots. Ridge and an eight-unit tanh time-delay neural network use the same historical features. Persistence predicts zero change. Direction compares weakening, steady and strengthening after rounding the prediction to the nearest knot. Validation MAE selected Ridge at each horizon. External verification counts are small. The dashboard displays individual issued forecasts and verification values.

## Reproduce

Run python stage_study.py, python forecast_study.py and python expanded_resnet.py from the repository root. The first two use requirements-local.txt. Transfer learning additionally requires compatible PyTorch and torchvision packages and ImageNet ResNet-18 V1 weights. Training artifacts are checked in for Flask inference without PyTorch. Prior experiments remain reproducible with research.py and resnet_experiment.py.
