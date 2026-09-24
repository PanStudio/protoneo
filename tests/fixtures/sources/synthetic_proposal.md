# FieldPulse: A Low-Cost Soil Moisture Network for Smallholder Irrigation Decisions

Principal investigator: Dr. Renata Oduya, Department of Agricultural Engineering, Calder Valley University

Co-investigator: Dr. Tomas Lekgwa, School of Environmental Data Science, Calder Valley University

Requested amount: $179,000 over 24 months

## 1. Summary

Smallholder farmers in the Upper Maren basin irrigate by habit and by calendar, not by measurement. Water is scarce in the dry season, pumping costs are rising, and over-irrigation leaches fertilizer from sandy soils. We propose FieldPulse, a network of 400 low-cost soil moisture sensor nodes deployed on 200 smallholder plots across three districts, with a text-message advisory service that tells each farmer when a plot needs water. The project will measure whether sensor-based advice reduces water use without reducing yield, and it will produce an open hardware design and data set that extension services can reuse.

## 2. Background and need

The Upper Maren basin supports about 40,000 smallholder households, most farming between one and three hectares of maize, beans and vegetables. District extension offices estimate that farmers apply between 30% and 60% more water than their crops need during the dry season, based on crop water requirements and reported pumping hours. Diesel and electricity costs for pumping have roughly doubled over the past five years, and the regional water authority has begun rationing abstraction from the river in drought years.

Commercial soil moisture probes cost several hundred dollars each and are designed for large farms with an agronomist on staff. Several pilot projects in the region have shown that farmers will change irrigation practice when given clear, timely advice, but those pilots relied on manual readings by extension officers and ended when the funding stopped. What is missing is a sensing system cheap enough to leave in the field and simple enough that the advice arrives without anyone visiting the plot.

## 3. Objectives

The project has three objectives:

1. Design, build and deploy a soil moisture sensor node that costs less than $100 in parts and runs for a full season on a small solar panel.
2. Deliver plot-level irrigation advice to farmers by text message, derived from sensor readings, local weather and crop stage.
3. Measure the effect of the advice on water use, pumping cost and yield through a comparison between advised and non-advised plots over two dry seasons.

## 4. Study sites

We will work in three districts of the Upper Maren basin: Tarrow, Asheru and Kobbe Valley. The districts were chosen to cover the basin's main soil types and farming systems. Tarrow lies along the main road and has good mobile network coverage. Two of the three districts, Asheru and Kobbe Valley, have no reliable cellular coverage outside the market towns. Kobbe Valley is also the district with the highest share of pump-irrigated plots, which makes it the most important site for measuring water savings.

In each district, we will recruit about 67 farmers through the district extension office, for a total of 200 plots. Each plot receives two sensor nodes, one at 15 cm and one at 40 cm depth. Half of the plots in each district will receive advice from the start, and half will serve as a comparison group that receives advice only after the second season.

## 5. Methods

### 5.1 Sensor node

Each node combines a capacitive soil moisture probe, a soil temperature sensor, a low-power microcontroller, a small solar panel with a battery, and a cellular modem. Each sensor node costs $85 in parts, for a hardware cost of $34,000 for the 400 nodes. Nodes are housed in a sealed plastic enclosure on a short stake. We will calibrate the probes against gravimetric soil samples for each of the three main soil types before deployment.

Each node reports readings every 30 minutes over the cellular network through a low-cost modem. Readings go to a hosted database, where the advisory model runs once per day.

### 5.2 Advisory model

The advisory model estimates root-zone soil water from the two probe depths, combines it with a daily water balance driven by weather data from six project weather stations, and compares the result with a crop-specific depletion threshold. When a plot falls below its threshold, the farmer receives a text message in the local language naming the plot and the suggested irrigation amount. The model is simple on purpose, so that extension officers can explain it and adjust thresholds.

### 5.3 Deployment and maintenance

All 400 nodes will be installed during the first three months of the project by the field technician. The technician will also handle repairs, battery replacements and farmer questions for the rest of the project. A graduate research assistant will manage the database, the advisory model and the analysis.

### 5.4 Evaluation

We will record pumping hours on every plot using a simple hour meter fitted to each pump, and we will measure yield at harvest by weighing produce from a marked sub-plot. The primary outcome is water applied per hectare during the dry season. Secondary outcomes are pumping cost and yield. We will compare advised and comparison plots within each district using a mixed-effects model with district and season as factors. With 100 plots per arm, the study has about 80% power to detect a 15% reduction in water applied, based on the variance in pumping hours reported by the extension offices.

## 6. Timeline

| Period | Activity |
| --- | --- |
| Months 1-3 | Calibrate probes, build and install all 400 nodes, recruit farmers |
| Months 4-9 | First dry season: advisory service live for the advised group |
| Months 10-12 | Interim analysis, model adjustments, farmer workshops |
| Months 13-18 | Second dry season: advisory service live for the advised group |
| Months 19-24 | Final analysis, open hardware release, advice for comparison group |

## 7. Budget

| Item | Amount (USD) |
| --- | --- |
| Sensor nodes (400 units) | 24,000 |
| Weather stations and solar kits (6) | 9,000 |
| Field technician, 50% FTE, 24 months | 56,000 |
| Graduate research assistant, 24 months | 62,000 |
| Travel to field sites | 14,500 |
| Data hosting and cellular data plans | 7,200 |
| Farmer workshops | 6,300 |
| Total | 179,000 |

The field technician is budgeted at half time because the sensor nodes are designed to need little maintenance after installation. Travel covers monthly visits to each district by the technician and quarterly visits by the investigators.

## 8. Team

Dr. Oduya has led two extension-linked irrigation studies in the basin and will direct field work and farmer recruitment. Dr. Lekgwa leads a group that builds low-power environmental sensors and will direct hardware design and data management. The district extension offices in all three districts have provided letters of support and will introduce the team to farmer groups.

## 9. Expected outcomes and broader impact

The project will deliver a tested sensor design that costs less than a tenth of a commercial probe, an open data set of soil moisture and irrigation behavior from 200 smallholder plots over two seasons, and a measured estimate of how much water sensor-based advice can save. If the advice reduces water use without harming yields, the district extension offices have agreed to consider adopting the advisory service in their regular programs. All hardware designs, firmware and analysis code will be released under open licenses, and the anonymized data set will be deposited in a public repository at the end of the project.

## 10. Risks

The main risks are sensor failure in the field, farmers ignoring the advice, and a wetter-than-normal dry season that reduces irrigation demand. We will manage sensor failure through the technician's monthly visits and a stock of spare nodes, farmer disengagement through the workshops and the involvement of extension officers, and weather risk through the second season of data.
