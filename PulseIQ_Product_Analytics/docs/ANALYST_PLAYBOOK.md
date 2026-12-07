# Analyst playbook — how to turn PulseIQ output into a product decision

## 1. Start with the question

Avoid starting with a chart. Example: “Where does a new user fail to reach their first useful AI answer?” This defines the population, event sequence and success metric.

## 2. Check the data before interpreting it

Review the quality tab first. Confirm unique event IDs, complete required fields, valid taxonomy, non-negative durations, feedback range, valid user references and timestamp consistency. A chart built on broken event instrumentation can be precise and still be wrong.

## 3. Diagnose the journey

Use the sequential funnel to find the largest observed drop-off. Then segment the affected stage by plan, acquisition channel, persona and device. The drop-off is a lead for investigation; it does not establish the cause.

## 4. Pair behavioural telemetry with qualitative evidence

Use session observations, support tickets, user interviews or feedback to explain why a user struggled. In the benchmarking studio, record the task, product version, evidence, date, reviewer and source. Keep the scoring rubric consistent across products.

## 5. Evaluate an experiment carefully

Before reading the p-value, verify:

- users were randomly assigned and assignment was stable;
- exposure was logged, not just assignment;
- the primary metric and guardrails were chosen before analysis;
- users had a complete observation window;
- sample size and experiment duration were adequate;
- the result is not driven by a broken segment or instrumentation issue.

The app's two-proportion test is a demonstration baseline, not a substitute for an experiment design review.

## 6. Tell a stakeholder story

Use this structure:

1. **Context:** who, what product area and which time window?
2. **Observation:** what changed or where is the friction?
3. **Evidence:** which metric, segment and data-quality checks support it?
4. **Interpretation:** what are plausible explanations and what is still unknown?
5. **Recommendation:** what should Product/Design/Engineering test or change?
6. **Success measure:** which KPI and guardrails will determine whether it worked?

## Example recommendation format

**Observation:** Users who complete onboarding are not consistently reaching their first AI query.

**Hypothesis:** The next step is not sufficiently obvious or users do not know what to ask.

**Recommendation:** Test contextual sample prompts immediately after upload, while keeping the existing flow as the control.

**Primary metric:** 7-day first-query activation.

**Guardrails:** answer success rate, median response latency, error rate and user feedback.

**Validation:** run a pre-registered experiment with stable random assignment and a complete observation window.
