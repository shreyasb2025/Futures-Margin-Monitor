# Domain ontology

The shared vocabulary of the Margin Monitor, written in OWL/Turtle with SKOS definitions.
Instrument values in it are synthetic demo values.

| File | Contents |
| --- | --- |
| `margin-monitor.ttl` | Concepts (`mm:Account`, `mm:FuturesContract`, `mm:Trade`, `mm:Position`), risk measures with formulas (`mm:UnrealizedPnL`, `mm:AccountEquity`, `mm:MarginUtilization`, ...), and users, roles and permissions |
| `mapping.json` | For each term: the table/column, Python code, API schema fields, endpoints and screen labels that implement it |

Namespace: `https://example.org/margin-monitor/ontology#` (prefix `mm:`).

`tests/test_ontology.py` keeps both files in step with the code. When you add or change a concept,
update the `.ttl`, add its entry to `mapping.json`, and run `pytest`.
