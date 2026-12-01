# test_jtag_scan.py - scan testing of the core through the four JTAG pins.
#
# A scan test is: load the flops, capture one normal cycle, unload.
# Through JTAG this is just DR scans with the SCAN instruction loaded:
# Capture-DR does the capture, Shift-DR does the load and the unload.
import json
import os
import random

import cocotb
import numpy as np
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge, Timer

N = int(os.environ.get("N", 2))
AW, ACCW = 8, 32
I_IDCODE, I_SCAN = 0b0001, 0b0010
IDCODE = 0x1ACCE001
MAP = os.path.join(os.path.dirname(__file__), "../../dft/build/core_scan.map.json")


def chain():
    with open(MAP) as f:
        return json.load(f)["chains"][0]


def pack(values, width):
    bus = 0
    for i, v in enumerate(values):
        bus |= (int(v) & ((1 << width) - 1)) << (i * width)
    return bus


def signed(x, width):
    return x - (1 << width) if x >> (width - 1) else x


# ------------------------------------------------------------------ JTAG driver
async def step(dut, tms, tdi=0):
    """One TCK cycle. Returns tdo as it was just before this rising edge."""
    await FallingEdge(dut.tck)
    await ReadOnly()
    out = int(dut.tdo.value)
    await Timer(1, unit="ns")
    dut.tms.value = tms
    dut.tdi.value = tdi
    await RisingEdge(dut.tck)
    return out


async def scan(dut, bits_in, ir=False):
    """From Run-Test/Idle: one IR or DR scan, back to Run-Test/Idle."""
    await step(dut, 1)
    if ir:
        await step(dut, 1)
    await step(dut, 0)                 # Capture
    await step(dut, 0)                 # Shift
    out = []
    for i, b in enumerate(bits_in):
        out.append(await step(dut, int(i == len(bits_in) - 1), b))
    await step(dut, 1)                 # Update
    await step(dut, 0)                 # Run-Test/Idle
    return out


async def load_instruction(dut, code):
    await scan(dut, [(code >> i) & 1 for i in range(4)], ir=True)


async def start(dut, test_mode=1):
    cocotb.start_soon(Clock(dut.tck, 20, unit="ns").start())
    cocotb.start_soon(Clock(dut.sys_clk, 10, unit="ns").start())
    for sig in (dut.en, dut.clear, dut.a_col, dut.b_row, dut.tdi):
        sig.value = 0
    dut.tms.value = 1
    dut.test_mode.value = test_mode
    dut.rst_n.value = 0
    dut.trst_n.value = 0
    await Timer(50, unit="ns")
    dut.rst_n.value = 1
    dut.trst_n.value = 1
    if test_mode:
        for _ in range(5):             # reset the TAP with TMS, then idle
            await step(dut, 1)
        await step(dut, 0)


# ------------------------------------------------------------------ tests
@cocotb.test()
async def test_normal_mode(dut):
    """test_mode = 0: the chip multiplies matrices on sys_clk as before."""
    await start(dut, test_mode=0)
    rng = np.random.default_rng()
    for _ in range(5):
        A = rng.integers(-128, 128, (N, N))
        B = rng.integers(-128, 128, (N, N))
        for t in range(N + 2 * (N - 1)):
            await FallingEdge(dut.sys_clk)
            dut.a_col.value = pack(A[:, t], AW) if t < N else 0
            dut.b_row.value = pack(B[t, :], AW) if t < N else 0
            dut.en.value = 1
            dut.clear.value = int(t == 0)
        await RisingEdge(dut.sys_clk)
        await ReadOnly()
        bus = int(dut.c_out.value)
        C = np.array([signed((bus >> (k * ACCW)) & 0xFFFFFFFF, ACCW)
                      for k in range(N * N)]).reshape(N, N)
        assert (C == A @ B).all(), f"got\n{C}\nexpected\n{A @ B}"


@cocotb.test()
async def test_idcode_still_works(dut):
    await start(dut)
    out = await scan(dut, [0] * 32)
    assert sum(b << i for i, b in enumerate(out)) == IDCODE


@cocotb.test()
async def test_chain_integrity_through_jtag(dut):
    """One long DR scan with the SCAN instruction: a random pattern followed by
    zeros. Once the pattern has passed through the whole chain, it must come
    out of TDO unchanged."""
    await start(dut)
    await load_instruction(dut, I_SCAN)
    length = len(chain())
    rng = random.Random(5)
    pattern = [rng.randint(0, 1) for _ in range(length)]
    out = await scan(dut, pattern + [0] * length)
    assert out[length:] == pattern, "the chain through JTAG is broken"


@cocotb.test()
async def test_load_capture_unload_through_jtag(dut):
    """The full scan test through JTAG.
    Scan 1 loads zeros into every flop. Scan 2 starts with Capture-DR: one
    normal cycle with a = 7, b = -5 and clear = 1 on PE(0,0)'s inputs. Its
    shift then unloads the result: PE(0,0) must hold -35, all others 0."""
    await start(dut)
    await load_instruction(dut, I_SCAN)
    cmap = chain()
    length = len(cmap)

    await scan(dut, [0] * length)                          # load
    dut.a_col.value = pack([7] + [0] * (N - 1), AW)        # inputs for the capture
    dut.b_row.value = pack([-5] + [0] * (N - 1), AW)
    dut.clear.value = 1
    out = await scan(dut, [0] * length)                    # capture + unload

    state = {}
    for t, bit in enumerate(out):                          # bit t sat at position L-1-t
        for name in cmap[length - 1 - t]:
            state[name] = bit
    acc00 = signed(sum(state[f"c_out[{i}]"] << i for i in range(ACCW)), ACCW)
    assert acc00 == -35, f"PE(0,0) captured {acc00}, expected -35"
    others = [state[f"c_out[{i}]"] for i in range(ACCW, N * N * ACCW)]
    assert not any(others), "another PE captured something non-zero"


@cocotb.test()
async def test_flops_hold_outside_shift_and_capture(dut):
    """With SCAN loaded, the flops may change only in Shift-DR and Capture-DR.
    Run A: load a pattern, unload at once.
    Run B: load the same pattern, sit 10 cycles in Run-Test/Idle and do an
    IR scan, then unload. If anything moved in between, B differs from A."""
    await start(dut)
    await load_instruction(dut, I_SCAN)
    length = len(chain())
    rng = random.Random(6)
    pattern = [rng.randint(0, 1) for _ in range(length)]
    dut.a_col.value = pack([rng.randint(-128, 127) for _ in range(N)], AW)
    dut.b_row.value = pack([rng.randint(-128, 127) for _ in range(N)], AW)

    await scan(dut, pattern)
    out_a = await scan(dut, [0] * length)

    await scan(dut, pattern)
    for _ in range(10):
        await step(dut, 0)
    await load_instruction(dut, I_SCAN)
    out_b = await scan(dut, [0] * length)

    assert out_a == out_b, "a flop changed outside Shift-DR and Capture-DR"
