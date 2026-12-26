"""Check box images for the test tree. Tk's tree has no check boxes."""

import tkinter as tk

SIZE = 16
BORDER = "#8a919c"  # these colors work on light and dark backgrounds
FILL = "#2f73c4"
MARK = "#ffffff"


def create_images(master):
    """Return the images for no, some and all tests selected."""
    return {
        "none": _draw(master, BORDER, None, []),
        "some": _draw(master, FILL, FILL, [(x, 7) for x in range(4, 11)]),
        "all": _draw(
            master,
            FILL,
            FILL,
            [(4, 7), (5, 8), (6, 9), (7, 8), (8, 7), (9, 6), (10, 5)],
        ),
    }


def _draw(master, border, fill, mark):
    image = tk.PhotoImage(master=master, width=SIZE, height=SIZE)
    first, last = 1, SIZE - 2
    for x in range(first, last + 1):
        for y in range(first, last + 1):
            if x in (first, last) and y in (first, last):
                continue  # round corners
            if x in (first, last) or y in (first, last):
                image.put(border, (x, y))
            elif fill is not None:
                image.put(fill, (x, y))
    for x, y in mark:
        image.put(MARK, (x, y, x + 1, y + 2))
    return image
