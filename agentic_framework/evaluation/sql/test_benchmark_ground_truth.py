"""Offline checks: run pytest on this file before contacting MCP."""
import json
from pathlib import Path
import pandas as pd
import pytest

from agentic_framework.evaluation.sql.benchmark_ground_truth import calculate_expected

CASES = json.loads((Path(__file__).resolve().parents[1] / 'cases' / 'sql_benchmark_cases_50.json').read_text(encoding='utf-8'))


def observations_for(case):
    rows = []
    for i, selection in enumerate(case['selections']):
        for year in range(selection['start_year'], selection['end_year'] + 1):
            if case.get('require_missing') and year >= 2024:
                continue
            rows.append(dict(indicator_id=selection['indicator_id'],
                             country_iso3=selection['country_code'], year=year,
                             value=float(10 * (i + 1) + year - selection['start_year'])))
    return pd.DataFrame(rows)


@pytest.mark.parametrize('case', CASES, ids=[case['id'] for case in CASES])
def test_every_case_has_supported_reference_calculation(case):
    result = calculate_expected(case, observations_for(case))
    assert not result.empty
    assert not result.columns.duplicated().any()


def test_reference_values():
    # Synthetic source values are 10 at the first year, increasing by one each year.
    by_id = {c['id']: c for c in CASES}
    def run(q):
        c = by_id[q]
        return calculate_expected(c, observations_for(c))
    assert run('Q01').iloc[0, 0] == 10
    assert run('Q04').iloc[0].to_dict() == {'absolute_change': 23., 'percentage_change': 230.}
    assert run('Q23')['year'].tolist() == [2000, 2010, 2020]
    assert run('Q31')['year'].tolist() == [2000]
    assert run('Q42').iloc[0, 0] == .5
    assert pd.isna(run('Q47').iloc[0, 0])
    assert run('Q48').iloc[0, 0] == 7
    assert run('Q49').iloc[0].to_dict() == {'absolute_change': 0., 'percentage_change': 0.}
    assert run('Q50').iloc[0, 0] == 0


def test_incomplete_regular_case_is_rejected():
    case = CASES[1]
    with pytest.raises(ValueError, match='incomplete source data'):
        calculate_expected(case, observations_for(case).iloc[:-1])


def test_extreme_tie_uses_earliest_year():
    case = next(c for c in CASES if c['id'] == 'Q30')
    observations = observations_for(case)
    observations['value'] = 123.0
    result = calculate_expected(case, observations)
    assert result.iloc[0].to_dict() == {'year': 2000, 'value': 123.0}


def test_missing_endpoint_case_requires_missing_endpoint():
    case = next(c for c in CASES if c['id'] == 'Q47')
    observations = observations_for(case)
    row = observations.iloc[0].copy()
    row['year'] = 2030
    observations = pd.concat([observations, row.to_frame().T], ignore_index=True)
    with pytest.raises(ValueError, match='neither endpoint is missing'):
        calculate_expected(case, observations)
