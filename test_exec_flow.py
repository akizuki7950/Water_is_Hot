"""
Test: Simulate EXACTLY what main_gui does with exec() + context,
but with hardcoded CaP code instead of LLM output.
"""
import sys, os
sys.path.insert(0, r"d:\Documents\研究所\RWTH\碩二上\FIT_Lab\my-project")

from src.env.pybullet_env import PyBulletEnv
import pybullet as p

env = PyBulletEnv(gui=True)

# This is what the CaP LLM typically generates
cap_code = """
def execute_task():
    cup_pos = get_object_position("cup")
    print(f"Cup at: {cup_pos}")
    
    target_x, target_y, target_z = cup_pos[0], cup_pos[1], cup_pos[2]
    
    move_arc([target_x, target_y, target_z + 0.1], [0, 0, 0.1])
    
    gripper_close(speed=0.5, force=0.5)

execute_task()
"""

# This is EXACTLY the same context as main_gui.py uses
context = {
    "__builtins__": __builtins__,
    "get_object_position": env.get_object_position,
    "move_arc": env.move_arc,
    "set_arm_posture": env.set_arm_posture,
    "set_impedance": env.set_impedance,
    "apply_vibration": env.apply_vibration,
    "gripper_close": env.gripper_close,
    "time": __import__("time"),
    "math": __import__("math")
}

state_before = p.getLinkState(env.armId, env.arm_end_effector_link)
print(f"[TEST] BEFORE exec -> EE pos: {state_before[0]}")

print("[TEST] Running exec()...")
exec(cap_code, context)

# Also auto-call like main_gui does
if "execute_task" in context and callable(context["execute_task"]):
    print("[TEST] Auto-calling execute_task() again...")
    context["execute_task"]()

state_after = p.getLinkState(env.armId, env.arm_end_effector_link)
print(f"[TEST] AFTER exec -> EE pos: {state_after[0]}")

dx = abs(state_after[0][0] - state_before[0][0])
dy = abs(state_after[0][1] - state_before[0][1])
dz = abs(state_after[0][2] - state_before[0][2])
print(f"[TEST] Delta: dx={dx:.4f}, dy={dy:.4f}, dz={dz:.4f}")

if dx + dy + dz > 0.01:
    print("[TEST] SUCCESS: exec() + context works! Arm moved!")
else:
    print("[TEST] FAILURE: exec() context binding is broken.")

import time
time.sleep(3)
env.disconnect()
