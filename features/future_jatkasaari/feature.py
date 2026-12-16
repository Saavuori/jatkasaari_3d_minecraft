"""Future Jätkäsaari (scripts/future_jatkasaari.py): planned blocks, parks, canal, streets."""
import future_jatkasaari


def build(ctx):
    r = future_jatkasaari.build_future_jatkasaari(ctx)
    ctx["tree_skip"] |= ctx["future_mask"]
    ctx["footprint"] |= ctx["future_label"] > 0
    return r
