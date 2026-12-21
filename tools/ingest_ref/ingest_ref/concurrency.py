"""Concurrency check (plan section 5, tests: "random pairs and triples of calls on one ride
run at the same time. The outcome must equal some serial order of the same calls in the
model"). The harness runs `calls` at once after `prefix`, then hands over what it saw."""

from __future__ import annotations

import itertools

from .model import Model


def serial_orders(cfg, now, prefix, calls, gate=False):
    """Every serial order of `calls` after `prefix`: [(order, responses by call index,
    final snapshot)]."""
    out = []
    for order in itertools.permutations(range(len(calls))):
        m = Model(cfg, now, gate=gate)
        for e in prefix:
            m.apply(e)
        responses = [None] * len(calls)
        for i in order:
            responses[i] = m.apply(calls[i])
        out.append((list(order), responses, m.snapshot("http" if gate else "rpc")))
    return out


def matching_order(cfg, now, prefix, calls, observed_responses, observed_snapshot,
                   compare=None, gate=False):
    """The first serial order whose responses and final state equal the observed ones, or
    None. `compare(model_snapshot, observed_snapshot)` may narrow the state compared."""
    compare = compare or (lambda a, b: a == b)
    for order, responses, snap in serial_orders(cfg, now, prefix, calls, gate):
        if responses == observed_responses and compare(snap, observed_snapshot):
            return order
    return None
