`timescale 1ns/1ps
`default_nettype none
// Same 5+4 reduction as P9. Every stage advances even when a bubble enters.
module conv_pipelined #(parameter STAGES = 2) (
    input wire clk, rst, in_valid,
    output wire in_ready,
    input wire [71:0] window, weights,
    output wire out_valid,
    output reg signed [31:0] out_data
);
    assign in_ready = !rst;
    reg [STAGES-1:0] valid_q;
    assign out_valid = valid_q[STAGES-1];
    reg signed [15:0] product [0:8];
    wire signed [31:0] p [0:8];
    genvar i;
    generate
        for (i=0; i<9; i=i+1) begin : lanes
            wire signed [7:0] x = window[8*i +: 8];
            wire signed [7:0] k = weights[8*i +: 8];
            always @(posedge clk) product[i] <= x * k;
            assign p[i] = {{16{product[i][15]}},product[i]};
        end
    endgenerate
    wire signed [31:0] s01 = p[0]+p[1], s34 = p[3]+p[4];
    wire signed [31:0] s56 = p[5]+p[6], s78 = p[7]+p[8];
    wire signed [31:0] result;
    generate
        if (STAGES == 4) begin : cuts
            reg signed [31:0] a01, a2, a34, a56, a78;
            reg signed [31:0] b012, b34, b5678;
            always @(posedge clk) begin
                a01 <= s01;
                a2 <= p[2];   // Bypass the first addition with matching delay.
                a34 <= s34;
                a56 <= s56;
                a78 <= s78;
                b012 <= a01 + a2;
                b34 <= a34;
                b5678 <= a56 + a78;
            end
            assign result = (b012 + b34) + b5678;
        end else begin : two
            assign result = ((s01 + p[2]) + s34) + (s56 + s78);
        end
    endgenerate
    always @(posedge clk) begin
        if (rst) begin
            valid_q <= 0;
            out_data <= 0;
        end else begin
            valid_q <= {valid_q[STAGES-2:0],in_valid};
            out_data <= result;
        end
    end
endmodule
`default_nettype wire
