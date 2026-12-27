# CFP Bias Audit

![CI](https://github.com/aidencizek/cfp-bias-audit/actions/workflows/ci.yml/badge.svg)

Does the College Football Playoff committee treat every conference the same?

This project rates every FBS team using only statistics, with no polls, brand names
or preseason rankings. It then compares the committee's final top 25 with what each
team earned on the field, over 12 seasons (2014-2026, without 2020).

## What it found

**Teams from smaller leagues are ranked lower than they earned.** With the same resume,
losses and power rating, the committee treats a power-league team as if it had about two
fewer losses than a smaller-league team.

**There is no sign that it favors the SEC over the Big Ten or Big 12.** SEC teams are
ranked slightly lower than their resumes, mostly because the committee punishes losses
more heavily than the resumes do.

| League | Teams | Spots higher (+) or lower (-) than earned | 95% range |
|---|---|---|---|
| Pac-12 (through 2023) | 39 | +2.8 | 1.2 to 4.7 |
| Notre Dame | 10 | +1.2 | 0.4 to 2.2 |
| ACC | 41 | +1.0 | 0.4 to 1.7 |
| Big 12 | 46 | +0.3 | -1.1 to 1.6 |
| Big Ten | 66 | 0.0 | -1.2 to 1.2 |
| Smaller leagues | 41 | -1.3 | -2.5 to -0.1 |
| SEC | 89 | -1.4 | -2.3 to -0.5 |

This table corrects for a flaw in the ratings, which overrate smaller leagues by
about 3 points. Without the correction, smaller leagues rank 2.9 spots too low.

These are patterns, not motives. The committee may weigh things this project does
not measure, such as injuries.

## 2026 regular season
| Team | Record | Resume rank | Power rank | Committee rank |
|---|---|---|---|---|
| Utah | 13-0 | 1 | 5 | 2 |
| Georgia | 12-1 | 2 | 1 | 1 |
| Wake Forest | 12-1 | 3 | 6 | 4 |
| Texas | 10-3 | 4 | 4 | 5 |
| Notre Dame | 11-1 | 5 | 2 | 3 |

Conferences by average power rating, in points better than an average FBS team:

| Conference | Average | 80% range |
|---|---|---|
| SEC | 14.4 | 11.1 to 17.4 |
| Big Ten | 9.0 | 6.1 to 11.6 |
| Big 12 | 9.0 | 5.9 to 11.7 |
| ACC | 4.6 | 2.0 to 7.2 |
| Pac-12 | -3.2 | -7.1 to 0.6 |

## How it works

1. **Power rating: how strong is a team?** Combines scoring margin, success rate and
   explosiveness, adjusted for opponent and home field. Wins by more than 28 points
   earn nothing extra, and garbage time is left out of the efficiency stats.
2. **Resume: what did a team earn?** Asks how often an average top-12 team would match
   its record against the same schedule. Only wins and losses count, not the score.
3. **Audit: did the committee agree?** Compares resume rank with committee rank, then
   subtracts the gaps that a fair but imperfect committee would produce.

Ordinary bowl games are never used, because many players opt out. Playoff games are an
option for conference rankings only.

## How well it holds up

| Test | Result |
|---|---|
| Winners picked in 6,933 games the ratings had not seen | 71.7% |
| Average miss on those games | 12.9 points |
| 80% ranges that held the truth in simulated seasons | 82% of teams, 77% of conferences |

## Limits 

- Ratings overrate smaller leagues by about 3 points. The cause is not known, and the
  size of the correction affects the size of the finding.
- The smaller-league result in the table only just excludes zero. The two-loss gap is
  the stronger evidence.
- The audit covers 12 seasons, so its ranges are rough.
- The model uses conference membership to estimate how strong each league is. Every league
  starts equal, and only that season's games move it.
- 2020 is left out of the audit because leagues barely played each other.
- James Madison's 2023 team is left out because it was not eligible for the rankings.

## Setup
1. Get a free API key from https://collegefootballdata.com/key
2. Create a `.env` file containing `CFBD_API_KEY=your_key`
3. Install the project and download the data:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m cfp_audit.data
```

## Commands

| Command | What it does |
|---|---|
| `python -m cfp_audit.rankings 2025` | Ranks every FBS team and saves a CSV |
| `python -m cfp_audit.weekly Missouri` | Shows a 2026 team week by week; use a week number for that top 25, or nothing to compare with the AP |
| `python -m cfp_audit.conferences 2025 playoff` | Ranks conferences, here with playoff games |
| `python -m cfp_audit.audit` | Compares the committee with the resumes, uncorrected |
| `python -m cfp_audit.audit_checks` | Repeats the audit with the 3-point correction and loss counting |
| `python -m cfp_audit.backtest` | Tests the ratings on unseen games |
| `python -m cfp_audit.validation` | Checks the settings chosen by hand |
| `python -m cfp_audit.coverage` | Tests the uncertainty ranges on simulated seasons |

Data comes from the [CollegeFootballData API](https://collegefootballdata.com).