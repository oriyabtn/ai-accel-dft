// jtag_tap.sv - IEEE 1149.1 TAP controller with IDCODE and BYPASS
//
// Four pins: tck, tms, tdi, tdo (trst_n is the optional async reset pin).
// The 16-state machine moves on the rising edge of tck, steered by tms.
// Shift registers move on the rising edge; tdo and the instruction
// update change on the falling edge, as the standard requires.
//
// Instructions (4 bits):  IDCODE = 0001  (selected after reset)
//                         SCAN   = 0010  (the chip's scan chain sits between tdi and tdo)
//                         BYPASS = 1111  (also used for any unknown code)
module jtag_tap #(
  parameter logic [31:0] IDCODE_VALUE = 32'h1ACC_E001  // bit 0 must be 1
) (
  input  logic       tck,
  input  logic       trst_n,
  input  logic       tms,
  input  logic       tdi,
  output logic       tdo,
  output logic       tdo_en,     // 1 while shifting; tdo is undriven otherwise
  output logic [3:0] state,      // current TAP state, for tests and debug
  output logic [3:0] ir,         // current instruction
  // a user data register outside the TAP (here: the scan chain)
  output logic       sel_scan,   // the SCAN instruction is loaded
  input  logic       scan_tdo    // last bit of that register
);

  // state codes: the encoding suggested in the standard
  localparam logic [3:0]
    TLR = 4'hF, RTI = 4'hC,
    SEL_DR = 4'h7, CAP_DR = 4'h6, SH_DR = 4'h2, EX1_DR = 4'h1,
    PA_DR  = 4'h3, EX2_DR = 4'h0, UPD_DR = 4'h5,
    SEL_IR = 4'h4, CAP_IR = 4'hE, SH_IR = 4'hA, EX1_IR = 4'h9,
    PA_IR  = 4'hB, EX2_IR = 4'h8, UPD_IR = 4'hD;

  localparam logic [3:0] I_IDCODE = 4'b0001, I_SCAN = 4'b0010, I_BYPASS = 4'b1111;

  // ---------------------------------------------------------------- state machine
  logic [3:0] next;
  always_comb begin
    case (state)
      TLR:    next = tms ? TLR    : RTI;
      RTI:    next = tms ? SEL_DR : RTI;
      SEL_DR: next = tms ? SEL_IR : CAP_DR;
      CAP_DR: next = tms ? EX1_DR : SH_DR;
      SH_DR:  next = tms ? EX1_DR : SH_DR;
      EX1_DR: next = tms ? UPD_DR : PA_DR;
      PA_DR:  next = tms ? EX2_DR : PA_DR;
      EX2_DR: next = tms ? UPD_DR : SH_DR;
      UPD_DR: next = tms ? SEL_DR : RTI;
      SEL_IR: next = tms ? TLR    : CAP_IR;
      CAP_IR: next = tms ? EX1_IR : SH_IR;
      SH_IR:  next = tms ? EX1_IR : SH_IR;
      EX1_IR: next = tms ? UPD_IR : PA_IR;
      PA_IR:  next = tms ? EX2_IR : PA_IR;
      EX2_IR: next = tms ? UPD_IR : SH_IR;
      UPD_IR: next = tms ? SEL_DR : RTI;
      default: next = TLR;
    endcase
  end

  always_ff @(posedge tck or negedge trst_n) begin
    if (!trst_n) state <= TLR;
    else         state <= next;
  end

  // ---------------------------------------------------------------- instruction register
  logic [3:0] ir_sr;                       // shift stage
  always_ff @(posedge tck) begin
    if (state == CAP_IR)     ir_sr <= 4'b0001;        // standard: the two low bits are 01
    else if (state == SH_IR) ir_sr <= {tdi, ir_sr[3:1]};
  end

  always_ff @(negedge tck or negedge trst_n) begin    // update stage
    if (!trst_n)              ir <= I_IDCODE;
    else if (state == TLR)    ir <= I_IDCODE;
    else if (state == UPD_IR) ir <= ir_sr;
  end

  // ---------------------------------------------------------------- data registers
  logic        bypass_sr;
  logic [31:0] idcode_sr;
  logic        sel_idcode;
  assign sel_idcode = (ir == I_IDCODE);
  assign sel_scan   = (ir == I_SCAN);

  always_ff @(posedge tck) begin
    if (state == CAP_DR) begin
      bypass_sr <= 1'b0;
      idcode_sr <= IDCODE_VALUE;
    end else if (state == SH_DR) begin
      bypass_sr <= tdi;
      if (sel_idcode) idcode_sr <= {tdi, idcode_sr[31:1]};
    end
  end

  // ---------------------------------------------------------------- tdo, on the falling edge
  always_ff @(negedge tck or negedge trst_n) begin
    if (!trst_n) begin
      tdo    <= 1'b0;
      tdo_en <= 1'b0;
    end else begin
      tdo_en <= (state == SH_IR) || (state == SH_DR);
      if (state == SH_IR)      tdo <= ir_sr[0];
      else if (state == SH_DR) tdo <= sel_idcode ? idcode_sr[0] :
                                      sel_scan   ? scan_tdo     : bypass_sr;
      else                     tdo <= 1'b0;
    end
  end

endmodule
