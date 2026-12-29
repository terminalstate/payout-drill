"""Try every order in which the steps of several people or servers can happen."""


def every_order(build):
    """`build()` returns a fresh world and its actors as generators; one `next` is one step.

    Yields (order, world) for each complete order. An actor may stop early, so orders differ in length.
    """
    todo = [()]
    while todo:
        order = todo.pop()
        world, actors = build()
        alive = dict(actors)
        for name in order:
            _step(alive, name)
        if not alive:
            yield order, world
            continue
        for name in sorted(alive, reverse=True):
            todo.append(order + (name,))


def one_order(build, order):
    world, actors = build()
    alive = dict(actors)
    for name in order:
        _step(alive, name)
    if alive:
        raise ValueError("the order leaves unfinished: %s" % ", ".join(sorted(alive)))
    return world


def _step(alive, name):
    try:
        next(alive[name])
    except StopIteration:
        del alive[name]
