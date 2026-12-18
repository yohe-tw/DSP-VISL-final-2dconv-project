`timescale 1ns/1ps
`default_nettype none
module conv3x3_wino12 (
    input wire clk, rst, in_valid,
    output wire in_ready,
    input wire [143:0] window,
    input wire [71:0] weights,
    output wire out_valid,
    output wire [63:0] out_data
);
    wino_pair #(.FOLD(0)) pair (
        .clk(clk), .rst(rst), .in_valid(in_valid), .in_ready(in_ready),
        .window(window), .weights(weights), .out_valid(out_valid), .out_data(out_data)
    );
endmodule
`default_nettype wire
