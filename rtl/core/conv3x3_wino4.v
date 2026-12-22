`timescale 1ns/1ps
`default_nettype none
// Each even pair contributes only the row absent from the following odd pair.
module conv3x3_wino4 (
    input wire clk, rst, in_valid,
    output wire in_ready,
    input wire [143:0] window,
    input wire [71:0] weights,
    output wire out_valid,
    output wire [63:0] out_data
);
    localparam EVEN=0, ODD=1, WAIT_LAST=2, DRAIN=3;
    reg [1:0] state;
    reg [3:0] col, wr;
    reg [31:0] first [0:14];
    reg [63:0] lower [0:14];
    wire [127:0] tile, result;
    wire ready, done;
    genvar r;
    generate
        for (r=0; r<3; r=r+1) begin : unpack
            assign tile[32+32*r +: 32] = {window[88+24*r +: 8],window[24*r +: 24]};
        end
    endgenerate
    assign tile[31:0] = first[col];
    assign in_ready = !rst && (state==EVEN || (state==ODD && ready));
    wino_tile core (
        .clk(clk), .rst(rst), .in_valid(state==ODD && in_valid), .in_ready(ready),
        .window(tile), .weights(weights), .out_valid(done), .out_data(result)
    );
    assign out_valid = done || state==DRAIN;
    assign out_data = state==DRAIN ? lower[col] : result[63:0];
    // Both arrays are completely refilled before read after any reset.
    always @(posedge clk) begin
        if (rst) begin
            col <= 0;
            wr <= 0;
            state <= EVEN;
        end else begin
            if (in_ready && in_valid) begin
                if (state==EVEN) first[col] <= tile[63:32];
                col <= col==14 ? 0 : col+1'b1;
                if (col==14) state <= state==EVEN ? ODD : WAIT_LAST;
            end
            if (done) begin
                lower[wr] <= result[127:64];
                wr <= wr==14 ? 0 : wr+1'b1;
                if (wr==14) state <= DRAIN;
            end
            if (state==DRAIN) begin
                col <= col==14 ? 0 : col+1'b1;
                if (col==14) state <= EVEN;
            end
        end
    end
endmodule
`default_nettype wire
