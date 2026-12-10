# Clinical Plausibility Review — STUDY-001

- Disease state: **Type 2 Diabetes Mellitus** (knowledge base reviewed 2026-11-30)
- Mechanism class: **SGLT2 inhibitors**
- Findings: CRITICAL=0, WARN=5, INFO=24

> Benchmark ranges are only as good as the knowledge base. Confirm sources in the YAML are current.

## Data checks

| check                | severity   | item           | message                                          |
|:---------------------|:-----------|:---------------|:-------------------------------------------------|
| physiological_limits | INFO       | HBA1C          | 0 record(s) outside 3.5-18.0 %                   |
| physiological_limits | INFO       | FPG            | 0 record(s) outside 30-600 mg/dL                 |
| implausible_change   | INFO       | HBA1C          | 0 record(s) with |change| > 4.0                  |
| implausible_change   | INFO       | FPG            | 0 record(s) with |change| > 200                  |
| inclusion_criteria   | INFO       | baseline HBA1C | 0 FAS subject(s) outside protocol range 7.0-10.5 |
| inclusion_criteria   | INFO       | AGE            | 0 FAS subject(s) outside protocol range 18-80    |

## Result checks

| check                   | severity   | item                 | message                                                                                                                                                                     |
|:------------------------|:-----------|:---------------------|:----------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| placebo_response        | INFO       | EFF-01               | Placebo LS mean change -0.32 within expected range [-0.5, 0.3]                                                                                                              |
| effect_plausibility     | INFO       | EFF-01: DRUG-X 5 mg  | Placebo-adjusted effect -0.48 (95% CI -0.59, -0.36) within plausible range [-2.8, 0.2]                                                                                      |
| mcid                    | INFO       | EFF-01: DRUG-X 5 mg  | Point estimate meets MCID -0.3; CI bound nearest null excludes MCID                                                                                                         |
| target_product_profile  | WARN       | EFF-01: DRUG-X 5 mg  | Effect -0.48 vs TPP base -0.6 / upside -1.0: below base case                                                                                                                |
| competitive_positioning | WARN       | EFF-01: DRUG-X 5 mg  | Effect -0.48 falls within benchmark range of: no class. Outside own class (SGLT2 inhibitors: -0.9 to -0.5) - verify data and confirm with medical/competitive intelligence. |
| effect_plausibility     | INFO       | EFF-01: DRUG-X 10 mg | Placebo-adjusted effect -0.79 (95% CI -0.90, -0.67) within plausible range [-2.8, 0.2]                                                                                      |
| mcid                    | INFO       | EFF-01: DRUG-X 10 mg | Point estimate meets MCID -0.3; CI bound nearest null excludes MCID                                                                                                         |
| target_product_profile  | INFO       | EFF-01: DRUG-X 10 mg | Effect -0.79 vs TPP base -0.6 / upside -1.0: base case                                                                                                                      |
| competitive_positioning | INFO       | EFF-01: DRUG-X 10 mg | Effect -0.79 falls within benchmark range of: DPP-4 inhibitors, SGLT2 inhibitors. Consistent with own class (SGLT2 inhibitors).                                             |
| placebo_response        | INFO       | EFF-02               | Placebo LS mean change -0.33 within expected range [-0.5, 0.3]                                                                                                              |
| effect_plausibility     | INFO       | EFF-02: DRUG-X 5 mg  | Placebo-adjusted effect -0.48 (95% CI -0.59, -0.36) within plausible range [-2.8, 0.2]                                                                                      |
| mcid                    | INFO       | EFF-02: DRUG-X 5 mg  | Point estimate meets MCID -0.3; CI bound nearest null excludes MCID                                                                                                         |
| target_product_profile  | WARN       | EFF-02: DRUG-X 5 mg  | Effect -0.48 vs TPP base -0.6 / upside -1.0: below base case                                                                                                                |
| competitive_positioning | WARN       | EFF-02: DRUG-X 5 mg  | Effect -0.48 falls within benchmark range of: no class. Outside own class (SGLT2 inhibitors: -0.9 to -0.5) - verify data and confirm with medical/competitive intelligence. |
| effect_plausibility     | INFO       | EFF-02: DRUG-X 10 mg | Placebo-adjusted effect -0.78 (95% CI -0.90, -0.67) within plausible range [-2.8, 0.2]                                                                                      |
| mcid                    | INFO       | EFF-02: DRUG-X 10 mg | Point estimate meets MCID -0.3; CI bound nearest null excludes MCID                                                                                                         |
| target_product_profile  | INFO       | EFF-02: DRUG-X 10 mg | Effect -0.78 vs TPP base -0.6 / upside -1.0: base case                                                                                                                      |
| competitive_positioning | INFO       | EFF-02: DRUG-X 10 mg | Effect -0.78 falls within benchmark range of: DPP-4 inhibitors, SGLT2 inhibitors. Consistent with own class (SGLT2 inhibitors).                                             |
| placebo_response        | INFO       | EFF-05               | Placebo LS mean change -3.02 within expected range [-20, 15]                                                                                                                |

## Safety checks

| check       | severity   | item                     | message                                                                                    |
|:------------|:-----------|:-------------------------|:-------------------------------------------------------------------------------------------|
| aesi_signal | WARN       | Hypoglycaemia            | DRUG-X 10 mg 6.0% vs placebo 2.5%: NOT a known class effect - review with safety physician |
| aesi_signal | INFO       | Genital infection fungal | DRUG-X 10 mg 5.1% vs placebo 0.8%: consistent with known class effect                      |
| aesi_signal | INFO       | Urinary tract infection  | DRUG-X 10 mg 8.5% vs placebo 0.8%: consistent with known class effect                      |
| aesi_signal | INFO       | Nausea                   | No elevation (max active 5.0% vs placebo 5.0%)                                             |
