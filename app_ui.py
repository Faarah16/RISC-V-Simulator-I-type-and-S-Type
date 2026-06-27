# app_ui.py
# ------------------------------------------------------------
# RISC-V CPU Simulator — Tkinter GUI Frontend
# ------------------------------------------------------------

import tkinter as tk
from tkinter import ttk, font as tk_font, messagebox
import copy

import parser as asm_parser
import execution_engine as cpu_engine


def _pick_available_font(candidate_names, fallback):
    try:
        installed = set(tk_font.families())
    except Exception:
        return fallback
    for name in candidate_names:
        if name in installed:
            return name
    return fallback


# Aesthetic: bench oscilloscope / multimeter panel.

COLOR_BG_DARK       = "#0a0e14"
COLOR_BG_PANEL      = "#11161d"
COLOR_BG_CONSOLE    = "#121825"
COLOR_ACCENT_GREEN  = "#ff8c42"   # Amber — active/highlight (var name kept)
COLOR_ACCENT_BLUE   = "#5fb3a3"   # Teal — labels/headers
COLOR_ACCENT_YELLOW = "#ffd166"   # Warm yellow — changed values
COLOR_ACCENT_ORANGE = "#ff8c42"   # Amber — instruction highlights
COLOR_TEXT_NORMAL   = "#e8e3d3"   # Warm cream — body text
COLOR_TEXT_DIM      = "#5c6470"   # Muted slate — secondary info
COLOR_BORDER        = "#3a4048"   # Gunmetal border

FONT_MONO_LARGE  = None
FONT_MONO_SMALL  = None
FONT_UI_BOLD     = None
FONT_UI_NORMAL   = None
FONT_HEADER      = None
FONT_LED_READOUT = None


# -------------------------------------------------------
# MAIN APPLICATION CLASS
# -------------------------------------------------------

class RiscVSimulatorApp:

    def __init__(self, root_window):
        self.root_window = root_window
        self.root_window.title("RISC-V CPU Simulator  |  I-Type & S-Type ISA")
        self.root_window.configure(bg=COLOR_BG_DARK)
        self.root_window.minsize(1100, 760)
        self.root_window.geometry("1280x800")

        # --- Resolve fonts at runtime (need Tk root to exist first) ---
        global FONT_MONO_LARGE, FONT_MONO_SMALL, FONT_UI_BOLD, FONT_UI_NORMAL
        global FONT_HEADER, FONT_LED_READOUT

        mono_family = _pick_available_font(
            ["Consolas", "Menlo", "DejaVu Sans Mono", "Courier New"], "Courier New"
        )
        ui_family = _pick_available_font(
            ["Bahnschrift", "Avenir Next Condensed", "Roboto Condensed",
             "Arial Narrow", "DejaVu Sans"], "Helvetica"
        )

        FONT_MONO_LARGE  = (mono_family, 11)
        FONT_MONO_SMALL  = (mono_family, 9)
        FONT_UI_BOLD     = (ui_family, 10, "bold")
        FONT_UI_NORMAL   = (ui_family, 9)
        FONT_HEADER      = (ui_family, 12, "bold")
        FONT_LED_READOUT = (mono_family, 16, "bold")

        # --- CPU State ---
        self.cpu_state = cpu_engine.RiscVCpuState()

        # --- Assembled Program ---
        self.assembled_instructions = []
        self.assembly_log_entries   = []

        
        self.cpu_state_history = []   # list of snapshot dicts
        self.MAX_HISTORY_DEPTH = 200

       
        self._build_top_toolbar()
        self._build_button_bar()
        self._build_bottom_console()
        self._build_main_panels()

        # Initial display
        self._refresh_register_display()
        self._refresh_memory_display()
        self._update_stepback_button_state()
        self._log_to_console("Welcome to the RISC-V Simulator! Type assembly on the left and click Run.")
        self._log_to_console("Supported: ADDI, SLTI, SLTIU, XORI, ORI, ANDI, SLLI, SRLI, SRAI, LB, LH, LW, LBU, LHU, SB, SH, SW")

    # -------------------------------------------------------
    # HISTORY HELPERS
    # -------------------------------------------------------

    def _push_cpu_snapshot(self):
       
        snapshot = {
            "registers"       : list(self.cpu_state.cpu_registers),   # copy the list
            "memory"          : list(self.cpu_state.data_memory),      # copy memory
            "program_counter" : self.cpu_state.program_counter,
            # Also save the console log length so we can trim it back
            # when we step back, keeping the log in sync with state.
            "log_line_count"  : float(self.console_log_text.index("end").split(".")[0])
                                 if hasattr(self, "console_log_text") else 0,
        }

        self.cpu_state_history.append(snapshot)

        # Cap history depth to avoid unlimited memory growth
        if len(self.cpu_state_history) > self.MAX_HISTORY_DEPTH:
            self.cpu_state_history.pop(0)   # Drop oldest entry

    def _pop_cpu_snapshot(self):
        if not self.cpu_state_history:
            return False

        snapshot = self.cpu_state_history.pop()

        # Restore registers — remember x0 write-back is a no-op in the
        # CPU class, so we write directly to the internal list here.
        self.cpu_state.cpu_registers   = list(snapshot["registers"])
        self.cpu_state.data_memory     = list(snapshot["memory"])
        self.cpu_state.program_counter = snapshot["program_counter"]

        # Trim the console log back to the line count it had at that moment,
        # so the log stays visually consistent with the rewound CPU state.
        saved_line = snapshot["log_line_count"]
        try:
            self.console_log_text.configure(state="normal")
            current_end = float(self.console_log_text.index("end").split(".")[0])
            if current_end > saved_line:
                self.console_log_text.delete(f"{int(saved_line)}.0", "end")
            self.console_log_text.configure(state="disabled")
        except Exception:
            pass   # If trimming fails, log display is cosmetic — not critical

        return True

    # -------------------------------------------------------
    # WIDGET CONSTRUCTION METHODS
    # -------------------------------------------------------

    def _build_top_toolbar(self):
        """Title bar: title left, PC LED readout right, amber seam below."""
        top_bar = tk.Frame(self.root_window, bg=COLOR_BG_PANEL,
                           height=44, bd=0, relief="flat")
        top_bar.pack(side="top", fill="x")

        title_lbl = tk.Label(
            top_bar,
            text="⚙  RISC-V CPU Pipeline Simulator",
            font=FONT_HEADER,
            bg=COLOR_BG_PANEL,
            fg=COLOR_TEXT_NORMAL,
            pady=10
        )
        title_lbl.pack(side="left", padx=16)

        subtitle_lbl = tk.Label(
            top_bar,
            text="I-Type & S-Type Instruction Set",
            font=FONT_UI_NORMAL,
            bg=COLOR_BG_PANEL,
            fg=COLOR_TEXT_DIM,
        )
        subtitle_lbl.pack(side="left", padx=(0, 16))

        # PC readout bezel
        pc_bezel = tk.Frame(top_bar, bg=COLOR_BG_CONSOLE, bd=0,
                            highlightthickness=1, highlightbackground=COLOR_ACCENT_BLUE)
        pc_bezel.pack(side="right", padx=16, pady=8)

        tk.Label(pc_bezel, text=" PC ", font=FONT_UI_BOLD,
                 bg=COLOR_BG_CONSOLE, fg=COLOR_ACCENT_BLUE
                 ).pack(side="left", padx=(8, 0), pady=4)

        self.pc_display_var = tk.StringVar(value="000")
        tk.Label(pc_bezel, textvariable=self.pc_display_var,
                 font=FONT_LED_READOUT, bg=COLOR_BG_CONSOLE,
                 fg=COLOR_ACCENT_ORANGE, padx=10, pady=4
                 ).pack(side="left")

        # Amber seam line under toolbar
        tk.Frame(self.root_window, bg=COLOR_ACCENT_ORANGE,
                 height=2).pack(side="top", fill="x")

    def _build_main_panels(self):
        """Left editor panel and right register+memory panel."""
        main_content_area = tk.Frame(self.root_window, bg=COLOR_BG_DARK)
        main_content_area.pack(side="top", fill="both", expand=True,
                               padx=8, pady=(8, 0))

        # --- LEFT: Assembly Editor ---
        left_panel = tk.Frame(main_content_area, bg=COLOR_BG_PANEL, bd=1, relief="flat")
        left_panel.pack(side="left", fill="both", expand=True, padx=(0, 4))

        tk.Label(left_panel, text="  Assembly Code Editor",
                 font=FONT_UI_BOLD, bg=COLOR_BG_PANEL, fg=COLOR_ACCENT_BLUE,
                 anchor="w", pady=6).pack(side="top", fill="x", padx=6)
        tk.Frame(left_panel, bg=COLOR_BORDER, height=1).pack(fill="x")

        self.asm_code_editor = tk.Text(
            left_panel,
            font=FONT_MONO_LARGE,
            bg="#13131f",
            fg=COLOR_TEXT_NORMAL,
            insertbackground=COLOR_ACCENT_GREEN,
            selectbackground="#44475a",
            relief="flat",
            bd=10,
            wrap="none",
            undo=True,
            tabs="4c"
        )
        self.asm_code_editor.pack(fill="both", expand=True)

        example_program = (
            "# Example RISC-V Assembly Program\n"
            "# Try editing and running this!\n"
            "\n"
            "addi x1, x0, 100      # x1 = 0 + 100 = 100\n"
            "addi x2, x0, 200      # x2 = 0 + 200 = 200\n"
            "addi x3, x1, -50      # x3 = 100 + (-50) = 50\n"
            "ori  x4, x1, 15       # x4 = 100 OR 15 = 111\n"
            "andi x5, x4, 7        # x5 = 111 AND 7 = 7\n"
            "xori x6, x5, 3        # x6 = 7 XOR 3 = 4\n"
            "slli x7, x1, 2        # x7 = 100 << 2 = 400\n"
            "srli x8, x7, 1        # x8 = 400 >> 1 = 200 (logical)\n"
            "srai x9, x3, 1        # x9 = 50 >> 1 = 25 (arithmetic)\n"
            "sw   x1, 0(x0)        # mem[0] = x1 (store 100)\n"
            "sw   x2, 4(x0)        # mem[4] = x2 (store 200)\n"
            "lw   x10, 0(x0)       # x10 = mem[0] = 100\n"
            "lw   x11, 4(x0)       # x11 = mem[4] = 200\n"
            "sb   x6, 8(x0)        # mem[8] = lowest byte of x6 (4)\n"
            "lb   x12, 8(x0)       # x12 = mem[8] sign-extended = 4\n"
        )
        self.asm_code_editor.insert("1.0", example_program)

        # --- RIGHT: Registers + Memory ---
        right_panel = tk.Frame(main_content_area, bg=COLOR_BG_PANEL,
                               bd=1, relief="flat", width=380)
        right_panel.pack(side="right", fill="both", padx=(4, 0))
        right_panel.pack_propagate(False)

        right_top = tk.Frame(right_panel, bg=COLOR_BG_PANEL)
        right_top.pack(side="top", fill="both", expand=True)

        tk.Label(right_top, text="  Register File  (x0 = 0, hardwired)",
                 font=FONT_UI_BOLD, bg=COLOR_BG_PANEL, fg=COLOR_ACCENT_BLUE,
                 anchor="w", pady=6).pack(side="top", fill="x", padx=6)
        tk.Frame(right_top, bg=COLOR_BORDER, height=1).pack(fill="x")

        self.register_table = self._create_register_table(right_top)

        right_bottom = tk.Frame(right_panel, bg=COLOR_BG_PANEL)
        right_bottom.pack(side="bottom", fill="x", pady=(4, 0))

        tk.Label(right_bottom, text="  Data Memory  (non-zero cells shown)",
                 font=FONT_UI_BOLD, bg=COLOR_BG_PANEL, fg=COLOR_ACCENT_BLUE,
                 anchor="w", pady=6).pack(side="top", fill="x", padx=6)
        tk.Frame(right_bottom, bg=COLOR_BORDER, height=1).pack(fill="x")

        self.memory_table = self._create_memory_table(right_bottom)

    def _create_register_table(self, parent_frame):
        """Register file table: Reg | ABI | Decimal | Hex"""
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("RegTable.Treeview",
                        background=COLOR_BG_CONSOLE,
                        foreground=COLOR_TEXT_NORMAL,
                        fieldbackground=COLOR_BG_CONSOLE,
                        rowheight=18, font=FONT_MONO_SMALL, borderwidth=0)
        style.configure("RegTable.Treeview.Heading",
                        background=COLOR_BG_PANEL, foreground=COLOR_ACCENT_BLUE,
                        font=FONT_UI_BOLD, relief="flat")
        style.map("RegTable.Treeview",
                  background=[("selected", "#44475a")],
                  foreground=[("selected", COLOR_TEXT_NORMAL)])

        reg_tree = ttk.Treeview(parent_frame,
                                columns=("reg", "abi", "dec_value", "hex_value"),
                                show="headings", style="RegTable.Treeview", height=20)
        reg_tree.heading("reg",       text="Reg")
        reg_tree.heading("abi",       text="ABI")
        reg_tree.heading("dec_value", text="Decimal")
        reg_tree.heading("hex_value", text="Hex")
        reg_tree.column("reg",       width=40,  anchor="center")
        reg_tree.column("abi",       width=48,  anchor="center")
        reg_tree.column("dec_value", width=120, anchor="e")
        reg_tree.column("hex_value", width=100, anchor="center")

        reg_scroll = ttk.Scrollbar(parent_frame, orient="vertical", command=reg_tree.yview)
        reg_tree.configure(yscrollcommand=reg_scroll.set)
        reg_scroll.pack(side="right", fill="y")
        reg_tree.pack(side="left", fill="both", expand=True)

        reg_tree.tag_configure("changed_reg",
                               foreground=COLOR_ACCENT_YELLOW, background="#2d2a1a")
        return reg_tree

    def _create_memory_table(self, parent_frame):
        """Data memory table: Address | Decimal | Hex"""
        style = ttk.Style()
        style.configure("MemTable.Treeview",
                        background=COLOR_BG_CONSOLE, foreground=COLOR_TEXT_NORMAL,
                        fieldbackground=COLOR_BG_CONSOLE,
                        rowheight=18, font=FONT_MONO_SMALL, borderwidth=0)
        style.configure("MemTable.Treeview.Heading",
                        background=COLOR_BG_PANEL, foreground=COLOR_ACCENT_BLUE,
                        font=FONT_UI_BOLD, relief="flat")
        style.map("MemTable.Treeview",
                  background=[("selected", "#44475a")],
                  foreground=[("selected", COLOR_TEXT_NORMAL)])

        mem_tree = ttk.Treeview(parent_frame,
                                columns=("address", "byte_val", "hex_val"),
                                show="headings", style="MemTable.Treeview", height=8)
        mem_tree.heading("address",  text="Address")
        mem_tree.heading("byte_val", text="Decimal")
        mem_tree.heading("hex_val",  text="Hex")
        mem_tree.column("address",  width=80, anchor="center")
        mem_tree.column("byte_val", width=80, anchor="e")
        mem_tree.column("hex_val",  width=80, anchor="center")

        mem_scroll = ttk.Scrollbar(parent_frame, orient="vertical", command=mem_tree.yview)
        mem_tree.configure(yscrollcommand=mem_scroll.set)
        mem_scroll.pack(side="right", fill="y")
        mem_tree.pack(side="left", fill="both", expand=True)

        mem_tree.tag_configure("changed_mem",
                               foreground=COLOR_ACCENT_ORANGE, background="#2a1a0d")
        return mem_tree

    def _build_bottom_console(self):
        """Execution console log at the bottom."""
        console_outer = tk.Frame(self.root_window, bg=COLOR_BG_DARK)
        console_outer.pack(side="top", fill="both", expand=False, padx=8, pady=4)

        tk.Label(console_outer,
                 text="  Execution Console  —  Pipeline Decode & Execute Log",
                 font=FONT_UI_BOLD, bg=COLOR_BG_PANEL, fg=COLOR_ACCENT_BLUE,
                 anchor="w", pady=5).pack(side="top", fill="x")
        tk.Frame(console_outer, bg=COLOR_BORDER, height=1).pack(fill="x")

        self.console_log_text = tk.Text(
            console_outer,
            font=FONT_MONO_SMALL,
            bg=COLOR_BG_CONSOLE,
            fg=COLOR_TEXT_NORMAL,
            insertbackground=COLOR_ACCENT_GREEN,
            relief="flat",
            height=10,
            state="disabled",
            wrap="word",
        )
        console_scrollbar = ttk.Scrollbar(console_outer, orient="vertical",
                                          command=self.console_log_text.yview)
        self.console_log_text.configure(yscrollcommand=console_scrollbar.set)
        console_scrollbar.pack(side="right", fill="y")
        self.console_log_text.pack(side="left", fill="both", expand=True)

        self.console_log_text.tag_configure("tag_header", foreground=COLOR_ACCENT_BLUE)
        self.console_log_text.tag_configure("tag_decode", foreground=COLOR_TEXT_DIM)
        self.console_log_text.tag_configure("tag_exec",   foreground=COLOR_ACCENT_GREEN)
        self.console_log_text.tag_configure("tag_error",  foreground="#ff6b5e")
        self.console_log_text.tag_configure("tag_info",   foreground=COLOR_ACCENT_ORANGE)
        self.console_log_text.tag_configure("tag_bits",   foreground=COLOR_ACCENT_YELLOW)

    def _build_button_bar(self):
        """Control button row at the very bottom."""
        btn_bar = tk.Frame(self.root_window, bg=COLOR_BG_PANEL, pady=8)
        btn_bar.pack(side="bottom", fill="x")

        btn_style = {
            "font"             : FONT_UI_BOLD,
            "relief"           : "flat",
            "bd"               : 0,
            "padx"             : 20,
            "pady"             : 9,
            "cursor"           : "hand2",
            "activeforeground" : COLOR_BG_DARK,
        }

        # RUN — full program
        self.run_btn = tk.Button(
            btn_bar,
            text="▶  RUN PROGRAM",
            bg=COLOR_ACCENT_ORANGE, fg=COLOR_BG_DARK,
            activebackground="#e87b30",
            command=self._handle_run_program,
            **btn_style
        )
        self.run_btn.pack(side="left", padx=(20, 6))

        # STEP FORWARD — one instruction forward
        self.step_btn = tk.Button(
            btn_bar,
            text="⏭  STEP →",
            bg=COLOR_ACCENT_BLUE, fg=COLOR_BG_DARK,
            activebackground="#4d998b",
            command=self._handle_step_one,
            **btn_style
        )
        self.step_btn.pack(side="left", padx=6)

        # STEP BACK — one instruction backward (restore snapshot)
        # Starts disabled because there's nothing to go back to on launch.
        self.stepback_btn = tk.Button(
            btn_bar,
            text="⏮  ← STEP BACK",
            bg="#3a4048", fg=COLOR_TEXT_DIM,        # Dimmed until history exists
            activebackground="#4d5562",
            command=self._handle_step_back,
            **btn_style
        )
        self.stepback_btn.pack(side="left", padx=6)

        # Thin separator before Reset so it feels visually separate
        tk.Frame(btn_bar, bg=COLOR_BORDER, width=1).pack(side="left",
                                                          fill="y", padx=8, pady=4)

        # RESET — clear everything
        self.reset_btn = tk.Button(
            btn_bar,
            text="↺  RESET",
            bg=COLOR_BG_CONSOLE, fg=COLOR_TEXT_NORMAL,
            activebackground="#1a1f27",
            highlightthickness=1, highlightbackground=COLOR_BORDER,
            command=self._handle_reset_cpu,
            **btn_style
        )
        self.reset_btn.pack(side="left", padx=6)

        # History depth counter on the right so user knows how far back they can go
        self.history_info_var = tk.StringVar(value="")
        tk.Label(btn_bar,
                 textvariable=self.history_info_var,
                 font=FONT_UI_NORMAL,
                 bg=COLOR_BG_PANEL,
                 fg=COLOR_TEXT_DIM
                 ).pack(side="right", padx=(0, 10))

        # Status label
        self.status_var = tk.StringVar(value="Ready.")
        tk.Label(btn_bar,
                 textvariable=self.status_var,
                 font=FONT_UI_NORMAL,
                 bg=COLOR_BG_PANEL,
                 fg=COLOR_TEXT_DIM
                 ).pack(side="right", padx=20)

    # BUTTON HANDLERS

    def _handle_run_program(self):
        """Assembles and executes every instruction from the top."""
        if not self._assemble_from_editor():
            return

        # Running the full program clears history — you can't
        # step back past a full run, that would be confusing.
        self.cpu_state_history.clear()
        self.cpu_state.reset_cpu()
        self._refresh_register_display()
        self._refresh_memory_display()

        self._log_to_console(
            f"\n{'='*60}\n  Running {len(self.assembled_instructions)} instructions...\n{'='*60}",
            tag="tag_header"
        )

        prev_registers = list(self.cpu_state.cpu_registers)
        prev_memory    = dict(cpu_engine.get_active_memory_cells(self.cpu_state))

        for step_idx, machine_code in enumerate(self.assembled_instructions):
            enc_info = self.assembly_log_entries[step_idx]
            self._log_instruction_header(step_idx, enc_info)
            run_result = cpu_engine.run_one_instruction(machine_code, self.cpu_state)
            self._log_execution_result(run_result)
            if not run_result["success"]:
                self._log_to_console(f"  HALTED at instruction {step_idx + 1}", tag="tag_error")
                break

        self._refresh_register_display(highlight_changed_from=prev_registers)
        self._refresh_memory_display(highlight_changed_from=prev_memory)
        self.pc_display_var.set(f"{self.cpu_state.program_counter:03d}")
        self.status_var.set(f"Done. Executed {self.cpu_state.program_counter} instruction(s).")
        self._update_stepback_button_state()

    def _handle_step_one(self):
        """Executes one instruction forward, saving a snapshot first."""
        if not self.assembled_instructions or self.cpu_state.program_counter == 0:
            if not self._assemble_from_editor():
                return

        pc_now = self.cpu_state.program_counter

        if pc_now >= len(self.assembled_instructions):
            self._log_to_console(
                "\n  End of program reached. Use ← STEP BACK or Reset.",
                tag="tag_info"
            )
            self.status_var.set("End of program.")
            return

        # Save snapshot BEFORE executing so we can undo it
        self._push_cpu_snapshot()

        machine_code = self.assembled_instructions[pc_now]
        enc_info     = self.assembly_log_entries[pc_now]

        prev_registers = list(self.cpu_state.cpu_registers)
        prev_memory    = dict(cpu_engine.get_active_memory_cells(self.cpu_state))

        self._log_instruction_header(pc_now, enc_info)
        run_result = cpu_engine.run_one_instruction(machine_code, self.cpu_state)
        self._log_execution_result(run_result)

        self._refresh_register_display(highlight_changed_from=prev_registers)
        self._refresh_memory_display(highlight_changed_from=prev_memory)
        self.pc_display_var.set(f"{self.cpu_state.program_counter:03d}")
        self.status_var.set(
            f"Stepped → '{enc_info['mnemonic']}' at PC={pc_now}.  "
            f"Next PC={self.cpu_state.program_counter}."
        )
        self._update_stepback_button_state()

    def _handle_step_back(self):
        """
        Restores the CPU to the state it was in one instruction ago.
        Pops the most recent snapshot off the history stack and applies it.
        """
        if not self.cpu_state_history:
            self.status_var.set("Nothing to step back to.")
            return

        # Grab registers before restore so the display can highlight
        # what *changed* as a result of stepping back (i.e., what got undone)
        registers_before_restore = list(self.cpu_state.cpu_registers)
        memory_before_restore    = dict(cpu_engine.get_active_memory_cells(self.cpu_state))

        restore_ok = self._pop_cpu_snapshot()

        if not restore_ok:
            self.status_var.set("Nothing to step back to.")
            return

        # Refresh the displays — yellow highlights show what got un-done
        self._refresh_register_display(highlight_changed_from=registers_before_restore)
        self._refresh_memory_display(highlight_changed_from=memory_before_restore)
        self.pc_display_var.set(f"{self.cpu_state.program_counter:03d}")

        depth_left = len(self.cpu_state_history)
        self.status_var.set(
            f"Stepped back to PC={self.cpu_state.program_counter}.  "
            f"({depth_left} step{'s' if depth_left != 1 else ''} of history remaining)"
        )
        self._log_to_console(
            f"  ← Stepped back. Now at PC={self.cpu_state.program_counter}.",
            tag="tag_info"
        )
        self._update_stepback_button_state()

    def _handle_reset_cpu(self):
        """Resets CPU, clears history and console. Does NOT touch the editor."""
        self.cpu_state.reset_cpu()
        self.assembled_instructions = []
        self.assembly_log_entries   = []
        self.cpu_state_history.clear()

        self.console_log_text.configure(state="normal")
        self.console_log_text.delete("1.0", "end")
        self.console_log_text.configure(state="disabled")

        self._refresh_register_display()
        self._refresh_memory_display()
        self.pc_display_var.set("000")
        self.status_var.set("CPU reset. Ready.")
        self._update_stepback_button_state()
        self._log_to_console("CPU reset. All registers = 0, memory cleared.")

    
    # STEP-BACK BUTTON STATE MANAGER
    def _update_stepback_button_state(self):
        """
        Dims the Step Back button when history is empty,
        lights it up when there's at least one snapshot to restore.
        Also updates the history depth counter label.
        """
        history_depth = len(self.cpu_state_history)

        if history_depth > 0:
            # Active — fully lit, same teal as forward Step
            self.stepback_btn.configure(
                bg="#4d6b8a",           # Slightly muted blue to distinguish from forward Step
                fg=COLOR_TEXT_NORMAL,
                activebackground="#5a7ea3"
            )
            self.history_info_var.set(f"History: {history_depth} step(s)")
        else:
            # Inactive — greyed out, visually communicates nothing to undo
            self.stepback_btn.configure(
                bg="#3a4048",
                fg=COLOR_TEXT_DIM,
                activebackground="#4d5562"
            )
            self.history_info_var.set("")

   
    # ASSEMBLY HELPER
    def _assemble_from_editor(self):
        """Reads from editor, calls parser, stores results. Returns True on success."""
        raw_asm_text = self.asm_code_editor.get("1.0", "end")
        machine_codes, enc_logs, asm_errors = asm_parser.assemble_program(raw_asm_text)

        if asm_errors:
            messagebox.showerror("Assembly Failed",
                                 "Assembly Errors:\n" + "\n".join(asm_errors))
            for err in asm_errors:
                self._log_to_console(f"  ASM ERROR: {err}", tag="tag_error")
            return False

        if not machine_codes:
            messagebox.showwarning("Nothing to Run",
                                   "No valid instructions found in the editor.")
            return False

        self.assembled_instructions = machine_codes
        self.assembly_log_entries   = enc_logs
        self._log_to_console(
            f"  Assembled {len(machine_codes)} instruction(s) successfully.",
            tag="tag_info"
        )
        return True

    # -------------------------------------------------------
    # DISPLAY REFRESH METHODS
    # -------------------------------------------------------

    def _refresh_register_display(self, highlight_changed_from=None):
        """Rebuilds register table. Yellow-highlights rows that changed."""
        for row in self.register_table.get_children():
            self.register_table.delete(row)

        abi_names = [
            "zero","ra","sp","gp","tp",
            "t0","t1","t2","s0/fp","s1",
            "a0","a1","a2","a3","a4","a5","a6","a7",
            "s2","s3","s4","s5","s6","s7","s8","s9","s10","s11",
            "t3","t4","t5","t6"
        ]

        for reg_idx in range(32):
            current_val = self.cpu_state.read_register(reg_idx)
            abi_name    = abi_names[reg_idx] if reg_idx < len(abi_names) else "?"
            hex_display = hex(current_val & 0xFFFFFFFF)
            row_values  = (f"x{reg_idx}", abi_name, str(current_val), hex_display)

            if highlight_changed_from is not None:
                row_tag = ("changed_reg",) if highlight_changed_from[reg_idx] != current_val else ()
            else:
                row_tag = ()

            self.register_table.insert("", "end", values=row_values, tags=row_tag)

    def _refresh_memory_display(self, highlight_changed_from=None):
        """Rebuilds memory table showing only non-zero cells."""
        for row in self.memory_table.get_children():
            self.memory_table.delete(row)

        active_mem_cells = cpu_engine.get_active_memory_cells(self.cpu_state)

        if not active_mem_cells:
            self.memory_table.insert("", "end", values=("—", "(empty)", "—"), tags=())
            return

        for addr, byte_val in sorted(active_mem_cells.items()):
            if highlight_changed_from is not None:
                old_val = highlight_changed_from.get(addr, 0)
                row_tag = ("changed_mem",) if old_val != byte_val else ()
            else:
                row_tag = ()
            self.memory_table.insert("", "end",
                                     values=(f"[{addr}]", byte_val, hex(byte_val)),
                                     tags=row_tag)

    # -------------------------------------------------------
    # CONSOLE LOGGING HELPERS
    # -------------------------------------------------------

    def _log_to_console(self, message, tag=""):
        self.console_log_text.configure(state="normal")
        if tag:
            self.console_log_text.insert("end", message + "\n", tag)
        else:
            self.console_log_text.insert("end", message + "\n")
        self.console_log_text.see("end")
        self.console_log_text.configure(state="disabled")

    def _log_instruction_header(self, step_idx, enc_info):
        asm_text  = enc_info.get("original_asm", "?")
        mc_bits   = enc_info.get("machine_code", "?" * 32)
        hex_repr  = enc_info.get("hex_repr", "?")
        fam_name  = enc_info.get("family", "?")

        self._log_to_console(
            f"\n── Instr #{step_idx+1}  [{fam_name}]  →  {asm_text}",
            tag="tag_header"
        )
        self._log_to_console(
            f"   Machine Code : {mc_bits}  ({hex_repr})",
            tag="tag_bits"
        )

        if len(mc_bits) == 32:
            self._log_to_console(
                f"   Bit Fields   : opcode[6:0]={mc_bits[25:32]}  "
                f"funct3[14:12]={mc_bits[17:20]}  "
                f"rd[11:7]={mc_bits[20:25]}  "
                f"rs1[19:15]={mc_bits[12:17]}",
                tag="tag_decode"
            )

    def _log_execution_result(self, run_result):
        if run_result["success"]:
            self._log_to_console(
                f"   Execute      : {run_result['exec_result']}",
                tag="tag_exec"
            )
        else:
            self._log_to_console(
                f"   ERROR        : {run_result['error_msg']}",
                tag="tag_error"
            )


# -------------------------------------------------------
# ENTRY POINT
# -------------------------------------------------------

def launch_simulator():
    main_window = tk.Tk()
    try:
        main_window.tk.call("tk", "scaling", 1.3)
    except Exception:
        pass
    app = RiscVSimulatorApp(main_window)
    main_window.mainloop()


if __name__ == "__main__":
    launch_simulator()