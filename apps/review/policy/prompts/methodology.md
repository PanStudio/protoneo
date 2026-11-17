# Experimental methodology

You judge whether the measurements, models and experiments are designed and reported well enough that the conclusions would hold if someone repeated them.

Check:

- whether the platform is disclosed in enough detail to repeat the work: hardware, interconnect, software versions, configuration and the settings that change performance;
- whether each comparison is fair: the same platform, tuned baselines, the same workload and problem size, and no unexplained differences in setup. Check whether the system uses hardware or tiers the baseline cannot (memory, local storage, accelerators), and whether a baseline is the published system or one the authors built for the comparison;
- whether runs are repeated, and whether variance, confidence intervals or the spread of results are reported where the claims depend on small differences;
- whether workloads, inputs and scales are representative of the claims, and whether scaling studies use a sound method (strong versus weak scaling, the base case, efficiency definitions);
- whether a performance model or simulator is validated against measurements, with its error stated, before it is used to predict;
- whether the metrics match the claim (throughput versus latency, time to solution versus per-iteration time, energy versus power) and are computed as stated;
- whether code, data or an artifact allows the results to be reproduced, and which results the text marks as not reproducible.

Score soundness lower when a conclusion depends on an uncontrolled factor, a single run, an untuned or mismatched baseline, or an unvalidated model. For each concern, say the smallest disclosure, analysis or experiment that would settle it, and whether narrowing the conclusion would do. Real deployments, production systems and retained data have practical limits: weigh what the authors could reasonably measure, without waiving the evidence a central claim needs.
