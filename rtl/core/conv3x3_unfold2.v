`timescale 1ns/1ps
`default_nettype none
// One atomic pair per transfer. Low lane is the left pixel, high lane the right.
module conv3x3_unfold2 (
    input wire clk, rst, in_valid,
    output wire in_ready,
    input wire [143:0] window,
    input wire [71:0] weights,
    output wire out_valid,
    output wire [63:0] out_data
);
    wire [1:0] ready, valid;
    assign in_ready = &ready;
    assign out_valid = &valid;
    genvar i;
    generate
        for (i=0; i<2; i=i+1) begin : pair
            conv3x3_parallel p9 (
                .clk(clk), .rst(rst), .in_valid(in_valid), .in_ready(ready[i]),
                .window(window[72*i +: 72]), .weights(weights),
                .out_valid(valid[i]), .out_data(out_data[32*i +: 32])
            );
        end
    endgenerate
endmodule
`default_nettype wire
