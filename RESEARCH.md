# CycloStage-India research protocol

The predicted quantity is the IMD **intensity class**. The project uses seven ordered classes, D, DD, CS, SCS, VSCS, ESCS and SuCS. It has no independent cloud-structure annotations. Classifier scores are normalized model probabilities. Calibration on new storms remains unverified.

## Design

The split was fixed before evaluation on Yaas. Fani and Nivar supply all fitting data, Tauktae supplies all validation data and Yaas supplies all test data. The four enhanced-colour Amphan frames remain a separate presentation set. The loader checks file hashes for duplicate images including exact copies of presentation frames. Scalers and class-balancing weights use fitting rows alone. Each model uses the same labelled test frames. A single test storm limits the strength of inferences about other seasons and basins.

* **Balanced logistic regression.** A conventional multiclass logistic classifier uses spatial brightness, texture and histogram features, matching the legacy feature extractor. This comparison refits on Fani and Nivar. The original deployed model has its own training split and artifact.
* **Ordinal classifier.** For each successive threshold among supported stages, an independent logistic model learns whether the observed stage exceeds the threshold. Inverse-frequency stage weights balance its binary cross-entropy losses. A large ordinal error crosses multiple thresholds. Inference enforces monotone exceedance probabilities and differences them to obtain stage probabilities.
* **Transition-aware classifier.** Supervised counts of adjacent, same-storm stage pairs exactly three hours apart fit a transition matrix, with one pseudo-count per cell. The forward filter raises the previous posterior's predicted transition prior to a validation-selected power and multiplies it by the current image probabilities, then renormalizes. The matrix is advanced by one to four steps only for exact 3, 6, 9 or 12-hour gaps. Longer or irregular gaps restart from image evidence. The model receives only earlier predicted distributions during inference. Time order and a verified common storm are prerequisites. The validation sweep minimizes ordinal MAE, with macro F1 and lower prior strength breaking ties.
* **ResNet-18 transfer experiment.** The optional benchmark freezes the ImageNet-1K backbone. A balanced multiclass linear head learns on 512 pooled features. Four Grad-CAM overlays use the class-specific pre-softmax derivative at layer4, aligned to the checkpoint's 224-pixel input crop. Their associated scores belong to this benchmark. Heatmaps measure sensitivity of the fitted model and require expert review for meteorological interpretation. [Torchvision checkpoint and input transforms](https://docs.pytorch.org/vision/main/models/generated/torchvision.models.resnet18.html)

Per-stage support is the count of recorded observations of that stage in the test set. Confusion matrix rows give recorded stages and columns give predicted stages. Macro F1 averages only stages with test observations. Ordinal MAE measures mean absolute distance in the seven-stage ordering.

## Reproduction

From the project root with the local requirements installed:

    python research.py --resnet
    python -m unittest test_research
    python resnet_experiment.py "Sample Images/amphan-20200516-0300.jpg" heatmap.jpg

The ResNet command requires PyTorch and torchvision locally and downloads the official 44.7 MB checkpoint on first use. The serving application reads compact JSON parameters and precomputed presentation overlays. Heavy training libraries and the checkpoint stay outside the Vercel request path. Run `python research.py` to fit the lightweight comparisons alone. That command replaces the experiment report with the results of that run.

See [the saved report](models/research.json) for split counts, validation settings, withheld-storm metrics, transition errors and per-frame test predictions.
