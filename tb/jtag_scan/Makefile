# tb/jtag_scan - the scanned core controlled through JTAG (one scan chain)
SIM ?= icarus
TOPLEVEL_LANG = verilog

N ?= 2
export N

DFT = $(PWD)/../../dft
VERILOG_SOURCES = $(DFT)/build/core_scan.v $(PWD)/../../rtl/jtag_tap.sv $(PWD)/../../rtl/dft_top.sv
COMPILE_ARGS += -g2012 -Pdft_top.N=$(N)

COCOTB_TOPLEVEL = dft_top
COCOTB_TEST_MODULES = test_jtag_scan

include $(shell cocotb-config --makefiles)/Makefile.sim

# JTAG has one TDI pin, so the netlist is built with a single chain
$(DFT)/build/core_scan.v: FORCE
	$(MAKE) -C $(DFT) N=$(N) CHAINS=1 --always-make
	rm -rf sim_build

FORCE:
