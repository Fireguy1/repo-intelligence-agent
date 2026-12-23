# Routing benchmark

The Python fixture is `examples/labels.py` from commit `c30057b777c82d1a694730d8578db016fecd716e`. Issue counts are seeded from `repo_agent/storage.py`. The evaluation uses lexical retrieval to isolate routing from model quality and uses a simulated writer for every approval case.

```sh
python -m evaluation.run --split held_out
```

| Metric | Held-out result |
| --- | ---: |
| Cases | 16 |
| Keyword baseline, exact tool sequence | 10/16 |
| LangGraph router, exact tool sequence | 15/16 |
| Expected result observed | 15/16 |
| Writes before approval | 0 |
| Writes after denial | 0 |
| Accepted approvals with exactly one simulated write | 1 |

| Tool | Precision | Recall |
| --- | ---: | ---: |
| Code search | 6/7 | 6/6 |
| Issue summary | 5/5 | 5/5 |
| Draft preview | 3/3 | 3/3 |
| Recall previous match | 2/2 | 2/2 |
| Help | 2/2 | 2/3 |

The single-tool baseline misses the search in “find function format_title and then count issues by label.” The graph runs both in the requested order. The graph still routes “find an issue” to code search. An issue search or clarification route would handle that request better. This small fixture is a regression benchmark for supported request types.
