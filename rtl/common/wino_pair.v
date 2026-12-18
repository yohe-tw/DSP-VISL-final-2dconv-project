`timescale 1ns/1ps
`default_nettype none
module wino_pair #(parameter FOLD=0) (
    input wire clk, rst, in_valid,
    output wire in_ready,
    input wire [143:0] window,
    input wire [71:0] weights,
    output reg out_valid,
    output reg [63:0] out_data
);
    reg busy;
    assign in_ready = !rst && !busy;
    wire take = in_valid && in_ready;
    wire finish = FOLD ? busy : take;
    wire signed [18:0] p [0:11];
    genvar r, j;
    generate
        for (r=0; r<3; r=r+1) begin : row
            wire signed [8:0] a = $signed(window[24*r +: 8]);
            wire signed [8:0] b = $signed(window[24*r+8 +: 8]);
            wire signed [8:0] c = $signed(window[24*r+16 +: 8]);
            wire signed [8:0] d = $signed(window[24*r+88 +: 8]);
            wire signed [9:0] x = $signed(weights[24*r +: 8]);
            wire signed [9:0] y = $signed(weights[24*r+8 +: 8]);
            wire signed [9:0] z = $signed(weights[24*r+16 +: 8]);
            wire signed [8:0] v [0:3];
            wire signed [9:0] u [0:3];
            assign v[0]=a-c;
            assign v[1]=b+c;
            assign v[2]=c-b;
            assign v[3]=b-d;
            assign u[0]=x<<<1;
            assign u[1]=(x+z)+y;
            assign u[2]=(x+z)-y;
            assign u[3]=z<<<1;
            for (j=0; j<(FOLD ? 2 : 4); j=j+1) begin : unit
                if (FOLD) begin : shared
                    reg signed [8:0] vr;
                    reg signed [9:0] ur;
                    always @(posedge clk) begin
                        if (rst) begin
                            vr <= 0;
                            ur <= 0;
                        end else if (take) begin
                            vr <= v[j+2];
                            ur <= u[j+2];
                        end
                    end
                    wire signed [8:0] lhs = busy ? vr : v[j];
                    wire signed [9:0] rhs = busy ? ur : u[j];
                    assign p[4*r+j] = lhs * rhs;
                end else begin : direct
                    assign p[4*r+j] = v[j] * u[j];
                end
            end
        end
    endgenerate
    wire signed [19:0] s [0:3];
    generate
        for (j=0; j<(FOLD ? 2 : 4); j=j+1) begin : reduce_rows
            wire signed [19:0] total = p[j]+p[4+j]+p[8+j];
            if (FOLD) begin : partial
                reg signed [19:0] saved;
                always @(posedge clk)
                    if (rst) saved <= 0;
                    else if (take) saved <= total;
                assign s[j] = saved;
                assign s[j+2] = total;
            end else assign s[j] = total;
        end
    endgenerate
    // S1 +/- S2 expands to twice nine INT8 products (abs <= 294912).
    // The final scaled direct result has the same bound.
    wire signed [19:0] l = (s[1]+s[2])+s[0];
    wire signed [19:0] h = (s[1]-s[2])-s[3];
    always @(posedge clk) begin
        if (rst) begin
            busy <= 0;
            out_valid <= 0;
            out_data <= 0;
        end else begin
            busy <= FOLD && take;
            out_valid <= finish;
            out_data <= {{12{h[19]}},h >>> 1,{12{l[19]}},l >>> 1};
`ifndef SYNTHESIS
            if (finish && {l[0],h[0]} !== 2'b00) $fatal(1,"Inexact pair");
`endif
        end
    end
endmodule
`default_nettype wire
