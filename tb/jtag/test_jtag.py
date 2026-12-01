# test_jtag.py - checks the TAP controller.
#
# The testbench plays the tester: it drives tms and tdi before each rising
# edge of tck, and samples tdo after each falling edge (that is when the
# TAP changes it).
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge, Timer

IDCODE = 0x1ACCE001
I_IDCODE, I_BYPASS = 0b0001, 0b1111

# reference model: the TAP state table from the standard, (state, tms) -> next
TLR, RTI = 0xF, 0xC
SEL_DR, CAP_DR, SH_DR, EX1_DR, PA_DR, EX2_DR, UPD_DR = 0x7, 0x6, 0x2, 0x1, 0x3, 0x0, 0x5
SEL_IR, CAP_IR, SH_IR, EX1_IR, PA_IR, EX2_IR, UPD_IR = 0x4, 0xE, 0xA, 0x9, 0xB, 0x8, 0xD
NEXT = {
    TLR: (RTI, TLR),        RTI: (RTI, SEL_DR),
    SEL_DR: (CAP_DR, SEL_IR), CAP_DR: (SH_DR, EX1_DR), SH_DR: (SH_DR, EX1_DR),
    EX1_DR: (PA_DR, UPD_DR),  PA_DR: (PA_DR, EX2_DR),  EX2_DR: (SH_DR, UPD_DR),
    UPD_DR: (RTI, SEL_DR),
    SEL_IR: (CAP_IR, TLR),    CAP_IR: (SH_IR, EX1_IR), SH_IR: (SH_IR, EX1_IR),
    EX1_IR: (PA_IR, UPD_IR),  PA_IR: (PA_IR, EX2_IR),  EX2_IR: (SH_IR, UPD_IR),
    UPD_IR: (RTI, SEL_DR),
}
NAMES = {TLR: "Test-Logic-Reset", RTI: "Run-Test/Idle",
         SEL_DR: "Select-DR", CAP_DR: "Capture-DR", SH_DR: "Shift-DR", EX1_DR: "Exit1-DR",
         PA_DR: "Pause-DR", EX2_DR: "Exit2-DR", UPD_DR: "Update-DR",
         SEL_IR: "Select-IR", CAP_IR: "Capture-IR", SH_IR: "Shift-IR", EX1_IR: "Exit1-IR",
         PA_IR: "Pause-IR", EX2_IR: "Exit2-IR", UPD_IR: "Update-IR"}


async def start(dut, use_trst=True):
    cocotb.start_soon(Clock(dut.tck, 10, unit="ns").start())
    dut.tms.value = 1
    dut.tdi.value = 0
    dut.scan_tdo.value = 0
    dut.trst_n.value = 0 if use_trst else 1
    await Timer(12, unit="ns")
    dut.trst_n.value = 1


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


async def reset_by_tms(dut):
    for _ in range(5):
        await step(dut, 1)


async def shift(dut, bits_in):
    """From Run-Test/Idle: Shift-DR scan of len(bits_in) bits, back to Run-Test/Idle."""
    return await _scan(dut, bits_in, ir=False)


async def shift_ir(dut, bits_in):
    return await _scan(dut, bits_in, ir=True)


async def _scan(dut, bits_in, ir):
    await step(dut, 1)                 # Select-DR
    if ir:
        await step(dut, 1)             # Select-IR
    await step(dut, 0)                 # Capture
    await step(dut, 0)                 # Shift
    out = []
    for i, b in enumerate(bits_in):    # the last bit leaves Shift with tms = 1
        out.append(await step(dut, int(i == len(bits_in) - 1), b))
    await step(dut, 1)                 # Update
    await step(dut, 0)                 # Run-Test/Idle
    return out


def bits(value, n):
    return [(value >> i) & 1 for i in range(n)]


def value(bit_list):
    return sum(b << i for i, b in enumerate(bit_list))


@cocotb.test()
async def test_state_machine_matches_standard(dut):
    """3000 random TMS bits: after every cycle the TAP must be in the
    same state as the reference model."""
    await start(dut)
    model = TLR
    rng = random.Random(1)
    for i in range(3000):
        tms = rng.randint(0, 1)
        await step(dut, tms)
        model = NEXT[model][tms]
        await ReadOnly()
        got = int(dut.state.value)
        assert got == model, f"cycle {i}: TAP in {NAMES.get(got, got)}, expected {NAMES[model]}"


@cocotb.test()
async def test_five_ones_reset_from_anywhere(dut):
    """From every one of the 16 states, five cycles with TMS = 1 reach Test-Logic-Reset."""
    await start(dut)
    rng = random.Random(2)
    reached = set()
    model = TLR
    while len(reached) < 16:
        tms = rng.randint(0, 1)
        await step(dut, tms)
        model = NEXT[model][tms]
        if model in reached:
            continue
        reached.add(model)
        for _ in range(5):
            await step(dut, 1)
        await ReadOnly()
        assert int(dut.state.value) == TLR, f"no reset from {NAMES[model]}"
        model = TLR


@cocotb.test()
async def test_idcode_after_reset(dut):
    """After reset the instruction is IDCODE: a 32-bit DR scan reads the chip ID."""
    await start(dut, use_trst=False)   # no reset pin: TMS alone must do it
    await reset_by_tms(dut)
    await step(dut, 0)                 # Run-Test/Idle
    out = await shift(dut, [0] * 32)
    got = value(out)
    assert got == IDCODE, f"IDCODE read {got:#010x}, expected {IDCODE:#010x}"
    assert got & 1, "bit 0 of an IDCODE must be 1"


@cocotb.test()
async def test_ir_capture_and_bypass(dut):
    """Shifting the IR returns the captured 0001. With BYPASS loaded,
    data comes out of TDO exactly one cycle after it goes into TDI."""
    await start(dut)
    await step(dut, 0)
    captured = await shift_ir(dut, bits(I_BYPASS, 4))
    assert value(captured) & 0b11 == 0b01, f"IR captured {captured}, low bits must be 01"
    assert int(dut.ir.value) == I_BYPASS

    rng = random.Random(3)
    data = [rng.randint(0, 1) for _ in range(40)]
    out = await shift(dut, data)
    assert out[0] == 0, "BYPASS captures 0"
    assert out[1:] == data[:-1], "BYPASS must delay TDI by exactly one cycle"


@cocotb.test()
async def test_tdo_only_driven_while_shifting(dut):
    """tdo_en is 1 only in Shift-DR and Shift-IR (half a cycle later, on the falling edge)."""
    await start(dut)
    model = TLR
    rng = random.Random(4)
    for _ in range(500):
        await step(dut, rng.randint(0, 1))
        await ReadOnly()
        state = int(dut.state.value)
        await FallingEdge(dut.tck)
        await ReadOnly()
        assert int(dut.tdo_en.value) == (state in (SH_DR, SH_IR))
