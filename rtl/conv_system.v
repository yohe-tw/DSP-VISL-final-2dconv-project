`timescale 1ns/1ps
`default_nettype none
// The mapped composition and RTL simulation share exactly this wiring.
module conv_system #(parameter MODE=0, LANES=1) (
    input wire clk, rst, src_valid,
    output wire src_ready,
    input wire [1:0] bandwidth,
    input wire [71:0] pixels, weights,
    output wire [3:0] read_count,
    output wire out_valid,
    output wire [32*LANES-1:0] out_data
);
    wire window_valid, window_ready;
    wire [72*LANES-1:0] window;
`ifdef MAPPED_FRONT
    `MAPPED_FRONT
`else
    conv_front #(.MODE(MODE),.LANES(LANES))
`endif
    front (
        .clk(clk), .rst(rst), .src_valid(src_valid), .src_ready(src_ready),
        .bandwidth(bandwidth), .pixels(pixels), .read_count(read_count),
        .window_valid(window_valid), .window_ready(window_ready), .window(window)
    );
    `CORE core (
        .clk(clk), .rst(rst), .in_valid(window_valid), .in_ready(window_ready),
        .window(window), .weights(weights), .out_valid(out_valid), .out_data(out_data)
    );
endmodule
`default_nettype wire
