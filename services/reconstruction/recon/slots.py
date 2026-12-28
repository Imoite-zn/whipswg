"""The guided photo positions. The app uses the same names (capture_slot.dart)."""

# slot -> (azimuth, elevation) in degrees. 0 is in front of the car, and 90 is
# on the car's own left-hand side (+X; the car's nose points to +Z).
SLOTS = {
    "front": (0, 12), "front_left": (45, 12), "left": (90, 12), "rear_left": (135, 12),
    "rear": (180, 12), "rear_right": (225, 12), "right": (270, 12), "front_right": (315, 12),
    "high_front": (0, 40), "high_left": (90, 40), "high_rear": (180, 40), "high_right": (270, 40),
}
