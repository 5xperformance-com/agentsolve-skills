# agentsolve-skills

Verified optimization for AI agents: one schema, many solvers, a locked quote, pay per job.

AgentSolve lets an AI agent buy a solution from specialist optimization software through a single API. The agent turns the buyer’s data and rules into a model, sees which algorithms can run it and gets a price before spending. AgentSolve runs the job and independently checks the answer.

For example, a meal-kit seller must order before knowing how many customers will buy. The agent supplies the possible demand levels, their probabilities and the cost of buying, selling or clearing a kit. The [inventory example](plugins/agentsolve/skills/agentsolve/examples/run_newsvendor.py) returns an order of **35 kits**, with expected profit of **165** across those scenarios. The same interface can return a vehicle-by-vehicle route, a start time for each operation in a factory, or decision values for a mathematical model.

Use the [catalog](https://agentsolve.io/docs/problem-classes) to match a decision to one of 14 supported classes, or [run an example offline](plugins/agentsolve/skills/agentsolve/examples/). On a live job, the receipt identifies the algorithm, reports the checks and states whether the evidence establishes an optimum.

## What's inside

```
plugins/agentsolve/skills/agentsolve/
├── SKILL.md          # entrypoint: happy path, launch classes, guardrails
├── references/       # 39 one-hop references: class selection, per-class guides,
│                     # methods, formulation patterns, REST/MCP/payments/receipts
├── examples/         # 14 runnable quote → job → poll examples, one per launch
│                     # class, each with a deterministic --dry-run
├── tools/            # three standard-library tools: translate a native instance
│                     # file, submit a canonical document, or do both in one call
└── manifest.json     # bundle inventory and publication metadata
```

The package is generated from AgentSolve's governed adoption corpus and versioned with the
canonical problem language it teaches (current adoption version: 0.26.6).

## Install

### Codex

[Assign tasks to eligible workers with capacity limits — offline example](plugins/agentsolve/skills/agentsolve/examples/run_assignment.py).
From your project directory, install the skill and run its offline example:

```bash
npx skills add 5xperformance-com/agentsolve-skills --skill agentsolve --agent codex
python3 .agents/skills/agentsolve/examples/run_assignment.py --dry-run
```

The fixture assigns audit to Alice and onboarding to Bob for a total cost of 5,950 in the
input's weight units. For a live job, [check the assignment price menu](https://api.agentsolve.io/v1/problems/5.1.assignment/menu)
before requesting a quote.

### Claude Code (plugin marketplace)

```
/plugin marketplace add 5xperformance-com/agentsolve-skills
/plugin install agentsolve@agentsolve-skills
```

### Any harness that reads SKILL.md folders

```bash
git clone https://github.com/5xperformance-com/agentsolve-skills
cp -r agentsolve-skills/plugins/agentsolve/skills/agentsolve ~/.claude/skills/agentsolve
# or into your project's .claude/skills/
```

## Try it without credentials

Every example has a deterministic dry-run mode:

```bash
python plugins/agentsolve/skills/agentsolve/examples/run_tsp.py --dry-run
```

The live API is at `https://api.agentsolve.io`. A new agent pays by x402; see `SKILL.md`,
"Before the first job".

## Links

- Website & docs: https://agentsolve.io/docs
- Machine-readable guide: https://agentsolve.io/llms-full.txt
- Frozen contract artifacts: https://agentsolve.io/openapi.json · https://agentsolve.io/mcp-tools.json
