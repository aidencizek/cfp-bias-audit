# CFP Bias Audit

![CI](https://github.com/aidencizek/cfp-bias-audit/actions/workflows/ci.yml/badge.svg)

Rates college football teams and conferences from game results alone, then tests
whether the playoff committee's rankings favor particular conferences or brands.

Every assumption is published, applied equally to every team, and tested.

## Setup
1. Get a free API key from https://collegefootballdata.com/key
2. Create a `.env` file containing `CFBD_API_KEY=your_key`
3. Run:

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -e ".[dev]"
    pytest
    python -m cfp_audit.data