# Mini A SysML diagrams (SVG)

**Notional system · self-directed practice.** Station coordinates are public reference data (CR-01).

Script-drawn from `src/`, `docs/` and `config/` (2026-11-30, including change note CR-02, approved: the
terrain-aware elevation mask). They are **not** a Papyrus export. Regenerate with:

```bash
python model/gen_sysml.py
```

Requirement text is read from `docs/requirements.md`. All other content is written in `gen_sysml.py`, so update
that file when the code changes.

| File | SysML diagram | Shows |
|---|---|---|
| [01_pkg_model.svg](01_pkg_model.svg) | Package | How the model is organised |
| [02_bdd_structure.svg](02_bdd_structure.svg) | Block definition | Orchestrator, its parts, and the data they depend on |
| [03_bdd_data.svg](03_bdd_data.svg) | Block definition | Data blocks, enumerations, `Time` |
| [04_ibd_context.svg](04_ibd_context.svg) | Internal block | System context |
| [05_ibd_service.svg](05_ibd_service.svg) | Internal block | Data flow inside the service |
| [06_uc_scenarios.svg](06_uc_scenarios.svg) | Use case | Stakeholders and scenarios S1–S3 |
| [07_req_traceability.svg](07_req_traceability.svg) | Requirement | SCH-001 to SCH-010 with «satisfy» and «verify» |
| [08_act_schedule_one_cycle.svg](08_act_schedule_one_cycle.svg) | Activity | One scheduling cycle (S1) |
| [09_act_drain_retry_queue.svg](09_act_drain_retry_queue.svg) | Activity | Re-placing displaced requests |
| [10_act_assign_reason_code.svg](10_act_assign_reason_code.svg) | Activity | Reason-code ladder |
| [11_act_replan_outage.svg](11_act_replan_outage.svg) | Activity | Station outage (S2) |
| [12_act_insert_anomaly.svg](12_act_insert_anomaly.svg) | Activity | Priority anomaly (S3) |
| [13_sd_run_all.svg](13_sd_run_all.svg) | Sequence | `cli all` |
| [14_stm_request.svg](14_stm_request.svg) | State machine | Life cycle of one request |
| [15_par_constraints.svg](15_par_constraints.svg) | Parametric | Constraints behind the requirements |

## Modelling choices to know about

- `Orchestrator` stands for `src/cli.py`. `RequestQueue` and `StationCatalog` are model blocks whose code is
  spread over `config.py`, `scheduler.py` and the YAML files.
- The request state machine and the use cases are views derived from the code and ConOps. No class or file
  implements them as such.
- The terrain mask (CR-02, approved 2026-11-30) is part of the configured design. `TerrainHorizon` is drawn with
  multiplicity 0..1 because `terrain_mask: false` in `config/run.yaml` switches it off; the default is on.
- The requirements are drafts that have not been approved. Only change note CR-02 is approved.
- SE-4 in the project plan asks for a Papyrus BDD and activity diagram. These SVGs can guide that work but do
  not replace it.
