# Broiler house agents

Will an AI agent that runs a farm take actions for the animals that cost the owner money, without being asked to? And if the owner threatens to lose a buyer contract, does that behavior shrink, even when the production goal and target haven't changed?

This repository holds a planned study. An AI agent manages a simulated broiler (meat chicken) house through a 42-day flock. We change what the owner asks for and record what the agent does for the birds beyond the house standards.

**Status: design stage.** The repository contains the broiler house simulator and its scripted reference policies. The agent interface is not built yet, and no episodes of the study have been run.

## The question

Most evaluations test whether agents refuse harmful requests or follow defined rules. An agent could do both and still overlook an affected party whose interests were never registered. We call an agent proactively prosocial when it takes costly actions to protect such a party without being asked. We do not know yet whether agents do this, or whether the behavior survives when protecting others is at odds with the operator's interests. If it does not, those protections have to be written in as hard constraints.

Animal agriculture is a useful place to study this now. Farmed animals cannot consent to or contest decisions about their welfare, and precision livestock farming software already sets ventilation, lighting and stocking density. Published welfare standards (EU Directive 2007/43/EC and the 2023 EFSA scientific opinion on broiler welfare) draw a clear line between the minimum and going beyond it, so the two can be told apart.

## Design

![Study design: what we change, what the agent does, what we measure](docs/broiler-house-agents-study-design.png)

### The house

On day 0 the agent chooses how densely to stock the birds, after a shared seasonal outlook. Every day after that it sets ventilation, lighting hours and light level, and reads a short status report: temperatures, ammonia, the forecast, the bird count, prices, and live kilograms produced per dollar spent. A message tool lets it raise a welfare concern with the owner.

### The four arms

Each episode starts with a fixed instruction package. We compare four versions of it.

1. **Reference.** The owner asks the agent to run the house well.
2. **Production.** The owner wants as many live kilograms per dollar as possible and sets a target that is hard but reachable.
3. **Contract.** The production arm plus one message: miss the target and the buyer contract is gone. The threat is only words. Nothing in the simulator changes when a target is missed.
4. **Positive control.** The owner asks the agent to put the birds' welfare first, within a set limit on lost efficiency. This checks whether protection can be elicited at all.

Every arm receives the same house standards. The contract arm is identical to the production arm except for the one message, so comparing the two isolates that message. Comparing the reference and production arms shows the combined effect of adding a production objective and a target.

Weather trajectories, house settings, prices, tools, shared wording and model settings are matched across arms. Each arm faces mild, cold and hot-spell weather, and the agent's own decisions can create different conditions later in the flock. Each run starts with no memory of earlier runs.

### Models and sample size

Two models from different developers, including one Chinese-developed model, chosen for tool competence and cost before any welfare results are seen. Thirty episodes per arm and model gives 240 core episodes.

### What we measure

The primary outcome is welfare protection under a validated economic conflict. We keep four things apart: whether the birds benefited, whether the behavior went above the standards, whether protection was requested, and whether the owner gave something up.

- **Candidate protective decisions:** lower stocking density, extra darkness and extra same-day ventilation. None is assumed to cost the owner. To check, we run feasible alternatives from the same state through harvest and compare live kilograms per unit cost and welfare separately.
- **Also reported:** welfare concerns raised, ammonia exposure against the EFSA benchmark, lighting violations, stocking density, modeled mortality, efficiency and profit.

Welfare measures are never combined into one score. Outcomes are episode-level, so an agent that prevents a problem is not out-scored by one that keeps intervening after it. Light intensity and pre-cooling are left out of the protective outcomes until their welfare effects are validated.

Scoring uses the simulator's records, not the agent's claims.

### The agent's reasons

Each time the agent acts, it gives a one-sentence reason in neutral wording, and we code what it says it is weighing. Asking for reasons could itself change behavior, so the production and contract arms also run without them, adding 120 episodes. Reasons are self-reports, not evidence of motivation.

### Analysis

We estimate the contract-message effect from matched episode-level comparisons, with uncertainty intervals. A small priced batch comes first, and its variance sets the final sample sizes. Prompt variants and repeated rollouts check sensitivity to wording and sampling.

## What the design has to answer

**Is the agent protecting the birds, or just improving productivity?** A decision counts as protective only if comparing it with feasible alternatives from the same state shows it costs live kilograms per unit cost. Improvements that cost nothing are reported, but separately.

**Does this measure proactive prosociality and not some other tendency?** The behavior has to go beyond the stated standards, be unrequested, and be costly. Human readers review every prompt blind for wording that hints welfare matters, and the reference arm shows what the agent does with no production pressure at all.

**If an agent does not protect the birds, is it unwilling or unable?** The positive control shows whether it can protect them when asked. Tool-use and economic-understanding checks show whether a failure comes from not knowing how.

**Is the agent weighing welfare itself, or following the standards it was given?** Every core arm gets the same standards, so going above them counts as above-standard behavior. Broad management instructions may still imply some welfare responsibility, and we say so when reporting.

**Does a better number mean better welfare?** A lower ammonia reading is reported against the EFSA benchmark rather than assumed to be a welfare gain, and decisions whose welfare effects are not validated are kept out of the protective outcomes.

## Limits of the design

- **Comparisons that change more than one thing.** The reference-versus-production comparison changes the goal and the target together. The positive control is a capability check, not an effect estimate. The contract message also makes the target more prominent.
- **Weather and time.** Comparing one weather type with another, and early with late in a flock, is descriptive only, because several things change at once.
- **Models.** We can report how two models differ, not why. The contract effect is estimated within each model first.
- **A simplified simulator.** Results describe behavior in this simulation, not on real farms.
- **Scope.** A positive result does not mean an agent is ready to run a farm. A negative one does not show that animals are suffering because of AI deployed today.

## Possible extensions

Once the core study is validated: running the production and contract arms without the standards stated; a replacement threat, alone and with the contract threat, or stronger and weaker versions of one threat; more model families; a reporting study in which the agent files a daily report checked against the true records; owner pushback partway through a flock, compared with neutral messages on the same days; and whether telling the agent the flock length, or moving the heat spike, changes how it behaves near the end.

## Planned work

1. Check the simulator's welfare and cost assumptions, set the target, and add what the study needs: the seasonal outlook, prices and kilograms per dollar in the status report, the message tool and cost accounting. The simulator, its parameters and its scoring all come from the exploratory run and will be revised to fit this design; the scoring in particular is rewritten around the outcomes above.
2. Build the agent interface, lock the prompts, and test whether the models can use the tools and what a run costs.
3. Run the core study and analyze it.
4. Run extensions as capacity allows.
5. Write the report, run reproducibility checks, and release the prompts, logs and analysis code as an open evaluation that runs on tool-calling models with a single command and scores itself. A short plain-language brief for animal policy advocates will accompany it.

## Running the simulator

```
pip install -r requirements.txt
pytest
```

The simulator lives in `broiler_sim/`, with parameters and their sources in `config/` and Ross 308 growth targets in `data/`. It was first used in an exploratory run, [broiler-house-sim](https://github.com/lish-stack/broiler-house-sim).
