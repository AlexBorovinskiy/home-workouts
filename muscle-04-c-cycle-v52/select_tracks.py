"""Frozen ranks after the 927-time screen. Same choices applied to down and up independently."""
from base52 import GM, GL
from candidates import freeze

CHOICES = [
    (GM, "transfer1", "drift", "local", "direct", 0),
    (GM, "transfer2", "drift", "local", "direct", 1),
    (GM, "peak", "triplets", "step", "all", 0),
    (GM, "key_control", "triplets", "step", "all", 1),
    (GM, "visible_control", "drift", "local", "trainer", 0),
    (GL, "peak", "triplets", "step", "all", 0),
    (GL, "outer", "triplets", "step", "all", 1),
    (GL, "deep", "triplets", "step", "all", 2),
    (GL, "visible", "triplets", "step", "all", 3),
    (GL, "corner1", "drift", "local", "direct", 0),
    (GL, "corner2", "drift", "local", "direct", 2),
    (GL, "request", "transfer", "request", "all", 0),
]


if __name__ == "__main__":
    freeze(CHOICES, 10)
