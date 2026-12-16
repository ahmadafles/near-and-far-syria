# Near and Far: How Arabic- and English-Language Commenters Discussed Syria After Assad

Replication material for a pre-registered computational study of 345,372 YouTube comments on the Arabic and English channels of seven international broadcasters (Al Jazeera, Al Arabiya, BBC, DW, Euronews, France 24 and TRT), in the month after the fall of the Assad government (8 December 2024 to 7 January 2025) and in the month of the second anniversary (8 November to 8 December 2026).

Author: Ahmad Afles, independent researcher, Doha. [ahmadafles.netlify.app](https://ahmadafles.netlify.app)

## Read the report

[paper/Syria_Two_Years_Methods_Report.pdf](paper/Syria_Two_Years_Methods_Report.pdf), the full methods and results report, with the hypotheses, the decision rule, validation, robustness checks, limitations and an amendment log.

## Main results (fall month)

| Hypothesis | Difference (points) | 95% CI | Organisations in expected direction | Verdict |
|---|---|---|---|---|
| H1 English-language commenters mention external actors more | +17.8 | 13.8 to 22.0 | 6 of 6 | Confirmed |
| H2 Arabic-language commenters mention domestic affairs more | +11.9 | 8.2 to 15.3 | 6 of 6 | Confirmed |
| H3a Joy among Arabic-language commenters fell by the anniversary | +6.2 | 4.0 to 8.3 | 5 of 5 | Confirmed, fragile |
| H3b Security and economy rose by the anniversary | +2.8 | 0.9 to 4.8 | 5 of 5 | Not confirmed |

See Section 7 of the report for re-weighted results, matched pairs and corrections for classification error.

## Contents

| Folder | What it holds |
|---|---|
| `paper/` | The report (HTML and PDF) and its figures |
| `scripts/` | Collection, coding, classification and analysis scripts, numbered in the order they ran |
| `llm/` | Classification code and the prompts compared (v2b is the one used) |
| `codebook/` | Codebook version 3 and the coder guide |
| `config/` | Channels, keywords and entity lists |
| `outputs/analysis/`, `outputs/descriptive/` | Every aggregate result reported, as CSV |
| `outputs/coding/` | Human agreement statistics, gold-standard codes without comment identifiers, relevance validation |
| `outputs/relevance/` | Relevance judgment for every candidate video |

Appendix D of the report maps every table and figure to the script that produced it.

## Data and privacy

Comments were collected through the YouTube Data API v3 and are not redistributed. As the YouTube API policies require, all comment texts were deleted within 30 days of collection. This repository contains no comment text, no commenter names and no comment or account identifiers. Every published figure is an aggregate, and no cell describes fewer than ten people. The scripts expect a private local archive of codes and hashed identifiers, which is not shared. The analysis can be re-run on newly collected data with the same scripts, codebook and prompt.

## Licence

Code under the MIT licence. Report, figures and aggregate outputs under CC BY 4.0. See `LICENSE`.

## Citation

Afles, A. (2026). *Near and Far: How Arabic- and English-Language Commenters Discussed Syria After Assad. Methods and results report, version 1.1.*
