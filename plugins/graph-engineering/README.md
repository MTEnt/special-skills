# Graph Engineering

Selects, designs, compiles, audits, diagnoses, optimizes, and evolves executable prompt, workflow, and agent graphs as explicit, versioned artifacts with typed state, bounded runtime semantics, security controls, and evaluation.

**Scope.** This is graph engineering in the execution-graph sense: nodes that do work, edges that constrain transitions, state that coordinates the run, and authority boundaries around each step. The `select` mode starts by asking whether a graph is justified at all and returns `no_graph` when deterministic code, one model call, or a bounded loop is enough. Knowledge graphs, GraphRAG, graph databases, and graph-ML prompting are out of scope by design; the skill says so and does not force those requests into this workflow.

Compile targets are framework-neutral: a GraphSpec maps to LangGraph, AutoGen GraphFlow, Google ADK, Microsoft Agent Framework, the OpenAI Agents SDK, the Claude Code `Workflow` tool, Google Antigravity `run_workflow`, MCP Tasks and Elicitation boundaries, or a code-first harness. See `references/framework-mappings.md` for the verified mappings and their verification date.

## Package contents

| Path | Purpose |
| --- | --- |
| `skills/graph-engineering/SKILL.md` | Boundary, mode and profile selection, shared invariants, reference routing. |
| `skills/graph-engineering/references/` | Philosophy, playbook, topologies, runtime and recovery, coordination, optimization and evolution, security, evaluation, framework mappings (including the Claude Code `Workflow` tool), high-assurance profile. |
| `skills/graph-engineering/schemas/` | Seven public JSON Schemas: GraphSpec, GraphDecision, GraphAudit, RunDiagnosis, OptimizationPlan, EvolutionProposal, ImplementationMapping. |
| `skills/graph-engineering/scripts/graph_tool.py` | Deterministic validator and renderer. It never executes workflows, models, or network calls. |
| `skills/graph-engineering/templates/`, `tests/`, `evals/` | Templates, fixtures, golden files, unit tests, and the fresh-session behavior suite with its recorded results. |

## Install

Claude Code: `/plugin marketplace add MTEnt/special-skills` then `/plugin install graph-engineering@special-skills`.

Codex: `codex plugin marketplace add MTEnt/special-skills` then `codex plugin add graph-engineering@special-skills`.

## Verify

```text
cd skills/graph-engineering
python -m unittest discover -s tests -v
python scripts/graph_tool.py validate templates/graph-spec.json
python evals/run_behavior_suite.py --output evals/behavior-results.json   # needs codex
```
