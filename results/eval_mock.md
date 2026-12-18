# Evaluation: mock (rule-based-mock)

| Metric | Value |
|---|---|
| claims | 10 |
| extraction field accuracy | 0.8 |
| route accuracy | 0.8 |
| flag accuracy | 1.0 |
| claims with guardrail override | 0 |
| avg seconds per claim | 0.0 |

| Claim | Expected route | Agent route | Correct | Fields correct | Overrides |
|---|---|---|---|---|---|
| CLM-1001.txt | FAST_TRACK | FAST_TRACK | yes | 6/6 | 0 |
| CLM-1002.txt | STANDARD_REVIEW | STANDARD_REVIEW | yes | 6/6 | 0 |
| CLM-1003.txt | FAST_TRACK | FAST_TRACK | yes | 6/6 | 0 |
| CLM-1004.txt | REFER_TO_INVESTIGATOR | REFER_TO_INVESTIGATOR | yes | 6/6 | 0 |
| CLM-1005.txt | NOT_COVERED | NOT_COVERED | yes | 6/6 | 0 |
| CLM-1006.txt | REFER_TO_INVESTIGATOR | REFER_TO_INVESTIGATOR | yes | 6/6 | 0 |
| CLM-1007.txt | REFER_TO_INVESTIGATOR | REFER_TO_INVESTIGATOR | yes | 6/6 | 0 |
| CLM-1008.txt | FAST_TRACK | FAST_TRACK | yes | 6/6 | 0 |
| CLM-1009.txt | NOT_COVERED | STANDARD_REVIEW | no | 0/6 | 0 |
| CLM-1010.txt | FAST_TRACK | STANDARD_REVIEW | no | 0/6 | 0 |
