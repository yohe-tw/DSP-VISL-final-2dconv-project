`timescale 1ns/1ps
`default_nettype none
// MULTS = 1 or 3. The first group is computed on the accepting edge.
// Only the remaining operands are stored. No separate load or drain cycle.
module conv_folded #(parameter MULTS = 1) (
    input wire clk, rst, in_valid,
    output wire in_ready,
    input wire [71:0] window, weights,
    output reg out_valid,
    output reg signed [31:0] out_data
);
    localparam GROUPS = 9 / MULTS;
    localparam BITS = 8 * MULTS;
    reg [$clog2(GROUPS)-1:0] step;
    reg [71-BITS:0] pixels_q, weights_q;
    reg signed [31:0] acc;
    wire first = (step == 0);
    assign in_ready = first && !rst;
    wire [BITS-1:0] x = first ? window[BITS-1:0] : pixels_q[BITS-1:0];
    wire [BITS-1:0] k = first ? weights[BITS-1:0] : weights_q[BITS-1:0];

    wire signed [31:0] term [0:MULTS-1];
    genvar i;
    generate
        for (i=0; i<MULTS; i=i+1) begin : lanes
            wire signed [7:0] a = x[8*i +: 8];
            wire signed [7:0] b = k[8*i +: 8];
            wire signed [15:0] p = a * b;
            assign term[i] = {{16{p[15]}},p};
        end
    endgenerate
    wire signed [31:0] partial;
    generate
        if (MULTS == 1) assign partial = term[0];
        else assign partial = (term[0] + term[1]) + term[2];
    endgenerate
    wire signed [31:0] next_acc = (first ? 32'sd0 : acc) + partial;
    always @(posedge clk) begin
        if (rst) begin
            step <= 0;
            out_valid <= 0;
            out_data <= 0;
        end else begin
            out_valid <= 0;
            if (!first || in_valid) begin
                pixels_q <= first ? window[71:BITS] : (pixels_q >> BITS);
                weights_q <= first ? weights[71:BITS] : (weights_q >> BITS);
                if (step == GROUPS-1) begin
                    out_data <= next_acc;
                    out_valid <= 1;
                    step <= 0;
                end else begin
                    acc <= next_acc;
                    step <= step + 1'b1;
                end
            end
        end
    end
endmodule
`default_nettype wire
