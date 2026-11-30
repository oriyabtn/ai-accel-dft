# Notes for Claude working in this repository

This file lets a new Claude session (for example Claude Code inside VS Code)
pick up where the earlier work stopped. Read it fully before doing anything.

## Who you are working with

- Oriya Biton, finishing a B.Sc. in electrical engineering at Ariel University
  (computers and VLSI tracks). Knows VHDL; learning SystemVerilog through this project.
- Goal of the project: a portfolio piece to land a first job in chip design,
  with a focus on **DFT** (design for test). Learning matters as much as the code.
- Works on Windows with **WSL Ubuntu**; the repo lives at `~/ai-accel-dft`.

## How to talk to him

- **Reply in Hebrew.** Keep code, commands, file names and signal names in English.
- **Right-to-left layout is important to him.** Never start a line, a heading or a
  bullet with an English word or symbol; it flips the line and becomes unreadable.
  Start with a Hebrew word, and put English terms mid-sentence or on their own line
  inside a code block. Prefer code blocks for anything in English.
- Explain step by step, in plain words, with small concrete examples. When he says
  he does not understand, re-explain from the background, not just rephrase.
- He likes drawings (diagrams, interactive step-by-step pages) for anything spatial
  or sequential.
- He asked to be told **what you are doing behind the scenes** when you build things:
  a short "what I did and why" after each piece of work.

## How the work is split (agreed)

1. Claude writes the code, runs **all** tests, and commits.
2. Oriya runs `git pull` and (optionally) the tests, and reviews.
3. Claude asks one or two questions about the change, so the understanding stays his.
4. Before running something new, ask him to **predict** the result, then compare.
5. Short hands-on exercises (paper and pencil) between project steps; check his answers,
   explain mistakes, then raise the level.

Always **test the tests**: plant a bug on purpose and show that a test catches it.

## Environment on his machine

- Python venv: `source ~/hw-env/bin/activate` (needed in every new terminal).
- Tools: Icarus Verilog 12, Yosys 0.52 (results differ slightly from Yosys 0.33,
  which produced the numbers in the README), cocotb 2.1, numpy, python-sat, gh CLI.
- Every testbench folder has a Makefile: `cd tb/<name> && make` (some take `N=` and `CHAINS=`).

## Project status

Stage 1, design: **done**. Stage 2, structural DFT: **in progress**.

| Done | Where |
|---|---|
| PE (INT8 MAC, 32-bit accumulator), NxN output-stationary systolic array | `rtl/pe.sv`, `rtl/systolic_array.sv` |
| Skew buffers, core, controller (IDLE/RUN FSM), synchronous SRAMs, top | `rtl/` |
| Control aligned with the 1-cycle SRAM latency | `rtl/controller.sv` |
| Generic synthesis: 4x4 core = 800 flip-flops (864 minus 64 unused edge registers) | `synth/core.ys` |
| Scan insertion on the gate-level netlist, map of chain positions | `dft/insert_scan.py`, `tb/scan/` |
| Stuck-at fault simulator (bit-parallel, full-scan view) | `dft/fault_sim.py` |
| SAT-based ATPG for faults random patterns miss (PE: 1 untestable, test coverage 100%) | `dft/atpg.py` |
| Transition fault simulation, LOS and LOC (2x2 core: 81% / 79%) | `dft/transition_sim.py` |
| JTAG TAP controller: 16-state FSM, IR, IDCODE, BYPASS | `rtl/jtag_tap.sv`, `tb/jtag/` |

The README has the full results and is kept up to date with each step.

## Concepts he has already learned (do not re-teach from zero)

Systolic dataflow and skew; signed widths; testbench vs reference model; directed
before random tests; synthesis and dead logic; stuck-at faults (activate + propagate),
equivalent faults and collapsing, minimal test sets, untestable/redundant faults,
fault vs test coverage, defect level / DPPM; scan chains (mux + OR on enable),
chain test, load/capture/unload; random-pattern-resistant faults; ATPG idea;
transition faults, LOS vs LOC trade-off, why registered inputs help at-speed test;
JTAG pins, TAP states, IR vs DR, five TMS=1 reset, shifting on the exit edge.

## Exercises done

1-3: stuck-at tests on small AND/OR circuits, minimal test set, an untestable fault.
4: transition-fault test pairs. 5: tracing the TAP state machine.

## Next steps

1. **JTAG exercise 6** (was given, not answered yet): TMS sequence to load BYPASS
   (1111) into the IR from Run-Test/Idle; first 8 TDO bits of an IDCODE ending in
   ...00000001 (answer 1,0,0,0,0,0,0,0); two chips in a JTAG chain, A in BYPASS and
   B in IDCODE: 33 bits, B's bits come out first.
2. Add custom JTAG instructions: one that puts the scan chains between TDI and TDO,
   later one that starts BIST and reads its result.
3. Stage 3, BIST: March C- memory BIST for the SRAMs, LFSR/MISR logic BIST for the array.
4. Stage 4, FPGA demo; stage 5, OpenLane on SkyWater 130 nm and the cost of DFT.

## Repository conventions

- One folder per testbench under `tb/`, each with its own Makefile.
- Generated files (`sim_build/`, `dft/build/`, logs) are git-ignored.
- After each step: run every affected testbench, update the README, commit with a
  message that says what changed and what the results were.
