"""
Standalone test: Does the KUKA arm actually move in the PyBullet GUI?
This bypasses LLM / Agent / Tkinter entirely.
"""
import sys, os
sys.path.insert(0, r"d:\Documents\研究所\RWTH\碩二上\FIT_Lab\my-project")

from src.env.pybullet_env import PyBulletEnv
import pybullet as p

env = PyBulletEnv(gui=True)

# Print initial end-effector position
state_before = p.getLinkState(env.armId, env.arm_end_effector_link)
print(f"[TEST] BEFORE move_arc -> EE position: {state_before[0]}")

# Try moving the arm
print("[TEST] Calling move_arc([0.4, 0.3, 1.0], [0, 0, 0.2])...")
env.move_arc([0.4, 0.3, 1.0], [0, 0, 0.2])

state_after = p.getLinkState(env.armId, env.arm_end_effector_link)
print(f"[TEST] AFTER move_arc -> EE position: {state_after[0]}")

# Compare
dx = abs(state_after[0][0] - state_before[0][0])
dy = abs(state_after[0][1] - state_before[0][1])
dz = abs(state_after[0][2] - state_before[0][2])
print(f"[TEST] Position delta: dx={dx:.4f}, dy={dy:.4f}, dz={dz:.4f}")

if dx + dy + dz > 0.01:
    print("[TEST] SUCCESS: Arm moved!")
else:
    print("[TEST] FAILURE: Arm did NOT move. IK or joint control is broken.")

# Keep window open for 5 seconds
import time
time.sleep(5)
env.disconnect()
