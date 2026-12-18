# 01 — Research papers: how to raise day-ahead dense-fog forecast accuracy (Kohra Desk)

Research-papers agent report, 18 Dec 2026. Written for the final-plan agent.

## 0. How this was researched (and what I could not access)

- **Access limits:** In this cloud session, `WebFetch` could not reach `arxiv.org`, `eprints.iisc.ac.in` or `www.tropmet.res.in`. DNS failed because these hosts are not on the session's network allowlist. Following the tool's guidance, I stopped trying further hosts. **Every paper below was read through search-engine abstracts and snippets (WebSearch)**, which included the publisher abstract and sometimes text excerpts from the full paper. **I did not read any full PDF end to end.** Each entry records the access level. To read the full texts, add `arxiv.org`, `journals.ametsoc.org`, `link.springer.com`, `mdpi.com`, `acp.copernicus.org` and `api.semanticscholar.org` to the environment's allowed hosts.
- I did not invent any numbers. Where sources disagree, both values are given and the conflict is flagged.
- **Our own baseline, restated in standard scores** (derived from 00-context: 421 nights, 114 events, POD 0.82, FAR 0.46):
  - Contingency table: hits ≈ 93, misses ≈ 21, false alarms ≈ 80, correct negatives ≈ 227.
  - **CSI ≈ 0.48, ETS (GSS) ≈ 0.32, POFD ≈ 0.26, Peirce/TSS ≈ 0.56, frequency bias ≈ 1.52.** We forecast fog about 1.5 times as often as it happens.
  - Persistence: CSI ≈ 0.38. "Likely" level (0.62 / 0.33): CSI ≈ 0.47.
  - Sampling noise: with 114 events, the 95% CI on POD is about ±7 pp. With about 20 events per airport it is about ±17 pp. Most per-airport differences are therefore noise. Patna (FAR 63%) and Jaipur (FAR 67%) stand out.

### Literature benchmarks for dense fog (vis < 200 m) at Delhi IGI, single site

These are easier than our leave-one-airport-out setup, so they are not a like-for-like comparison.

| System | POD/HR | FAR | CSI | Source |
|---|---|---|---|---|
| WRF 2 km real-time (WiFEX), 43 events | 0.78 | 0.19 (abstract) / 0.14–0.15 (body) | 0.6 | Pithani et al. 2020 |
| IMD-GFS + forecaster "value addition", 24 h | 0.92 | 0.28 | 0.68 | Arun et al. 2022 |
| IITM 21-member EPS, 50% prob. threshold | 0.95 | 0.43 | 0.55 | Parde et al. 2022 |
| **Ours (6 airports, LOAO)** | 0.82 | 0.46 | ≈0.48 | 00-context |

---

## 1. Papers ranked by relevance to our problem

### Tier A — directly about IGP / Delhi dense fog forecasting

#### 1. Real-Time Forecast of Dense Fog Events over Delhi: The Performance of the WRF Model during the WiFEX Field Campaign
- **Authors / year / venue:** Pithani, P., Ghude, S. D., et al. (IITM and co-authors; I did not verify the full author list). 2020. *Weather and Forecasting* 35(2), 739–756.
- **URL:** https://journals.ametsoc.org/waf/article/35/2/739/344916 ; open copy at https://opensky.ucar.edu/system/files/2024-08/articles_24086.pdf
- **Access:** abstract plus search-engine excerpts of the body.
- **Method:** WRF at 2 km, run in real time. Visibility is diagnosed from model output. Initial conditions come from IITM GFS. Verification covers 43 very-dense-fog episodes (vis < 200 m) at IGI over winters 2016-17 and 2017-18.
- **Key numbers:**
  - Hit rate 0.78.
  - FAR is 0.19 in the abstract, but the body computes 5/(29+5) = 0.14, and another excerpt gives 0.15. The numbers are inconsistent.
  - Missing rate 0.32 is quoted. It is inconsistent with HR 0.78, so verify before citing.
  - CSI 0.6.
  - Mean fog-onset error is about 4 h, much larger than the dissipation error.
  - Failed cases came from large near-surface RH and temperature errors inherited from the GFS initial conditions.
- **2-day takeaway:**
  - (a) A good NWP model at a single airport achieves CSI ≈ 0.6. Use that as the "expert" benchmark on the slide.
  - (b) **Onset timing is the weak spot even for 2 km WRF.** Score the night-level forecast (fog any time 00–10) as the headline. Treat hourly alerts as indicative only. This explains our hourly FAR of 65%.
  - (c) Misses come from near-surface humidity errors. Correcting NWP humidity bias is the main lever (see ideas #2 and #3).

#### 2. WiFEX: Walk into the Warm Fog over Indo-Gangetic Plain Region
- **Authors / year / venue:** Ghude, S. D., et al. 2023. *BAMS* 104(5), E980–E1005. DOI 10.1175/BAMS-D-21-0197.1
- **URL:** https://journals.ametsoc.org/view/journals/bams/104/5/BAMS-D-21-0197.1.xml
- **Access:** abstract plus excerpts.
- **Method:** Overview of the multi-winter IGI field campaign. Measured micrometeorology, radiation, turbulence, aerosol and droplet microphysics, alongside the WRF forecasting system.
- **Key numbers (Jan 2016 case):**
  - The 10 m layer cooled at about **2 °C/h**, building a strong surface inversion.
  - Near-surface RH rose from about **62% to 85%** within a few hours, then the air saturated and fog deepened rapidly.
  - Sources disagree on scope: one says the campaign covered more than 90 dense fog events, another gives a 2016-18 study window.
- **2-day takeaway:** Sudden onset in the IGP is a **rapid evening/night cooling** event. Add a feature for forecast evening-to-night cooling, T(18 IST) − T(min overnight), and the forecast **T − Td at sunset**. The literature supports both as onset precursors.

#### 3. Operational Probabilistic Fog Prediction Based on Ensemble Forecast System: A Decision Support System for Fog
- **Authors / year / venue:** Parde, A. N., Ghude, S. D., et al. 2022. *Atmosphere* 13(10), 1608. DOI 10.3390/atmos13101608 (open access).
- **Access:** abstract plus excerpts.
- **Method:** IITM 21-member WRF ensemble with a visibility diagnostic, producing probabilistic fog/visibility forecasts for 4 visibility categories at 6 IGP airports. Compared with the deterministic control run. Verified at IGI over 2020-21 and 2021-22.
- **Key numbers:** At a 50% probability threshold, **HR 0.95, FAR 0.43, MR 0.04, CSI 0.55**. The ensemble beat the control run (I could not retrieve the control's numbers). Also uses ROC.
- **2-day takeaway:** Even a 21-member, km-scale ensemble has **FAR ≈ 0.43**. Our FAR of 0.46 is in the same league, and we should say so. The cheap version of this idea is a **"poor-man's ensemble"**: pull the same variables from several Open-Meteo models (ECMWF IFS, GFS, ICON, etc.) or from the Open-Meteo ensemble API. Feed the logistic model the mean and spread, or the fraction of models predicting near-saturation (see idea #5).

#### 4. A study to improve the fog/visibility forecast at IGI Airport, New Delhi during the winter season 2020–2021
- **Authors / year / venue:** Arun S. H., et al. 2022. *J. Earth System Science* 131, 124. DOI 10.1007/s12040-022-01874-5
- **Access:** abstract only.
- **Method:** IMD-GFS output (RH, surface winds, backing/veering winds) plus a forecaster "value addition" method. 24 h and 48 h forecasts, verified against METAR and SYNOP for Dec–Jan.
- **Key numbers:**
  - 24 h: **hit rate 0.92, CSI 0.68, FAR 0.28**.
  - 48 h: weaker, with the authors saying it "needs work".
  - Recommended visibility tolerance ±100 m.
- **2-day takeaway:** Wind *backing/veering* (direction change) appears as a predictor. Add forecast 10 m wind-direction change and evening→night wind-speed drop. Cite this as a benchmark only; it is a single site with a human in the loop.

#### 5. Fog trends in India: relationships to fog type and western disturbances
- **Authors / year / venue:** Smith, D. K. E., et al. 2022/2023. *Int. J. Climatology*. DOI 10.1002/joc.7832
- **Open copy:** https://eprints.whiterose.ac.uk/189998/
- **Access:** abstract plus secondary excerpts.
- **Method:** 2000-2020 fog climatology at about 69 Indian stations, typed by mechanism and cross-referenced with a western disturbance (WD) catalogue.
- **Key numbers:**
  - Radiation fog is about 68% of all fog events and about 70% of dense fog events.
  - Fog frequency trends upward at Delhi, Lucknow and Patna.
  - **46.9% of Delhi Dec–Jan radiation-fog onsets occurred with an active WD**, but only 32.3% of WDs coincided with fog onset.
- **2-day takeaway:** Add a **"post-WD" signal**: rain or cloud in the previous 24–72 h, followed by clearing low cloud on the forecast night. This is cheap to compute from Open-Meteo (precipitation_sum lagged; cloud_cover_low). WD is a conditional ingredient, not a rule.

#### 6. Assessment of fog conditions over capital city Delhi (India) during December 2023–January 2024
- **Authors / year / venue:** Kant, S., Kumar, N., Jenamani, R. K. 2025. *Natural Hazards* 121(10). DOI 10.1007/s11069-025-07273-5
- **Access:** abstract only.
- **Key numbers:**
  - In dense and very dense fog, **dew-point depression was ≤ 1.0 °C for 75–100% of the time**.
  - **Winds were 0–6 kt**, mostly W/NW.
  - RH > 95% on about 78% of dense-fog days (from a secondary snippet).
  - 17 WDs passed in two months. Dense fog also occurred without a WD.
- **2-day takeaway:** Use thresholded or "hinge" features, e.g. hours overnight with forecast T−Td ≤ 1 °C (or ≤ 2 °C to allow for model dry bias) and wind ≤ 3 m/s. These work better in logistic regression than raw means.

#### 7. On the Conditions for Onset and Development of Fog Over New Delhi: An Observational Study from the WiFEX
- **Authors / year / venue:** Dhangar, N. G., Lal, D. M., Ghude, S. D., Kulkarni, R., Parde, A. N., Pithani, P., …, Rajeevan, M. 2021. *Pure Appl. Geophys.* 178(9), 3727–3746. DOI 10.1007/s00024-021-02800-4
- **Access:** abstract excerpt.
- **Method:** Four dense-fog events in Jan 2016, studied with tower observations.
- **Key findings:**
  - Fog starts as a shallow, stable, optically thin layer.
  - It then transitions to deep, weakly unstable fog, driven by nocturnal radiative cooling and saturation of the near-surface layer.
  - Whether the air at **20 m** reaches saturation controls the transition to very dense fog.
  - A related WiFEX decision-tree paper found 2 m humidity predicts onset better than 20 m humidity, and that **dense fog can form with RH < 95%** in polluted air.
- **2-day takeaway:** The gridded 2 m humidity of a coarse NWP model will often *not* reach 100% on fog nights. **Do not use an RH ≥ 95–100% hard rule.** Let the model learn from continuous T−Td plus cooling and wind.

#### 8. Challenges in Simulating Prevailing Fog Types Over Urban Region of Delhi
- **Authors / year / venue:** Parde, A. N., et al. 2024. *JGR: Atmospheres* 129. DOI 10.1029/2023JD039772
- **Access:** abstract.
- **Method:** WRF control run vs WRF with HRLDAS-assimilated soil fields, over 2019-20 and 2020-21.
- **Key numbers:**
  - 25 dense-fog (< 500 m) episodes: 14 radiation, 5 cloud-base-lowering, 3 advection+radiation, 3 evaporation (forming within about 1 h after sunrise).
  - The control run **missed 5 of 25 because of a dry bias in initial moisture**.
  - Better soil moisture raised the Fraction Skill Score from 0.36 to 0.44 and **cut radiation-fog onset error by 40%**.
  - Cloud-base-lowering fog was wrongly forecast as radiation fog.
  - Evaporation fog after sunrise dissipates too fast in models.
- **2-day takeaway:**
  - (a) **Soil moisture matters.** Add Open-Meteo `soil_moisture_0_to_7cm` (or 0–1 cm) as a feature, if the Previous Runs API exposes it for our model. Otherwise use lagged precipitation.
  - (b) About 20–30% of dense fog is *not* classical radiation fog. Expect a floor of misses from a single-mechanism model.
  - (c) Some fog forms *after* sunrise (07–09 IST). Our 00–10 window is right, but evening features alone may miss these cases.

#### 9. Forecasts of fog events in northern India dramatically improve when weather prediction models include irrigation effects
- **Authors / year / venue:** Smith, D. K. E., et al. 2024. *Communications Earth & Environment* 5, 141. DOI 10.1038/s43247-024-01314-w (open access).
- **Access:** abstract plus news summary.
- **Method:** Met Office Unified Model with and without winter irrigation over the IGP, for 2016 fog cases.
- **Key findings:** Irrigation counteracts the **common NWP dry bias** over the IGP and improves the spatial extent and timing of simulated fog. Irrigation is a plausible cause of the upward fog trend.
- **2-day takeaway:**
  - Global NWP (what Open-Meteo serves) is **systematically too dry over the irrigated IGP in winter**. Our model should be trained on forecast values, not physical thresholds. This is already true for logistic regression, but argues *against* hard "RH ≥ 97%" rules.
  - Our model should also use a **site-specific humidity bias correction** (idea #3).
  - The Yamuna Expressway runs through irrigated farmland. Expect more fog there than at the urban airports used for training (see #12).

#### 10. WiFEX urban vs rural: IGI (Delhi) vs Jewar — EGU25-15225 conference abstract
- **Authors / year / venue:** Pakkattil, A., et al. 2025. EGU General Assembly abstract.
- **URL:** https://meetingorganizer.copernicus.org/EGU25/EGU25-15225.html
- **Access:** abstract. Not peer-reviewed.
- **Key numbers:** Dec 2023–Feb 2024: **15 dense-fog events at IGI vs 25 at Jewar**. Jewar is the Noida International Airport site, *on the Yamuna Expressway*. The Delhi urban heat island delays onset and brings earlier dissipation. Jewar showed stronger nocturnal cooling, more moisture, more radiation fog and longer-lasting inversions.
- **2-day takeaway:** **This is the single most relevant finding for the expressway.** Training "truth" from urban airports (Delhi, Lucknow, Patna, Jaipur) likely **under-represents fog over the rural expressway**. Options:
  - (a) Add a land-use/urban flag or "rural offset" per stretch.
  - (b) Lower the Watch threshold for rural stretches.
  - (c) Check whether Noida International Airport (Jewar) METAR is now in IEM. If it is, it is the best possible validation site.
  - (d) Present this as a documented reason why the 16 Dec 2025 Mathura scores (0.02–0.27) were too low.
- Related: **Lal et al. 2025, "Urbanisation-driven shifts in fog patterns and fog hole formation in the Indo-Gangetic Plain", *Weather*** (abstract only). Reports a notable *decline* in dense fog in Delhi, with satellite "fog holes" over built-up areas, while fog increases elsewhere. EGU26-17840 (abstract) also reports later onset and earlier dissipation over Delhi urban areas than over surrounding farmland.

#### 11. Aerosol–fog interaction in the IGP (cluster of 4 papers)
- **"Role of atmospheric aerosols in severe winter fog over the Indo-Gangetic Plain of India: a case study"**, *ACP* 24, 6635–6662 (2024). https://acp.copernicus.org/articles/24/6635/2024/
  - Access: abstract. Authors not verified.
  - WRF-Chem with aerosol–radiation interaction and aqueous chemistry made **fog form 1–2 h earlier and last longer**. Humidity-driven aerosol growth raised fog water.
- **Jayakumar, A., et al. 2025, "Development of an integrated modeling framework for visibility and air quality forecasting in Delhi" (DM-Chem)**, *BAMS* 106(2), E261–E274. DOI 10.1175/BAMS-D-24-0194.1 (open copy: ueaeprints.uea.ac.uk/100705).
  - Access: abstract.
  - NCMRWF / UK Met Office real-time visibility + PM2.5 model. The baseline over-predicted dense fog. The aerosol-chemistry version substantially improved visibility and PM2.5 skill. Irrigation improved fog but degraded wind.
- **"Two-Way Relationship between Aerosols and Fog: A Case Study at IGI Airport"**, *Aerosol and Air Quality Research* (abstract).
  - Aerosols act as nuclei at onset and are then scavenged by fog.
- **"Microphysical evolution of fog: Transition from haze to fog in Delhi"** (*Atmospheric Environment*, ScienceDirect S1352231026004589; abstract).
  - WiFEX 2017-18 data. Dense fog grows out of prolonged haze, driven by aerosol hygroscopic growth (NH3 chemistry). Describes a sudden "fog burst" (droplet number ≈ 1500 cm⁻³, LWC ≈ 0.4 g m⁻³).
- **2-day takeaway:** A "haze-to-fog burst" is a documented mechanism for **sudden onset**, which is the Mathura-type event.
  - Add a **PM2.5 / aerosol feature**: Open-Meteo Air-Quality API (CAMS) `pm2_5` forecast for the evening, or observed CPCB/OpenAQ evening PM2.5.
  - Or add an interaction PM2.5 × (T−Td small).
  - Caveat: I found **no paper that tests the ML gain from adding PM2.5 for Indian fog**, so this must be tested, not assumed. Possible lead: GitHub project "AeroViz" (Anwesha-TU) lists PM2.5 and boundary-layer height as inputs for IGI visibility. That is for the GitHub agent.

### Tier B — ML fog forecasting methods and feature engineering

#### 12. Geographic Transferability of Machine Learning Models for Short-Term Airport Fog Forecasting
- **Authors / year / venue:** Cerda Castillo, M. 2025. arXiv:2510.21819 (single-author preprint; not peer-reviewed).
- **Access:** abstract plus excerpts. arxiv.org was blocked for full text.
- **Method:**
  - XGBoost ("FOG-Net"), trained on Santiago SCEL 2002-2009 and tested on SCEL 2010-12.
  - **Zero-shot** transfer to Puerto Montt, San Francisco and London.
  - Data: ERA5 plus METAR, about 19 atmospheric variables. **Geographic coordinates deliberately excluded.**
- **Key numbers:** **AUC 0.923–0.947** across sites up to 11,650 km apart and across radiative, advective and marine fog regimes. **SHAP ranking is consistent across sites: visibility persistence, solar angle and thermal gradients dominate.**
- **2-day takeaway (this is what enables transfer):**
  - (a) **Leave out site IDs and lat/lon.** Use only physically meaningful variables, which suits our leave-one-airport-out test.
  - (b) **Persistence of observed visibility is the top feature.** We already have it, since persistence alone gives POD 55%. Add *last night's minimum visibility* and *hours of fog last night* from METAR as **inputs to the model**, not just as a baseline.
  - (c) Add **thermal-gradient features**: T2m − T925 (or T2m − T850) as an inversion/stability proxy, and the evening cooling rate.
  - (d) Add time and solar features: night length or hours since sunset, day-of-season.
  - (e) Note that short-term (nowcast) persistence is far stronger than at our 6–16 h lead. Expect smaller gains.

#### 13. Physics-Informed Lightweight Machine Learning for Aviation Visibility Nowcasting Across Multiple Climatic Regimes
- **Authors / year / venue:** Cerda Castillo, M. Dec 2025. arXiv:2512.16967 (preprint).
- **Access:** abstract.
- **Method:** XGBoost on METAR only. 11 airports, 2000–2024. **14 physics-guided features in 4 groups:** thermodynamic (incl. dew-point depression), kinematic (wind components), temporal context (visibility lags, day/night) and radiative. Predicts vis < 3 mi at +2/+3/+6 h.
- **Key numbers:** Recall **2.5–4.0×** that of operational TAFs at 3 h, with fewer false alarms. SHAP recovers advection, radiation and subsidence drivers.
- **2-day takeaway:** Copy the *feature recipe*: u/v wind components instead of speed alone, dew-point depression, lags, and a day/night flag. Keep the feature count small (about 14), which fits our small sample.

#### 14. Probabilistic nowcasting of low-visibility procedure states at Vienna International Airport (ordered logistic regression) + tree-based / boosting follow-ups
- **Kneringer, P., Dietz, S. J., Mayr, G. J., Zeileis, A.** 2019 (online 2018). *Pure Appl. Geophys.* DOI 10.1007/s00024-018-1863-4
  - Access: abstract.
  - Ordered logistic regression on standard observations, lead 30 min–2 h, scored with the ranked probability score. **Beats persistence and is competitive with human forecasters.**
- **Dietz, S. J., Kneringer, P., Mayr, G. J., Zeileis, A.** 2019. "Forecasting Low-Visibility Procedure States with Tree-Based Statistical Methods", *PAGEOPH*, DOI 10.1007/s00024-018-1914-x.
  - Access: abstract.
  - Trees and forests. A later Dietz et al. paper in *ASCMO* 5, 101 (2019) uses **boosted trees with NWP inputs** for longer leads and studies predictability limits.
- **2-day takeaway:** With small samples (we have 114 events), **(ordered) logistic regression is a respected, publishable choice**. A sensible upgrade is an *ordered* logistic model over the classes {no fog, fog < 1000 m, dense < 200 m}. It uses the more numerous moderate-fog nights to stabilise the dense-fog boundary, which effectively adds training signal without new data.

#### 15. Machine-learning regression applied to diagnose horizontal visibility from mesoscale NWP model forecasts
- **Authors / year / venue:** Bari, D., Ouagabi, A. 2020. *SN Applied Sciences* 2, 556. DOI 10.1007/s42452-020-2327-x
- **Access:** abstract. I could not retrieve the scores.
- **Method:** AROME 2.5 km output → visibility, at 36 Moroccan stations. Compares tree ensembles, feed-forward neural nets and GLMs, using boundary-layer parameters as inputs.
- **Key findings:** Tree-based ensembles improved low-visibility skill over raw NWP. A later Bari paper ranks XGBoost and LightGBM highest.
- **2-day takeaway:** Supports "ML on NWP output beats NWP's own visibility field", which matches our result of beating Open-Meteo visibility. Tree ensembles are worth a comparison run, but they need more data than we have to beat a well-featured LR reliably.

#### 16. Machine learning regression and classification methods for fog events prediction
- **Authors / year / venue:** Castillo-Botón, C., Casillas-Pérez, D., Casanova-Mateo, C., et al. (incl. Salcedo-Sanz, S.). 2022. *Atmospheric Research* 272, 106157. DOI 10.1016/j.atmosres.2022.106157 (open access).
- **Access:** abstract.
- **Method:** Systematic comparison of many ML methods, framing low visibility as either regression or classification, at Spanish airports.
- **Takeaway:** The formulation choice (regress visibility vs classify fog) matters. With few events, regressing log-visibility or using ordinal classes adds information compared with plain binary. Same idea as #14. Companion review: **Salcedo-Sanz, S., et al. 2025, "Artificial Intelligence-Based Methods and Algorithms in Fog and Atmospheric Low-Visibility Forecasting", *Atmosphere* 16(9), 1073** (abstract). It includes **ordinal classification** experiments.

#### 17. Radiation-fog ML with temporal-trend features (FOG-ML project, Marburg)
- **Vorndran, M., Schütz, A., Bendix, J., Thies, B.** 2022. "Current Training and Validation Weaknesses in Classification-Based Radiation Fog Nowcast Using Machine Learning Algorithms", *AI for the Earth Systems* 1(2).
- **"Improving classification-based nowcasting of radiation fog with machine learning based on filtered and preprocessed temporal data"**, *QJRMS* 150(759), 577–596. First author is listed as Vorndran in one source and Schütz in another.
- **Access:** abstracts only.
- **Key findings:**
  - Adding **trend variables** (change in T, RH and T−Td over previous hours) improved XGBoost radiation-fog prediction.
  - They propose an **"expanding window" validation** that respects time order and autocorrelation. Random K-fold on fog time series inflates scores.
- **2-day takeaway:**
  - Add **trend features from the forecast**: ΔT−Td from 18→00 IST, ΔRH and Δwind.
  - Our validation (train 2024-25, test 2025-26, leave-one-airport-out) is already time-ordered, which is good. Say so on the slide, and **never use random-shuffle CV** for the final numbers.

#### 18. FogNet: A multiscale 3D CNN with double-branch dense block and attention mechanism for fog prediction
- **Authors / year / venue:** Kamangir, H., Collins, W., Tissot, P., King, S. A., et al. 2021. *Machine Learning with Applications* 5, 100038. Follow-up: "Importance of 3D convolution and physics on a deep learning coastal fog model", *Environmental Modelling & Software* (2022).
- **Access:** abstract.
- **Method / key findings:** NWP plus satellite SST post-processed by a CNN for coastal Texas fog at 6/12/24 h. **Beat the HREF ensemble on 8 metrics.** Physics-based grouping of features mattered.
- **2-day takeaway:** For citation only. Deep learning is not feasible or explainable in 2 days. The useful lesson is that **grouping features by physics** (moisture, wind/turbulence, cooling/stability) helps, and it is also the right way to explain our model.

#### 19. IIT Kanpur data-driven fog forecasting for North Indian airports
- **Sharma, S., Bajaj, K., Deshpande, P., Bhattacharya, A., Tripathi, S.** 2024. "Short-Term Fog Forecasting using Meteorological Observations at Airports in North India", *CODS-COMAD '24* (ACM). DOI 10.1145/3632410.3632449. Public site: fog.iitk.ac.in
  - Access: abstract.
  - METAR 1974–2021, 10 North-Indian airports, up to 6 h lead. Compares LR, DT, MLP, SVM, NB and kNN.
- **Deshpande, P., Bhattacharya, A., Tripathi, S.** 2025. "Data-driven fog forecasting for the Indo-Gangetic Plains", *Current Science* 129(6) (research account).
  - Access: abstract and project page.
  - Introduces a **"fog index"** (duration × intensity). Project page claims about 0.9 accuracy for 6 h visibility forecasts, which I could not verify. Reports that about 84% of events are radiation fog.
- **2-day takeaway:**
  - (a) The **same airport set and METAR truth as ours has been used in peer-reviewed work**, which strengthens our methodology.
  - (b) **Decades of METAR (since 1974) are available.** For persistence and climatology features, and to train an observation-only "evening-obs" model, we are not limited to one winter.
  - (c) A "fog index" target (hours of fog × severity) could be an alternative regression target.

#### 20. IMD Patna ML fog papers
- **Shankar, A., Kumar, A., Sinha, V.** 2024. "Machine Learning approach in the prediction of Fog: An Early Warning System", *MAUSAM* 75(4), 1039–1050. DOI 10.54302/mausam.v75i4.5919
  - Access: abstract and index.
  - Patna airport. Stacked ensemble of RF, GB and XGBoost outperformed the base models. Exact scores not retrieved.
- **Shankar, A., et al.** 2026. "Development of Machine Learning Models for the Nearcasting of the duration of low-visibility events in the Indo-Gangetic plains", *MAUSAM* 77(1), 203–218.
  - Access: abstract.
  - Weighted ensemble of LightGBM, RF and SVR from 1500 UTC initial conditions. R² = 0.89 (fog duration) and 0.88 (dense fog duration) at 1-day lead, vs LightGBM 0.79, RF 0.78 and SVR 0.76.
- **2-day takeaway:** Patna is our worst airport (POD 54 / FAR 63). IMD's own Patna work shows local predictability exists. Consider a **per-airport intercept or recalibration** for Patna (and Jaipur, which is drier and western, with less radiation fog), or exclude Jaipur from the training set as climatologically different from the expressway.

### Tier C — post-processing, calibration, verification

#### 21. Extremal Dependence Indices: Improved Verification Measures for Deterministic Forecasts of Rare Binary Events
- **Authors / year / venue:** Ferro, C. A. T., Stephenson, D. B. 2011. *Weather and Forecasting* 26(5), 699–713.
- **Access:** abstract plus software docs.
- **Key point:** CSI and ETS degenerate as events get rare. **SEDI** is base-rate-independent and recommended for rare events.
- **2-day takeaway:** Our base rate is 27% (114/421), so dense fog is not extremely rare here. Report **CSI, ETS, Peirce (TSS), frequency bias and SEDI** next to POD/FAR. Then reviewers cannot say "you just lowered the threshold". **Frequency bias = 1.52 is the number to fix.**

#### 22. The harm of class imbalance corrections for risk prediction models: illustration and simulation using logistic regression
- **Authors / year / venue:** van den Goorbergh, R., van Smeden, M., Timmerman, D., Van Calster, B. 2022. *JAMIA*. DOI 10.1093/jamia/ocac093 ; arXiv 2202.09101
- **Access:** abstract and summary.
- **Key finding:** Random under/oversampling and **SMOTE gave no AUC gain and strongly over-estimated minority-class probabilities**, i.e. destroyed calibration. Follow-ups (Carriero et al. 2024, arXiv 2404.19494) agree for ML models.
- **2-day takeaway:** If our training used `class_weight='balanced'` or resampling, the scores are **inflated**. That is consistent with our calibration table: score 0.3–0.5 gives only 26% observed, and 0.5–0.7 gives 47%.
  - Fix by **training unweighted** (or keeping weights) and then **recalibrating** with Platt scaling or isotonic regression on a held-out winter or LOAO folds.
  - **Set Watch/Likely thresholds on the recalibrated probability**, using a cost–loss or max-CSI criterion.
  - Calibration does not change POD/FAR at a fixed ranking. It makes the 0.28 / 0.60 thresholds *mean* something, and lets us move them deliberately.
  - Classic reference for calibration methods (from background knowledge, not fetched this session): Niculescu-Mizil & Caruana 2005, "Predicting good probabilities with supervised learning", ICML.

#### 23. Using Reforecasts to Improve Forecasting of Fog and Visibility for Aviation
- **Authors / year / venue:** Herman, G. R., Schumacher, R. S. 2016. *Weather and Forecasting* 31(2), 467–482. DOI 10.1175/WAF-D-15-0108.1 ; follow-up *WAF* 32(5) 2017 with 2nd-generation GEFS reforecasts.
- **Access:** abstract.
- **Method:** Statistical post-processing (MOS-style) of 15 years of GEFS reforecasts to predict flight-rule categories (ceiling/visibility).
- **2-day takeaway:** **Long training sets of archived forecasts are the key ingredient for statistical fog post-processing.** Our biggest structural weakness is "only one training winter". Pull as many winters of archived forecasts as the Open-Meteo Previous Runs / Historical Forecast APIs provide (I have not verified their start dates). Alternatively train a "perfect-prog" version on ERA5 for 2010–2024, which is what Cerda Castillo did, then apply it to forecasts.

#### 24. Fog Prediction from a Multimodel Mesoscale Ensemble Prediction System
- **Authors / year / venue:** Zhou, B., Du, J. 2010. *Weather and Forecasting* 25, 303–322. DOI 10.1175/2009WAF2222289.1
- **Access:** abstract and secondary summary.
- **Method:** 10-member multi-model (WRF-NMM + ARW) ensemble at 15 km. A **multivariable fog diagnosis** beats a liquid-water-content-only diagnosis. A secondary source describes the rule set as roughly: cloud base ≤ 50 m and top ≤ 400 m, **or** 10 m wind ≤ 2 m/s with 2 m RH ≥ 90%.
- **Key number:** A secondary NCEP summary says the rule-based scheme improved the fog score "by a factor of two". Treat this as indicative only.
- **2-day takeaway:** A **multi-model "rule vote"** is a cheap extra feature: the fraction of Open-Meteo models with wind ≤ 2 m/s and RH ≥ 90% overnight. Using RH ≥ 90% rather than 100% fits the dry-bias evidence above.

#### 25. Parametric model for post-processing visibility ensemble forecasts
- **Authors / year / venue:** Baran, Á., Baran, S. 2024. *Advances in Statistical Climatology, Meteorology and Oceanography* 10, 105. arXiv 2310.16824
- **Access:** abstract.
- **Method:** Gamma + truncated-normal mixture, censored at the maximum reported visibility, applied to the 51-member ECMWF visibility ensemble.
- **Key findings:** Post-processed forecasts are **substantially superior to the raw ensemble** and beat BMA (Chmielecki & Raftery 2011). The precursor (Baran & Lakatos 2023) used proportional-odds logistic regression and MLP classifiers.
- **2-day takeaway:** Raw NWP visibility is a weak predictor, but post-processed ensemble visibility is strong. A cheap version: include the **ECMWF ensemble's fraction of members with visibility < 1 km** (if available via the Open-Meteo ensemble API) as a single feature in our LR.

#### 26. Understanding and Reducing False Alarms in Observational Fog Prediction
- **Authors / year / venue:** Izett, J. G., van de Wiel, B. J. H., Baas, P., Bosveld, F. C. 2018. *Boundary-Layer Meteorology* 169, 347–372. DOI 10.1007/s10546-018-0374-2 (open access, PMC6208920).
- **Access:** abstract.
- **Method:** Five years of Cabauw observations, diagnostic fog prediction with lead times up to 6 h.
- **Key numbers:**
  - Hit rate > 90% with **false-alarm rate about 13%** at short lead, against about 40% in the earlier method.
  - **Any reasonable combination of saturation + turbulence + near-surface cooling predictors performs about equally.** Adding 31 more predictor combinations changed little.
  - Remaining false alarms were caused by **missing spatio-temporal information** (temporal evolution, advective history of the air mass).
- **2-day takeaway:**
  - (a) Use **one predictor from each physical group** (moisture/saturation, wind/turbulence, cooling/stability). Adding many correlated variables will not help; with our small sample it will hurt.
  - (b) To cut FAR, add *upstream/temporal* information: **trend features** and **upwind airport observations**, e.g. visibility/humidity reported at Delhi/Agra-side stations in the evening.

### Tier D — satellite "live signal"

#### 27. Detection of Fog Using Temporally Consistent Algorithm With INSAT-3D Imager Data Over India
- **Authors / year / venue:** Chaurasia, S., Jenamani, R. K. 2017. *IEEE JSTARS* 10(12), 5307–5313. DOI 10.1109/JSTARS.2017.2759197
- **Access:** abstract.
- **Method:** Single 3.9 / 10.8 µm brightness-temperature-difference (BTD) algorithm, consistent day and night. **Image-based dynamic thresholds** plus TIR, water-vapour and visible checks and a spatial-homogeneity test to remove false alarms.
- **Key numbers:** Against visibility at 5 IGP airports: **POD 66% / false detection 10%** (2013-14) and **68% / 10%** (2015-16).
- **2-day takeaway:** A night-time satellite fog flag is a credible **live confirmation layer** with a low false-detection rate. It misses about a third of events, mainly shallow fog (see #29). Use it to *upgrade* Watch to Likely during the night, not as a day-ahead predictor. Data: INSAT-3D/3DR via MOSDAC (registration required), or the IMD RAPID viewer.

#### 28. Bayesian neural network-based satellite fog detection (EGU23-613)
- **Authors / year / venue:** Deshpande, P., Tripathi, S., Bhattacharya, A. 2023. EGU General Assembly abstract.
- **Access:** abstract. Not peer-reviewed.
- **Method:** 6 INSAT-3D bands at 4 km, METAR truth, 7 North-Indian cities, 2016–2020 sub-hourly.
- **Key numbers:** **CSI 0.44 vs 0.17** for ISRO's operational INSAT-3D fog product. Cohen's κ 0.50 vs 0.22.
- **2-day takeaway:** The operational ISRO fog product alone is weak (CSI 0.17) against airport visibility. **Do not over-sell a raw BTD threshold.** Present the satellite layer as "situational awareness", calibrated against METAR.

#### 29. Supporting satellite references
- **ISPRS Archives XLII-5, 511 (2018), "Radiative transfer model simulations to determine the night time fog detection threshold"** (abstract).
  - SBDART simulations suggest **BTD > 5 K** detects night fog over the IGP (BT10.8 − BT3.9; the sign convention must be checked).
  - A secondary INSAT-3D product catalogue lists an operational band of about 0.5–2.5 K for fog, with > 2.5 K treated as cloud. Provenance unverified. **The thresholds conflict, so calibrate on our own METAR matches.**
- **Banerjee, S., Padmakumari, B. 2020** (abstract via secondary source). INSAT-3D (30-min) captures very dense, dense and moderate fog well, and **shallow fog only occasionally**.
- **Singh, M., Gautam, R., et al. 2022. "Developing a long-term high-resolution winter fog climatology over South Asia using satellite observations from 2002 to 2020"**, *Remote Sensing of Environment* 279, 113128 (abstract).
  - MODIS ~1 km fog/low-stratus climatology. Widespread over the IGP, maximum in Terai.
  - MODIS overpasses are too infrequent for diurnal analysis, so a geostationary satellite is needed.
  - **2-day use:** a static per-stretch *fog climatology prior* (frequency map) as a feature or tie-breaker per expressway stretch.
- I did not find an India-specific Meteosat-IODC (SEVIRI) fog paper. Himawari's disk edge is near 80°E, so Delhi/Agra is viewed at a very oblique angle; I did not verify its usefulness.

### Tier E — Variable speed limits under fog (citation only)

#### 30. Evaluation of the I-77 Variable Speed Limit System (Fancy Gap, Virginia)
- **VTRC Report 19-R6** (Virginia Transportation Research Council, 2018). https://vtrc.virginia.gov/reports/all-reports/19-r6/ ; UVA thesis by D. Gonzales Hidalgo.
- **Access:** summary.
- **System:** 12-mile mountainous fog corridor, VSL active since Oct 2016.
- **Key findings:**
  - **Crash rates in low visibility fell to less than half** of pre-VSL rates. This is preliminary: the "after" data were limited, and a 3-year re-evaluation was recommended.
  - **Mean speed and speed variance fell significantly** when the VSL was active. Speeds stayed above the SSD-safe speed.
- **VTRC 17-R4** (2016), the background study: observed speeds **exceeded safe speeds in all low-visibility conditions at all sites**. It was used to design the VSL algorithm, which is the same SSD logic as our live module.
- **Tennessee I-75 fog warning system** (FHWA best-practice case studies). Built after a 99-vehicle fog pile-up in 1990: visibility sensors, VSL, DMS, and ramp-gate closure below about 240 ft (73 m). Agency-reported "near-zero fog crashes" afterwards. These are self-reported and conflicting, not peer-reviewed.
- **Takeaway:** Cite I-77 (VTRC 19-R6) for "VSL tied to visibility reduces speed and speed variance and is associated with fewer low-visibility crashes". Cite 17-R4 for "drivers over-drive fog", which justifies the SSD-based advisory.

---

## 2. What the literature says about our specific failure modes

| Our symptom | Most likely cause (literature) | Fix to test |
|---|---|---|
| Frequency bias 1.5, FAR 46% | Uncalibrated/weighted scores; correlated humidity features; even km-scale EPS has FAR ≈ 0.43 (Parde 2022) | Recalibrate (Platt/isotonic), pick thresholds by max-CSI / cost-loss, add wind/turbulence and trend features (Izett 2018) |
| 16 Dec 2025 Mathura miss (0.02–0.27) | NWP dry bias over irrigated IGP (Smith 2024; Parde 2024); rural fog > urban-airport fog (Jewar 25 vs IGI 15 events); haze-to-fog burst (aerosol papers); onset error ~4 h even in WRF | Humidity bias-correction feature, rural offset per stretch, PM2.5 feature, night-time satellite/patrol upgrade path |
| 4 Jan 2026 Delhi false alarm | Delhi urban heat island / fog hole (Lal 2025; EGU25-15225); cloud-base-lowering vs radiation confusion (Parde 2024) | Urban flag; low-cloud-cover feature; per-site recalibration |
| Patna 54/63, Jaipur 80/67 | Different fog regimes (eastern IGP moisture; Jaipur drier, semi-arid) | Per-airport intercept or recalibration; consider dropping Jaipur from training as climatologically unlike the expressway |
| Hourly FAR 65% | Onset timing error is inherent (mean 4 h for WRF) | Keep the night-level product; present hourly as "most likely window", verified with ±2–3 h tolerance |
| Only one training winter | MOS needs long archives (Herman & Schumacher 2016) | More winters of archived forecasts, ERA5 "perfect-prog" training, more IGP airports |

---

## 3. Top 10 accuracy ideas from the literature, ranked by expected gain / effort

Effort is for our stack (Python LR + Open-Meteo + IEM, about 2 days). Gains are my judgement from the evidence above, **not measured**. Test each one against the current LOAO/winter-2025-26 setup and report CSI, ETS and bias alongside POD/FAR.

1. **Recalibrate probabilities and re-pick thresholds.** Effort: ~2 h. Gain: large for FAR and trust.
   - Fit Platt or isotonic scaling on out-of-fold LOAO predictions. If class weighting or resampling was used, refit unweighted first (van den Goorbergh 2022).
   - Choose the Watch threshold for POD ≥ 0.8 and the Likely threshold by max-CSI, both on the calibrated scale. Show a reliability diagram and the Brier skill score vs climatology.
   - Expected effect: frequency bias from 1.5 toward 1.1–1.2, FAR down several points at similar POD. This is the cheapest win.

2. **Persistence and evening-observation features in the model** (Cerda Castillo 2025a/b; Izett 2018). Effort: ~3 h.
   - Last night's minimum visibility, hours below 1000 m and below 200 m, observed at 17:30–18:00 IST.
   - The **observed evening T−Td and wind** from METAR, plus **observed minus forecast T−Td at 18 IST**. This is a same-day humidity bias correction that directly targets the NWP dry bias.
   - All of this is available at our 6 pm decision time. Persistence was the top SHAP feature across continents.

3. **Physics-guided engineered features from the same Open-Meteo data** (WiFEX/BAMS 2023; Dhangar 2021; Kant 2025; Vorndran 2022/24). Effort: ~3 h.
   - Overnight minimum forecast T−Td.
   - Hours with T−Td ≤ 1.5–2 °C.
   - Forecast cooling 18 IST → T_min.
   - Wind at 18 IST and its drop overnight, plus hours with wind ≤ 2–3 m/s.
   - Low-cloud cover (clear-sky cooling).
   - T2m − T925/T850 (inversion proxy), if pressure levels are available.
   - Trends ΔT−Td and ΔRH from 18 to 00 IST.
   - Keep about 10–14 features with one or two per physical group, and use L2 regularisation.

4. **Fix the training-data shortage** (Herman & Schumacher 2016; IITK uses METAR from 1974). Effort: 3–6 h.
   - (a) Pull every winter the Open-Meteo Previous Runs / Historical Forecast archive offers (check the start date per model).
   - (b) Add more IGP airports with IEM METAR: e.g. Chandigarh, Gorakhpur, Prayagraj, Kanpur, Bareilly, Gwalior, Dehradun, Hindon. Also add **Noida International Airport (Jewar)** if it now reports, since it is on the expressway. Verify ICAO codes and IEM coverage.
   - (c) Optionally a perfect-prog model trained on ERA5 for 2010–2024 (Cerda Castillo, transfer AUC ≈ 0.93).
   - More events matter more than a fancier model at n = 114.

5. **Multi-model / ensemble agreement features** (Parde 2022; Zhou & Du 2010; Baran & Baran 2024). Effort: ~3 h.
   - Fetch the same variables from 2–4 Open-Meteo models, or from the ensemble API.
   - Features: mean and spread of overnight min T−Td, and the fraction of models meeting "wind ≤ 2 m/s and RH ≥ 90%".
   - Ensembles were the main improvement over deterministic runs at IITM. Spread also helps calibration.

6. **Rural/urban adjustment per expressway stretch** (EGU25-15225 Jewar vs IGI; Lal 2025; Smith 2024 irrigation). Effort: ~2 h.
   - Add an "urban fraction" feature from OSM/ESA WorldCover around each airport (training) and each stretch (inference), or a simple rural offset.
   - The literature says rural IGP farmland has **more and earlier dense fog** than Delhi airport. This is the best-documented explanation for under-forecasting on the expressway, the Mathura type of miss.

7. **Post-western-disturbance and soil-moisture features** (Smith 2022/23; Parde 2024 HRLDAS; Smith 2024). Effort: ~1–2 h.
   - Precipitation in the previous 24–72 h, cloud-clearing on the forecast night, and soil moisture 0–7 cm if available.
   - Cheap, physically motivated, and ties to the documented 47% WD association with Delhi radiation-fog onset.

8. **Aerosol (PM2.5) feature** (ACP 2024 aerosol case; DM-Chem BAMS 2025; haze-to-fog transition). Effort: ~2–3 h.
   - Open-Meteo Air-Quality (CAMS) PM2.5 forecast for 18–00 IST, or CPCB/OpenAQ observed evening PM2.5.
   - Physics strongly supports it: fog forms at RH < 95% in polluted air, with earlier onset. But **no paper I found quantifies the ML gain**, so A/B test it and keep it only if out-of-fold CSI or Brier score improves.

9. **Ordinal target instead of binary** (Kneringer 2019; Castillo-Botón 2022; Salcedo-Sanz 2025). Effort: ~2 h.
   - Ordered logistic regression over {clear, fog < 1000 m, dense < 200 m}, or regress log(min visibility).
   - Uses the extra signal from moderate-fog nights and stays fully explainable. Optionally compare a **shallow, monotone-constrained gradient boosting** model (depth 2–3), as in the XGBoost papers. With about 114 positives, expect at best small gains over a well-featured LR, so keep LR as the primary model for explainability.

10. **Night-time live upgrade layer: satellite plus nearby METAR** (Chaurasia & Jenamani 2017; Deshpande et al. EGU23; Izett 2018). Effort: 4–8 h, mainly data access (MOSDAC registration).
    - Between 18:00 and 06:00, re-score using new METARs (falling T−Td and visibility at Delhi/Agra-side stations), and, if accessible, an INSAT-3D/3DR BTD fog flag calibrated on our airports.
    - This does not improve the day-ahead score. It is the documented way to **catch sudden-onset events** that day-ahead NWP misses by about 4 h. Satellite POD is about 66–68% with about 10% false detection, and is weak for shallow fog.

**Honest-reporting items (no accuracy gain, but credibility):**
- Report CSI, ETS, Peirce, bias, SEDI, Brier/BSS and reliability, with bootstrap 95% CIs (±7 pp on overall POD; ±15–20 pp per airport).
- Compare against the Delhi benchmarks table (§0), noting that ours is a harder multi-airport, leave-one-out test.
- Never use random-shuffle CV (Vorndran 2022).

---

## 4. Full reference list (with access level)

| # | Reference | Access |
|---|---|---|
| 1 | Pithani et al. 2020, WAF 35(2):739–756 | abstract + body excerpts |
| 2 | Ghude et al. 2023, BAMS 104(5), doi 10.1175/BAMS-D-21-0197.1 | abstract + excerpts |
| 3 | Parde et al. 2022, Atmosphere 13:1608, doi 10.3390/atmos13101608 | abstract + excerpts |
| 4 | Arun S H et al. 2022, JESS 131:124, doi 10.1007/s12040-022-01874-5 | abstract |
| 5 | Smith et al. 2022/23, IJoC, doi 10.1002/joc.7832 | abstract + secondary |
| 6 | Kant, Kumar, Jenamani 2025, Nat. Hazards 121(10), doi 10.1007/s11069-025-07273-5 | abstract |
| 7 | Dhangar et al. 2021, PAGEOPH 178:3727–3746, doi 10.1007/s00024-021-02800-4 | abstract excerpt |
| 8 | Parde et al. 2024, JGR-A 129, doi 10.1029/2023JD039772 | abstract |
| 9 | Smith et al. 2024, Commun. Earth Environ. 5:141, doi 10.1038/s43247-024-01314-w | abstract |
| 10 | Pakkattil et al. 2025, EGU25-15225; Lal et al. 2025, *Weather*; EGU26-17840 | abstracts |
| 11 | ACP 24:6635 (2024); Jayakumar et al. 2025 BAMS doi 10.1175/BAMS-D-24-0194.1; AAQR aerosol–fog IGI; Atmos. Environ. haze-to-fog (2026) | abstracts |
| 12 | Cerda Castillo 2025, arXiv:2510.21819 | abstract + excerpts (arxiv blocked) |
| 13 | Cerda Castillo 2025, arXiv:2512.16967 | abstract |
| 14 | Kneringer et al. 2019 PAGEOPH doi 10.1007/s00024-018-1863-4; Dietz et al. 2019 PAGEOPH doi 10.1007/s00024-018-1914-x; Dietz et al. 2019 ASCMO 5:101 | abstracts |
| 15 | Bari & Ouagabi 2020, SN Appl. Sci. 2:556, doi 10.1007/s42452-020-2327-x | abstract |
| 16 | Castillo-Botón et al. 2022, Atmos. Res. 272:106157; Salcedo-Sanz et al. 2025, Atmosphere 16:1073 | abstracts |
| 17 | Vorndran et al. 2022, AIES 1(2); Vorndran/Schütz et al., QJRMS 150(759):577–596 | abstracts |
| 18 | Kamangir et al. 2021, MLWA 5:100038; 2022 EMS follow-up | abstracts |
| 19 | Sharma et al. 2024, CODS-COMAD doi 10.1145/3632410.3632449; Deshpande et al. 2025, Curr. Sci. 129(6) | abstracts |
| 20 | Shankar et al. 2024, MAUSAM 75(4); Shankar et al. 2026, MAUSAM 77(1) | abstracts |
| 21 | Ferro & Stephenson 2011, WAF 26(5):699–713 | abstract |
| 22 | van den Goorbergh et al. 2022, JAMIA doi 10.1093/jamia/ocac093 | abstract |
| 23 | Herman & Schumacher 2016, WAF 31(2):467–482, doi 10.1175/WAF-D-15-0108.1 | abstract |
| 24 | Zhou & Du 2010, WAF 25:303–322, doi 10.1175/2009WAF2222289.1 | abstract + secondary |
| 25 | Baran & Baran 2024, ASCMO 10:105 (arXiv 2310.16824) | abstract |
| 26 | Izett et al. 2018, BLM 169:347–372, doi 10.1007/s10546-018-0374-2 | abstract |
| 27 | Chaurasia & Jenamani 2017, IEEE JSTARS 10(12):5307–5313, doi 10.1109/JSTARS.2017.2759197 | abstract |
| 28 | Deshpande, Tripathi, Bhattacharya 2023, EGU23-613 | abstract |
| 29 | ISPRS Arch. XLII-5:511 (2018); Singh et al. 2022 RSE 279:113128; Banerjee & Padmakumari 2020 | abstracts / secondary |
| 30 | VTRC 19-R6 (2018); VTRC 17-R4 (2016); FHWA Tennessee I-75 case studies | summaries |
| — | MAUSAM 2022 decision tree for fog nowcasting at IGI (WiFEX; about 66% success on 6 events) | abstract |
| — | Niculescu-Mizil & Caruana 2005, ICML (calibration) | from background knowledge; not fetched |

**Not accessed / could not verify:**
- Full texts of every paper above.
- The control-run scores in Parde 2022.
- The exact SHAP ranks in Cerda Castillo 2025.
- Scores in Bari & Ouagabi 2020 and Castillo-Botón 2022.
- The July 2025 IITM press release on the 3 km probabilistic fog model and its ">85% accuracy" claim (host blocked; seen only in a search summary, so don't cite the number without checking).
- The exact Fog Stability Index formula used in India (Arun et al. 2018, IJRS, not retrieved).
