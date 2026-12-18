# 02 - Web survey: datasets, APIs and operational fog solutions (Kohra Desk)

Author: web-solutions & datasets agent. Date: Fri 18 Dec 2026.
Scope: (a) data and APIs that could raise day-ahead dense-fog accuracy for the Yamuna Expressway, (b) operational systems to learn from, (c) live tests.

Legend: **[tested]** = I called it from the sandbox this session and saw the data. **[web]** = found via web search, not fetched. **[unverified]** = plausible but not confirmed; check before citing.

Network notes: WebFetch could not reach any site (DNS refused for open-meteo.com and others), so all documentation facts come from WebSearch result summaries. From Bash, `curl` got proxy 403s for Open-Meteo and IEM on the first try. A few minutes later Python `urllib` (same proxy) reached `historical-forecast-api.open-meteo.com`, `previous-runs-api.open-meteo.com` and `mesonet.agron.iastate.edu`. `air-quality-api.open-meteo.com` was still **blocked in sandbox**: proxy 403, "no rule allows this host". After about 40 Open-Meteo calls, the sandbox's shared IP started getting `HTTP 429 "Daily API request limit exceeded"`, so I stopped. **Implication for the build:** cache Open-Meteo responses (S3/DynamoDB) and batch many points into one call. A Lambda's egress IP may also be shared.

Scripts (re-runnable outside the sandbox, `python3 -I script.py OUTDIR`):
- `research/agent-scripts/web/run_tests.py`: tests 1-3 (Previous Runs, Historical Forecast per model, Air Quality, IEM METAR)
- `research/agent-scripts/web/om_prevruns.py`: which variables accept `_previous_day1`, plus night-time values on test nights
- `research/agent-scripts/web/iem_network.py`: IEM India station list near the expressway
- `research/agent-scripts/web/iem_history.py`: per-station, per-winter METAR coverage and dense-fog-night counts
- Raw outputs: `research/agent-scripts/web/data/ (not committed; re-run scripts) `, `research/agent-scripts/web/test_output.txt`, `research/agent-scripts/web/prevruns_out.txt`, `research/agent-scripts/web/iem_history_out.txt`

---

## 1. Live test results (what actually worked)

### Test 1a - Open-Meteo Historical Forecast API, Delhi (28.56N, 77.10E), 16 Dec and 30 Dec 2025 [tested]
Endpoint: `https://historical-forecast-api.open-meteo.com/v1/forecast?...&models=<m>&timezone=Asia/Kolkata`
Response shape: `{latitude, longitude, generationtime_ms, utc_offset_seconds, timezone, elevation, hourly_units:{...}, hourly:{time:[24 ISO strings], <var>:[24 values or null]}}`. A variable the model does not provide comes back as an **all-null array, not an error**.

Non-null hours out of 24, by model, for the extra variables (same for both days):

| variable | best_match | ecmwf_ifs025 | gfs_seamless | icon_seamless |
|---|---|---|---|---|
| visibility | 24 | **null** | 24 (but stuck at 24 140 m) | null |
| boundary_layer_height | 24 | **null** | 24 | null |
| temperature_925hPa / 850hPa | 24 | 24 | 24 | 24 |
| soil_moisture_0_to_1cm | 24 | 24 | null | 24 |
| wind_speed_80m, cape, shortwave_radiation, surface_pressure, cloud_cover_low | 24 | 24 | 24 | 24 |

Values on the dense-fog night of **30 Dec 2025** (VIDP observed minimum 48 m, 00-10 IST):
- best_match: visibility min **80 m**, BLH min 15 m, RH max 100, wind10 2.0-7.2 km/h. This is a strong fog signal.
- ecmwf_ifs025: RH 59-100, Td 7.9-11.9 C. This is realistic.
- **gfs_seamless: Td -5.1 to -2.3 C, RH 16-28 %, visibility fixed at 24 140 m.** GFS 2 m humidity at Delhi is badly dry on both nights. This is a 2-night sample, but the bias is huge.

On 16 Dec 2025 (Delhi observed minimum 595 m, the night of the Mathura crash), best_match visibility was 8 960-14 140 m and BLH 100-655 m.

### Test 1b - Open-Meteo Previous Runs API (true day-ahead, `_previous_day1`) [tested]
- Pressure-level variables with the suffix are **rejected**: `HTTP 400 "Cannot initialize ... from invalid String value temperature_925hPa_previous_day1"`. Inversion features (T925 minus T2m) therefore **cannot** be taken as day-ahead values from this API. Alternative: take them from the Single Runs API (ECMWF IFS from Mar 2024 [web]), or archive them yourself from now on.
- Accepted with `_previous_day1` at Delhi on 16 Dec 2025 (default model): temperature_2m (24/24), relative_humidity_2m (24/24), wind_speed_10m (24/24). The following were accepted but returned **all null**: visibility, boundary_layer_height, soil_moisture_0_to_1cm, cloud_cover_low. The remaining checks (dew_point, 80 m wind, SW radiation, surface pressure, CAPE) hit the 429 rate limit, so they are untested here.
- Night-time (00-10 IST) day-ahead values per model:

| model | site | night | RH max | min T-Td | wind10 km/h | observed (VIDP) |
|---|---|---|---|---|---|---|
| ecmwf_ifs025 | Delhi | 16 Dec 25 | 93 | 1.1 | 6.8-10.8 | 595 m (no dense fog in Delhi; Mathura crash) |
| ecmwf_ifs025 | Delhi | 30 Dec 25 | 100 | 0.0 | 2.0-4.5 | **48 m dense fog** |
| ecmwf_ifs025 | Delhi | 4 Jan 26 | 100 | 0.0 | 1.1-6.4 | 1 303 m (**the known false alarm**) |
| ecmwf_ifs025 | Mathura km~127 (27.47N 77.80E, approx.) | 16 Dec 25 | 93 | 1.1 | 7.0-9.7 | crash in "sudden" fog |
| gfs_seamless | Delhi | 30 Dec 25 | 28 | 18.2 | 6.0-8.1 | 48 m dense fog |
| gfs_seamless | Mathura | 16 Dec 25 | 36 | 14.7 | 9.0-11.8 | crash |

**Takeaways.** (i) If the current model uses `best_match` or any GFS-derived humidity for India, check this first; pin `models=ecmwf_ifs025` (or average ECMWF and ICON) for T, Td and RH. (ii) The 16 Dec miss shows "near-saturated but breezy" (T-Td about 1 C, wind 7-10 km/h); a single NWP run cannot resolve this. Better hope comes from evening observations, aerosol and stretch-level local factors. (iii) The 4 Jan false alarm looked like a perfect fog night in ECMWF (RH 100, T-Td 0, calm), so NWP features alone cannot remove it. Candidate discriminators: low cloud, evening observed spread, and haze or wind at the nearest airport.

### Test 2 - Open-Meteo Air Quality API (PM2.5, AOD, dust), same days: **blocked in sandbox**
`Tunnel connection failed: 403 Forbidden (agent proxy: no rule or network setting allows this host)` for `air-quality-api.open-meteo.com`. Per the docs [web]: CAMS global composition forecast, about 0.4 deg (~45 km), 3-hourly, 5-day horizon, **archive from Aug 2022**; variables include `pm2_5`, `pm10`, `aerosol_optical_depth`, `dust`. Whether past dates return archived *forecasts* or analyses is not stated [unverified]. Run `run_tests.py` on a laptop to confirm.

### Test 3 - IEM METAR (asos.py) [tested]
Endpoint: `https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=...&data=vsby&data=tmpf&data=dwpf&data=sknt&data=wxcodes&year1=...&tz=Etc/UTC&format=onlycomma&missing=M&report_type=3&report_type=4`
Response: CSV `station,valid,vsby,tmpf,dwpf,sknt,wxcodes` (vsby in statute miles; 0.03 mi = 48 m, 0.12 mi ~ 200 m).
- **Dec 2025:** VIDP returned 1 481 rows, 94 observations at or below ~200 m. **VIAG returned 0 rows** for Dec 2025, which matches the brief's "no Agra data".
- **IEM India network** (`/geojson/network/IN__ASOS.geojson`, 147 stations). Stations within 450 km of mid-expressway, with distance: VIND Noida/Jewar 33 km, **VIAH Aligarh 39 km**, VIAG Agra 85 km, VIDD Safdarjung 92 km, VIDP 97 km, VIMB Moradabad 154 km, VIBY Bareilly 170 km, VIGR Gwalior 191 km, VIJP 224 km, VIDN Dehradun 258 km, VILK 333 km. (Hindon VIDX and Kanpur VIKA are not in the list.) **VIND and VIAH exist but returned 0 rows (2014-2026).**
- **Per-winter coverage** (nights with any 00-10 IST observation / dense-fog nights, Nov-Feb):

| station | 14-15 | 15-16 | 16-17 | 17-18 | 18-19 | 19-20 | 20-21 | 21-22 | 22-23 | 23-24 | 24-25 | 25-26 | 26-27 (to 18 Dec) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| VIDP | 120/34 | 119/34 | 120/44 | 120/25 | 119/17 | 121/24 | 117/24 | 120/14 | 120/21 | 121/30 | 120/21 | 120/21 | 48/0 |
| VILK | 120/40 | 115/25 | 120/44 | 120/31 | 120/4 | 121/19 | 120/41 | 120/27 | 120/20 | 121/28 | 89/14 | 120/24 | 48/4 |
| VIJP | 119/9 | 121/5 | 120/3 | 120/2 | 120/1 | 121/2 | 120/1 | 120/5 | 120/3 | 121/14 | 120/7 | 120/5 | 48/0 |
| **VIAG Agra** | - | - | 58/1 | - | 55/1 | 5/0 | 16/0 | 1/0 | 19/1 | **70/22** | 6/1 | 1/0 | **46/1 (live now, hourly)** |
| VIGR Gwalior | - | 47/2 | 120/10 | 119/4 | 58/0 | 5/0 | 16/0 | 1/0 | 18/1 | 69/23 | 9/1 | 1/0 | 46/1 |
| VIDD Safdarjung | - | 43/9 | 118/27 | 1/0 | 79/2 | 10/2 | 53/6 | 27/2 | 3/1 | 3/0 | 5/1 | 3/0 | 47/2 |
| VIBY Bareilly | - | - | - | - | - | - | - | - | 14/6 | 72/27 | 5/1 | - | - |

**Correction to the brief:** Agra (VIAG) *does* have IEM data, but only in some winters. Winter 2023-24 has 70 nights and 22 dense-fog nights, and **the current winter 2026-27 is reporting hourly right now** (46 nights so far). VIAG can therefore serve (a) as an extra *test* winter for the Agra end (2023-24) and (b) as a **live verification and nowcast feed for the Agra stretch this week**. Caveat: the VIAG and VIGR counts are nearly identical every winter, which could point to a feed artefact; spot-check a few raw rows before relying on it. VIDP, VILK and VIJP have 12+ complete winters, so the truth side can support multi-winter training. Training winters are limited by forecast availability, not by observations.

---

## 2. Dataset and API catalogue

Usefulness: 5 = do it in the hackathon; 1 = not worth it now.

| # | Name | URL | Access / cost | Licence | History | Resolution | Covers Delhi-Agra? | Tested? | Use (1-5) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Open-Meteo Previous Runs API | previous-runs-api.open-meteo.com | Free, no key; <10k calls/day, 5k/h, 600/min (non-commercial) | Data CC BY 4.0 | From **Jan 2024** [web; one source says 2021, unresolved] | Hourly, model-native (ECMWF 0.25 deg, GFS, ICON...) | Yes | **yes** (pressure-level `_previous_dayN` rejected; vis/BLH null) | 5 |
| 2 | Open-Meteo Historical Forecast API | historical-forecast-api.open-meteo.com | Same | CC BY 4.0 | IFS 0.4 deg from 2022-11-07, IFS 0.25 deg from 2024-02-03 [web]; other models vary | Hourly | Yes | **yes**: best_match has vis + BLH; ecmwf_ifs025 has T925/T850, soil moisture, 80 m wind, no vis/BLH; GFS Td badly dry | 4 (short-lead stitched data [unverified wording], so slightly optimistic for training) |
| 3 | Open-Meteo Single Runs API | open-meteo.com/en/docs/single-runs-api | Same | CC BY 4.0 | ECMWF IFS HRES from Mar 2024 [web] | Per run, all lead times | Yes | no | 3 (route to day-ahead T925/BLH/visibility for 2024-26) |
| 4 | Open-Meteo Ensemble API | open-meteo.com/en/docs/ensemble-api | Free | CC BY 4.0 | **No archive of past ensembles** (Open-Meteo comment [web]) | Members, hourly | Yes | no | 2 (start logging spread now; cannot train on it this weekend) |
| 5 | Open-Meteo Historical Weather (ERA5 / ERA5-Land / IFS analysis) | archive-api.open-meteo.com | Free | CC BY 4.0 (Copernicus source) | ERA5 1940-, ERA5-Land 1950-, IFS analysis 2017- [web] | 0.25 deg / 0.1 deg, hourly | Yes | no | 4 (multi-winter "perfect-prog" training, 2014-2025) |
| 6 | Open-Meteo Air Quality (CAMS) | air-quality-api.open-meteo.com | Free | CC BY 4.0 (CAMS) | Global from Aug 2022 [web] | ~0.4 deg, 3-hourly | Yes | **blocked in sandbox** | 4 (PM2.5/AOD = aerosol for IGP fog) |
| 7 | CAMS global reanalysis EAC4 (ADS) | ads.atmosphere.copernicus.eu | Free, account + accept licence in web UI, then API | Copernicus licence | 2003-2024/25 [web, sources differ] | 0.75 deg, 3-hourly | Yes | no | 2 (too slow for 2 days) |
| 8 | IEM ASOS/METAR archive | mesonet.agron.iastate.edu/request/download.phtml | Free, no key; be polite | Public (IEM collects public feeds) | VIDP 1975-, VILK/VIJP 1944- (station metadata) | 30-min METAR + specials | Delhi, Agra (patchy), Gwalior; **not Aligarh/Noida** | **yes** | 5 |
| 9 | NOAA ISD / GHCNh (hourly) | ncei.noaa.gov/products/global-historical-climatology-network-hourly; AWS `noaa-isd` / `noaa-ghcnh` buckets | Free, no account | US public domain | Decades | Hourly/synoptic incl. visibility | Agra WMO 42260/42261 [web; ID unresolved] | no | 3 (may fill VIAG gaps with SYNOP; ISD being replaced by GHCNh) |
| 10 | OGIMET SYNOP | ogimet.com | Free web | Unclear | Long | 3-hourly SYNOP | Probably Agra/Aligarh [unverified] | no | 2 |
| 11 | IMD WIS2 SYNOP feed | wis2box.imd.gov.in/oapi/collections/urn:wmo:md:in-imd:surface-based-observations.synop | Open OGC API (WIS2) [web] | WMO WIS2 (core data open) | Recent only [unverified] | Hourly SYNOP | IMD stations incl. likely Agra/Aligarh [unverified] | no (not attempted, likely not on allowlist) | 4 if it works: **free live visibility at Aligarh/Agra (Taj) stations** |
| 12 | IMD API (api.imd.gov.in) | api.imd.gov.in/public/api_reference.html | **IP whitelisting** on request [web] | IMD data policy | - | City forecast, current_wx, district nowcast/warnings | Yes | no | 2 (approval time > 2 days) |
| 13 | IMD daily fog press releases (PDF) | mausam.imd.gov.in/Forecast/marquee_data/Press Release DD-MM-YYYY.pdf ; internal.imd.gov.in/press_release/ | Free PDF | IMD | ~2023- | Daily; lists stations with vis <= 200 m at 0530/0830 IST, e.g. "Agra-0, Bareilly-25" (15 Jan 2024), "Agra (Taj) & Aligarh-30 m each" (30 Jan 2026) | **Yes: Agra Taj, Aligarh, Bareilly, Mathura?** | no | 4 (scrape into *extra truth labels on the expressway*; also cite IMD fog warnings) |
| 14 | IITM WiFEX / probabilistic fog model | tropmet.res.in (WiFEX press release 22 Jul 2025) | Papers/press only; no public data feed found | - | 2015-2020 campaign | 3 km probabilistic model, ">85% accuracy for very dense fog" (MoES claim) | Delhi IGIA; network now incl. **Jewar** and Hisar | no | 3 (benchmark + citation; WiFEX data on UCAR is a publication record, not a dataset) |
| 15 | ews.tropmet.res.in | ews.tropmet.res.in | Free web | - | - | It is the **Air Quality EWS for Delhi**, not a fog map [web] | Delhi | no | 2 |
| 16 | MOSDAC INSAT-3D/3DR fog product (3DIMG_L2C_FOG) | mosdac.gov.in (DOI 10.19038/SAC/10/3DIMG_L2C_FOG) | Free after MOSDAC registration; research use only, not commercial | ISRO/SAC terms | INSAT-3D era | 4 km, 30 min; night = TIR1-MIR BTD (>5 K over IGP) | Yes | no | 3 (registration lag; great for verifying fog area per stretch) |
| 17 | IMD RAPID (satellite viewer) | rapid.imd.gov.in | Free web viewer | IMD | Recent | INSAT-3DR/3DS RGB incl. night-time fog RGB | Yes | no | 2 (manual/visual only; good for demo screenshots) |
| 18 | EUMETSAT Meteosat-9 IODC (45.5E) | EUMETSAT Data Store | Free registration | EUMETSAT data policy [unverified] | Jun 2022- (Met-8 before) | SEVIRI 3 km, 15 min; Night Microphysics RGB | Yes (oblique view) | no | 2 |
| 19 | Himawari-9 | JMA / NOAA AWS | Free | - | - | 2 km | Delhi at the far western edge of the disk (~64 deg from sub-satellite point) [my calculation] | no | 1 |
| 20 | MODIS fog climatology IGP 2002-2020 (Singh et al. 2022, RSE 279:113128) | paper | Data on request [unverified] | - | 19 winters | ~1 km | Yes | no | 3 (per-stretch fog-frequency prior; r=0.89 with visibility) |
| 21 | Sentinel-5P (NO2, aerosol index) | Copernicus / GEE | Free | Copernicus | 2018- | Daily ~5 km, daytime only | Yes | no | 1 |
| 22 | OSM / Overpass, Yamuna Expressway | overpass-api.de; relations **2258068 (North)**, **2258069 (South)**; ways tagged motorway, maxspeed 100, AH1 | Free | ODbL | Current | Vector | Yes | no | 4 (stretch geometry, distance to Yamuna/canals/wetlands = fog hotspot feature) |
| 23 | Kaggle / HuggingFace / Zenodo | - | - | - | - | - | **No relevant Delhi fog/visibility dataset found** [web]; image-visibility datasets exist (FACI synthetic, FHVI, highway CNN dataset in Sensors 2023) | no | 1 |
| 24 | Highway cameras / traffic | YEIDA: "42 cameras, 64 more planned" (news); no public feed or API found | - | - | - | - | Yamuna Expwy | no | 1 for data; 3 as "future input" in the pitch |
| 25 | NHAI-Jio fog alert pilot | MoU Dec 2025 (Deccan Herald) | - | - | - | SMS/WhatsApp/call alerts for fog zones; to integrate with Rajmargyatra | NH network | no | 2 (context/integration story) |
| 26 | Accident data | MoRTH "Road Accidents in India" yearly; RTI analysis in Open Magazine (unverified) | - | - | - | No fog-specific crash dataset for the expressway found | - | no | 1 |

---

## 3. Operational solutions to learn from

| System | What it does | Numbers (as reported) | Lesson for Kohra Desk |
|---|---|---|---|
| **Tennessee I-75, Hiwassee River** (1993/94-) | 19 mi; visibility sensors, 10 changeable speed-limit signs, ramp gates | <1 320 ft (~400 m): 50 mph; <240 ft (~73 m): Highway Patrol closes the road and diverts to US-11. Activated ~once a week Oct-Mar. Fog crashes: "none since 1994" vs "one in 2001" (FHWA sources conflict) | Tiered visibility thresholds mapped to a speed and an action. Kohra's SSD rule is the same idea; cite it |
| **Virginia I-77 Fancy Gap VSL** | 12 mi, sensors, cameras, VSL; ~$7.5 M | Significant mean-speed reduction; crash rate in low visibility "more than halved" (ITS-KR summary of VTRC 2018 report; "limited data") | Speeds still above SSD speed, so compliance needs enforcement or patrol pacing, which matches Kohra's patrol position |
| **Caltrans SR-99 Fog Pilot** (D6, Fresno, 2009) | 12 mi; visibility and speed detectors, CMS warnings ~30 s after detection; CHP pace traffic below ~500 ft | "No major collisions since enabled" (2009 claim) | Detection plus pacing; the human (CHP) stays in the loop |
| **Netherlands A16 (Breda)** 1990s | ~20 visibility sensors over ~12 km; <140 m: 80 km/h; <70 m: 60 km/h | Mean speed 8-10 km/h lower; **but at <35 m speeds were *higher* with the system (60 vs 29 km/h)** | A posted limit can act as a "permission" speed in very thick fog. Below ~50 m, show "STOP / convoy / do not overtake", not a number. Matches UK Met Office "severe disruption <50 m" and the reported SC committee directive to halt vehicles below 50 m on the expressway [unverified] |
| **China expressways** (Jiangsu/Shanghai-Nanjing; Anhui agglomerate-fog index) | Road weather stations + GIS colour alarms; forecasts use inversion analysis; thresholds from 4 years of station visibility | Speed limits at 50-200 m, closure below 50 m (WMO) | "Agglomerate fog" (patchy, sudden) is their name for the 16 Dec Mathura type. Station-level climatology sets thresholds per segment |
| **UK Met Office / National Highways** | Embedded forecasters, road sensors incl. visibility, site-specific road forecasts (MORST heritage) | - | Site-specific (per stretch) forecasts + human advisory, as in Kohra |
| **Japan NEXCO** | Fog-prone spots get visibility-enhancing and fog-defence facilities (NEXCO West Oita); lights-on rule below 200 m visibility | - | Hotspot-specific infrastructure |
| **IITM/IMD WiFEX** | WRF 2 km real-time fog forecast at IGIA; now a 3 km probabilistic model | WRF: hit rate 0.78, FAR 0.19, onset timing error ~4 h (Pithani et al. 2020, WAF 35:739); MoES: ">85% accuracy, very dense fog"; NCUM-driven runs had many more false alarms (40 vs 15 of 43) | Benchmark: our 82% POD is in the same range as hit rate 0.78, while our 46% FAR is far worse than 0.19. **Reducing FAR is the gap.** Also: aerosol chemistry improved visibility skill |
| **Indian Railways Fog PASS** | GPS handheld; announces next 3 landmarks ~500 m ahead; 19 742 devices (2023-24) | - | Fog-independent "where am I / what's ahead" works in India. Kohra's sign text could name the next hazard (canal bridge, toll plaza) in the same way |
| **NHAI-Jio alerts / Rajmargyatra** | Planned SMS/WhatsApp/call alerts near fog zones; Rajmargyatra integration "phased" | Pilot (Dec 2025) | Distribution channel; Kohra's approved sign text could feed it |
| **Yamuna Expressway today** | Winter speed cap 75 km/h (cars) from mid-Dec to 15 Feb; cameras; fog lights at entry/exit points | 16 Dec 2025 pile-up near **km 127 (Baldev, Mathura)**, "zero visibility near canal" (Amar Ujala); reported toll 4 to 13+ (reports differ) | The crash site is next to a canal, which supports a water-proximity hotspot feature per stretch |

---

## 4. Top 10 data/feature additions to raise accuracy, ranked by gain/effort for a 2-day hackathon

Gain estimates are my judgement, not measured, except where marked [tested].

1. **Pin the NWP source to ECMWF (and/or ICON) for T, Td, RH; drop GFS humidity.** *Effort: 1 h.* [tested] On both test nights, GFS 2 m RH at Delhi was 16-36 % against a real 48 m fog night, while ECMWF had 100 %. If `best_match` or GFS fields are in the current inputs, this alone could move FAR. Re-run leave-one-airport-out with `models=ecmwf_ifs025` and with `ecmwf_ifs025`+`icon_seamless` averaged.
2. **Evening observed state at the nearest airport (17:30-18:30 IST METAR): T-Td spread, wind, visibility, `wxcodes` (BR/HZ/FU/FG).** *Effort: 2-3 h* (IEM data already in hand: `research/agent-scripts/web/data/ (not committed; re-run scripts) iem_*.csv`). It is available at 6 pm plan time, corrects NWP moisture bias, and HZ/FU is a free aerosol proxy. Likely the largest FAR reduction for cases like 4 Jan (NWP saturated, reality drier).
3. **Day-ahead "spread" and trend features from what you already download:** min(T-Td) 00-08 IST, hours with RH>=97, mean wind 00-06, evening-to-dawn cooling rate (T18 - Tmin), and yesterday's observed fog (persistence, already 55/45 on its own). *Effort: 2 h.* Logistic regression handles these cleanly and they stay explainable.
4. **Add winters by switching truth to IEM's long VIDP/VILK/VIJP series and inputs to Historical Forecast (`ecmwf_ifs`) back to Nov 2022, or ERA5 back to 2014 ("perfect-prog").** *Effort: 3-4 h.* 1 winter becomes 3-4 (or 10+ with ERA5). Caveat: Historical Forecast and ERA5 inputs are better than a real day-ahead forecast, so calibrate on Previous Runs winters (2024-25 onward) and report that honestly.
5. **Aerosol: CAMS PM2.5 and AOD (Open-Meteo Air Quality API, from Aug 2022).** *Effort: 1-2 h once reachable* (blocked here; run on a laptop). Aerosol loading is a known IGP fog factor (WiFEX: chemistry improved visibility forecasts). Use the evening PM2.5 and 00-06 AOD as two features.
6. **Inversion and stability: T925 - T2m and 80 m wind from `ecmwf_ifs025` (Historical Forecast), plus GFS BLH as a stability index only (not its humidity).** *Effort: 2 h.* Note that `_previous_dayN` does not work for pressure levels [tested], so day-ahead T925 needs the Single Runs API or live archiving. For the hackathon, use Historical Forecast values and flag them as short-lead.
7. **Per-stretch local modifier from OSM: distance to the Yamuna, canals and water bodies, plus land cover (irrigated cropland).** *Effort: 3 h* (Overpass on relations 2258068/2258069). A static multiplier or offset per stretch explains why km 127 near a canal fogs first. Cite China's agglomerate-fog hotspot practice and the 16 Dec canal report. Also catches "sudden fog" without new weather data.
8. **More truth near the road: VIAG (2023-24 winter + live 2026-27), plus IMD fog press-release station lists (Agra Taj, Aligarh, Bareilly at 0530/0830 IST).** *Effort: 2 h for VIAG, ~4 h to scrape PDFs.* Gives a test that is actually on the expressway's Agra end and a live check this week. VIAH (Aligarh) and VIND (Jewar) exist in IEM but have no data.
9. **Calibrated two-threshold output tuned for FAR.** *Effort: 1 h.* Use isotonic/Platt calibration on the pooled score, then pick Watch/Likely thresholds to hit a target FAR (e.g. <=35 %) at each airport. Not new data, but the calibration table in the brief (0.3-0.5 bin = 26 %) shows the middle bins are weak. Report a reliability diagram and the Brier skill score against persistence.
10. **Satellite verification and nowcast hook (INSAT-3D/3DR fog product via MOSDAC; RAPID night-fog RGB for screenshots).** *Effort: registration may take more than 2 days; screenshots take 30 min.* Low forecast gain this weekend, but it is the right "live response" story. It shows fog extent per stretch where no airport exists. Mention it as the next step; use RAPID images in the demo.

Not recommended for the weekend: ensemble spread (no archive), CAMS EAC4 via ADS (account + slow queue), Meteosat IODC/Himawari (heavy processing, oblique view), camera computer vision (no public feeds), IMD API (IP whitelisting).

---

## 5. Citable facts (with source pages)

- Open-Meteo terms: free API non-commercial, <10 000 calls/day; data CC BY 4.0 - open-meteo.com/en/terms, open-meteo.com/en/licence
- Previous Runs API from Jan 2024, `_previous_dayN` naming - open-meteo.com/en/docs/previous-runs-api; openmeteo.substack.com/p/weather-forecasts-from-previous-model-runs
- No ensemble archive - Open-Meteo Substack comments (undated)
- CAMS in Open-Meteo, 0.4 deg, from Aug 2022 - open-meteo.com/en/docs/air-quality-api
- CAMS EAC4 0.75 deg 3-hourly 2003- - ads.atmosphere.copernicus.eu/datasets/cams-global-reanalysis-eac4
- IEM METAR sources (Unidata IDD, NCEI ISD, ...) - mesonet.agron.iastate.edu/info/datasets/metar.html
- GHCNh replaces ISD - ncei.noaa.gov/products/global-historical-climatology-network-hourly
- IMD WIS2 SYNOP collection - wis2box.imd.gov.in/oapi/collections/urn:wmo:md:in-imd:surface-based-observations.synop/items
- IMD press releases with station fog visibility - e.g. internal.imd.gov.in/press_release/20240115_pr_2753.pdf; mausam.imd.gov.in/Forecast/marquee_data/Press Release 16-12-2025.pdf
- MOSDAC fog product (research only, 4 km/30 min) - mosdac.gov.in/doi/139; Springer s12524-022-01587-8
- Pithani et al. 2020 WAF 35(2):739-756, doi 10.1175/WAF-D-19-0104.1 (WRF 2 km: HR 0.78, FAR 0.19, onset error ~4 h)
- MoES WiFEX press release 22 Jul 2025 (3 km probabilistic model, >85 % very dense fog; network at Jewar, Hisar) - tropmet.res.in/other-pdfs/WiFEX-Press-Release-22July2025.pdf; pib.gov.in PRID=2146721
- Singh et al. 2022 RSE 279:113128 (MODIS fog climatology 2002-2020, ~1 km, r=0.89)
- Noida International Airport (ICAO **VIND**, IATA DXN) commercial ops from 15 Jun 2026; IMD weather station cleared for it (aviationa2z, 27 May 2026). IEM has the VIND station but no data yet [tested]
- Tennessee I-75: ITS-KR 2001-b00219, 2008-b00531; FHWA case study 022
- Virginia I-77: VTRC report 19-R6 (2018)
- Caltrans SR-99: rosap.ntl.bts.gov/view/dot/27652; its.berkeley.edu/node/2476
- Netherlands A16: swov.nl / open.rijkswaterstaat.nl evaluations (1992-94); ITS-KR 2000-b00022
- China: WMO "Weather monitoring and forecasting services for provincial highways and railways in China" (wmo.int/node/25213); MDPI Atmosphere 14(6):960
- Fog PASS: pib.gov.in PRID=1992743; RDSO Fog PASS v3 spec
- NHAI-Jio fog alert MoU: Deccan Herald / Greater Kashmir, Dec 2025
- Yamuna Expressway 16 Dec 2025 crash near km 127, canal: Business Today, Amar Ujala 19 Dec 2025; winter speed limits: ThePrint/OneIndia

## 6. Open items / unverified
- Which model `best_match` uses for visibility and BLH over India in the Historical Forecast API (it was non-null while ecmwf_ifs025, gfs (visibility) and icon were null or capped). Possibly ECMWF IFS HRES 9 km native visibility [unverified].
- Remaining `_previous_day1` variable checks (dew point, 80 m wind, radiation, pressure, CAPE) were cut off by the 429 limit.
- The Air Quality API was blocked here; run `run_tests.py` elsewhere.
- WMO/ISD ID for Agra (42259 vs 42260 vs 42261) and whether ISD/GHCNh fills VIAG gaps.
- The VIAG and VIGR winter counts are nearly identical; check the raw rows for a feed artefact.
- The "<50 m halt vehicles" SC committee directive for the expressway comes from a single news source.
