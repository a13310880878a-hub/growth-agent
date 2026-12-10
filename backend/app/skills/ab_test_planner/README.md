# ab_test_planner

Plans deterministic, tenant-scoped A/B test groups. Every creative becomes a
group and is matched to audience segments with the same market and language.
The total budget is split evenly in currency cents; remainder cents go to the
earlier creatives. Each group budget is spread across the test days, retaining
the exact group total. Output is Pydantic validated before returning.

The versioned policy is in `prompts/v1.md`. The planner is deterministic and
does not call an LLM. If plan construction or output validation fails, it
records the input and error in `badcase_memory` before raising
`SkillExecutionError`.

## Input example

```json
{
  "tenant_id": 12,
  "total_budget": "1000.00",
  "currency": "USD",
  "audience": [
    {"segment_id": "us-en", "market": "US", "language": "English", "estimated_size": 50000}
  ],
  "thresholds": {
    "max_cpi": "4.50", "min_cvr": "0.025", "min_roi": "1.20", "min_sample_size": 1000
  },
  "creatives": [
    {"creative_id": "cr-101", "market": "US", "language": "English"},
    {"creative_id": "cr-102", "market": "US", "language": "English"}
  ],
  "start_date": "2026-12-08",
  "duration_days": 7
}
```

## Output example

```json
{
  "prompt_version": "v1",
  "status": "planned",
  "start_date": "2026-12-08",
  "end_date": "2026-12-14",
  "duration_days": 7,
  "total_budget": "1000.00",
  "currency": "USD",
  "test_matrix": [
    {
      "group_id": "group-01", "creative_id": "cr-101", "market": "US",
      "language": "English", "audience_segment_ids": ["us-en"],
      "allocation_percent": "50.00", "budget": "500.00", "currency": "USD",
      "stop_conditions": [
        {"metric": "cpi", "operator": "gt", "value": "4.50", "action": "pause_group"},
        {"metric": "cvr", "operator": "lt", "value": "0.025", "action": "pause_group"},
        {"metric": "roi", "operator": "lt", "value": "1.20", "action": "pause_group"},
        {"metric": "sample_size", "operator": "gte", "value": 1000, "action": "evaluate_group"},
        {"metric": "duration_days", "operator": "elapsed", "value": 7, "action": "evaluate_group"}
      ]
    }
  ],
  "schedule": [
    {"group_id": "group-01", "day_number": 1, "date": "2026-12-08", "budget": "71.43", "currency": "USD"}
  ]
}
```

The `schedule` contains one row per group per day; the abbreviated example
shows only the first row.
