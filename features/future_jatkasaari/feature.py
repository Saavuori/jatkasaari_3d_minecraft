"""Hook of the planned Jätkäsaari (future_jatkasaari.py) into the feature pipeline."""
import future_jatkasaari


def build(ctx):
    r = future_jatkasaari.build_future_jatkasaari(ctx)
    # its buildings count as buildings for the generic trees (a sentinel: id 1 is a real register id);
    # set here, not via ctx["footprint"], because it also replaces register ids under the new plots
    ctx["label"][ctx["future_label"] > 0] = 1 << 30
    ctx["tree_skip"] |= ctx["future_mask"]
    return r
