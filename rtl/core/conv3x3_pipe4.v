`timescale 1ns/1ps
`default_nettype none
module conv3x3_pipe4 (
    input wire clk, rst, in_valid,
    output wire in_ready,
    input wire [71:0] window, weights,
    output wire out_valid,
    output wire signed [31:0] out_data
);
    conv_pipelined #(.STAGES(4)) core (
        .clk(clk), .rst(rst), .in_valid(in_valid), .in_ready(in_ready),
        .window(window), .weights(weights), .out_valid(out_valid), .out_data(out_data)
    );
endmodule
`default_nettype wire
