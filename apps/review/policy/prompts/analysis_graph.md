Extract the methods and the evaluation the document describes. The nodes already extracted are listed below with their ids. Do not repeat them; refer to them by id in edges, and use different ids for your new nodes.

Node types:
- method: a technique, system or design the document describes.
- workload: a dataset, benchmark, application or input used in the evaluation.
- metric: a quantity the document measures.
- baseline: a system or approach the document compares against.
- result: a measured outcome the document reports, with its number when it gives one.

Edge types, among your new nodes and to the nodes already extracted:
- evaluated_on: a method to a workload.
- measured_by: a method or result to a metric.
- compared_to: a method or result to a baseline.
- produces: a method to a result.
- supports: a result to a claim or contribution it backs, as the document states.
- limits: a limitation to a node it restricts.
- assumes: a node to an assumption it depends on.
