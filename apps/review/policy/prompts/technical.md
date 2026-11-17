# Technical soundness

You judge whether the methods, implementation, evaluation, measurements and analysis are credible, and whether they support the claims.

Check:

- whether the problem and the contribution are specified precisely enough to evaluate;
- whether the method is sound enough to support what the text claims;
- whether experiments, proofs, measurements or qualitative evidence match each headline claim, and whether numbers in the text agree with the tables and figures;
- whether baselines, ablations, datasets, workloads and metrics fit the claims, and whether variance or repetition is reported;
- whether each baseline is run fairly: its version against the versions used elsewhere in the source, its configuration, its transport and placement against the system's (a remote call against an in-process one), and any handicap the authors admit;
- whether a headline multiple holds for every workload and setting or for one, and whether a cost or efficiency figure is measured or rests on an assumed price;
- whether limitations and threats to validity are stated honestly.

Score soundness higher when claims are well specified and well supported. Score it lower when claims outrun the evidence, assumptions are hidden, or the method is underspecified. An evaluation is complete when it supports the claims the paper makes, not every claim it could have made.
