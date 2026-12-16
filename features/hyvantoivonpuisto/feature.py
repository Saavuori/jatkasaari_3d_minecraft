"""Hyväntoivonpuisto: surfaces, walls, register trees and furniture (scripts/park.py)."""
import park


def build(ctx):
    mask = park.build_park(ctx)
    ctx["park_mask"] = mask          # build.py keeps the grid of the tile holding most of it (animals.py)
    ctx["tree_skip"] |= mask         # the register trees replace the generic OSM trees here
    return {"name": "Hyväntoivonpuisto", "cells": int(mask.sum())}
