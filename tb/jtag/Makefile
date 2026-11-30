SIM ?= icarus
TOPLEVEL_LANG = verilog

VERILOG_SOURCES = $(PWD)/../../rtl/jtag_tap.sv
COMPILE_ARGS += -g2012

COCOTB_TOPLEVEL = jtag_tap
COCOTB_TEST_MODULES = test_jtag

include $(shell cocotb-config --makefiles)/Makefile.sim
