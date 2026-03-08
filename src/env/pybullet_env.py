import pybullet as p
import pybullet_data
import time
import math
import numpy as np
import threading

class PyBulletEnv:
    def __init__(self, gui=True):
        self.gui = gui
        self.tk_root = None  # Will be set by GUI to keep tkinter responsive during simulation
        self.physicsClient = p.connect(p.GUI if gui else p.DIRECT)
        
        # PyBullet C++ core fails when the path contains non-ASCII characters (e.g. Chinese username)
        data_path = pybullet_data.getDataPath()
        import os
        if not data_path.isascii():
            import shutil
            safe_path = "C:\\temp\\pb_data_safe" if os.name == 'nt' else "/tmp/pb_data_safe"
            if not os.path.exists(os.path.join(safe_path, "plane100.obj")):
                print("Copying pybullet_data to safe ASCII path to bypass C++ loader bug...")
                try:
                    shutil.copytree(data_path, safe_path, dirs_exist_ok=True)
                except Exception as e:
                    print(f"Safe copy warning: {e}")
            data_path = safe_path
            
        p.setAdditionalSearchPath(data_path)
        p.setGravity(0, 0, -9.81)
        self.planeId = p.loadURDF("plane.urdf")
        
        # Load Table and Object (Cup / Block)
        self.tableId = p.loadURDF("table/table.urdf", [0.5, 0, 0], useFixedBase=True)
        # Using a small cube or block to represent the "water cup" for now
        self.cupId = p.loadURDF("cube_small.urdf", [0.5, 0, 0.65], globalScaling=1.5)
        
        # Workspace safety limits (prevent IK divergence from unreachable targets)
        self.workspace_z_min = 0.66  # Table surface + safety margin (~2cm above table top)
        
        # Object Registry for Perception API
        self.objects = {
            "cup": self.cupId,
            "水杯": self.cupId,
            "table": self.tableId,
            "桌子": self.tableId
        }
        
        # Load Robot Arm (KUKA LBR iiwa - Humanoid Collaborative Arm)
        # We put the arm on top of the table height (z=0.625 roughly)
        self.armId = p.loadURDF("kuka_iiwa/model.urdf", [0, 0, 0.625], useFixedBase=True)
        self.arm_end_effector_link = 6 # For KUKA iiwa, link 6 is the end effector before the gripper mount
        
        # Load Dexterous Hand (Allegro Hand Left)
        import os
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        
        # The user downloaded the urdf_files package to assets/urdf_files.
        source_hand_dir = os.path.join(project_root, "assets", "urdf_files", "drake", "allegro_hand_description")
        original_hand_urdf_path = os.path.join(source_hand_dir, "urdf", "allegro_hand_description_left.urdf")
        
        # Handle PyBullet C++ non-ASCII path bug AND the missing "manipulation/models" folder structure
        # The URDF internally references: "package://drake/manipulation/models/allegro_hand_description/meshes/..."
        if not original_hand_urdf_path.isascii() or True: # We always reconstruct it to fix the missing drake structure
            import shutil
            safe_asset_dir = os.path.join(safe_path, "drake", "manipulation", "models", "allegro_hand_description")
            os.makedirs(safe_asset_dir, exist_ok=True)
            hand_urdf_path = os.path.join(safe_asset_dir, "urdf", "allegro_hand_description_left.urdf")
            if not os.path.exists(hand_urdf_path) or not os.path.exists(os.path.join(safe_asset_dir, "meshes")):
                print("Copying Allegro Hand assets to safe ASCII path and reconstructing missing Drake directories...")
                try:
                    shutil.copytree(source_hand_dir, safe_asset_dir, dirs_exist_ok=True)
                except Exception as e:
                    print(f"Safe copy for hand asset failed: {e}")
        else:
            hand_urdf_path = original_hand_urdf_path
            
        try:
            self.handId = p.loadURDF(hand_urdf_path, [0, 0, 1.0], useFixedBase=False, globalScaling=1.5)
            print("Allegro Hand URDF loaded successfully with scale 1.5")
        except Exception as e:
            print(f"Failed to load Allegro Hand URDF: {e}. Falling back to proxy box...")
            visualShapeId = p.createVisualShape(shapeType=p.GEOM_BOX, halfExtents=[0.05, 0.05, 0.05], rgbaColor=[1, 0, 0, 1])
            collisionShapeId = p.createCollisionShape(shapeType=p.GEOM_BOX, halfExtents=[0.05, 0.05, 0.05])
            self.handId = p.createMultiBody(baseMass=1, baseCollisionShapeIndex=collisionShapeId, baseVisualShapeIndex=visualShapeId, basePosition=[0,0,1])
        except Exception as e:
            print(f"Failed to load hand URDF, using fallback. {e}")
            
        self._weld_hand_to_arm()
        
        # Stabilize all joints so they don't flop around due to gravity instantly
        self._stabilize_joints()

    def _stabilize_joints(self):
        """Holds initial position for all joints to prevent ragdolling."""
        # === ARM: Initial posture setup (No strict IK restPoses to prevent snapping) ===
        self.arm_num_joints = p.getNumJoints(self.armId)
        self.arm_joint_lower = []
        self.arm_joint_upper = []
        self.arm_joint_ranges = []
        
        # Initial posture: Natural reaching-forward form
        # We explicitly set these so the IK solver starts from a sensible continuous seed
        self.arm_initial_poses = [0.0, 0.5, 0.0, -1.5, 0.0, 1.0, 0.0]
        
        for i in range(self.arm_num_joints):
            ji = p.getJointInfo(self.armId, i)
            if ji[2] != p.JOINT_FIXED:
                self.arm_joint_lower.append(ji[8])
                self.arm_joint_upper.append(ji[9])
                self.arm_joint_ranges.append(ji[9] - ji[8])
                
                # Force the physics state to start here safely
                p.resetJointState(self.armId, i, self.arm_initial_poses[i])
                p.setJointMotorControl2(self.armId, i, p.POSITION_CONTROL,
                                        targetPosition=self.arm_initial_poses[i], force=500)
        
        # === HAND: Identify revolute joints from URDF ===
        # Allegro Hand: joints 0,5,10,15,20=FIXED; revolute=[1-4, 6-9, 11-14, 16-19]
        self.hand_revolute_joints = []
        for i in range(p.getNumJoints(self.handId)):
            ji = p.getJointInfo(self.handId, i)
            if ji[2] == p.JOINT_REVOLUTE:
                self.hand_revolute_joints.append(i)
        
        # Natural open posture
        for joint_idx in self.hand_revolute_joints:
            p.setJointMotorControl2(self.handId, joint_idx, p.POSITION_CONTROL,
                                    targetPosition=0.1, force=30)

    def _weld_hand_to_arm(self):
        """
        Creates a fixed constraint (weld) between the arm's end-effector and the hand's base.
        """
        print("Welding hand base to arm end-effector...")
        # Get the current pose of the arm end effector
        state = p.getLinkState(self.armId, self.arm_end_effector_link)
        ee_pos, ee_orn = state[0], state[1]
        
        # Move the hand to exactly match the EE pose before welding
        p.resetBasePositionAndOrientation(self.handId, ee_pos, ee_orn)
        
        # Create constraint
        self.hand_cid = p.createConstraint(
            self.armId, self.arm_end_effector_link,
            self.handId, -1,
            p.JOINT_FIXED,
            [0, 0, 0],
            [0, 0, 0],   # Arm local frame
            [0, 0, 0]    # Hand local frame
        )
        print("Weld constraint created.")
        
    def step_simulation(self, steps=1, delay=1./240.):
        """Steps physics engine forward, keeping tkinter GUI alive if available."""
        for _ in range(steps):
            p.stepSimulation()
            if self.gui and self.tk_root:
                # Use tkinter's update() instead of time.sleep() so the GUI window
                # and PyBullet 3D viewport both stay responsive during motion execution.
                self.tk_root.update()
                time.sleep(delay)
            elif self.gui:
                time.sleep(delay)

    # ==========================================
    # CaP PERCEPTION & VIRTUAL APIs
    # ==========================================

    def get_object_position(self, object_name):
        """Returns the [x, y, z] position of a named object in the scene."""
        print(f"[CaP API Executed] get_object_position for '{object_name}'")
        if object_name.lower() in self.objects:
            obj_id = self.objects[object_name.lower()]
            pos, orn = p.getBasePositionAndOrientation(obj_id)
            return list(pos)
        else:
            print(f"Warning: Object '{object_name}' not found. Returning default position.")
            return [0.5, 0.0, 0.5] # Fallback position

    def get_current_position(self):
        """Returns the current [x, y, z] position of the robot's end-effector (wrist)."""
        state = p.getLinkState(self.armId, self.arm_end_effector_link, computeForwardKinematics=True)
        pos = list(state[0])
        print(f"[CaP API Executed] get_current_position -> {[round(v,4) for v in pos]}")
        return pos

    def _clamp_target(self, target_pos):
        """Clamp target position to workspace safety limits."""
        clamped = list(target_pos)
        if clamped[2] < self.workspace_z_min:
            print(f"[Safety] Target Z={clamped[2]:.3f} below workspace min {self.workspace_z_min:.3f}, clamping.")
            clamped[2] = self.workspace_z_min
        return clamped

    def _solve_ik(self, target_pos):
        """Solve IK using ONLY null-space limits (no restPoses, no orientation).
        By omitting restPoses, PyBullet uses the CURRENT joint states as the 
        IK seed for proximity, ensuring completely continuous motion without 
        singularity-snapping (which causes violent 'swinging' behavior).
        """
        joint_poses = p.calculateInverseKinematics(
            self.armId,
            self.arm_end_effector_link,
            target_pos,
            lowerLimits=self.arm_joint_lower,
            upperLimits=self.arm_joint_upper,
            jointRanges=self.arm_joint_ranges
        )
        return joint_poses

    def _apply_arm_ik(self, target_pos):
        """Solve IK and apply joint positions to the arm. Direct, no offset."""
        joint_poses = self._solve_ik(target_pos)
        for j in range(self.arm_num_joints):
            p.setJointMotorControl2(
                self.armId, j, p.POSITION_CONTROL,
                targetPosition=joint_poses[j], force=200
            )

    def move_arc(self, target_pos, via_point_offset, speed_profile='ease_in_out'):
        """Form an arc trajectory using null-space IK.
        This is a BLOCKING call - it completes the full motion before returning.
        """
        print(f"[CaP API Executed] move_arc to {target_pos} via offset {via_point_offset}")
        target_pos = self._clamp_target(target_pos)
        
        state = p.getLinkState(self.armId, self.arm_end_effector_link)
        start_pos = list(state[0])
        
        distance = math.sqrt(sum((t - s)**2 for t, s in zip(target_pos, start_pos)))
        steps = max(50, int(distance * 600))
        steps = min(steps, 300)
        
        for i in range(steps):
            t = (i + 1) / float(steps)
            
            if speed_profile == 'ease_in_out':
                t_smooth = t * t * (3.0 - 2.0 * t)
            else:
                t_smooth = t
            
            curr_x = start_pos[0] + (target_pos[0] - start_pos[0]) * t_smooth
            curr_y = start_pos[1] + (target_pos[1] - start_pos[1]) * t_smooth
            curr_z = start_pos[2] + (target_pos[2] - start_pos[2]) * t_smooth
            
            arc_factor = 4 * t * (1 - t)
            curr_x += via_point_offset[0] * arc_factor
            curr_y += via_point_offset[1] * arc_factor
            curr_z += via_point_offset[2] * arc_factor
            
            self._apply_arm_ik([curr_x, curr_y, curr_z])
            self.step_simulation(1)

    def goto_position(self, target_pos, target_orientation=None):
        """Move end-effector directly to a position. BLOCKING call."""
        print(f"[CaP API Executed] goto_position to {target_pos}")
        target_pos = self._clamp_target(target_pos)
        
        state = p.getLinkState(self.armId, self.arm_end_effector_link)
        start_pos = list(state[0])
        
        distance = math.sqrt(sum((t - s)**2 for t, s in zip(target_pos, start_pos)))
        steps = max(50, int(distance * 600))
        steps = min(steps, 300)
        
        for i in range(steps):
            t_smooth = ((i + 1) / float(steps))
            t_smooth = t_smooth * t_smooth * (3.0 - 2.0 * t_smooth)
            
            curr = [start_pos[k] + (target_pos[k] - start_pos[k]) * t_smooth for k in range(3)]
            self._apply_arm_ik(curr)
            self.step_simulation(1)

    def track_and_approach(self, object_name, hover_distance_z, duration_s=2.0):
        """Continuously tracks an object in real-time while moving to a hover position above it.
        This provides dynamic correction if the object slips or moves.
        """
        print(f"[CaP API Executed] track_and_approach '{object_name}' hover={hover_distance_z}m dur={duration_s}s")
        steps = int(max(duration_s, 0.1) * 240)
        steps = min(steps, 1000) # Safety cap
        
        state = p.getLinkState(self.armId, self.arm_end_effector_link)
        start_pos = list(state[0])
        
        for i in range(steps):
            # REAL-TIME perception: Get object position dynamically
            obj_pos = self.get_object_position(object_name)
            
            target_pos = [obj_pos[0], obj_pos[1], obj_pos[2] + hover_distance_z]
            target_pos = self._clamp_target(target_pos)
            
            t_smooth = ((i + 1) / float(steps))
            t_smooth = t_smooth * t_smooth * (3.0 - 2.0 * t_smooth)
            
            # Interpolate from starting position to the dynamically updating target
            curr = [start_pos[k] + (target_pos[k] - start_pos[k]) * t_smooth for k in range(3)]
            self._apply_arm_ik(curr)
            self.step_simulation(1)

    def idle_breathing(self, duration_s=1.0):
        """Plays a subtle breathing-like oscillation on the arm during a pause.
        Use this instead of time.sleep() to keep the arm looking alive.
        This is a BLOCKING call.
        Args:
            duration_s: How long to 'breathe' in seconds.
        """
        print(f"[CaP API Executed] idle_breathing for {duration_s}s")
        state = p.getLinkState(self.armId, self.arm_end_effector_link)
        base_pos = list(state[0])
        
        steps = int(duration_s * 240)
        for i in range(steps):
            t = i / 240.0
            offset_z = 0.003 * math.sin(2 * math.pi * 0.3 * t)
            offset_x = 0.001 * math.sin(2 * math.pi * 0.2 * t)
            
            target = [base_pos[0] + offset_x, base_pos[1], base_pos[2] + offset_z]
            self._apply_arm_ik(target)
            self.step_simulation(1)

    def set_arm_posture(self, elbow_elevation):
        """Null-space posture control (Simulated)."""
        print(f"[CaP API Executed] set_arm_posture elevation={elbow_elevation}")
        # Real implementation involves passing nullSpace parameters to calculateInverseKinematics
        self.step_simulation(10)

    def set_impedance(self, stiffness_k, damping_d):
        """Dynamic stiffness and damping adjustment."""
        print(f"[CaP API Executed] set_impedance k={stiffness_k}, d={damping_d}")
        # Convert impedance directly to Position Control PID gains in pybullet
        for i in range(p.getNumJoints(self.armId)):
            p.setJointMotorControl2(
                bodyIndex=self.armId,
                jointIndex=i,
                controlMode=p.POSITION_CONTROL,
                positionGain=stiffness_k,
                velocityGain=damping_d
            )
        self.step_simulation(5)

    def apply_vibration(self, axis, frequency_hz, amplitude_m, duration_s):
        """Compound vibration perturbation over time."""
        print(f"[CaP API Executed] apply_vibration axis={axis}, freq={frequency_hz}Hz, amp={amplitude_m}m, dur={duration_s}s")
        steps = int(duration_s * 240)
        state = p.getLinkState(self.armId, self.arm_end_effector_link)
        base_pos = list(state[0])
        
        for i in range(steps):
            t = i / 240.0
            offset = amplitude_m * math.sin(2 * math.pi * frequency_hz * t)
            
            target = base_pos.copy()
            if axis == 'z' or axis == 'all': target[2] += offset
            if axis == 'x' or axis == 'all': target[0] += offset
            if axis == 'y' or axis == 'all': target[1] += offset
            
            self._apply_arm_ik(target)
            self.step_simulation(1)

    def gripper_close(self, speed, force):
        """Actuate the Allegro Hand's revolute joints."""
        print(f"[CaP API Executed] gripper_close (Allegro Hand) speed={speed:.2f}, force={force:.2f}")
        
        # force 0.0 = open hand (all joint targets ~ 0.1)
        # force 1.0 = tight fist (all joint targets ~ 1.5 radians)
        target_angle = 0.1 + 1.4 * force  # Range: 0.1 (open) to 1.5 (closed)
        motor_force = max(10, 100 * force)
        
        for joint_idx in self.hand_revolute_joints:
            p.setJointMotorControl2(
                bodyIndex=self.handId,
                jointIndex=joint_idx,
                controlMode=p.POSITION_CONTROL,
                targetPosition=target_angle,
                force=motor_force,
                maxVelocity=speed * 5.0
            )
        
        sim_steps = max(20, int(100 / (speed + 0.001)))
        self.step_simulation(sim_steps)

    def disconnect(self):
        p.disconnect(self.physicsClient)
