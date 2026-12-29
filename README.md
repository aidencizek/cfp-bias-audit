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

**There is no clear sign that it favors the SEC over the Big Ten or Big 12.** The three
get nearly the same boost once losses and power rating are counted.

The audit scores resumes two ways. "Points" uses this project's own rules for how
much losses hurt. "Record" uses only wins, losses and schedule. A finding is only trusted
if both agree. Numbers are spots higher (+) or lower (-) than earned, with 95% ranges:

| League | Points | Record |
|---|---|---|
| Pac-12 (through 2023) | +3.8 (2.5 to 5.5) | +2.6 (1.0 to 4.4) |
| ACC | +1.8 (0.8 to 2.7) | +1.1 (0.5 to 1.7) |
| Notre Dame | +1.7 (0.4 to 2.9) | +1.2 (0.2 to 2.2) |
| Big 12 | +1.4 (0.6 to 2.4) | +0.4 (-0.9 to 1.7) |
| Big Ten | +0.7 (-0.3 to 1.6) | +0.1 (-1.2 to 1.3) |
| SEC | +0.6 (-0.2 to 1.4) | -1.5 (-2.3 to -0.5) | 
| Smaller leagues | -5.7 (-6.5 to -5.0) | -1.3 (-2.4 to -0.2) |

This table corrects for a flaw in the ratings, which overrate smaller leagues by
about 3 points. Without the correction, smaller leagues rank 6.4 (points) or 3.0
(record) spots too low.

These are patterns, not motives. The committee may weigh things this project does
not measure, such as injuries.

## 2026 regular season
| Team | Record | Resume rank | Power rank | Committee rank |
|---|---|---|---|---|
| Utah | 13-0 | 1 | 5 | 2 |
| Georgia | 12-1 | 2 | 1 | 1 |
| Wake Forest | 12-1 | 3 | 6 | 4 |
| Notre Dame | 11-1 | 4 | 2 | 3 |
| Miami | 11-2 | 5 | 9 | 7 |

Conferences by average power rating, in points better than an average FBS team:

| Conference | Average | 80% range |
|---|---|---|
| SEC | 14.5 | 11.2 to 17.5 |
| Big 12 | 9.0 | 6.0 to 11.8 |
| Big Ten | 8.9 | 6.1 to 11.7 |
| ACC | 4.8 | 2.1 to 7.7 |
| Pac-12 | -3.4 | -7.4 to 0.3 |

## How it works

1. **Power rating: how strong is a team?** Combines scoring margin, success rate and
   explosiveness, adjusted for opponent and home field. Wins by more than 28 points
   earn nothing extra, a win is worth 7 points more than its margin, and garbage time
   is left out of the efficiency stats.
2. **Resume: what did a team earn?** Compares every result with what an average top-12
   team would do. Beating a good team earns more, and an easy win never hurts. A loss
   costs more against a weak team, by a big margin, or after earlier losses. Losing
   a conference title game counts as half a loss, and near ties go to the team that won
   their game.
3. **Audit: did the committee agree?** Compares resume rank with committee rank, then
   subtracts the gaps that a fair but imperfect committee would produce.

Ordinary bowl games are never used, because many players opt out. Playoff games are an
option for conference rankings only.

## How well it holds up

| Test | Result |
|---|---|
| Winners picked in 6,933 games the ratings had not seen | 71.8% |
| Average miss on those games | 12.9 points |
| 80% ranges that held the truth in simulated seasons | 82% of teams, 76% of conferences |

## Limits 

- Ratings overrate smaller leagues by about 3 points. The cause is not known, and the
  size of the correction affects the size of the finding.
- How much losses hurt is a judgement about fairness, not something fitted to data. That
  is why the audit also uses the record method.
- The size of the smaller-league gap depends on the method: 5.7 spots or 1.3. The two-loss
  gap holds under both, so it is the stronger evidence.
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

## Dashboard

Explore the rankings, the 2026 season week by week, the conferences and the committee audit:

```bash
pip install -e ".[app]"
streamlit run streamlit_app.py
```

## Commands

| Command | What it does |
|---|---|
| `python -m cfp_audit.rankings 2025` | Ranks every FBS team and saves a CSV |
| `python -m cfp_audit.weekly Missouri` | Shows a 2026 team week by week; use a week number for that top 25, or nothing to compare with the AP |
| `python -m cfp_audit.conferences 2025 playoff` | Ranks conferences, here with playoff games |
| `python -m cfp_audit.audit` | Compares the committee with the resumes, uncorrected |
| `python -m cfp_audit.audit_checks` | Repeats the audit both ways, with the 3-point correction and loss counting |
| `python -m cfp_audit.backtest` | Tests the ratings on unseen games |
| `python -m cfp_audit.validation` | Checks the settings chosen by hand |
| `python -m cfp_audit.coverage` | Tests the uncertainty ranges on simulated seasons |

Data comes from the [CollegeFootballData API](https://collegefootballdata.com).