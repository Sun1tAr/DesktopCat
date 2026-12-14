"""Mouse intent thresholds in logical pixels and seconds."""
GRAB_DELAY=.25
DRAG_DISTANCE=6

def is_grab(elapsed, distance=0):
    return elapsed>=GRAB_DELAY or distance>=DRAG_DISTANCE

def release_action(grabbed, elapsed, distance=0):
    return 'land' if grabbed or is_grab(elapsed,distance) else 'pet'
