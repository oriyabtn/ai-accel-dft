// dft_top.sv - the core after scan insertion, controlled through JTAG.
//
// systolic_core_scan is the gate-level netlist made by dft/ (one scan chain).
//
// test_mode = 0: normal operation on sys_clk, the TAP is idle.
// test_mode = 1: the core runs on tck, and with the SCAN instruction loaded:
//   Shift-DR   -> scan_en = 1: the chain shifts one bit per tck, tdi -> tdo
//   Capture-DR -> en = 1 for one tck: one normal cycle, the flops capture
//   any other state: scan_en = 0 and en = 0, so every flop holds its value
// The flip-flops already have an enable, so no clock gating is needed.
module dft_top #(
  parameter int N  = 2,
  parameter int AW = 8,
  parameter int ACCW = 32
) (
  // normal operation
  input  logic                sys_clk,
  input  logic                rst_n,
  input  logic                en,
  input  logic                clear,
  input  logic [N*AW-1:0]     a_col,
  input  logic [N*AW-1:0]     b_row,
  output logic [N*N*ACCW-1:0] c_out,
  // test
  input  logic                test_mode,
  input  logic                tck,
  input  logic                trst_n,
  input  logic                tms,
  input  logic                tdi,
  output logic                tdo,
  output logic                tdo_en
);

  localparam logic [3:0] CAP_DR = 4'h6, SH_DR = 4'h2;

  logic [3:0] state, ir;
  logic       sel_scan, scan_out;

  jtag_tap u_tap (
    .tck, .trst_n, .tms, .tdi, .tdo, .tdo_en,
    .state, .ir, .sel_scan, .scan_tdo(scan_out)
  );

  // in a real chip this is a glitch-free clock-mux cell
  logic core_clk;
  assign core_clk = test_mode ? tck : sys_clk;

  logic core_en, core_scan_en;
  assign core_scan_en = test_mode && sel_scan && (state == SH_DR);
  assign core_en      = test_mode ? (sel_scan && state == CAP_DR) : en;

  systolic_core_scan u_core (
    .clk      (core_clk),
    .rst_n    (rst_n),
    .en       (core_en),
    .clear    (clear),
    .a_col    (a_col),
    .b_row    (b_row),
    .c_out    (c_out),
    .scan_en  (core_scan_en),
    .scan_in  (tdi),
    .scan_out (scan_out)
  );

endmodule
