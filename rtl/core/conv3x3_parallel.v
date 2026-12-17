// One 3x3 window per transfer. Lane 0 (top left) occupies bits [7:0].
// The sink is always ready. No registers inside the multiplier/adder tree.
`timescale 1ns/1ps
`default_nettype none
module conv3x3_parallel (
    input  wire               clk,
    input  wire               rst,
    input  wire               in_valid,
    output wire               in_ready,
    input  wire [71:0]        window,
    input  wire [71:0]        weights,
    output reg                out_valid,
    output reg signed [31:0]  out_data
);
    assign in_ready = !rst;

    wire signed [31:0] term [0:8];
    genvar i;
    generate
        for (i = 0; i < 9; i = i + 1) begin : lanes
            wire signed [7:0] pixel  = window[8*i +: 8];
            wire signed [7:0] weight = weights[8*i +: 8];
            wire signed [15:0] product = pixel * weight;
            assign term[i] = {{16{product[15]}}, product};
        end
    endgenerate

    // Eight additions. Split into groups of 5 and 4 (depths 3 and 2).
    wire signed [31:0] sum01 = term[0] + term[1];
    wire signed [31:0] sum34 = term[3] + term[4];
    wire signed [31:0] sum56 = term[5] + term[6];
    wire signed [31:0] sum78 = term[7] + term[8];
    wire signed [31:0] sum012 = sum01 + term[2];
    wire signed [31:0] sum5678 = sum56 + sum78;
    wire signed [31:0] sum01234 = sum012 + sum34;
    wire signed [31:0] result = sum01234 + sum5678;

    always @(posedge clk) begin
        if (rst) begin
            out_valid <= 1'b0;
            out_data <= 32'sd0;
        end else begin
            out_valid <= in_valid && in_ready;
            out_data <= result;  // meaningful only when out_valid is high
        end
    end
endmodule
`default_nettype wire
