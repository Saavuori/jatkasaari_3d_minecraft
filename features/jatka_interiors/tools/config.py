"""Plan pages of the buildings traced by trace_plans.py (dev tool). Clips and erase boxes in PDF points."""
S300 = 72 / 25.4 * 1000 / 300   # pt per m at 1:300


def _pages(pages, clip, erase=None, **kw):
    return [dict(page=p, storeys=s, clip=clip, erase=erase or [], **kw) for p, s in pages]


BUILDINGS = {
    "melkinlaituri4": dict(
        rid=880630, name="Heka Melkinlaituri 4", address="Melkinlaituri 4 / Atlantinkatu 23", storeys=8,
        pdf="melkinlaituri4/esite.pdf", pt_per_m=S300, sil_fills=True, open_px=0,
        pages=_pages([(16, [2, 3, 4]), (14, [0]), (15, [1]), (17, [5]), (18, [6]), (19, [7])],
                     (30, 250, 530, 700), [(30, 520, 92, 700)])),
    "atlantinkatu10": dict(
        rid=794877, name="Asunto Oy Helsingin Atlantinkaari (SATO Hitas)", address="Atlantinkatu 10", storeys=8,
        pdf="atlantinkatu10/esite.pdf", sil_fills=True, open_px=1, cores_pt=[(263, 257)],
        pages=_pages([(6, [2, 3, 4, 5, 6]), (4, [0]), (5, [1]), (7, [7])], (110, 180, 500, 565),
                     [(420, 560, 500, 640)])),
    "atlantinkatu8": dict(
        rid=879466, name="Asuntosäätiö Atlantinkatu 8 (asumisoikeus)", address="Atlantinkatu 8", storeys=8,
        pdf="atlantinkatu8/esite.pdf", sil_fills=True, open_px=1,
        pages=_pages([(15, [2]), (13, [0]), (14, [1]), (16, [3]), (17, [4]), (18, [5]), (19, [6]), (20, [7])],
                     (165, 100, 745, 530))),
    "azorit": dict(
        rid=875083, name="Asunto Oy Jätkäsaaren Azorit", address="Azorienkuja 1", storeys=7,
        pdf="azorit/esite.pdf", sil_fills=True, open_px=1, ppt=6.0,
        pages=_pages([(10, [1])], (45, 70, 400, 430)) + _pages([(10, [2]), (9, [0]), (11, [4]), (12, [6])],
                                                              (405, 70, 805, 430)) +
        _pages([(11, [3]), (12, [5])], (45, 70, 400, 430))),
    "l39_a": dict(
        rid=877117, name="HASO Atlantinkaari, A-talo", address="Länsisatamankatu 39 A", storeys=15,
        pdf="lansisatamankatu39/esite.pdf", sil_fills=True, open_px=1,
        pages=_pages([(23, [3])] + [(20 + k, [k]) for k in range(15) if k != 3], (40, 70, 535, 730),
                     [(55, 95, 170, 145)])),
    "l39_b": dict(
        rid=877118, name="HASO Atlantinkaari, B-talo", address="Länsisatamankatu 39 B", storeys=8,
        pdf="lansisatamankatu39/esite.pdf", sil_fills=True, open_px=1,
        pages=_pages([(38, [2])] + [(36 + k, [k]) for k in range(8) if k != 2], (140, 85, 420, 730))),
    "l39_c": dict(
        rid=877116, name="HASO Atlantinkaari, C-talo", address="Länsisatamankatu 39 C", storeys=6,
        pdf="lansisatamankatu39/esite.pdf", sil_fills=True, open_px=1,
        pages=_pages([(47, [2])] + [(45 + k, [k]) for k in range(6) if k != 2], (80, 200, 400, 705))),
}
