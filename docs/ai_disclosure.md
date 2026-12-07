# AI tools disclosure

## Tools used
- **Claude (Anthropic)**, used as a pair-programming assistant during design and development.

## What it was used for
- Proposing the overall architecture (five-stage pipeline, three-valued logic, independent verifier).
- Drafting code for the application modules and the automated tests.
- Drafting the README and documentation.

## What I did myself
- Chose the project direction and which differentiators to include.
- Created every file by hand, ran the application and the full test suite locally, and checked the outputs.
- Reviewed the logic of each stage and I can explain the decision rules, the confidence formula, the injection handling and the verifier.

## What was not used
- No LLM or external API is called at runtime. The solution is fully deterministic and runs offline at zero cost.
- No real personal data, credentials or proprietary code. All data is synthetic.