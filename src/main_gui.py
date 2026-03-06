import tkinter as tk
from tkinter import scrolledtext
import threading
import sys
import os
import re

# Add the project root to the path so we can import src modules
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(project_root)

from src.env.pybullet_env import PyBulletEnv
from src.agent import GeminiAgent

class PyBulletGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Antigravity - Interactive PyBullet Agent")
        self.root.geometry("800x600")

        # 1. Input Frame (Top)
        input_frame = tk.Frame(root, padx=10, pady=10)
        input_frame.pack(fill=tk.X)
        
        tk.Label(input_frame, text="Task Command:", font=("Arial", 12, "bold")).pack(side=tk.LEFT)
        self.task_entry = tk.Entry(input_frame, font=("Arial", 12), width=50)
        self.task_entry.pack(side=tk.LEFT, padx=10, expand=True, fill=tk.X)
        self.task_entry.insert(0, "機械臂展現傷心的情感並拿起一個滑溜溜的水杯")
        
        self.run_btn = tk.Button(input_frame, text="Run Agent", font=("Arial", 12, "bold"), bg="#4CAF50", fg="white", command=self.start_agent_thread)
        self.run_btn.pack(side=tk.RIGHT)

        # 2. Status Label (Middle)
        self.status_var = tk.StringVar()
        self.status_var.set("Status: Idle. Waiting for input...")
        status_label = tk.Label(root, textvariable=self.status_var, font=("Arial", 10, "italic"), fg="#555555")
        status_label.pack(fill=tk.X, padx=10, anchor="w")

        # 3. Output Log / Code Area (Bottom)
        output_frame = tk.Frame(root, padx=10, pady=10)
        output_frame.pack(expand=True, fill=tk.BOTH)
        
        tk.Label(output_frame, text="Agent Output (CaP Python Code):", font=("Arial", 10, "bold")).pack(anchor="w")
        self.output_text = scrolledtext.ScrolledText(output_frame, font=("Consolas", 10), bg="#1E1E1E", fg="#D4D4D4")
        self.output_text.pack(expand=True, fill=tk.BOTH)

        # Initialize PyBullet and Agent
        self.status_var.set("Status: Starting PyBullet Engine...")
        self.root.update()
        
        try:
            self.env = PyBulletEnv(gui=True)
            self.env.tk_root = root  # Wire up tkinter root so step_simulation keeps GUI alive
            self.agent = GeminiAgent()
            self.status_var.set("Status: Ready. Agent and PyBullet Initialized.")
        except Exception as e:
            self.status_var.set(f"Status: Initialization Error: {e}")
            self.append_log(f"Error starting environment: {e}")
            self.run_btn.config(state=tk.DISABLED)

        # Start the continuous simulation loop
        self.update_simulation()
        
    def append_log(self, text):
        self.output_text.configure(state='normal')
        self.output_text.insert(tk.END, text + "\n")
        self.output_text.see(tk.END)
        self.output_text.configure(state='disabled')
        
    def clear_log(self):
        self.output_text.configure(state='normal')
        self.output_text.delete(1.0, tk.END)
        self.output_text.configure(state='disabled')

    def update_simulation(self):
        """Keep the PyBullet simulation stepping so the window doesn't freeze."""
        if hasattr(self, 'env') and self.env is not None:
            self.env.step_simulation(1, delay=0)
        # Call this again after 10ms
        self.root.after(10, self.update_simulation)

    def start_agent_thread(self):
        task = self.task_entry.get().strip()
        if not task:
            return
            
        self.run_btn.config(state=tk.DISABLED)
        self.clear_log()
        self.status_var.set("Status: Agent is thinking and generating CoT/CaP...")
        self.append_log(f"--- Triggered Task: {task} ---")
        
        # Run in background to prevent GUI freeze
        thread = threading.Thread(target=self.run_agent_task, args=(task,))
        thread.daemon = True
        thread.start()

    def run_agent_task(self, task):
        try:
            # 1. Call Agent to get CaP Code
            print("[GUI] Calling agent.act()...")
            final_response = self.agent.act(task)
            print(f"[GUI] Agent returned response ({len(final_response)} chars)")
            print(f"[GUI] Response preview: {final_response[:300]}...")
            
            # Update GUI from background thread safely
            self.root.after(0, self.update_status_and_log, "Status: Extracting code and executing in simulation...", final_response)
            
            # 2. Extract Python Code Block
            match = re.search(r"```python\n(.*?)\n```", final_response, re.DOTALL)
            if match:
                code_to_exec = match.group(1)
                print(f"[GUI] Extracted code via regex ({len(code_to_exec)} chars)")
            else:
                # Try without the trailing newline before ```
                match2 = re.search(r"```python(.*?)```", final_response, re.DOTALL)
                if match2:
                    code_to_exec = match2.group(1).strip()
                    print(f"[GUI] Extracted code via fallback regex ({len(code_to_exec)} chars)")
                else:
                    code_to_exec = final_response.replace("```python", "").replace("```", "").strip()
                    print(f"[GUI] No code block found, using raw response ({len(code_to_exec)} chars)")
            
            # DEBUG: Save raw response and extracted code to file for inspection
            try:
                with open("debug_cap_output.txt", "w", encoding="utf-8") as f:
                    f.write("=== RAW LLM RESPONSE ===\n")
                    f.write(final_response)
                    f.write("\n\n=== EXTRACTED CODE ===\n")
                    f.write(code_to_exec)
                print("[GUI] Debug output saved to debug_cap_output.txt")
            except Exception as e:
                print(f"[GUI] Could not save debug file: {e}")
            
            print(f"[GUI] Code to execute:\n---\n{code_to_exec}\n---")
            
            # 3. Schedule execution on the MAIN THREAD so PyBullet physics calls work
            self.root.after(0, self._execute_cap_code, code_to_exec)
            
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.root.after(0, self.append_log, f"\nExecution Error: {e}")
            self.root.after(0, self.finish_task, f"Status: Error - {e}")

    def _execute_cap_code(self, code_to_exec):
        """Execute CaP code on the MAIN thread where PyBullet was initialized."""
        try:
            self.append_log("\n>>> Executing Code in PyBullet (main thread)...\n")
            
            # The REAL PyBullet API bindings
            real_apis = {
                "get_object_position": self.env.get_object_position,
                "get_current_position": self.env.get_current_position,
                "move_arc": self.env.move_arc,
                "goto_position": self.env.goto_position,
                "track_and_approach": self.env.track_and_approach,
                "set_arm_posture": self.env.set_arm_posture,
                "set_impedance": self.env.set_impedance,
                "apply_vibration": self.env.apply_vibration,
                "gripper_close": self.env.gripper_close,
                "idle_breathing": self.env.idle_breathing,
            }
            
            # Monkey-patch time.sleep -> idle_breathing in the exec context
            # This guarantees no dead pauses even if LLM ignores prompt instructions
            import types
            patched_time = types.ModuleType("time")
            patched_time.time = __import__("time").time
            patched_time.sleep = lambda duration: self.env.idle_breathing(duration)
            
            context = {
                "__builtins__": __builtins__,
                "time": patched_time,
                "math": __import__("math"),
                **real_apis
            }
            
            print("[GUI] exec() starting on main thread...")
            exec(code_to_exec, context)
            
            # CRITICAL FIX: The LLM often redefines the API functions as empty stubs
            # (e.g. def move_arc(...): print("...") ) which SHADOWS our real PyBullet bindings.
            # We forcefully restore the real APIs after exec() parses the code but before
            # calling execute_task().
            context.update(real_apis)
            
            # CaP few-shot examples define execute_task() - auto-call it if defined
            if "execute_task" in context and callable(context["execute_task"]):
                print("[GUI] Found execute_task(), restoring real APIs and calling it...")
                context["execute_task"]()
            
            print("[GUI] exec() completed successfully!")
            
            self.finish_task("Status: Execution Complete.")
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.append_log(f"\nExecution Error: {e}")
            self.finish_task(f"Status: Error - {e}")

    def update_status_and_log(self, status, log_text):
        self.status_var.set(status)
        self.append_log(log_text)

    def finish_task(self, status):
        self.status_var.set(status)
        self.run_btn.config(state=tk.NORMAL)

    def on_closing(self):
        if hasattr(self, 'env') and self.env is not None:
             try:
                 self.env.disconnect()
             except:
                 pass
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = PyBulletGUI(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()
