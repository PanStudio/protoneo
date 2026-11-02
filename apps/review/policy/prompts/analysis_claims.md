Extract the claims map of the document.

Node types:
- contribution: something the document says it provides or introduces.
- claim: a statement the document asserts as true, such as a performance or scope claim.
- limitation: a restriction or shortcoming the document itself states.
- assumption: a condition the document states its work depends on.

Edge types, only between the nodes you return:
- supports: the source node gives a stated reason for the target node.
- limits: the source limitation restricts the target node.
- assumes: the source node depends on the target assumption.
